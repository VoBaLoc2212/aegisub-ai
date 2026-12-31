"""Local Japanese readings and display-preserving karaoke units."""

import re
import unicodedata
from functools import lru_cache

# Keep long vowels as separate units. The timing model sees the vowel of each
# sung unit, including the second vowel of a long note.
_KANA = {}
for chars, roman in [
    ("アイウエオ", "a i u e o"),
    ("ァィゥェォ", "a i u e o"),
    ("カキクケコ", "ka ki ku ke ko"),
    ("ガギグゲゴ", "ga gi gu ge go"),
    ("サシスセソ", "sa shi su se so"),
    ("ザジズゼゾ", "za ji zu ze zo"),
    ("タチツテト", "ta chi tsu te to"),
    ("ダヂヅデド", "da ji zu de do"),
    ("ナニヌネノ", "na ni nu ne no"),
    ("ハヒフヘホ", "ha hi fu he ho"),
    ("バビブベボ", "ba bi bu be bo"),
    ("パピプペポ", "pa pi pu pe po"),
    ("マミムメモ", "ma mi mu me mo"),
    ("ラリルレロ", "ra ri ru re ro"),
    ("ヤユヨャュョ", "ya yu yo ya yu yo"),
    ("ワヮヰヱヲンヴヵヶ", "wa wa i e wo n vu ka ke"),
]:
    _KANA.update(zip(chars, roman.split(), strict=True))
for first, base in zip(
    "キギシジチヂニヒビピミリ",
    ["ky", "gy", "sh", "j", "ch", "j", "ny", "hy", "by", "py", "my", "ry"],
    strict=True,
):
    for small, vowel in zip("ャュョェ", "auoe", strict=True):
        _KANA[first + small] = base + vowel
_KANA.update(
    {
        "ウィ": "wi",
        "ウェ": "we",
        "ウォ": "wo",
        "イェ": "ye",
        "ティ": "ti",
        "ディ": "di",
        "トゥ": "tu",
        "ドゥ": "du",
        "テュ": "tyu",
        "デュ": "dyu",
        "ファ": "fa",
        "フィ": "fi",
        "フェ": "fe",
        "フォ": "fo",
        "フュ": "fyu",
        "ヴァ": "va",
        "ヴィ": "vi",
        "ヴェ": "ve",
        "ヴォ": "vo",
        "ヴュ": "vyu",
        "ツァ": "tsa",
        "ツィ": "tsi",
        "ツェ": "tse",
        "ツォ": "tso",
        "クァ": "kwa",
        "グァ": "gwa",
    }
)


@lru_cache(maxsize=1)
def dictionary():
    try:
        from sudachipy import dictionary as sudachi

        return sudachi.Dictionary()
    except ImportError as exc:
        raise ValueError(
            "Cần từ điển tiếng Nhật. Cài requirements-v2.txt trong môi trường dự án."
        ) from exc


def kana_units(kana):
    """Return units and an uncertainty flag for unhandled signs."""
    out = []
    double = False
    uncertain = False
    pos = 0
    while pos < len(kana):
        char = kana[pos]
        pos += 1
        if char == "ッ":
            double = True
            continue
        if char == "ー":
            if out and out[-1][-1] in "aiueo":
                out.append(out[-1][-1])
            else:
                uncertain = True
            continue
        if pos < len(kana) and char + kana[pos] in _KANA:
            char += kana[pos]
            pos += 1
        unit = _KANA.get(char)
        if not unit:
            uncertain = True
            continue
        if double:
            if unit[0] not in "aiueon":
                unit = ("t" if unit.startswith("ch") else unit[0]) + unit
            else:
                uncertain = True
            double = False
        if unit == "n" and out and out[-1][-1] in "aiueo":
            out[-1] += "n"
        else:
            if out and out[-1].endswith("n") and unit[0] in "aiueoy":
                out[-1] += "'"
            out.append(unit)
    return out, uncertain or double


def readings(text):
    """Split at lexical boundaries, joining inflections before resolving small tsu."""
    raw = unicodedata.normalize("NFKC", text)
    groups = []
    uncertain = False
    for token in dictionary().create().tokenize(raw):
        surface = token.surface()
        pos, sub = token.part_of_speech()[:2]
        if not surface.strip() or pos in {"空白", "補助記号"}:
            continue
        if re.fullmatch("[A-Za-z]+", surface):
            groups.append((surface, True))
            uncertain = True
            continue
        reading = token.reading_form()
        if pos == "助詞":
            reading = {"は": "ワ", "へ": "エ", "を": "ヲ"}.get(surface, reading)
        if not re.search("[ァ-ヺー]", reading):
            uncertain |= any(x.isalnum() for x in surface)
            continue
        uncertain |= (
            token.is_oov() or sub == "固有名詞" or any(c.isdigit() for c in surface)
        )
        if (
            groups
            and not groups[-1][1]
            and (
                pos == "接尾辞"
                or (pos == "助動詞" and surface not in {"です", "だ", "だろう"})
                or groups[-1][0].endswith("ッ")
                or (pos == "助詞" and sub == "接続助詞" and surface in {"て", "で"})
            )
        ):
            groups[-1] = (groups[-1][0] + reading, False)
        else:
            groups.append((reading, False))
    result = []
    for reading, english in groups:
        units, bad = ([reading], False) if english else kana_units(reading)
        uncertain |= bad
        if units:
            result.append(units)
    return result, uncertain


def phrases(text, limit=22):
    """Keep a Japanese phrase together and never break inside a dictionary token."""
    groups, review = readings(text)
    rows = []
    for group in groups:
        if not rows or len(rows[-1]) + len(group) > limit:
            rows.append([])
        if rows[-1]:
            group[0] = " " + group[0]
        rows[-1].extend(group)
    return rows, review
