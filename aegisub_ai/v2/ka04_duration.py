"""KA04 fixed-line duration allocator; experimental and disabled by default.

Pure integer-centisecond allocation only. No audio, feature arrays, model
weights, reference annotations, training, filesystem or serving side effects.
"""
from copy import deepcopy
from fractions import Fraction
import re

from .units import latin

VERSION = "ka04-fixed-duration-v1"
MIN_SUNG_CS = 8  # Current Timing V2 four 20 ms frames.
MAX_CS = 1800000
MAX_UNITS = 512
MAX_TEXT = 30000
MODES = ("off", "current", "uniform", "context")
CLASSES = ("consonant_vowel", "vowel_initial", "nasal", "unknown")
CLASS_ADJUST = {"consonant_vowel": 0, "vowel_initial": 12, "nasal": -12, "unknown": 0}
FINAL_ADJUST = 12
_ID = re.compile(r"[A-Za-z0-9_:-]{1,100}\Z")


class DurationConstraintError(ValueError):
    """A fixed-boundary allocation cannot safely proceed."""


def rules():
    """Preregistered configuration, independent of any target timings."""
    return {
        "version": VERSION, "default": "off", "minimum_spoken_cs": MIN_SUNG_CS,
        "gaps": "preserve all original non-unit intervals",
        "rests": "reserve exact positive explicit rest spans before allocation",
        "locks": "line bounds + original run endpoints + each locked unit endpoint",
        "uniform": "minimum-first equal weights, largest remainder, source ordinal tie",
        "context": {
            "source_duration_blend_percent": 75, "tempo_prior_blend_percent": 25,
            "class_adjust_percent": dict(CLASS_ADJUST), "last_spoken_adjust_percent": FINAL_ADJUST,
            "tempo_cs": "integer median of source spoken durations, clamp 8..120",
            "fast_cs_max": 20, "slow_cs_min": 60,
            "fast_context_strength": "1/2", "middle_context_strength": "1",
            "slow_context_strength": "3/4",
            "delta_bound_cs": "max(4,min(20,floor(source_duration/4)))",
            "rounding": "capacity-constrained exact largest remainder; source ordinal tie",
        },
        "abstain": "keep entire source line exactly, never partially modify",
        "review": "preserve all existing review metadata; no CHECK recalibration",
        "ka03": "off", "sustain_detection": "not implemented here (KA05)",
        "evidence": "synthetic_only", "release": "retain_stable",
    }


def _require(ok, reason):
    if not ok:
        raise DurationConstraintError(reason)


def _int(value, lo=0, hi=MAX_CS):
    return type(value) is int and lo <= value <= hi


def _valid_id(value):
    return type(value) is str and _ID.fullmatch(value) is not None


def _anchor(unit, side):
    return unit.get("locked_" + side + "_cs")


def _validate_lock(row):
    for side in ("start", "end"):
        lock = _anchor(row, side)
        _require(lock is None or (_int(lock) and lock == row[side+"_cs"]),
                 "invalid_locked_endpoint")


def _validate_line(line):
    _require(type(line) is dict and _valid_id(line.get("id")), "invalid_line_identity")
    _require(_int(line.get("start_cs")) and _int(line.get("end_cs")) and
             line["start_cs"] < line["end_cs"], "invalid_line_span")
    _require(type(line.get("text")) is str and 0 < len(line["text"]) <= MAX_TEXT and
             bool(line["text"].strip()), "invalid_line_text")
    _require("review" not in line or type(line["review"]) is bool, "invalid_review_state")
    _validate_lock(line)
    units = line.get("units")
    _require(type(units) is list and 0 < len(units) <= MAX_UNITS, "invalid_unit_budget")
    seen, text, cursor = set(), [], line["start_cs"]
    for unit in units:
        _require(type(unit) is dict and _valid_id(unit.get("id"))
                 and unit["id"] not in seen, "invalid_unit_identity")
        seen.add(unit["id"])
        _require(_int(unit.get("start_cs")) and _int(unit.get("end_cs")) and
                 cursor <= unit["start_cs"] < unit["end_cs"] <= line["end_cs"],
                 "invalid_unit_span")
        _require(type(unit.get("text")) is str and len(unit["text"]) <= MAX_TEXT
                 and type(unit.get("rest")) is bool
                 and bool(unit["text"].strip()) != unit["rest"], "invalid_unit_text_or_rest")
        _validate_lock(unit)
        text.append(unit["text"])
        cursor = unit["end_cs"]
    _require("".join(text) == line["text"], "normalized_text_not_exact")
    _require(any(not u["rest"] for u in units), "no_spoken_units")


def unit_class(text):
    """Text-only phonetic class; never infer a held note from text or length."""
    value = latin(text)
    if value == "n":
        return "nasal"
    if value and value[0] in "aeiou":
        return "vowel_initial"
    if any(v in "aeiou" for v in value):
        return "consonant_vowel"
    return "unknown"


