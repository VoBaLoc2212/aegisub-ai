"""Shared exact quality gates, editing workload and paired uncertainty (#63).

All functions accept already computed integer evidence. They perform no
inference, feature access, model loading, or private-data discovery.
"""
import argparse
from collections import Counter,defaultdict
from fractions import Fraction
import json
import random
import re
from pathlib import Path

from ..checkpoints import save_json,sha256
from ..workspace_guard import PROJECT,inside
from . import v4_eval as ev
from . import v4_validation_decision as prior


REFERENCE_DENOMINATORS=dict(chars=11786,units=5920,reference_lines=363)
VALIDATION_SONGS=12
FIXED_LINES=507
SEED=931
BOOTSTRAP_REPS=2000
BASE=Path("outputs/training-v4")
HISTORICAL=BASE/"phase3-validation-decision/run1/aggregate.json"
HISTORICAL_SHA="2d16f9763f866445065bcc42cbbc68d27a6acc784101c0066d32aa1706e6f80f"
BOUNDARY=BASE/"phase2-boundary-predictor/run1/aggregate.json"
BOUNDARY_SHA="716cbb96d3f682c67c17d3c68742c7817b2b8c0ee5a4c433b0da81dee7b6fdea"
OUT=BASE/"phase4-v43-scoring/run1"
HARD_REASON="V4_RECOGNITION_CHANGE"
REQUIRED_COUNTS=("errors","chars","check","lines","hit100","units",
                 "severe_unchecked","unchecked","unchecked_misses","reference_lines")
OPTIONAL_COUNTS=("review_units","output_units")
METRIC_SPECS={
    "cer":("errors","chars",100,True,"percentage_points"),
    "check_pct":("check","lines",100,True,"percentage_points"),
    "joint100_pct":("hit100","units",100,False,"percentage_points"),
    "severe_unchecked":("severe_unchecked",None,1,True,"count"),
    "unchecked_miss_pct":("unchecked_misses","unchecked",100,True,"percentage_points"),
}
WORKLOAD_SPECS={
    "check_count":("check",None,1,True,"count"),
    "review_units":("review_units",None,1,True,"count"),
    "output_units":("output_units",None,1,True,"count"),
    "unique_flagged_duration_cs":("flagged_duration_cs",None,1,True,"centiseconds"),
    "check_lines_per_song":("check","song_count",1,True,"lines_per_song"),
    "check_lines_per_recording_minute":("check","duration_cs",6000,True,"lines_per_minute"),
}
ALL_SPECS={**METRIC_SPECS,**WORKLOAD_SPECS}
REASON_CODE=re.compile(r"[A-Z][A-Z0-9_]{0,79}\Z")


def integer(value,key,*,optional=False):
    if value is None and optional:
        return None
    if type(value) is not int or value<0:
        raise ValueError("Expected nonnegative integer: "+key)
    return value


def validate_totals(counts,expected=REFERENCE_DENOMINATORS,*,fixed_lines=None):
    """Allow zero prediction denominators, but never treat the ratio as zero."""
    for k in REQUIRED_COUNTS:
        integer(counts.get(k),k)
    for k in OPTIONAL_COUNTS:
        integer(counts.get(k),k,optional=True)
    if expected is not None and any(counts[k]!=v for k,v in expected.items()):
        raise ValueError("Incomparable reference denominator")
    if fixed_lines is not None and counts["lines"]!=fixed_lines:
        raise ValueError("Fixed-window comparison changed predicted line count")
    if (counts["check"]>counts["lines"] or counts["hit100"]>counts["units"]
            or counts["unchecked_misses"]>counts["unchecked"]
            or counts["severe_unchecked"]>counts["lines"]-counts["check"]):
        raise ValueError("Impossible metric counts")
    if counts["lines"]==0 and (counts["unchecked"] or counts.get("review_units") or counts.get("output_units")):
        raise ValueError("Units present without predicted lines")
    if counts["check"]==0 and counts.get("review_units") not in (None,0):
        raise ValueError("Review units present without CHECK lines")
    if counts["check"]==counts["lines"] and counts["unchecked"]:
        raise ValueError("Unchecked units present with every line flagged")
    if counts.get("output_units") is not None and counts["unchecked"]>counts["output_units"]:
        raise ValueError("Unchecked units exceed output units")
    if counts.get("output_units") is not None and counts.get("review_units") is not None:
        if counts["review_units"]+counts["unchecked"]!=counts["output_units"]:
            raise ValueError("Review/unchecked output units do not conserve")
    return counts


