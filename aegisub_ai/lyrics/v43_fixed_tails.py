"""Offline fixed-pair versus rematched B5 endpoint tails (#69).

Uses only #68 timing-only validation geometry after prospective receipt
registration. No text matching, acoustic inference, or held-out data.
"""
import argparse
from collections import Counter,defaultdict
from fractions import Fraction
import math
from pathlib import Path
import subprocess

from ..checkpoints import sha256
from ..workspace_guard import PROJECT,inside
from . import v43_protocol as vp
from . import v4_boundary_sensitivity as bs
from .v4_coverage import PhraseWindow,classify_coverage


STAGE="69-fixed-tails"
OUT=Path("outputs/training-v4/phase4-v43-fixed-tails")
ENDPOINT_OUT=Path("outputs/training-v4/phase4-v43-endpoint")
HIST=Path("outputs/training-v4/phase2-boundary-predictor/run1/aggregate.json")
SENS=Path("outputs/training-v4/phase2-boundary-audit/sensitivity/aggregate.json")
MODES=("B0","B1","B2","B3")
EDGES=("start","end")
TAILS=(500,1000,2000)
SPARSE=5
EXPECTED_B5=dict(matched=349,unmatched_references=14,zero_overlap_references=2)
IOU_BINS=("le_025","gt_025_le_050","gt_050_le_075","gt_075")
DURATION_BINS=bs.DURATION_BINS
COMPONENT_BINS=("matched","split","merged","ambiguous")
GAP_BINS=("overlap","touching","positive_le_200ms","positive_201_500ms","gt_500ms","no_neighbor")
STRATA={"baseline_iou":IOU_BINS,"reference_duration":DURATION_BINS,
        "prediction_duration":DURATION_BINS,"overlap_component":COMPONENT_BINS,
        "reference_nearest_gap":GAP_BINS,"prediction_nearest_gap":GAP_BINS}


def windows(rows,duration=None):
    out={}
    for row in rows:
        p=PhraseWindow(row["phrase_id"],row["start_cs"],row["end_cs"])
        if p.phrase_id in out or duration is not None and p.end_cs>duration:
            raise ValueError("Duplicate or out-of-duration phrase window")
        out[p.phrase_id]=p
    return out


def prediction_map(rows,baseline=None,duration=None,*,baseline_mode=False):
    by_id=windows(rows,duration)
    persistent={}
    for r in rows:
        if type(r.get("trackable")) is not bool:
            raise ValueError("Missing explicit prediction trackability")
        ident=r["phrase_id"];old=r.get("baseline_phrase_id")
        if not r["trackable"]:
            if baseline_mode or old is not None:
                raise ValueError("Untrackable prediction cannot claim baseline identity")
            continue
        if not isinstance(old,str) or not old or (baseline_mode and old!=ident):
            raise ValueError("Malformed persistent prediction identity")
        if baseline is not None and old not in baseline:
            raise ValueError("Unknown baseline prediction identity")
        if old in persistent:
            raise ValueError("Ambiguous duplicate persistent prediction identity")
        persistent[old]=by_id[ident]
    return by_id,persistent


def b5(refs,preds):
    """Exact positive-overlap maximum-cardinality then maximum-IoU assignment."""
    edges=bs.overlap_edges(tuple(refs.values()),tuple(preds.values()))
    pairs=bs.optimal_assignment(refs,preds,{p:-v for p,v in edges.items()})
    zero_r=set(refs)-{r for r,_ in edges}
    zero_p=set(preds)-{p for _,p in edges}
    stats=dict(matched=len(pairs),unmatched_references=len(refs)-len(pairs),
        unmatched_predictions=len(preds)-len(pairs),zero_overlap_references=len(zero_r),
        zero_overlap_predictions=len(zero_p),
        unmatched_with_positive_overlap_references=len(refs)-len(pairs)-len(zero_r),
        unmatched_with_positive_overlap_predictions=len(preds)-len(pairs)-len(zero_p))
    return dict(pairs=dict(pairs),edges=edges,counts=stats)


def duration_bin(w):
    n=w.end_cs-w.start_cs
    return DURATION_BINS[0 if n<=20 else 1 if n<=50 else 2 if n<=100 else 3]


def iou_bin(iou):
    return IOU_BINS[0 if iou<=Fraction(1,4) else 1 if iou<=Fraction(1,2)
                    else 2 if iou<=Fraction(3,4) else 3]


def nearest_gap_bin(window,others):
    gaps=[]
    for other in others.values():
        if other.phrase_id!=window.phrase_id:
            # Half-open intervals: touching is 0, strict overlap negative.
            gaps.append(max(other.start_cs-window.end_cs,window.start_cs-other.end_cs))
    if not gaps:
        return "no_neighbor"
    g=min(gaps)
    return GAP_BINS[0 if g<0 else 1 if g==0 else 2 if g<=20 else 3 if g<=50 else 4]


def endpoint(w,edge):
    return w.start_cs if edge=="start" else w.end_cs


def error_ms(r,p,edge):
    return 10*(endpoint(p,edge)-endpoint(r,edge))


def stats(errors):
    vals=list(errors)
    return dict(signed_ms=bs._distribution(vals),absolute_ms=bs._distribution(abs(v) for v in vals),
                absolute_gt_ms={str(t):sum(abs(v)>t for v in vals) for t in TAILS})