def _duration(unit):
    return unit["end_cs"] - unit["start_cs"]


def _source_tempo(line):
    durations = sorted(_duration(u) for u in line["units"] if not u["rest"])
    mid = len(durations)//2
    median = durations[mid] if len(durations)%2 else (durations[mid-1]+durations[mid]+1)//2
    return min(120, max(MIN_SUNG_CS, median))


def gap_spans(line):
    """Positive implicit gaps, with source-clock positions; not new rest tags."""
    gaps, cursor = [], line["start_cs"]
    for unit in line["units"]:
        if unit["start_cs"] > cursor:
            gaps.append((cursor, unit["start_cs"]))
        cursor = unit["end_cs"]
    if cursor < line["end_cs"]:
        gaps.append((cursor, line["end_cs"]))
    return gaps


def _rest_spans(line):
    return [(u["id"], u["start_cs"], u["end_cs"], u["text"])
            for u in line["units"] if u["rest"]]


def _runs(line):
    """Partition adjacent spoken units at rests, implicit gaps and timing locks."""
    runs, current = [], []
    units = line["units"]
    for index, unit in enumerate(units):
        if unit["rest"]:
            if current:
                runs.append(current)
                current = []
            continue
        if current:
            prev = units[current[-1]]
            if (prev["end_cs"] != unit["start_cs"] or
                    _anchor(prev, "end") is not None or _anchor(unit, "start") is not None):
                runs.append(current)
                current = []
        current.append(index)
        if _anchor(unit, "end") is not None:
            runs.append(current)
            current = []
    if current:
        runs.append(current)
    return runs


def _apportion(budget, lower, upper, weights):
    """Exact positive capacity-constrained largest remainder allocation.

    Start at per-unit lower bounds. Saturate any quota hitting a cap, then
    recompute among remaining units. Otherwise floor all quotas and award
    leftover centiseconds by descending rational remainder, source ordinal tie.
    No floats or reference labels.
    """
    n = len(lower)
    _require(n > 0 and len(upper) == len(weights) == n and
             all(type(w) is int and w > 0 for w in weights) and
             all(0 <= a <= b for a, b in zip(lower, upper, strict=True)),
             "invalid_allocation_bounds")
    _require(sum(lower) <= budget <= sum(upper), "bounded_budget_infeasible")
    out, remaining = list(lower), budget-sum(lower)
    while remaining:
        active = [i for i in range(n) if out[i] < upper[i]]
        _require(bool(active), "bounded_budget_infeasible")
        total_weight = sum(weights[i] for i in active)
        shares = {i: Fraction(remaining*weights[i], total_weight) for i in active}
        saturated = [i for i in active if shares[i] >= upper[i]-out[i]]
        if saturated:
            for i in saturated:
                extra = upper[i]-out[i]
                out[i] += extra
                remaining -= extra
            continue
        for i in active:
            extra = int(shares[i])
            out[i] += extra
            remaining -= extra
        order = sorted(active, key=lambda i: (-(shares[i]-int(shares[i])), i))
        _require(remaining <= len(order), "rounding_conservation")
        for i in order[:remaining]:
            _require(out[i] < upper[i], "rounding_capacity")
            out[i] += 1
        remaining = 0
    _require(sum(out) == budget, "rounding_conservation")
    return out


