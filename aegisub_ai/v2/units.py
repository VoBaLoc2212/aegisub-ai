"""Map supplied syllables into a small, fixed phonetic inventory."""

import re
import unicodedata

VOWELS = "aiueon?"
INITIALS = "_kstnhmyrwgzdbpjcfv?"


def latin(text):
    return re.sub("[^a-z]", "", unicodedata.normalize("NFKD", text.lower()))


def classes(text):
    u = latin(text)
    vowels = re.findall("[aeiou]", u)
    v = vowels[-1] if vowels else ("n" if u == "n" else "?")
    c = u[0] if u else "?"
    if c in "aiueo":
        c = "_"
    return VOWELS.index(v), INITIALS.index(c if c in INITIALS else "?")


def tokenize(lyrics):
    """An explicit pipe anywhere on a line disables auto-splitting for that line."""
    rows = []
    for row in lyrics.strip().splitlines():
        row = row.strip()
        if not row:
            continue
        if "|" in row:
            units = row.split("|")
        else:
            starts = [
                m.start()
                for m in re.finditer(
                    r"(?i)[b-df-hj-np-tv-z]*[aeiouāīūēō](?:n(?![aeiouāīūēōy]))?|[a-z]+",
                    row,
                )
            ]
            if not starts:
                raise ValueError("Cần lời Romaji, mỗi câu một dòng.")
            starts[0] = 0
            units = [row[a:b] for a, b in zip(starts, starts[1:] + [len(row)])]
        if any(not latin(u) for u in units):
            raise ValueError("Mỗi phần giữa hai dấu | phải có chữ Latin.")
        rows.append(units)
    if not rows:
        raise ValueError("Hãy nhập lời Romaji.")
    return rows