def event_summary(errors,nrefs,npreds):
    n=len(errors)
    def ratio(a,b):
        return None if b==0 else str(Fraction(a,b))
    return {**bs._event_summary(errors,nrefs,npreds),
        "precision_exact":ratio(n,npreds),"recall_exact":ratio(n,nrefs),
        "f1_exact":ratio(2*n,nrefs+npreds)}


def event_errors(refs,preds,edge,tol_cs):
    """Independent endpoint assignment; equality at 50/100 ms is accepted."""
    if type(tol_cs) is not int or tol_cs<0:
        raise ValueError("Invalid tolerance")
    left={r:endpoint(w,edge) for r,w in refs.items()}
    right={p:endpoint(w,edge) for p,w in preds.items()}
    costs={(r,p):abs(b-a) for r,a in left.items() for p,b in right.items()
           if abs(b-a)<=tol_cs}
    pairs=bs.optimal_assignment(left,right,costs)
    return [10*(right[p]-left[r]) for r,p in pairs]


def foreign_boundaries(r,refs):
    return [v for w in refs.values() if w.phrase_id!=r.phrase_id
            for v in (w.start_cs,w.end_cs)]


def crossing(old,new,foreign):
    """Strict crossing of another annotation endpoint; touching is separate."""
    lo,hi=sorted((old,new))
    return dict(crossed_foreign=int(any(lo<t<hi for t in foreign)),
                touched_foreign_after_move=int(old!=new and any(t==new for t in foreign)),
                crossed_foreign_events=sum(lo<t<hi for t in foreign))


def paired_row(r,old,new,refs,edge):
    a,b=error_ms(r,old,edge),error_ms(r,new,edge)
    old_cs,new_cs=endpoint(old,edge),endpoint(new,edge)
    return dict(old=a,new=b,delta_abs=abs(b)-abs(a),delta_signed=b-a,
                final_displacement_cs=new_cs-old_cs,
                crossed_matched_annotation=int(a*b<0),
                reached_matched_annotation=int(a!=0 and b==0),
                left_matched_annotation=int(a==0 and b!=0),
                **crossing(old_cs,new_cs,foreign_boundaries(r,refs)))


def paired_summary(rows,expected):
    n=len(rows)
    if n>expected:
        raise ValueError("Measured pair count exceeds fixed denominator")
    old=[r["old"] for r in rows];new=[r["new"] for r in rows]
    deltas=[r["delta_abs"] for r in rows]
    return dict(expected_pairs=expected,measured_pairs=n,untrackable_pairs=expected-n,
        complete=n==expected,sparse_bin=n<SPARSE,
        paired_baseline=stats(old),variant=stats(new),
        absolute_delta_ms=bs._distribution(deltas),signed_delta_ms=bs._distribution(r["delta_signed"] for r in rows),
        improved=sum(d<0 for d in deltas),unchanged=sum(d==0 for d in deltas),
        worsened=sum(d>0 for d in deltas),gross_harm_ms=sum(max(0,d) for d in deltas),
        gross_gain_ms=sum(max(0,-d) for d in deltas),net_absolute_delta_ms=sum(deltas) if n else None,
        tail_transitions={str(t):dict(newly_above=sum(abs(r["old"])<=t<abs(r["new"]) for r in rows),
            returned_to_at_most=sum(abs(r["new"])<=t<abs(r["old"]) for r in rows),
            worsened_while_above=sum(r["delta_abs"]>0 and abs(r["new"])>t for r in rows),
            improved_while_above=sum(r["delta_abs"]<0 and abs(r["new"])>t for r in rows))
            for t in TAILS},
        crossings={k:sum(r[k] for r in rows) for k in (
            "crossed_matched_annotation","reached_matched_annotation","left_matched_annotation",
            "crossed_foreign","touched_foreign_after_move","crossed_foreign_events")},
        final_displacement_cs=bs._distribution(r["final_displacement_cs"] for r in rows),
        accepted_input_displacement_cs=bs._distribution(r["accepted_input_displacement_cs"] for r in rows
                                                       if r.get("accepted_input_displacement_cs") is not None),
        confidence_margin=bs._distribution(r["confidence_margin"] for r in rows if r.get("confidence_margin") is not None),
        accepted_input_moved_final_unchanged=sum(r.get("accepted_input_displacement_cs",0)!=0 and r["final_displacement_cs"]==0 for r in rows))


def movement_index(rows,baseline,persistent):
    result={}
    for row in rows:
        ident=row.get("phrase_id")
        if ident not in baseline or ident in result:
            raise ValueError("Malformed movement slot identity")
        q=persistent.get(ident)
        if row.get("trackable") is not (q is not None):
            raise ValueError("Movement trackability differs from final prediction")
        if (row.get("final_start_cs"),row.get("final_end_cs"))!=((q.start_cs,q.end_cs) if q else (None,None)):
            raise ValueError("Movement final coordinates differ from final prediction")
        for edge in EDGES:
            m=row[edge]
            a,b=m["original_cs"],m["accepted_cs"]
            if type(a) is not int or type(b) is not int or min(a,b)<0:
                raise ValueError("Invalid accepted input-stage movement")
            proposal=m.get("proposal_cs")
            if proposal is not None and (type(proposal) is not int or proposal<0):
                raise ValueError("Invalid proposed input-stage movement")
            reason=m.get("reason")
            if not isinstance(reason,str) or not reason or not all(c.isascii() and (c.isalpha() or c.isdigit() or c=="_") for c in reason):
                raise ValueError("Invalid movement reason code")
            if b!=a and (proposal!=b or reason!="accepted"):
                raise ValueError("Changed input endpoint lacks accepted proposal")
            for key in ("current_score","proposal_score","second_best_score"):
                v=m.get(key)
                if v is not None and (type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1):
                    raise ValueError("Invalid inference-side movement score")
        result[ident]=row
    if set(result)!=set(baseline):
        raise ValueError("Movement slot cohort changed")
    return result