def _scaled_adjust(value, tempo):
    # Sign-symmetric nearest integer; no binary floating point.
    n,d = (1,2) if tempo <= 20 else ((3,4) if tempo >= 60 else (1,1))
    amount = (abs(value)*n + d//2)//d
    return amount if value >= 0 else -amount


def context_delta_bound(unit):
    """Bound absolute duration change for the context arm; used for audit/tests."""
    return max(4, min(20, _duration(unit)//4))


def _context_bounds(units, tempo, last_spoken_index, indices):
    lo, hi, weights = [], [], []
    for unit, index in zip(units, indices, strict=True):
        src = _duration(unit)
        delta = context_delta_bound(unit)
        lower, upper = max(MIN_SUNG_CS, src-delta), max(MIN_SUNG_CS, src+delta)
        adjustment = CLASS_ADJUST[unit_class(unit["text"])] + (FINAL_ADJUST if index == last_spoken_index else 0)
        adjusted = _scaled_adjust(adjustment, tempo)
        # Desired duration = 75% source + 25% tempo × bounded context factor.
        # Weight its remaining amount above lower bound in exact 1/400cs units.
        desired = 300*src + tempo*(100+adjusted)
        lo.append(lower); hi.append(upper); weights.append(max(1, desired-400*lower))
    return lo, hi, weights


def _verify_output(source, output, *, mode):
    _validate_line(output)
    _require((source["start_cs"], source["end_cs"], source["text"]) ==
             (output["start_cs"], output["end_cs"], output["text"]), "line_identity_changed")
    _require(gap_spans(source) == gap_spans(output) and _rest_spans(source) == _rest_spans(output),
             "rest_or_gap_changed")
    _require(len(source["units"]) == len(output["units"]), "unit_identity_changed")
    for old, new in zip(source["units"], output["units"], strict=True):
        _require({k:v for k,v in old.items() if k not in ("start_cs","end_cs")} ==
                 {k:v for k,v in new.items() if k not in ("start_cs","end_cs")},
                 "unit_identity_changed")
        for side in ("start", "end"):
            lock = _anchor(old, side)
            _require(lock is None or new[side+"_cs"] == lock, "locked_endpoint_changed")
        if not new["rest"]:
            _require(_duration(new) >= MIN_SUNG_CS, "minimum_duration_violated")
            if mode == "context":
                # If a sub-minimum source is repaired, the minimum itself is
                # the only allowed exceptional upper bound.
                bound = context_delta_bound(old)
                _require(max(MIN_SUNG_CS, _duration(old)-bound) <= _duration(new)
                         <= max(MIN_SUNG_CS, _duration(old)+bound), "context_bound_violated")
    _require({k:v for k,v in source.items() if k != "units"} ==
             {k:v for k,v in output.items() if k != "units"}, "metadata_changed")
    total = sum(_duration(u) for u in output["units"]) + sum(b-a for a,b in gap_spans(output))
    _require(total == output["end_cs"]-output["start_cs"], "duration_not_conserved")


def _receipt(line, status, reason, *, tempo=None, runs=0, moved=0, shift=0):
    return {"line": deepcopy(line), "status": status, "reason": reason,
            "tempo_cs": tempo, "runs": runs, "moved_units": moved, "max_endpoint_shift_cs": shift}


def allocate_line(line, *, mode="off", tempo_cs=None):
    """Return a non-mutating fixed-boundary allocation receipt.

    Off/current are exact source controls. For explicit uniform/context mode,
    construct all runs before returning. Any validation or infeasibility
    returns the entire unchanged source, with abstention reason. tempo_cs,
    if explicitly supplied, must be a bounded source-derived hint; experiments
    use only the automatic median of current spoken durations.
    """
    if mode not in MODES:
        return _receipt(line, "abstained", "unknown_mode")
    if mode == "off":
        return _receipt(line, "disabled", "off_by_default")
    try:
        _validate_line(line)
        if mode == "current":
            return _receipt(line, "control", "source_allocation")
        tempo = _source_tempo(line) if tempo_cs is None else tempo_cs
        _require(_int(tempo, MIN_SUNG_CS, 120), "invalid_source_tempo")
        runs = _runs(line)
        output = deepcopy(line)
        last = max(i for i,u in enumerate(line["units"]) if not u["rest"])
        for indices in runs:
            old = [line["units"][i] for i in indices]
            a, b = old[0]["start_cs"], old[-1]["end_cs"]
            budget = b-a
            _require(budget >= MIN_SUNG_CS*len(old), "minimum_budget_infeasible")
            if mode == "uniform":
                lower, upper, weights = [MIN_SUNG_CS]*len(old), [budget]*len(old), [1]*len(old)
            else:
                lower, upper, weights = _context_bounds(old, tempo, last, indices)
            values = _apportion(budget, lower, upper, weights)
            cursor = a
            for index, value in zip(indices, values, strict=True):
                output["units"][index]["start_cs"] = cursor
                cursor += value
                output["units"][index]["end_cs"] = cursor
            _require(cursor == b, "duration_not_conserved")
        _verify_output(line, output, mode=mode)
    except (DurationConstraintError, TypeError, KeyError, ValueError, OverflowError) as exc:
        # Only fixed reason codes, never submitted content.
        reason = str(exc) if isinstance(exc, DurationConstraintError) else "invalid_source"
        return _receipt(line, "abstained", reason)
    shifts = [max(abs(a["start_cs"]-b["start_cs"]), abs(a["end_cs"]-b["end_cs"]))
              for a,b in zip(line["units"], output["units"], strict=True)]
    moved = sum(s > 0 for s in shifts)
    return _receipt(output, "applied" if moved else "unchanged",
                    "allocated" if moved else "already_fixed", tempo=tempo,
                    runs=len(runs), moved=moved, shift=max(shifts, default=0))


def render_line(line, tag):
    """Render a validated synthetic KA09 line through existing backend ASS export.

    This adapter is for explicit mechanics checks; it never writes an ASS file.
    Implicit gaps remain empty k tags in either mode; the explicit rest unit
    receives the chosen k/kf tag, just as the Studio export does.
    """
    from ..ass import render
    _validate_line(line)
    _require(tag in ("k","kf"), "unsupported_tag")
    row = {"start":line["start_cs"], "end":line["end_cs"], "text":line["text"],
           "review":line.get("review",False),
           "words":[{"start":u["start_cs"], "end":u["end_cs"], "text":u["text"], "plain":False}
                    for u in line["units"]]}
    return render([row], tag)
