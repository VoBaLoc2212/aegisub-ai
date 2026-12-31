"""Independent, stable review reasons shared by alignment and refinement."""

LOW_ONSET = "LOW_ONSET_STRENGTH"
UNIT_DURATION = "UNIT_DURATION"
LOW_ASR = "LOW_ASR_CONFIDENCE"
UNCERTAIN_READING = "UNCERTAIN_READING"
TIMING_DRIFT = "TIMING_DRIFT"
UNSPECIFIED = "UNSPECIFIED_REVIEW"


def reasons(line):
    codes = set(line.get("review_reasons", []))
    if line.get("review") and not codes:
        codes.add(UNSPECIFIED)
    return codes


def mark(line, codes):
    codes = sorted(set(codes))
    line["review_reasons"] = codes
    line["review"] = bool(codes)


def unit_reasons(words):
    codes = set()
    if any(w["prob"] < 0.25 for w in words):
        codes.add(LOW_ONSET)
    if any(w["end"] - w["start"] > 150 or w["end"] - w["start"] <= 8 for w in words):
        codes.add(UNIT_DURATION)
    return codes


def drift_reasons(line, start, end):
    # An ASR segment may contain multiple lyric rows. Only check extensions
    # outside the source segment, not interior row boundaries.
    return {TIMING_DRIFT} if line["start"] < start - 100 or line["end"] > end + 100 else set()