def margin(m):
    """Exact decimal arithmetic on stored scores; no new inference or fitting."""
    if m.get("proposal_score") is None or m.get("current_score") is None:
        return None
    a=Fraction(str(m["proposal_score"]));b=Fraction(str(m["current_score"]))
    if m.get("second_best_score") is not None:
        b=max(b,Fraction(str(m["second_best_score"])))
    return a-b


def risk_bin(m,guard):
    if m is None or m["accepted_cs"]==m["original_cs"]:
        return "no_accepted_move"
    if guard=="displacement":
        return "above_16cs" if abs(m["accepted_cs"]-m["original_cs"])>16 else "at_most_16cs"
    value=margin(m)
    if value is None:
        return "missing_margin"
    return "below_005" if value<Fraction(5,100) else "at_least_005"


def risk_support(summary):
    """Predeclared descriptive support, not a counterfactual guard outcome."""
    if not summary["complete"]:
        return dict(supported=False,reason="untrackable fixed pair in risk bin")
    if summary["measured_pairs"]<SPARSE:
        return dict(supported=False,reason="sparse risk bin (<5 measured pairs)")
    if summary["tail_transitions"]["500"]["worsened_while_above"]==0:
        return dict(supported=False,reason="no worsened >500ms tail in risk bin")
    if summary["net_absolute_delta_ms"]<=0:
        return dict(supported=False,reason="risk bin does not show net absolute harm")
    return dict(supported=True,reason="non-sparse observed risk bin has worsened >500ms tails and net absolute harm; no counterfactual claim")


def _strata(ref,pred,refs,preds,component):
    return dict(baseline_iou=iou_bin(bs.iou(ref,pred)),
                reference_duration=duration_bin(ref),prediction_duration=duration_bin(pred),
                overlap_component=component,reference_nearest_gap=nearest_gap_bin(ref,refs),
                prediction_nearest_gap=nearest_gap_bin(pred,preds))


def _rematch_category(r,old_pairs,new_pairs,new_to_base):
    a=old_pairs.get(r);b=new_pairs.get(r)
    if a is None:
        return "unmatched_both" if b is None else "gained"
    if b is None:
        return "lost"
    mapped=new_to_base.get(b)
    if mapped is None:
        return "rematched_untrackable_prediction"
    return "same_pair" if mapped==a else "switched_pair"


def full_b5_summary(report):
    return {f"{edge}_{kind}_ms":report[edge][f"{kind}_ms"]
            for edge in EDGES for kind in ("signed","absolute")}


def freeze_baseline(songs,*,split):
    """Compute the private B0 assignment table before looking at variants."""
    if split!="validation":
        raise ValueError("Fixed tails accept validation only")
    seen=set();rows=[]
    for song in sorted(songs,key=lambda s:s["song_id"]):
        sid=song["song_id"]
        if not isinstance(sid,str) or not sid or sid in seen:
            raise ValueError("Duplicate or missing baseline song identity")
        seen.add(sid)
        refs=windows(song["references"])
        preds,_=prediction_map(song["variants"]["B0"]["predictions"],
            duration=song["duration_cs"],baseline_mode=True)
        pairs=b5(refs,preds)["pairs"]
        rows.append(dict(song_id=sid,pairs=[dict(reference_id=r,baseline_phrase_id=p)
                                          for r,p in sorted(pairs.items())]))
    return dict(schema_version=1,split=split,songs=rows)