def value(totals,spec):
    num,den,mult,_,_=spec
    n=totals.get(num)
    if n is None:
        return None
    if den is None:
        return Fraction(n*mult)
    d=totals.get(den)
    if d in (None,0):
        return None
    return Fraction(mult*n,d)


def raw_measure(totals,spec):
    num,den,mult,_,unit=spec
    v=value(totals,spec)
    return dict(numerator=totals.get(num),denominator=totals.get(den) if den else None,
                denominator_field=den,multiplier=mult,unit=unit,
                value=None if v is None else float(v),exact=None if v is None else str(v))


def change(a,b,spec):
    before,after=value(a,spec),value(b,spec)
    num,den,_,lower,unit=spec
    delta=None if before is None or after is None else after-before
    num_a,num_b=a.get(num),b.get(num)
    den_a,den_b=(a.get(den),b.get(den)) if den else (None,None)
    return dict(before=raw_measure(a,spec),after=raw_measure(b,spec),
                numerator_change=None if None in (num_a,num_b) else num_b-num_a,
                denominator_change=None if None in (den_a,den_b) else den_b-den_a,
                value_change=None if delta is None else float(delta),
                exact_change=None if delta is None else str(delta),
                percentage_point_change=float(delta) if delta is not None and unit=="percentage_points" else None,
                improvement=None if delta is None else float(-delta if lower else delta))


def interval_union(intervals,duration_cs=None):
    """Union duration in centiseconds, never sum overlapping flagged lines."""
    if duration_cs is not None:
        integer(duration_cs,"duration_cs")
    ranges=[]
    for interval in intervals:
        if not isinstance(interval,(tuple,list)) or len(interval)!=2:
            raise ValueError("Flagged interval must be a start/end pair")
        a,b=interval
        integer(a,"interval_start");integer(b,"interval_end")
        if b<=a or (duration_cs is not None and b>duration_cs):
            raise ValueError("Invalid flagged interval bounds")
        ranges.append((a,b))
    total=0;left=right=None
    for a,b in sorted(ranges):
        if left is None:
            left,right=a,b
        elif a<=right:
            right=max(right,b)
        else:
            total+=right-left;left,right=a,b
    return total+(right-left if left is not None else 0)


def _song_totals(row):
    c=validate_totals(row["counts"],expected=None)
    duration=integer(row.get("duration_cs"),"duration_cs",optional=True)
    intervals=row.get("flagged_intervals")
    union=None
    if intervals is not None:
        if not isinstance(intervals,(list,tuple)) or len(intervals)!=c["check"]:
            raise ValueError("Flagged interval count must equal final CHECK count")
        union=interval_union(intervals,duration)
    return {**{k:c.get(k) for k in (*REQUIRED_COUNTS,*OPTIONAL_COUNTS)},
            "song_count":1,"duration_cs":duration,"flagged_duration_cs":union}


def _sum_totals(rows):
    rows=list(rows)
    if not rows:
        raise ValueError("Empty evidence cohort")
    keys=rows[0].keys()
    if any(r.keys()!=keys for r in rows):
        raise ValueError("Mismatched evidence columns")
    return {k:None if any(r[k] is None for r in rows) else sum(r[k] for r in rows) for k in keys}


def _index(rows,*,require_group=True):
    result={}
    for row in rows:
        ident=row.get("song_id")
        group=row.get("group_id")
        if not isinstance(ident,str) or not ident or (require_group and (not isinstance(group,str) or not group)):
            raise ValueError("Missing paired song or recording-group identity")
        if ident in result:
            raise ValueError("Duplicate song identity")
        result[ident]=row
    if not result:
        raise ValueError("Empty paired cohort")
    return result


def _workload(t):
    return dict(song_count=t["song_count"],check=t["check"],lines=t["lines"],
                check_pct=raw_measure(t,METRIC_SPECS["check_pct"]),
                check_lines_per_song=raw_measure(t,WORKLOAD_SPECS["check_lines_per_song"]),
                check_lines_per_recording_minute=raw_measure(t,WORKLOAD_SPECS["check_lines_per_recording_minute"]),
                duration_cs=t["duration_cs"],review_units=t["review_units"],
                output_units=t["output_units"],unique_flagged_duration_cs=t["flagged_duration_cs"],
                severe_unchecked=t["severe_unchecked"],
                missing_fields=[k for k in ("duration_cs","review_units","output_units","flagged_duration_cs") if t[k] is None],
                flagged_duration_definition="interval union of final CHECK lines within each song; not editing time")


