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


# Match the original Unicode IGNORECASE character classes explicitly.
# The ASCII ranges also matched long s, Kelvin sign, and dotted/dotless i.
_CONSONANTS = frozenset("bcdfghjklmnpqrstvwxyzBCDFGHJKLMNPQRSTVWXYZ\u017f\u212a")
_TOKEN_VOWELS = frozenset("aeiouAEIOU\u0101\u0100\u012b\u012a\u016b\u016a\u0113\u0112\u014d\u014c\u0130\u0131")


def _romaji_starts(row):
    """Yield the old auto-unit match starts in one forward pass."""
    i, size = 0, len(row)
    while i < size:
        start = i
        # A greedy consonant prefix followed by a vowel, or a consonant-
        # only fallback run. Every old ASCII-range letter belongs to one
        # of these two classes; no second scan or backtracking is needed.
        while i < size and row[i] in _CONSONANTS:
            i += 1
        if i < size and row[i] in _TOKEN_VOWELS:
            i += 1
            # Assimilate n/N only when not immediately followed by a
            # vowel or y/Y, exactly as the former negative lookahead did.
            if i < size and row[i] in "nN" and (
                i + 1 == size or (row[i + 1] not in _TOKEN_VOWELS and row[i + 1] not in "yY")
            ):
                i += 1
            yield start
        elif i > start:
            yield start
        else:
            i += 1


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
            starts = list(_romaji_starts(row))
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
