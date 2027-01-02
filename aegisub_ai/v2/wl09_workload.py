"""WL09 preregistered annotation CHECK/workload accounting; local pure helpers."""
from collections import Counter
from .ka09_protocol import digest

STATES=("error","correct","unknown")


def rules():
    return {"schema":"wl09-v1","reference":"WL07 exact NFC forced monotone LCS; unique canonical unit spans",
            "error":"line endpoint outside inclusive +/-10cs, any unmatched/reference extra unit or matched endpoint outside +/-10cs",
            "severe":"KA09: line joint100 miss, missing reference unit, or >half predicted units joint100 miss",
            "unknown":"ambiguous matching or missing adjudication; report coverage; no unknown treated as correct",
            "check":"flagged predicted lines/all valid predicted lines, unknown flag count separate",
            "unchecked":"known errors/eligible judged unflagged predicted units; unknown and unflagged total separate",
            "flags":"precision/recall on judged predicted lines only; unmatched refs separate",
            "review":"flagged predicted line count, units, union interval duration; absolute workload, no suppression-only pass",
            "effort":"separate owner-confirmed actual correction operations/session time; no passive save consent",
            "scope":"annotation disagreement not acoustic or human correction truth; no automatic promotion"}


def _ratio(n,d):
    return {"numerator":n,"denominator":d,"value":n/d if d else None}


def _union(intervals):
    total=0; end=None
    for a,b in sorted(intervals):
        if type(a) is not int or type(b) is not int or a>=b:raise ValueError("invalid_interval")
        if end is None or a>end:total+=b-a;end=b
        elif b>end:total+=b-end;end=b
    return total


def ledger_summary(lines,*,unmatched_reference_lines=0,unmatched_reference_units=0,status="ok"):
    """Lines are valid predicted rows only. Unit states and line state are adjudications."""
    if status not in ("ok","missing","failed","invalid","timeout","cancelled"):raise ValueError("invalid_status")
    if status!="ok" and lines:raise ValueError("invalid_attempt_predictions")
    if any(type(n) is not int or n<0 for n in (unmatched_reference_lines,unmatched_reference_units)):
        raise ValueError("invalid_unmatched")
    c=Counter(); intervals=[]
    for row in lines:
        flag=row["review"]; state=row["state"]; severe=row["severe"]; units=row["units"]
        if flag is not None and type(flag) is not bool:raise ValueError("invalid_review")
        if state not in STATES or (severe is not None and type(severe) is not bool) or any(u not in STATES for u in units):
            raise ValueError("invalid_adjudication")
        if (state=="unknown")!=(severe is None) or (severe is True and state!="error"):
            raise ValueError("inconsistent_adjudication")
        if state=="correct" and any(u!="correct" for u in units):raise ValueError("inconsistent_units")
        _union([(row["start_cs"],row["end_cs"])])
        c["predicted_lines"]+=1;c["predicted_units"]+=len(units)
        c["judged_lines"]+=state!="unknown"
        c["error_lines"]+=state=="error"
        if flag is None:c["unknown_flag_lines"]+=1;c["unknown_flag_units"]+=len(units)
        elif flag:
            c["check_lines"]+=1;c["review_units"]+=len(units)
            c["judged_flagged_lines"]+=state!="unknown";c["flagged_error_lines"]+=state=="error"
            intervals.append((row["start_cs"],row["end_cs"]))
        else:
            c["unflagged_units"]+=len(units)
            c["unchecked_judged_units"]+=sum(u!="unknown" for u in units)
            c["unchecked_misses"]+=sum(u=="error" for u in units)
            c["severe_unchecked_lines"]+=severe is True
            c["severe_unknown_lines"]+=severe is None
        c["error_lines_with_known_flag"]+=state=="error" and flag is not None
    c["flagged_union_cs"]=_union(intervals)
    c["unmatched_reference_lines"]=unmatched_reference_lines
    c["unmatched_reference_units"]=unmatched_reference_units
    return _report(c,Counter({status:1}))


KEYS=("predicted_lines","predicted_units","judged_lines","error_lines","unknown_flag_lines","unknown_flag_units","check_lines","review_units","judged_flagged_lines","flagged_error_lines","unflagged_units","unchecked_judged_units","unchecked_misses","severe_unchecked_lines","severe_unknown_lines","error_lines_with_known_flag","flagged_union_cs","unmatched_reference_lines","unmatched_reference_units")