def review_workload(songs):
    """Produce an aggregate-safe workload receipt from private per-song rows."""
    indexed=_index(songs,require_group=False)
    return _workload(_sum_totals(_song_totals(row) for row in indexed.values()))


def aggregate_workload(counts,song_count=VALIDATION_SONGS):
    """For historic aggregate rows, unknown recording and interval fields stay N/A."""
    validate_totals(counts,expected=None)
    integer(song_count,"song_count")
    return _workload({**counts,"song_count":song_count,"duration_cs":None,
                      "flagged_duration_cs":None,"review_units":counts.get("review_units"),
                      "output_units":counts.get("output_units")})


def _work_totals(counts,work):
    for key in ("check","lines","review_units","output_units","severe_unchecked"):
        if work.get(key)!=counts.get(key):
            raise ValueError("Workload receipt disagrees with quality totals: "+key)
    if work.get("song_count")!=VALIDATION_SONGS:
        raise ValueError("Mismatched workload validation song count")
    duration=integer(work.get("duration_cs"),"duration_cs",optional=True)
    union=integer(work.get("unique_flagged_duration_cs"),"flagged_duration_cs",optional=True)
    if duration is not None and union is not None and union>duration:
        raise ValueError("Flagged duration exceeds recording duration")
    if union is not None and counts["check"]==0 and union!=0:
        raise ValueError("Flagged duration present without CHECK lines")
    return {**counts,"song_count":work["song_count"],"duration_cs":duration,
            "flagged_duration_cs":union,"review_units":counts.get("review_units"),
            "output_units":counts.get("output_units")}


def _gate_result(base,new):
    missing=[k for k,spec in METRIC_SPECS.items()
             if value(base,spec) is None or value(new,spec) is None]
    if missing:
        return dict(comparable=False,reason="undefined ratio",undefined=missing,
                    exact_gates=None,legacy_gates=None,legacy_conformance=None,
                    meaningful_thresholds=None,eligible=False)
    exact,meaningful,_=prior.exact_gates(base,new)
    legacy,legacy_ok=ev.eligibility(base,new)
    conforms=exact==legacy and all(exact.values())==legacy_ok
    return dict(comparable=conforms,reason=None if conforms else "exact/legacy float disagreement",
                undefined=[],exact_gates=exact,legacy_gates=legacy,legacy_conformance=conforms,
                meaningful_thresholds=meaningful,eligible=conforms and all(exact.values()))


def score_counts(base_counts,new_counts,*,fixed_windows=True,base_workload=None,new_workload=None,
                 stage_admissible=True):
    """Actual full-validation comparison; all release/branch permissions remain external.

    Compare a stable or applicable same-mode comparator using the frozen
    reference totals. Calling twice preserves the separate workload gates.
    """
    if type(fixed_windows) is not bool or type(stage_admissible) is not bool:
        raise ValueError("Explicit comparison flags required")
    base=validate_totals(base_counts,fixed_lines=FIXED_LINES if fixed_windows else None)
    new=validate_totals(new_counts,fixed_lines=FIXED_LINES if fixed_windows else None)
    bw=aggregate_workload(base) if base_workload is None else base_workload
    nw=aggregate_workload(new) if new_workload is None else new_workload
    bt,nt=_work_totals(base,bw),_work_totals(new,nw)
    if None not in (bt["duration_cs"],nt["duration_cs"]) and bt["duration_cs"]!=nt["duration_cs"]:
        raise ValueError("Recording duration changed between paired workload receipts")
    quality=_gate_result(base,new)
    workload_gates={}
    for key in ("check","review_units","flagged_duration_cs"):
        workload_gates[key+"_nonregression"]=(None if None in (bt.get(key),nt.get(key))
                                              else nt[key]<=bt[key])
    workload_ok=all(v is True for v in workload_gates.values())
    return dict(kind="actual_full_validation",reference_denominators=REFERENCE_DENOMINATORS,
        fixed_windows=fixed_windows,base_counts=dict(base),new_counts=dict(new),
        quality=quality,metrics={k:change(base,new,s) for k,s in METRIC_SPECS.items()},
        workload=dict(before=_workload(bt),after=_workload(nt),metrics={k:change(bt,nt,s) for k,s in WORKLOAD_SPECS.items()},
                      gates=workload_gates,eligible=workload_ok),
        stage_admissible=stage_admissible,
        candidate_eligible=quality["eligible"] and workload_ok and stage_admissible)