def analyze(songs,*,split,frozen=None):
    """Private timing projection in; aggregate-only timing evidence out."""
    if split!="validation":
        raise ValueError("Fixed tails accept validation only")
    songs=list(songs)
    expected_freeze=freeze_baseline(songs,split=split)
    if frozen is None:
        frozen=expected_freeze
    if frozen!=expected_freeze:
        raise ValueError("Frozen baseline assignment differs")
    fixed_by_song={s["song_id"]:{p["reference_id"]:p["baseline_phrase_id"] for p in s["pairs"]}
                   for s in frozen["songs"]}
    seen=set();nrefs=0
    base_errors={e:[] for e in EDGES}
    actual_preds=Counter()
    assignments={m:Counter() for m in MODES}
    rematched={m:{e:[] for e in EDGES} for m in MODES}
    events={m:{(e,t):[] for e in EDGES for t in (5,10)} for m in MODES}
    fixed={m:{e:[] for e in EDGES} for m in MODES}
    expected_bins={d:Counter() for d in STRATA}
    fixed_bins={m:{d:{v:{e:[] for e in EDGES} for v in bins} for d,bins in STRATA.items()} for m in MODES}
    churn={m:Counter() for m in MODES}
    churn_expected={m:Counter() for m in MODES}
    churn_fixed={m:defaultdict(lambda:{e:[] for e in EDGES}) for m in MODES}
    geometry={m:Counter(dict(fixed_expected=0,fixed_measured=0,fixed_untrackable=0,
                      positive_overlap_retained=0,positive_overlap_lost=0,iou_improved=0,
                      iou_unchanged=0,iou_worsened=0)) for m in MODES}
    movement_reasons={m:{e:Counter() for e in EDGES} for m in MODES}
    move_stats={m:{e:Counter() for e in EDGES} for m in MODES}
    risk_names={"margin":("below_005","at_least_005","missing_margin","no_accepted_move"),
                "displacement":("above_16cs","at_most_16cs","no_accepted_move")}
    risk_expected={g:Counter() for g in risk_names}
    risk_rows={g:{b:[] for b in bins} for g,bins in risk_names.items()}
    for song in songs:
        sid=song.get("song_id")
        group=song.get("group_id")
        if not isinstance(sid,str) or not sid or sid in seen or not isinstance(group,str) or not group:
            raise ValueError("Duplicate or missing song/group identity")
        seen.add(sid)
        length=song["duration_cs"]
        if type(length) is not int or length<=0:
            raise ValueError("Invalid recording duration")
        refs=windows(song["references"])
        nrefs+=len(refs)
        modes=song["variants"]
        if set(modes)!=set(MODES):
            raise ValueError("Fixed endpoint variant set differs")
        base,persistent0=prediction_map(modes["B0"]["predictions"],duration=length,baseline_mode=True)
        if len(base)!=len(persistent0):
            raise ValueError("Missing baseline persistent identity")
        old=b5(refs,base);old_pairs=fixed_by_song[sid]
        if old_pairs!=old["pairs"]:
            raise ValueError("B0 assignment changed after freezing")
        components=classify_coverage(tuple(refs.values()),tuple(base.values()))
        categories={r.reference.phrase_id:r.category for r in components.references}
        pair_strata={}
        for rid,pid in old_pairs.items():
            r,p=refs[rid],base[pid]
            strata=_strata(r,p,refs,base,categories[rid])
            pair_strata[rid]=strata
            for dim,value in strata.items():
                expected_bins[dim][value]+=1
            for edge in EDGES:
                base_errors[edge].append(error_ms(r,p,edge))
        origins=None
        for mode in MODES:
            row=modes[mode]
            preds,persistent=prediction_map(row["predictions"],base,length,baseline_mode=mode=="B0")
            if len(preds)!=len(base) or row["counts"]["lines"]!=len(preds) or row["counts"]["reference_lines"]!=len(refs):
                raise ValueError("Fixed-window prediction/reference count drift")
            actual_preds[mode]+=len(preds)
            movements=movement_index(row["movements"],base,persistent)
            old_origins={p:tuple(movements[p][e]["original_cs"] for e in EDGES) for p in base}
            if origins is None:
                origins=old_origins
            if old_origins!=origins:
                raise ValueError("Intervention changed input-stage original endpoints")
            for pid,record in movements.items():
                for edge in EDGES:
                    m=record[edge]
                    if max(m["original_cs"],m["accepted_cs"],m.get("proposal_cs") or 0)>length:
                        raise ValueError("Input-stage endpoint outside recording")
                    moved=m["accepted_cs"]!=m["original_cs"]
                    enabled=(edge=="start" and mode in ("B1","B3")) or (edge=="end" and mode in ("B2","B3"))
                    if moved and not enabled:
                        raise ValueError("Disabled endpoint changed at input stage")
                    movement_reasons[mode][edge][m["reason"]]+=1
                    move_stats[mode][edge].update(input_slots=1,accepted_moves=int(moved),
                        proposed_moves=int(m.get("proposal_cs") is not None and m["proposal_cs"]!=m["original_cs"]),
                        untrackable_final=int(pid not in persistent),
                        final_endpoint_moves=int(pid in persistent and endpoint(persistent[pid],edge)!=endpoint(base[pid],edge)))
            new=b5(refs,preds);pairs=new["pairs"]
            assignments[mode].update(new["counts"])
            current_to_base={p.phrase_id:old_pid for old_pid,p in persistent.items()}
            categories_now={rid:_rematch_category(rid,old_pairs,pairs,current_to_base) for rid in refs}
            churn[mode].update(categories_now.values())
            for rid,pid in pairs.items():
                for edge in EDGES:
                    rematched[mode][edge].append(error_ms(refs[rid],preds[pid],edge))
            for edge in EDGES:
                for tol in (5,10):
                    events[mode][edge,tol].extend(event_errors(refs,preds,edge,tol))
            for rid,pid in old_pairs.items():
                r,old_p=refs[rid],base[pid]
                new_p=persistent.get(pid)
                category=categories_now[rid]
                churn_expected[mode][category]+=1
                bins=pair_strata[rid]
                if mode=="B2":
                    motion=movements[pid]["end"]
                    rb={g:risk_bin(motion,g) for g in risk_names}
                    for g,b in rb.items():
                        risk_expected[g][b]+=1
                geometry[mode]["fixed_expected"]+=1
                if new_p is None:
                    geometry[mode]["fixed_untrackable"]+=1
                    continue
                intr=bs.intersection(r,new_p)
                geometry[mode].update(fixed_measured=1,positive_overlap_retained=int(intr>0),
                    positive_overlap_lost=int(intr==0),
                    iou_improved=int(bs.iou(r,new_p)>bs.iou(r,old_p)),
                    iou_unchanged=int(bs.iou(r,new_p)==bs.iou(r,old_p)),
                    iou_worsened=int(bs.iou(r,new_p)<bs.iou(r,old_p)))
                for edge in EDGES:
                    pr=paired_row(r,old_p,new_p,refs,edge)
                    m=movements[pid][edge]
                    pr["accepted_input_displacement_cs"]=m["accepted_cs"]-m["original_cs"]
                    pr["confidence_margin"]=margin(m)
                    fixed[mode][edge].append(pr)
                    churn_fixed[mode][category][edge].append(pr)
                    for dim,v in bins.items():
                        fixed_bins[mode][dim][v][edge].append(pr)
                    if mode=="B2" and edge=="end":
                        for g,b in rb.items():
                            risk_rows[g][b].append(pr)
    expected=len(base_errors["start"])
    if not seen or len(base_errors["end"])!=expected:
        raise ValueError("Incomplete baseline fixed cohort")
    result={}
    for mode in MODES:
        if assignments[mode]["matched"]+assignments[mode]["unmatched_references"]!=nrefs or sum(churn[mode].values())!=nrefs:
            raise ValueError("Rematch/churn reference conservation failure")
        if sum(churn_expected[mode].values())!=expected:
            raise ValueError("Fixed rematch-churn conservation failure")
        if geometry[mode]["fixed_expected"]!=expected or geometry[mode]["fixed_measured"]+geometry[mode]["fixed_untrackable"]!=expected:
            raise ValueError("Persistent fixed cohort conservation failure")
        strata={}
        for dim,bins in STRATA.items():
            if sum(expected_bins[dim].values())!=expected:
                raise ValueError("Baseline strata denominator drift")
            strata[dim]={b:{e:paired_summary(fixed_bins[mode][dim][b][e],expected_bins[dim][b]) for e in EDGES}
                         for b in bins}
        result[mode]=dict(assignment=dict(assignments[mode]),geometry=dict(geometry[mode]),
            rematched={e:stats(rematched[mode][e]) for e in EDGES},
            fixed={e:paired_summary(fixed[mode][e],expected) for e in EDGES},
            rematch_churn={k:churn[mode][k] for k in (
                "same_pair","switched_pair","rematched_untrackable_prediction","lost","gained","unmatched_both")},
            fixed_by_rematch_category={k:{e:paired_summary(churn_fixed[mode][k][e],n) for e in EDGES}
                                       for k,n in sorted(churn_expected[mode].items())},
            baseline_strata=strata,endpoint_events={f"{e}_cs_{t*10}ms":event_summary(events[mode][e,t],nrefs,actual_preds[mode])
                       for e in EDGES for t in (5,10)},
            movement_reason_counts={e:dict(sorted(movement_reasons[mode][e].items())) for e in EDGES},
            movement_counts={e:dict(move_stats[mode][e]) for e in EDGES})
    risks={}
    for g,bins in risk_names.items():
        if sum(risk_expected[g].values())!=expected:
            raise ValueError("B2 risk stratum denominator drift")
        risks[g]={b:paired_summary(risk_rows[g][b],risk_expected[g][b]) for b in bins}
    support={"EP-B4":risk_support(risks["margin"]["below_005"]),
             "EP-B5":risk_support(risks["displacement"]["above_16cs"])}
    if result["B2"]["geometry"]["fixed_untrackable"]:
        support={k:dict(supported=False,reason="B2 fixed cohort incomplete; defer guard recommendation") for k in support}
    if result["B0"]["geometry"]["fixed_untrackable"] or any(result["B0"]["fixed"][e]["worsened"] or result["B0"]["fixed"][e]["improved"] for e in EDGES):
        raise ValueError("Frozen B0 comparison is not identity")
    return dict(schema_version=1,split=split,validation_songs=len(seen),
                reference_total=nrefs,fixed_baseline_pairs=expected,
                fixed_assignment_sha256=vp.digest(frozen),
                fixed_baseline_full={e:stats(base_errors[e]) for e in EDGES},
                prediction_totals=dict(actual_preds),variants=result,
                end_only_risk_strata=risks,guard_risk_support=support,
                paired_evidence_complete=all(result[m]["geometry"]["fixed_untrackable"]==0 for m in MODES),
                annotation_proxy_only=True,acoustic_omission_claimed=False,
                new_inference=False,test_scored=False,production_changed=False)