def _report(c,attempts):
    return {"schema":"wl09-v1","counts":{k:c[k] for k in KEYS},"attempts":dict(attempts),
            "rates":{"check":_ratio(c["check_lines"],c["predicted_lines"]),
                     "judged_coverage":_ratio(c["judged_lines"],c["predicted_lines"]),
                     "flag_precision":_ratio(c["flagged_error_lines"],c["judged_flagged_lines"]),
                     "flag_recall":_ratio(c["flagged_error_lines"],c["error_lines"]),
                     "unchecked_miss":_ratio(c["unchecked_misses"],c["unchecked_judged_units"]),
                     "unchecked_coverage":_ratio(c["unchecked_judged_units"],c["unflagged_units"]),
                     "flag_known_coverage":_ratio(c["predicted_lines"]-c["unknown_flag_lines"],c["predicted_lines"])}}


def aggregate(reports):
    c=Counter(); attempts=Counter()
    for row in reports:c.update(row["counts"]);attempts.update(row["attempts"])
    return _report(c,attempts)


def score_recording(reference,prediction):
    """Adapt WL07 pairs to predicted-line/units ledger without leaking reference into inference."""
    from .wl07_scoring import score_recording as score, forced_lcs, norm, _unit_pairs
    s=score(reference,prediction)
    if s["status"]!="ok":
        return ledger_summary([],unmatched_reference_lines=s["levels"]["lines"]["unmatched_reference"],
                              unmatched_reference_units=s["levels"]["units"]["unmatched_reference"],status=s["status"])
    ref=reference["lines"]; pred=prediction["lines"]
    matches,_=forced_lcs([norm(l["text"]) for l in ref],[norm(l["text"]) for l in pred])
    lookup={j:i for i,j in matches}; known_text={norm(l["text"]) for l in ref}
    out=[]
    def hit(a,b):return all(abs(a[k]-b[k])<=10 for k in ("start_cs","end_cs"))
    for j,b in enumerate(pred):
        if j not in lookup:
            state="unknown" if norm(b["text"]) in known_text else "error"
            states=[state]*len(b["units"]); severe=None if state=="unknown" else True
        else:
            a=ref[lookup[j]]; pairs,amb=_unit_pairs(a["units"],b["units"])
            by_pred={v:u for u,v in pairs}
            states=[
                    ("correct" if hit(a["units"][by_pred[k]],u) else "error") if k in by_pred
                    else ("unknown" if amb else "error") for k,u in enumerate(b["units"])]
            missing=len(a["units"])-len(pairs)
            if amb and hit(a,b):
                state="unknown";severe=None
            else:
                state="error" if not hit(a,b) or missing or any(u=="error" for u in states) else "correct"
                severe=not hit(a,b) or bool(missing) or 2*states.count("error")>len(states)
        out.append(dict(review=b.get("review"),state=state,severe=severe,units=states,
                        start_cs=b["start_cs"],end_cs=b["end_cs"]))
    return ledger_summary(out,unmatched_reference_lines=s["levels"]["lines"]["unmatched_reference"],
                          unmatched_reference_units=s["levels"]["units"]["unmatched_reference"])


def workload_gate(base,candidate):
    """No promotion inference; fail closed if support or adjudication missing."""
    bad=[]
    for name,report in (("base",base),("candidate",candidate)):
        c=report["counts"];r=report["rates"]
        if any(k!="ok" and v for k,v in report["attempts"].items()):bad.append(name+"_failed_attempt")
        if not c["predicted_lines"] or c["unknown_flag_lines"] or c["judged_lines"]!=c["predicted_lines"] or c["unchecked_judged_units"]!=c["unflagged_units"]:
            bad.append(name+"_unknown_support")
        if not r["unchecked_miss"]["denominator"]:bad.append(name+"_unchecked_unavailable")
    for k in ("check_lines","review_units","flagged_union_cs","severe_unchecked_lines","unchecked_misses","unmatched_reference_lines","unmatched_reference_units"):
        if candidate["counts"][k]>base["counts"][k]:bad.append(k)
    for k in ("check","unchecked_miss"):
        a,b=base["rates"][k],candidate["rates"][k]
        if not a["denominator"] or not b["denominator"] or b["numerator"]*a["denominator"]>a["numerator"]*b["denominator"]:
            bad.append(k+"_rate")
    return {"pass":not bad,"reasons":bad,"decision":"workload_nonregression_only"}