def _pair_rows(base_rows,new_rows):
    if base_rows is None or new_rows is None:
        return None,"paired evidence unavailable"
    base_rows=list(base_rows);new_rows=list(new_rows)
    if not base_rows or not new_rows:
        return None,"paired evidence unavailable"
    if any(r.get("group_id") in (None,"") for r in base_rows+new_rows):
        return None,"recording-group identity unavailable"
    old,new=_index(base_rows),_index(new_rows)
    if set(old)!=set(new):
        raise ValueError("Paired song cohort differs")
    if any(old[k]["group_id"]!=new[k]["group_id"] for k in old):
        raise ValueError("Paired recording-group identity differs")
    return [(k,old[k]["group_id"],old[k],new[k]) for k in sorted(old)],None


def _improvement(a,b,spec):
    old,new=value(a,spec),value(b,spec)
    if old is None or new is None:
        return None
    return old-new if spec[3] else new-old


def _percentile(values,q):
    data=sorted(values)
    pos=Fraction(len(data)-1)*q
    left=pos.numerator//pos.denominator
    weight=pos-left
    right=min(left+1,len(data)-1)
    return data[left]*(1-weight)+data[right]*weight


def _summary(values):
    defined=[v for v in values if v is not None]
    avg=sum(defined,Fraction())/len(defined) if defined else None
    return dict(pairs_total=len(values),pairs_defined=len(defined),undefined=len(values)-len(defined),
                better=sum(v>0 for v in defined),same=sum(v==0 for v in defined),
                worse=sum(v<0 for v in defined),
                mean_improvement=None if avg is None else float(avg),
                mean_improvement_exact=None if avg is None else str(avg))


def _paired_core(pairs,specs):
    """Paired whole-recording-group resampling; publish no IDs/group keys."""
    groups=defaultdict(list)
    for group,old,new in pairs:
        groups[group].append((old,new))
    keys=sorted(groups)
    grouped=[(_sum_totals(x[0] for x in groups[k]),_sum_totals(x[1] for x in groups[k]))
             for k in keys]
    aggregate_old=_sum_totals(x[0] for x in grouped)
    aggregate_new=_sum_totals(x[1] for x in grouped)
    full={k:_improvement(aggregate_old,aggregate_new,s) for k,s in specs.items()}
    macro={k:_summary([_improvement(old,new,s) for _,old,new in pairs]) for k,s in specs.items()}
    boot={k:[] for k in specs}
    rng=random.Random(SEED)
    for _ in range(BOOTSTRAP_REPS):
        chosen=[grouped[rng.randrange(len(grouped))] for _ in grouped]
        a,b=(_sum_totals(x[0] for x in chosen),_sum_totals(x[1] for x in chosen))
        for k,s in specs.items():
            # A metric missing at full-cohort level must stay N/A; do not
            # condition on bootstrap samples that happen to omit its missing row.
            boot[k].append(None if full[k] is None else _improvement(a,b,s))
    loo={k:[] for k in specs}
    if len(grouped)>1:
        for i in range(len(grouped)):
            keep=[x for j,x in enumerate(grouped) if i!=j]
            a,b=(_sum_totals(x[0] for x in keep),_sum_totals(x[1] for x in keep))
            for k,s in specs.items():
                loo[k].append(None if full[k] is None else _improvement(a,b,s))
    report={}
    for k,s in specs.items():
        bs=[v for v in boot[k] if v is not None]
        lo=[v for v in loo[k] if v is not None]
        interval=([float(_percentile(bs,Fraction(25,1000))),
                   float(_percentile(bs,Fraction(975,1000)))]
                  if len(bs)==BOOTSTRAP_REPS else None)
        report[k]=dict(full_comparison=change(aggregate_old,aggregate_new,s),
                       macro_song=macro[k],bootstrap=dict(replicates=BOOTSTRAP_REPS,
                         defined_replicates=len(bs),percentile_95_improvement=interval),
                       leave_one_group_out=dict(groups=len(grouped),**_summary(loo[k]),
                           minimum=float(min(lo)) if lo else None,
                           maximum=float(max(lo)) if lo else None))
    return dict(available=True,songs=len(pairs),groups=len(grouped),seed=SEED,
                bootstrap_replicates=BOOTSTRAP_REPS,sparse_bin_lt5=len(grouped)<5,
                convention="positive improvement; paired whole recording-group sums; descriptive only",
                metrics=report)


