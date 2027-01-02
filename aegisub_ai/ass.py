"""ASS v4+ input, style filtering, karaoke tags and output. Times in centiseconds."""

import itertools
import re
from numbers import Integral


# Match the default Python 3.12 decimal conversion limit explicitly, even
# when an embedding application disables or raises its interpreter limit.
_MAX_ASS_HOUR_DIGITS = 4300


def read_time(value):
    # The old regexp accepted Unicode decimal digits, but only ASCII 0-5
    # for the minute/second tens. Check the fixed suffix and bounded hours
    # directly instead of searching/backtracking over an untrusted field.
    clean = value.strip()
    colon = clean.find(":", 0, _MAX_ASS_HOUR_DIGITS + 1)
    if 1 <= colon <= _MAX_ASS_HOUR_DIGITS and len(clean) == colon + 9:
        # Only make slices after checking the full bounded shape.
        hours, tail = clean[:colon], clean[colon + 1:]
        if (
            hours.isdecimal() and tail[2] == ":" and tail[5] == "."
            and tail[0] in "012345" and tail[3] in "012345"
            and tail[1].isdecimal() and tail[4].isdecimal()
            and tail[6:].isdecimal()
        ):
            h, m, s, t = int(hours), int(tail[:2]), int(tail[3:5]), int(tail[6:])
            return ((h * 60 + m) * 60 + s) * 100 + t
    detail = value if len(value) <= 128 else value[:128] + "..."
    raise ValueError(f"Mốc ASS không hợp lệ: {detail}")


def references(ass):
    ranges = []
    for row in ass.lstrip("\ufeff").splitlines():
        if not row.lower().startswith("dialogue:"):
            continue
        fields = row.split(":", 1)[1].split(",", 9)
        if len(fields) != 10:
            raise ValueError("Cần tệp ASS v4+ với đủ 10 trường Dialogue.")
        a, b = map(read_time, fields[1:3])
        if b <= a:
            raise ValueError("Có câu không có thời lượng.")
        ranges.append((a, b))
    ranges.sort()
    if not ranges or any(x[1] > y[0] for x, y in itertools.pairwise(ranges)):
        raise ValueError("Cần một lớp lời hát với các dòng Dialogue không chồng nhau.")
    return ranges


def read_ass(path, style=""):
    text = path.read_text(encoding="utf-8-sig")
    rows = []
    styles = set()
    for row in text.splitlines():
        if not row.lower().startswith("dialogue:"):
            continue
        fields = row.split(":", 1)[1].split(",", 9)
        if len(fields) != 10:
            raise ValueError("Cần ASS v4+ với đủ 10 trường.")
        label = fields[3].strip()
        styles.add(label)
        if not style or label.casefold() == style.casefold():
            rows.append(row)
    if not rows:
        raise ValueError(
            f"Không có dòng Dialogue phù hợp. Style hiện có: {', '.join(sorted(styles)) or 'trống'}"
        )
    selected = "\n".join(rows)
    references(selected)
    return selected


HEADER = """[Script Info]
Title: Aegisub AI
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Lyrics,Arial,68,&H0049E8FF,&H00FFFFFF,&H00201712,&H88000000,-1,0,0,0,100,100,0,0,1,3,1,2,65,65,75,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _centisecond(value):
    if isinstance(value, bool) or not isinstance(value, Integral) or value < 0:
        raise ValueError("ASS timestamp must be a nonnegative integer centisecond")
    return int(value)


def _dialogue_span(line):
    start, end = _centisecond(line["start"]), _centisecond(line["end"])
    if end <= start:
        raise ValueError("ASS dialogue must have positive duration")
    return start, end


def timestamp(t):
    t = _centisecond(t)
    h, rem = divmod(t, 360000)
    m, rem = divmod(rem, 6000)
    s, cs = divmod(rem, 100)
    return f"{h}:{m:02}:{s:02}.{cs:02}"


def safe(text):
    return re.sub(r"[\r\n\t]", " ", text).translate(str.maketrans("{}\\", "（）＼"))


def _karaoke_spans(words, line_start, line_end):
    """Yield valid, ordered intersections with the dialogue interval.

    Legacy timing.group profiles keep original word evidence and intentionally
    trim the first or last word when a learned line head/tail moves inward.
    Permit just those outer-edge trims; never repair an overlap between words,
    reorder them or fabricate a duration for a wholly excluded word.
    """
    raw_end = 0
    for i, word in enumerate(words):
        start, end = _centisecond(word["start"]), _centisecond(word["end"])
        if not raw_end <= start <= end:
            raise ValueError("Karaoke words must be ordered, non-overlapping, nonnegative intervals")
        raw_end = end
        if start == end:
            # ASS permits explicit instant units (k0/kf0). Do not fabricate
            # one by clipping a positive unit completely out of the dialogue.
            if not line_start <= start <= line_end:
                raise ValueError("Zero-duration karaoke word is outside dialogue")
            yield start, end, word["text"]
            continue
        if (start < line_start and i != 0) or (end > line_end and i != len(words) - 1):
            raise ValueError("Karaoke word extends beyond an interior dialogue boundary")
        start, end = max(start, line_start), min(end, line_end)
        if end <= start:
            raise ValueError("Karaoke word has no positive intersection with dialogue")
        yield start, end, word["text"]


def karaoke(line, tag):
    line_start, line_end = _dialogue_span(line)
    if tag not in ("off", "k", "kf"):
        raise ValueError("Kiểu karaoke không hợp lệ.")
    if tag == "off":
        return safe(line["text"])
    words = line["words"]
    if not words or any(w["plain"] for w in words):
        # No trustworthy timed units: keep the ordinary dialogue text.
        return safe(line["text"])

    cursor, out = line_start, []
    for i, (start, end, text) in enumerate(_karaoke_spans(words, line_start, line_end)):
        if start > cursor:
            out.append(f"{{\\k{start - cursor}}}")
        # Legacy ASR word evidence may contain a prefix stripped from line.text.
        # Keep it when the supplied line preserves it, and keep authored rests.
        if i == 0 and text.strip() and not line["text"].startswith(text):
            text = text.lstrip()
        out.append(f"{{\\{tag}{end - start}}}{safe(text)}")
        cursor = end
    if cursor < line_end:
        out.append(f"{{\\k{line_end - cursor}}}")
    return "".join(out)


def render(lines, tag="kf"):
    out = [HEADER]
    for line in lines:
        a, b = timestamp(line["start"]), timestamp(line["end"])
        name = "CHECK" if line["review"] else ""
        out.append(f"Dialogue: 0,{a},{b},Lyrics,{name},0,0,0,,{karaoke(line, tag)}\n")
    return "".join(out)