def verify_aggregate_parity(report,historical,sensitivity,new):
    """Match historical B0/B3 and independently recompute all #68 geometry."""
    if (report["validation_songs"]!=12 or report["reference_total"]!=363
            or report["fixed_baseline_pairs"]!=349
            or any(report["prediction_totals"][m]!=507 for m in MODES)
            or historical["split"]!="validation" or historical["test_scored"]
            or sensitivity["split"]!="validation" or sensitivity["test_scored"]
            or new["split"]!="validation" or new["test_scored"] or not new["B0_B3_parity"]):
        raise ValueError("Historical validation scope/parity changed")
    base=report["variants"]["B0"]
    for k,v in EXPECTED_B5.items():
        if base["assignment"][k]!=v:
            raise ValueError("Historical B5 baseline denominator drift")
    if any(base["assignment"][k]!=sensitivity["assignment"][k] for k in base["assignment"]):
        raise ValueError("Historical B5 assignment parity drift")
    for mode,row in report["variants"].items():
        previous=new["variants"][mode]
        if (full_b5_summary(row["rematched"])!=previous["full_b5_errors"]
                or any(row["assignment"][k]!=previous["boundaries"]["assignment"][k] for k in row["assignment"])):
            raise ValueError("Independent rematched B5 parity differs from #68")
        for k,event in row["endpoint_events"].items():
            old=previous["boundaries"]["endpoint_events"][k]
            if any(event[j]!=v for j,v in old.items()):
                raise ValueError("Independent endpoint tolerance event parity differs from #68")
        if mode in ("B0","B3"):
            old=historical["variants"]["baseline" if mode=="B0" else "endpoint"]
            if full_b5_summary(row["rematched"])!=old["full_b5_errors"]:
                raise ValueError("Historical rematched B0/B3 quantile parity drift")
            for k,event in row["endpoint_events"].items():
                if any(event[j]!=v for j,v in old["boundaries"]["endpoint_events"][k].items()):
                    raise ValueError("Historical B0/B3 endpoint event parity drift")
    return True