def _whole_song_pairs(base_songs,new_songs,expected,fixed_windows):
    rows,missing=_pair_rows(base_songs,new_songs)
    if rows is None:
        return None,missing
    pairs=[]
    for ident,group,a,b in rows:
        old,new=_song_totals(a),_song_totals(b)
        if any(old[k]!=new[k] for k in REFERENCE_DENOMINATORS):
            raise ValueError("Paired per-song reference denominators differ")
        if fixed_windows and old["lines"]!=new["lines"]:
            raise ValueError("Paired fixed-window song line count differs")
        if None not in (old["duration_cs"],new["duration_cs"]) and old["duration_cs"]!=new["duration_cs"]:
            raise ValueError("Paired recording duration differs")
        pairs.append((ident,group,old,new))
    total_old=_sum_totals(x[2] for x in pairs)
    total_new=_sum_totals(x[3] for x in pairs)
    if expected is not None:
        if any(total_old[k]!=v or total_new[k]!=v for k,v in expected.items()):
            raise ValueError("Paired full-cohort reference denominators differ")
        if expected==REFERENCE_DENOMINATORS and (len(pairs)!=VALIDATION_SONGS or
                fixed_windows and (total_old["lines"]!=FIXED_LINES or total_new["lines"]!=FIXED_LINES)):
            raise ValueError("Paired full validation scope differs")
    return pairs,None


def paired_uncertainty(base_songs,new_songs,*,expected=REFERENCE_DENOMINATORS,fixed_windows=True):
    """Whole-song quality/workload uncertainty from paired per-song counts.

    Missing group/evidence returns N/A, never a fabricated confidence interval.
    Inconsistent complete evidence raises and must not advance a candidate.
    """
    pairs,missing=_whole_song_pairs(base_songs,new_songs,expected,fixed_windows)
    if pairs is None:
        return dict(available=False,reason=missing,metrics=None)
    return _paired_core([(group,a,b) for _,group,a,b in pairs],ALL_SPECS)


def paired_song_deltas(base_songs,new_songs,*,expected=REFERENCE_DENOMINATORS,fixed_windows=True):
    """Private per-song deltas; caller must keep this output locally, not publish."""
    pairs,missing=_whole_song_pairs(base_songs,new_songs,expected,fixed_windows)
    if pairs is None:
        return None
    return [dict(song_id=ident,group_id=group,metrics={k:change(a,b,s) for k,s in ALL_SPECS.items()})
            for ident,group,a,b in pairs]


def paired_ratio_uncertainty(base_rows,new_rows,*,lower_is_better=True,fixed_denominator=True):
    """Generic paired ratio (e.g., component oracle CER) without quality gating.

    Input numerator may exceed denominator (insertions). The default fixes each
    paired denominator; zero denominator is undefined and is never imputed.
    """
    if type(lower_is_better) is not bool or type(fixed_denominator) is not bool:
        raise ValueError("Explicit ratio comparison flags required")
    rows,missing=_pair_rows(base_rows,new_rows)
    if rows is None:
        return dict(available=False,reason=missing,metrics=None)
    pairs=[]
    for _,group,a,b in rows:
        old={k:integer(a.get(k),k,optional=True) for k in ("numerator","denominator")}
        new={k:integer(b.get(k),k,optional=True) for k in ("numerator","denominator")}
        if fixed_denominator and None not in (old["denominator"],new["denominator"]) and old["denominator"]!=new["denominator"]:
            raise ValueError("Paired ratio denominator differs")
        pairs.append((group,old,new))
    return _paired_core(pairs,{"ratio":("numerator","denominator",100,lower_is_better,"percentage_points")})


def _optional_bool(row,key):
    v=row.get(key)
    if v is not None and type(v) is not bool:
        raise ValueError("Expected optional boolean: "+key)
    return v


def _reason_set(row,key):
    values=row.get(key)
    if values is None:
        return None
    if not isinstance(values,(list,set,tuple)) or any(not isinstance(v,str) or REASON_CODE.fullmatch(v) is None for v in values):
        raise ValueError("Expected aggregate-safe review reason code")
    return set(values)


def _cross(rows,x,y):
    c=Counter({"false_false":0,"false_true":0,"true_false":0,"true_true":0})
    missing=0
    for r in rows:
        a,b=_optional_bool(r,x),_optional_bool(r,y)
        if a is None or b is None:
            missing+=1
        else:
            c[f"{str(a).lower()}_{str(b).lower()}"]+=1
    return dict(x=x,y=y,total=len(rows),known=len(rows)-missing,missing=missing,cells=dict(c))


