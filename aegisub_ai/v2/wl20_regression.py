"""WL20 pre-outcome safety gate; pure aggregate evidence, never accesses data."""
import hashlib
import json
from fractions import Fraction

RULES = {
    "schema": "wl20-regression-v1",
    "old_and_new_min_families": 5,
    "stratum_min_families": 2,
    "stratum_min_units": 20,
    "required_strata": ["fast", "slow", "sustained", "rest", "romaji", "japanese"],
    "uncertainty": "paired_equal_family_leave_one_out_range_not_confidence_interval",
    "thresholds_cs": [5, 10],
    "runtime_ratio_max": "5/4",
    "meaningful_relative_mae_reduction": "1/10",
    "protected": "original_validation_and_frozen_identities_only_no_payload",
}
HITS = ("line_start50", "line_start100", "line_end50", "line_end100",
        "line_joint50", "line_joint100", "unit_joint50", "unit_joint100")
COUNTS = ("reference_lines", "reference_units", "endpoint_support", "endpoint_abs_cs",
          "check", "review_units", "flagged_duration_cs", "severe",
          "unchecked", "unchecked_misses")


def digest():
    return hashlib.sha256(json.dumps(RULES, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _registration_digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",", ":")).encode()).hexdigest()


def register(rows, replay_families=(), protected_families=()):
    """Private opaque family IDs and strata only; no observed candidate outcome."""
    replay, protected = set(replay_families), set(protected_families)
    if not rows or replay & protected:
        raise ValueError("missing_or_conflicting_population")
    families = set()
    for row in rows:
        family = row["family"]
        if family in families or family in replay or family in protected:
            raise ValueError("family_collision")
        families.add(family)
        if row["cohort"] not in ("old", "new") or row["authorized"] is not True:
            raise ValueError("unauthorized_or_unknown_cohort")
        if row["exposure"] not in ("in_sample", "unknown", "independent_verified", "synthetic"):
            raise ValueError("unknown_exposure")
        if not set(row["strata"]) <= set(RULES["required_strata"]):
            raise ValueError("undeclared_stratum")
    canonical = json.loads(json.dumps(sorted(rows, key=lambda r:r["family"])))
    record={"rules_digest": digest(), "rows": canonical, "replay": sorted(replay), "protected": sorted(protected)}
    return dict(record, registration_digest=_registration_digest(record))


def _valid(x):
    if not all(type(x.get(k)) is int and x[k] >= 0 for k in (*HITS, *COUNTS)):
        return False
    receipt=x.get("matched_support_receipt")
    return (isinstance(receipt,str) and len(receipt)==64 and all(c in "0123456789abcdef" for c in receipt) and
            x["reference_lines"] > 0 and x["reference_units"] > 0 and
            x["endpoint_support"] > 0 and x["unchecked"] > 0 and
            x["unchecked_misses"] <= x["unchecked"] and
            all(x[k] <= x["reference_lines"] for k in HITS if k.startswith("line")) and
            all(x[k] <= x["reference_units"] for k in HITS if k.startswith("unit")))


def _mae(x):
    return Fraction(x["endpoint_abs_cs"], x["endpoint_support"])


def _summarize(pairs):
    if not pairs:
        return {"families": 0, "mean_mae_delta_cs": None, "worst_mae_delta_cs": None,
                "leave_one_out_range_cs": None, "nonregression": False}
    deltas = [_mae(b)-_mae(a) for a,b in pairs]
    n = len(deltas)
    loo = [(sum(deltas)-d)/(n-1) for d in deltas] if n>1 else []
    # All timing hits retain fixed reference denominators. Workload own denominators.
    safe = all(
        all(b[k] >= a[k] for k in HITS) and _mae(b)<=_mae(a) and
        all(b[k] <= a[k] for k in ("check","review_units","flagged_duration_cs","severe")) and
        Fraction(b["unchecked_misses"],b["unchecked"]) <= Fraction(a["unchecked_misses"],a["unchecked"])
        for a,b in pairs)
    return {"families":n, "reference_units":sum(a["reference_units"] for a,_ in pairs),
            "mean_mae_delta_cs":str(sum(deltas)/n), "worst_mae_delta_cs":str(max(deltas)),
            "leave_one_out_range_cs":[str(min(loo)),str(max(loo))] if loo else None,
            "nonregression":safe}


def evaluate(registration, stable, candidate, *, runtime_gate=None, integrity=None,
             recovery=None, fit_performed=False):
    """Compare paired per-family aggregates; report-only, no promotion authority."""
    outcome = {"protocol":digest(),"candidate_present":fit_performed,"production_eligible":False}
    if not fit_performed:
        return dict(outcome,status="blocked",reason="candidate_not_fitted",regression="unavailable",recovery=recovery)
    rows = registration["rows"]
    if (registration["rules_digest"]!=digest() or registration["registration_digest"]!=
            _registration_digest({k:v for k,v in registration.items() if k!="registration_digest"})):
        return dict(outcome,status="blocked",reason="changed_protocol")
    ids = {r["family"] for r in rows}
    if set(stable)!=ids or set(candidate)!=ids:
        return dict(outcome,status="blocked",reason="missing_or_extra_family")
    pairs = {}
    for family in ids:
        a,b=stable[family],candidate[family]
        if not (_valid(a) and _valid(b)) or any(a[k]!=b[k] for k in
                ("reference_lines","reference_units","endpoint_support","matched_support_receipt")):
            return dict(outcome,status="blocked",reason="invalid_or_changed_support")
        pairs[family]=(a,b)
    cohorts={name:_summarize([pairs[r["family"]] for r in rows if r["cohort"]==name])
             for name in ("old","new")}
    strata={s:_summarize([pairs[r["family"]] for r in rows if s in r["strata"]])
            for s in RULES["required_strata"]}
    gates={
        "input_integrity": isinstance(integrity,dict) and set(integrity)=={"lyrics","explicit_boundaries","anchors","rests","valid_output"} and all(v is True for v in integrity.values()),
        "runtime":runtime_gate is True,
        "recovery":recovery=="synthetic_verified",
        "cohort_support":all(v["families"]>=RULES["old_and_new_min_families"] for v in cohorts.values()),
        "stratum_support":all(v["families"]>=RULES["stratum_min_families"] and v.get("reference_units",0)>=RULES["stratum_min_units"] for v in strata.values()),
        "old_skill":cohorts["old"]["nonregression"],
        "new_skill":cohorts["new"]["nonregression"],
        "strata":all(v["nonregression"] for v in strata.values()),
    }
    base_total=sum(a["endpoint_abs_cs"] for a,b in pairs.values())
    candidate_total=sum(b["endpoint_abs_cs"] for a,b in pairs.values())
    gates["meaningful_mae"] = base_total>0 and candidate_total*10<=base_total*9
    scope = "synthetic" if all(r["exposure"]=="synthetic" for r in rows) else "development_not_independent"
    # Even a passing development result never authorizes package activation.
    return dict(outcome,status=("synthetic_review_only" if scope=="synthetic" else "development_review_only") if all(gates.values()) else "blocked",
                scope=scope,gates=gates,cohorts=cohorts,strata=strata,recovery=recovery)