def folder(attempt):
    if attempt!=1:
        raise ValueError("Offline fixed-tail stage has no registered retry")
    return inside(PROJECT,OUT/"attempt-01")


def relative(path):
    return Path(path).resolve().relative_to(PROJECT.resolve()).as_posix()


def source_manifest(commit):
    if not isinstance(commit,str) or len(commit)!=40 or any(c not in "0123456789abcdef" for c in commit):
        raise ValueError("Expected exact base Git SHA")
    files=[Path(__file__),Path(__file__).with_name("v43_protocol.py"),
           Path(__file__).with_name("v4_boundary_sensitivity.py"),Path(__file__).with_name("v4_coverage.py")]
    return dict(schema_version=1,stage=STAGE,commit=commit,
                files={relative(p):sha256(inside(PROJECT,p)) for p in files},
                fixed_policy=dict(iou_bins=["<=.25",">.25 and <=.5",">.5 and <=.75",">.75"],
                    duration_bins_ms=[200,500,1000],gap_bins_ms=[0,200,500],
                    tail_strictly_above_ms=list(TAILS),sparse_lt=SPARSE,
                    margin_threshold="0.05",displacement_cap_cs=16,
                    support="complete non-sparse risk bin, worsened >500ms tail, positive net absolute harm"))


def endpoint_receipt(protocol_sha):
    path=inside(PROJECT,vp.DEFAULT)
    stage=vp.attempt_dir(path,"68-endpoint")
    completed=[]
    for n in (1,2):
        resultfile=stage/f"{n:02}-result.json"
        if not resultfile.exists():
            continue
        result,result_hash=vp.load_canonical(resultfile)
        if result.get("status")!="complete":
            continue
        start,start_hash=vp.load_canonical(stage/f"{n:02}-start.json")
        if (start.get("protocol_sha256")!=protocol_sha or result.get("protocol_sha256")!=protocol_sha
                or start.get("attempt")!=n or result.get("attempt")!=n
                or result.get("started_sha256")!=start_hash
                or start.get("planned_rows")!=vp.STAGES["68-endpoint"]["rows"]):
            raise ValueError("Endpoint ledger completion lineage differs")
        dest=inside(PROJECT,ENDPOINT_OUT/f"attempt-{n:02}")
        agg=sha256(dest/"aggregate.json")
        private=sha256(dest/"private.json")
        src=sha256(dest/"source-receipt.json");inp=sha256(dest/"input-receipt.json")
        if agg!=result.get("artifact_sha256") or src!=start.get("source_receipt_sha256") or inp!=start.get("input_receipt_sha256"):
            raise ValueError("Completed endpoint receipt mismatch")
        completed.append(dict(attempt=n,aggregate_sha256=agg,private_sha256=private,
                              source_receipt_sha256=src,input_receipt_sha256=inp,
                              started_sha256=start_hash,result_sha256=result_hash))
    if len(completed)!=1:
        raise ValueError("Require exactly one completed #68 endpoint attempt")
    return completed[0]


def input_manifest(protocol_sha):
    vp.verify_registration(vp.DEFAULT,protocol_sha)
    endpoint=endpoint_receipt(protocol_sha)
    historical={p.as_posix():sha256(inside(PROJECT,p)) for p in (HIST,SENS)}
    if any(historical[p]!=vp.PINS[p] for p in historical):
        raise ValueError("Historical aggregate receipt differs")
    return dict(schema_version=1,stage=STAGE,split="validation",protocol_sha256=protocol_sha,
                endpoint=endpoint,historical_aggregate_receipts=historical,
                timing_projection_only=True,raw_opened=False,test_scored=False)


def prepare(attempt,protocol_sha,commit):
    dest=folder(attempt)
    if dest.exists():
        raise FileExistsError("Choose fresh fixed-tail output")
    source=source_manifest(commit)
    inputs=input_manifest(protocol_sha)
    if source!=source_manifest(commit):
        raise ValueError("Stage source changed during preparation")
    dest.mkdir(parents=True,exist_ok=False)
    vp.write_json(dest/"source-receipt.json",source)
    vp.write_json(dest/"input-receipt.json",inputs)
    return dict(stage=STAGE,source_receipt_sha256=vp.digest(source),input_receipt_sha256=vp.digest(inputs),
                endpoint_attempt=inputs["endpoint"]["attempt"],private_geometry_parsed=False)