def rewrite_crosstabs(rows):
    """Aggregate actual text rewrite × independent final CHECK and calibration.

    Missing fields are not false. The hard recognition-change reason must
    survive every actual rewrite and retain mandatory/final review before
    and after calibration; no hard reason may be silently dropped.
    """
    rows=[] if rows is None else list(rows)
    if not rows:
        return dict(available=False,reason="rewrite/calibration evidence unavailable",hard_reason_gate=None)
    crosses={label:_cross(rows,x,y) for label,x,y in (
        ("rewrites_cross_stable_final_CHECK","rewritten","stable_final_check"),
        ("rewrites_cross_same_mode_legacy_CHECK","rewritten","same_mode_legacy_final_check"),
        ("rewrites_cross_pre_calibration_CHECK","rewritten","pre_calibration_check"),
        ("rewrites_cross_post_calibration_CHECK","rewritten","post_calibration_check"),
        ("check_before_after_calibration","pre_calibration_check","post_calibration_check"),
        ("mandatory_before_after_calibration","mandatory_before","mandatory_after"))}
    c=Counter({"rewrites":0,"rewrite_status_missing":0,"fully_measured_rewrites":0,
               "missing_rewrite_evidence":0,"hard_before":0,"hard_after":0,
               "hard_lost":0,"hard_reason_violations":0})
    frequencies={stage:Counter() for stage in ("pre_reasons","post_reasons")}
    measured={stage:0 for stage in frequencies}
    for row in rows:
        rewritten=_optional_bool(row,"rewritten")
        reason_sets={stage:_reason_set(row,stage) for stage in frequencies}
        for stage,values in reason_sets.items():
            if values is not None:
                measured[stage]+=1;frequencies[stage].update(values)
        if rewritten is None:
            c["rewrite_status_missing"]+=1
            continue
        if not rewritten:
            continue
        c["rewrites"]+=1
        before,after=reason_sets["pre_reasons"],reason_sets["post_reasons"]
        if before is not None:
            c["hard_before"]+=int(HARD_REASON in before)
        if after is not None:
            c["hard_after"]+=int(HARD_REASON in after)
        if before is not None and after is not None:
            c["hard_lost"]+=int(HARD_REASON in before and HARD_REASON not in after)
        required=[_optional_bool(row,k) for k in (
            "pre_calibration_check","post_calibration_check","mandatory_before","mandatory_after")]
        if before is None or after is None or None in required:
            c["missing_rewrite_evidence"]+=1
            continue
        c["fully_measured_rewrites"]+=1
        if HARD_REASON not in before or HARD_REASON not in after or not all(required):
            c["hard_reason_violations"]+=1
    complete=not c["rewrite_status_missing"] and not c["missing_rewrite_evidence"]
    hard_gate=not c["hard_reason_violations"] if complete else None
    cross_complete=all(v["missing"]==0 for v in crosses.values())
    return dict(available=True,rows=len(rows),crosstabs=crosses,hard_reason_counts=dict(c),
                hard_reason_evidence_complete=complete,hard_reason_gate=hard_gate,
                cross_tab_evidence_complete=cross_complete,eligible=hard_gate is True and cross_complete,
                hard_retention_rate=None if c["rewrites"]==0 or not complete else c["hard_after"]/c["rewrites"],
                reason_frequency={stage:dict(measured_rows=measured[stage],
                    missing_rows=len(rows)-measured[stage],counts=dict(sorted(counts.items())))
                    for stage,counts in frequencies.items()})


