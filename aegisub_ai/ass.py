"""ASS v4+ input, style filtering, karaoke tags and output. Times in centiseconds."""

import itertools
import re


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


def timestamp(t):
    h, rem = divmod(t, 360000)
    m, rem = divmod(rem, 6000)
    s, cs = divmod(rem, 100)
    return f"{h}:{m:02}:{s:02}.{cs:02}"


def safe(text):
    return re.sub(r"[\r\n\t]", " ", text).translate(str.maketrans("{}\\", "（）＼"))


def karaoke(line, tag):
    if tag == "off" or any(w["plain"] for w in line["words"]):
        return safe(line["text"])
    if tag not in ("k", "kf"):
        raise ValueError("Kiểu karaoke không hợp lệ.")
    cursor, out = line["start"], []
    for i, w in enumerate(line["words"]):
        start, end = max(cursor, w["start"]), min(line["end"], w["end"])
        if start > cursor:
            out.append(f"{{\\k{start - cursor}}}")
        text = w["text"] if i else w["text"].lstrip()
        out.append(f"{{\\{tag}{end - start}}}{safe(text)}")
        cursor = end
    if cursor < line["end"]:
        out.append(f"{{\\k{line['end'] - cursor}}}")
    return "".join(out)


def render(lines, tag="kf"):
    out = [HEADER]
    for line in lines:
        a, b = timestamp(line["start"]), timestamp(line["end"])
        name = "CHECK" if line["review"] else ""
        out.append(f"Dialogue: 0,{a},{b},Lyrics,{name},0,0,0,,{karaoke(line, tag)}\n")
    return "".join(out)