def ledger_open(attempt,protocol_sha,source_sha,input_sha):
    path=inside(PROJECT,vp.DEFAULT)
    stage=vp.attempt_dir(path,STAGE)
    item,_=vp.load_canonical(stage/f"{attempt:02}-start.json")
    if ((stage/f"{attempt:02}-result.json").exists()
            or item.get("stage")!=STAGE or item.get("attempt")!=attempt
            or item.get("protocol_sha256")!=protocol_sha
            or item.get("source_receipt_sha256")!=source_sha or item.get("input_receipt_sha256")!=input_sha
            or item.get("planned_rows")!=vp.STAGES[STAGE]["rows"]):
        raise ValueError("No matching open prospective fixed-tail stage")


def render_report(result):
    def value(x):
        return "N/A" if x is None else f"{x:.2f}" if isinstance(x,float) else str(x)
    lines=["# Issue #69 — Fixed-pair endpoint tails and rematching sensitivity","",
        f"Original B5 fixed cohort: {result['fixed_baseline_pairs']}/{result['reference_total']} assignments, "
        "14 unmatched references, two zero-overlap references. All historical B0/B3 rematched quantiles "
        "and event tolerance summaries and all #68 rematched outputs reconciled independently. "
        "A fixed pair is preserved through its baseline prediction identity; no text matching.",
        "", "## Fixed and rematched error distributions (milliseconds)","",
        "| Variant / endpoint | Fixed measured / expected | Fixed signed mean / median / p90 / p95 | Fixed abs mean / median / p90 / p95 | Rematched abs mean / median / p90 / p95 | Worsened fixed |",
        "|---|---:|---:|---:|---:|---:|"]
    def four(x):
        return " / ".join(value(x[k]) for k in ("mean","median","p90","p95"))
    for mode,row in result["variants"].items():
        for edge in EDGES:
            p=row["fixed"][edge];r=row["rematched"][edge]
            lines.append(f"| {mode} {edge} | {p['measured_pairs']}/{p['expected_pairs']} | "
                         f"{four(p['variant']['signed_ms'])} | {four(p['variant']['absolute_ms'])} | "
                         f"{four(r['absolute_ms'])} | {p['worsened']} |")
    lines.extend(["","Signed error = prediction minus annotation. Positive absolute delta means worse. "
        "Fixed baseline distributions are also computed on each measured subset; no untrackable pair "
        "is imputed. P90/P95 use historical nearest rank. Rematched rows may compare different pairs.",
        "", "| Variant / endpoint | Fixed abs >500 / >1000 / >2000 ms | Rematched abs >500 / >1000 / >2000 ms | Improved / same / worsened | Net absolute delta ms | Matched annotation crossings | Foreign annotation crossings |",
        "|---|---:|---:|---:|---:|---:|---:|"])
    for mode,row in result["variants"].items():
        for edge in EDGES:
            p=row["fixed"][edge];r=row["rematched"][edge]
            tails=lambda t:" / ".join(str(t[str(k)]) for k in TAILS)
            lines.append(f"| {mode} {edge} | {tails(p['variant']['absolute_gt_ms'])} | "
                         f"{tails(r['absolute_gt_ms'])} | {p['improved']} / {p['unchanged']} / {p['worsened']} | "
                         f"{value(p['net_absolute_delta_ms'])} | {p['crossings']['crossed_matched_annotation']} | "
                         f"{p['crossings']['crossed_foreign']} |")
    lines.extend(["", "## Independent event tolerance and assignment churn","",
        "| Variant | Start ±50 ms TP/FP/FN; P/R/F1 | Start ±100 ms TP/FP/FN; P/R/F1 | End ±50 ms TP/FP/FN; P/R/F1 | End ±100 ms TP/FP/FN; P/R/F1 | B5 assigned | Same pair / switched / lost / gained / untrackable rematched |",
        "|---|---:|---:|---:|---:|---:|---:|"])
    for mode,row in result["variants"].items():
        events=row["endpoint_events"];c=row["rematch_churn"]
        def fmt(k):
            e=events[k]
            ratios="/".join("N/A" if e[n] is None else f"{e[n]:.4f}" for n in ("precision","recall","f1"))
            return f"{e['tp']}/{e['fp']}/{e['fn']}; {ratios}"
        lines.append(f"| {mode} | {fmt('start_cs_50ms')} | {fmt('start_cs_100ms')} | "
                     f"{fmt('end_cs_50ms')} | {fmt('end_cs_100ms')} | {row['assignment']['matched']} | "
                     f"{c['same_pair']} / {c['switched_pair']} / {c['lost']} / {c['gained']} / {c['rematched_untrackable_prediction']} |")
    lines.extend(["","Tolerance matches are independent maximum-cardinality, minimum absolute "
        "endpoint-distance assignments within each song; threshold equality included. Full precision, "
        "recall, exact ratios, FP/FN, and signed/absolute event errors are in aggregate JSON.",
        "", "## Prespecified baseline strata — measured B1/B2/B3","",
        "| Variant / endpoint | Stratum | Bin | Measured / expected | Sparse | Abs median / p90 / p95 ms | Worsened | Net absolute delta ms |",
        "|---|---|---|---:|---|---:|---:|---:|"])
    for mode in ("B1","B2","B3"):
        row=result["variants"][mode]
        for edge in EDGES:
            for dim,bins in row["baseline_strata"].items():
                for bin_name,entry in bins.items():
                    p=entry[edge];a=p["variant"]["absolute_ms"]
                    lines.append(f"| {mode} {edge} | {dim} | {bin_name} | {p['measured_pairs']}/{p['expected_pairs']} | "
                                 f"{'yes' if p['sparse_bin'] else 'no'} | "
                                 f"{value(a['median'])} / {value(a['p90'])} / {value(a['p95'])} | "
                                 f"{p['worsened']} | {value(p['net_absolute_delta_ms'])} |")
    lines.extend(["","## End-only observed guard-risk strata (B2)","",
        "| Risk | Bin | Measured / expected | Improved / worsened | Worsened >500 ms | Net absolute delta ms |",
        "|---|---|---:|---:|---:|---:|"])
    for risk,bins in result["end_only_risk_strata"].items():
        for name,p in bins.items():
            lines.append(f"| {risk} | {name} | {p['measured_pairs']}/{p['expected_pairs']} | "
                         f"{p['improved']} / {p['worsened']} | {p['tail_transitions']['500']['worsened_while_above']} | "
                         f"{value(p['net_absolute_delta_ms'])} |")
    lines.extend(["","Descriptive prospective risk-support checks (not guard counterfactuals):"])
    for guard,decision in result["guard_risk_support"].items():
        lines.append(f"- {guard}: {'supported' if decision['supported'] else 'defer'} — {decision['reason']}.")
    lines.extend(["","Input-stage accepted movements and margins are separated from final recognition-window "
        "displacements. Guard rejection could affect downstream recognition and is not simulated here. "
        "Only the independently authorized subsequent branch may test a supported guard.",
        "", "All evidence concerns ASS annotation agreement; it does not establish acoustic onset/offset "
        "truth or omitted vocals. #44 stays deferred. No new model, feature access, inference, frozen test, "
        "release or production change. Private timing IDs remain within the workspace.",
        "", "See [fixed-tail protocol](V43_FIXED_TAILS.md) and [ADR 0038](adr/0038-v43-fixed-pair-tails.md).",""])
    return "\n".join(lines)