def historical_reproduction(previous,boundary):
    """Recompute #47 solely from existing public-safe aggregate counts."""
    if (previous.get("schema_version")!=1 or previous.get("split")!="validation"
            or previous.get("validation_songs")!=VALIDATION_SONGS
            or previous.get("test_scored") is not False
            or previous.get("production_changed") is not False
            or previous.get("reference_denominators")!=REFERENCE_DENOMINATORS
            or boundary.get("schema_version")!=1 or boundary.get("split")!="validation"
            or boundary.get("validation_songs")!=VALIDATION_SONGS
            or boundary.get("test_scored") is not False
            or boundary.get("production_changed") is not False
            or boundary.get("e0_parity") is not True):
        raise ValueError("Historical validation lineage differs")
    baseline=previous["baseline_counts"]
    validate_totals(baseline,fixed_lines=FIXED_LINES)
    expected={**prior.STABLE_COUNTS,"review_units":1635,"output_units":6066}
    if any(baseline.get(k)!=v for k,v in expected.items()):
        raise ValueError("Historical stable baseline changed")
    if boundary["variants"]["baseline"]["counts"]!=baseline:
        raise ValueError("Historical boundary baseline differs")
    id_seen=set();actual=[];excluded=[]
    vectors=set();old_winners=0
    for row in previous["rows"]:
        ident=row["id"]
        if ident in id_seen:
            raise ValueError("Duplicate historical decision row")
        id_seen.add(ident)
        if row["kind"]=="oracle_only":
            if row["regression_candidate"] is not False:
                raise ValueError("Historical oracle incorrectly treated as candidate")
            excluded.append(dict(id=ident,issue=row["issue"],kind="oracle_only",
                                 reason="Matched conditional oracle; not a complete actual outcome."))
            continue
        if row["kind"]!="actual_full_validation":
            raise ValueError("Unknown historical row classification")
        counts=row["counts"]
        fixed=not (row["issue"]==43 and row["variant"]=="split_merge")
        result=score_counts(baseline,counts,fixed_windows=fixed,stage_admissible=row["stage_admissible"])
        quality=result["quality"]
        if (not quality["legacy_conformance"] or quality["exact_gates"]!=row["gates"]
                or quality["legacy_gates"]!=row["legacy_gates"]
                or quality["eligible"]!=row["quality_eligible"]
                or ev.metrics(counts)!=row["metrics"]):
            raise ValueError("Historical gate/metric parity drift")
        prior_candidate=quality["eligible"] and row["stage_admissible"]
        if prior_candidate!=row["regression_candidate"]:
            raise ValueError("Historical branch decision parity drift")
        old_winners+=int(prior_candidate)
        vectors.add(tuple(value(counts,s) for s in METRIC_SPECS.values()))
        actual.append(dict(id=ident,issue=row["issue"],arm=row["arm"],variant=row["variant"],
                           mode=row["mode"],prior_regression_candidate=prior_candidate,**result))
    if (len(actual)!=52 or len(excluded)!=12 or len(vectors)!=11 or old_winners!=0
            or previous["decision"]["eligible_count"]!=0
            or previous["decision"]["status"]!="retain_stable"):
        raise ValueError("Historical #47 decision row census differs")
    by_id={r["id"]:r for r in actual}
    for variant,expected_counts in {
        "endpoint":dict(errors=1934,check=161,lines=507,hit100=4355,severe_unchecked=17,
                        unchecked=4393,unchecked_misses=865,review_units=1656,output_units=6049),
        "split_merge":dict(errors=1944,check=184,lines=588,hit100=4354,severe_unchecked=19,
                          unchecked=4350,unchecked_misses=841,review_units=1704,output_units=6054),
    }.items():
        source=boundary["variants"][variant]
        row=by_id["boundary:"+variant]
        if (row["new_counts"]!=source["counts"]
                or any(source["counts"].get(k)!=v for k,v in expected_counts.items())
                or source["decision"]["quality_gates"]!=row["quality"]["legacy_gates"]
                or source["decision"]["eligible"]!=row["stage_admissible"]):
            raise ValueError("Historical #43 endpoint/split-merge parity drift")
    return dict(schema_version=1,split="validation",validation_songs=VALIDATION_SONGS,
                reference_denominators=REFERENCE_DENOMINATORS,
                receipts={HISTORICAL.as_posix():HISTORICAL_SHA,BOUNDARY.as_posix():BOUNDARY_SHA},
                historical_census=dict(actual_rows=len(actual),excluded_oracle_rows=len(excluded),
                    distinct_quality_vectors=len(vectors),prior_regression_candidates=old_winners,
                    workload_eligible_candidates=sum(r["candidate_eligible"] for r in actual)),
                stable_counts=baseline,stable_review_workload=aggregate_workload(baseline),
                rows=actual,excluded_oracle_rows=excluded,
                historical_missing_fields=["per-song/group paired counts","recording duration",
                                           "final flagged intervals","rewrite/calibration cross-tab evidence"],
                paired_uncertainty=dict(available=False,reason="Historical pinned aggregate rows have no paired group evidence",metrics=None),
                historical_workload_caveat="Missing flagged-duration evidence blocks candidate review; no imputation.",
                decision="retain_stable",test_scored=False,production_changed=False,
                raw_or_private_opened=False,new_inference=False)


def _read_pinned(path,expected):
    # Only known aggregate JSON paths; no configurable file argument.
    p=inside(PROJECT,path)
    if sha256(p)!=expected:
        raise ValueError("Historical aggregate receipt mismatch")
    return json.loads(p.read_text(encoding="utf8"))


def render_historical_report(report):
    b=report["stable_counts"];c=report["historical_census"]
    lines=["# Issue #63 — Historical aggregate workload and exact-gate parity","",
        f"Verified {c['actual_rows']} full-validation rows, {c['excluded_oracle_rows']} excluded matched "
        f"oracle rows, {c['distinct_quality_vectors']} distinct five-metric outcomes and "
        f"{c['prior_regression_candidates']} prior regression candidates. New workload-aware review "
        f"candidates: {c['workload_eligible_candidates']}. Retain Singing V3 + Timing V2.",
        "", "The original 12-song reference totals are 11,786 characters, 5,920 units and 363 phrases. "
        "Stable has 507 predicted lines. CHECK and unchecked rates use actual output denominators, "
        "not fixed counts in segmentation experiments.", "",
        "## Historical evidence example", "",
        "| Variant | CER edits / chars | CHECK lines / predictions | CHECK % | Absolute CHECK change | CHECK pp change | Review units | Joint hits / units | Severe unchecked | Unchecked misses / units |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        f"| Stable | {b['errors']}/{b['chars']} | {b['check']}/{b['lines']} | "
        f"{100*b['check']/b['lines']:.4f} | 0 | 0 | {b['review_units']} | "
        f"{b['hit100']}/{b['units']} | {b['severe_unchecked']} | {b['unchecked_misses']}/{b['unchecked']} |"]
    for r in report["rows"]:
        if r["id"] not in ("boundary:endpoint","boundary:split_merge"):
            continue
        n=r["new_counts"];ck=r["metrics"]["check_pct"]
        lines.append(f"| {r['variant']} | {n['errors']}/{n['chars']} | {n['check']}/{n['lines']} | "
            f"{ck['after']['value']:.4f} | {ck['numerator_change']:+} | "
            f"{ck['percentage_point_change']:+.4f} | {n['review_units']} | "
            f"{n['hit100']}/{n['units']} | {n['severe_unchecked']} | "
            f"{n['unchecked_misses']}/{n['unchecked']} |")
    lines.extend(["",
        "The split/merge rate is close to stable but adds 26 CHECK lines and 69 review units. "
        "Endpoint adds 3 CHECK lines and 21 review units. Both fail quality and absolute-burden safeguards.",
        "", "| Variant | CHECK lines/song | CHECK lines/minute | Unique flagged duration | Paired uncertainty |",
        "|---|---:|---|---|---|",
        f"| Stable | {b['check']/12:.4f} | N/A | N/A | N/A |"])
    for r in report["rows"]:
        if r["id"] in ("boundary:endpoint","boundary:split_merge"):
            n=r["new_counts"]
            lines.append(f"| {r['variant']} | {n['check']/12:.4f} | N/A | N/A | N/A |")
    lines.extend(["",
        "N/A means the approved historical aggregate records do not contain recording lengths, "
        "final flagged interval unions, paired recording-group rows or actual rewrite cross-tabs. "
        "Nothing has been imputed; missing workload evidence blocks future candidate review. "
        "Flagged interval duration would quantify exposed timeline, not measured editing time.",
        "", "Exact non-regression and meaningful-gain gates were recomputed from integer counts and "
        "matched the unchanged production evaluator for every historical actual row. "
        "Branch-specific admissibility was preserved. Oracle-only results were excluded. "
        "No model/feature/private trace/raw source was opened and no new inference or training ran.",
        "", "Receipt checks:"])
    for path,receipt in report["receipts"].items():
        lines.append(f"- `{path}`: `{receipt}`")
    lines.extend(["","See [scoring field dictionary](V43_SCORING.md) and [ADR 0032](adr/0032-v43-shared-exact-scoring.md).",""])
    return "\n".join(lines)


def run_historical():
    dest=inside(PROJECT,OUT)
    if dest.exists():
        raise FileExistsError("Historical scorer destination must be unused")
    old=_read_pinned(HISTORICAL,HISTORICAL_SHA)
    boundary=_read_pinned(BOUNDARY,BOUNDARY_SHA)
    result=historical_reproduction(old,boundary)
    dest.mkdir(parents=True,exist_ok=False)
    save_json(result,dest/"aggregate.json")
    (dest/"REPORT.md").write_text(render_historical_report(result),encoding="utf8")
    print(json.dumps({"historical_census":result["historical_census"],"test_scored":False,
                      "new_inference":False,"decision":"retain_stable"}))
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("historical",))
    parser.parse_args(argv)
    run_historical()


if __name__=="__main__":
    main()