def run(attempt,protocol_sha):
    dest=folder(attempt)
    src,source_sha=vp.load_canonical(dest/"source-receipt.json")
    inputs,input_sha=vp.load_canonical(dest/"input-receipt.json")
    ledger_open(attempt,protocol_sha,source_sha,input_sha)
    if src!=source_manifest(src["commit"]) or inputs!=input_manifest(protocol_sha):
        raise ValueError("Prospective stage receipt changed")
    if any((dest/name).exists() for name in ("aggregate.json","REPORT.md","private-fixed-pairs.json")):
        raise FileExistsError("Use fresh fixed-tail output")
    ep=inputs["endpoint"]
    endpoint_dir=inside(PROJECT,ENDPOINT_OUT/f"attempt-{ep['attempt']:02}")
    private,private_sha=vp.load_canonical(endpoint_dir/"private.json")
    aggregate,aggregate_sha=vp.load_canonical(endpoint_dir/"aggregate.json")
    if (private_sha!=ep["private_sha256"] or aggregate_sha!=ep["aggregate_sha256"]
            or private.get("schema_version")!=1 or private.get("split")!="validation"
            or private.get("protocol_sha256")!=protocol_sha or aggregate.get("protocol_sha256")!=protocol_sha
            or any(private.get(key)!=ep[key] or aggregate.get(key)!=ep[key] for key in
                   ("source_receipt_sha256","input_receipt_sha256"))):
        raise ValueError("Completed endpoint projection lineage differs")
    # Persist the baseline-only matched identities before comparing variants.
    frozen=freeze_baseline(private["songs"],split="validation")
    vp.write_json(dest/"private-fixed-pairs.json",frozen)
    result=analyze(private["songs"],split="validation",frozen=frozen)
    # Earlier aggregate files use their own JSON serialization, not #62 canonical JSON.
    import json
    hist=json.loads(inside(PROJECT,HIST).read_text(encoding="utf8"))
    sens=json.loads(inside(PROJECT,SENS).read_text(encoding="utf8"))
    verify_aggregate_parity(result,hist,sens,aggregate)
    if src!=source_manifest(src["commit"]) or inputs!=input_manifest(protocol_sha):
        raise ValueError("Stage receipts changed after analysis")
    result.update(protocol_sha256=protocol_sha,source_receipt_sha256=source_sha,
                  input_receipt_sha256=input_sha,endpoint_attempt=ep["attempt"],
                  historical_B0_B3_rematched_parity=True,independent_B0_B3_event_parity=True,
                  independent_all_variant_rematched_parity=True)
    vp.write_json(dest/"aggregate.json",result)
    (dest/"REPORT.md").write_text(render_report(result),encoding="utf8")
    return dict(stage=STAGE,fixed_pairs=result["fixed_baseline_pairs"],
                paired_evidence_complete=result["paired_evidence_complete"],
                guard_risk_support=result["guard_risk_support"],
                aggregate_sha256=sha256(dest/"aggregate.json"),test_scored=False)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=("prepare","run"))
    parser.add_argument("--attempt",required=True,type=int,choices=(1,))
    parser.add_argument("--protocol-sha256",required=True)
    parser.add_argument("--commit")
    a=parser.parse_args(argv)
    if a.command=="prepare":
        if not a.commit:
            raise ValueError("Prepare requires actual source commit")
        result=prepare(a.attempt,a.protocol_sha256,a.commit)
    else:
        if a.commit:
            raise ValueError("Run uses frozen source receipt")
        result=run(a.attempt,a.protocol_sha256)
    import json
    print(json.dumps(result,sort_keys=True))


if __name__=="__main__":
    main()
