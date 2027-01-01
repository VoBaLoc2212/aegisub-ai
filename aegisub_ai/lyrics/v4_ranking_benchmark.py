"""Fixed E2/F0 surviving candidate ranking and abstention (#41).

Original validation only. No candidate generation or filter changes, no
reference-derived rank features, no fitted rank weights, no test or serving.
"""
import argparse
from collections import Counter
from copy import deepcopy
import math
from pathlib import Path
import platform
import random
import subprocess
import time

import numpy as np
import torch

from ..backend.manager import ComputeLock
from ..checkpoints import save_json, sha256
from ..workspace_guard import PROJECT, inside
from ..v2.units import latin
from . import v4_decode as dec
from . import v4_diagnostics_replay as p0
from . import v4_eval as ev
from . import v4_filter_benchmark as fb
from . import v4_nbest_benchmark as nb
from .v4_nbest import SEARCH_POLICIES
from .v4_coverage import PhraseWindow, classify_coverage
from .v4_oracle import aggregate_reports, score_trace

OUT=p0.BASE/"phase1-ranking"
PRIOR={
    "control":{
        "protocol.json":"c1746f1f4e9e52ea17d97549a3bba0b13d79b96ed749c24adf91d49988656b0c",
        "private.json":"762374a5469fd3999814bdf78db882259bfc8d88144441028ba424b1d817374f",
        "aggregate.json":"2d0f7c90ce0ec63af478e9141eaf001474ad0564e5a0b733d8488843871e5288"},
    "expanded":{
        "protocol.json":"67e7a6da20252d0333d01d00be4bf284a6abb014c79590e88fa52bd368a2a4f3",
        "private.json":"89eb31643b536779c6f965b5d1b4e2dedaec3e271370859c1516aba3fa82054e",
        "aggregate.json":"76506c3fa53a767d9088c9cd60fb2b9923de5c9326521ab8ab11040865c4c33a"},
}
VARIANTS=("R0","R1","R2")
MIN_GAIN=.02
MIN_MARGIN=.005
SCORE_WEIGHTS={"min_delta":.60,"delta":.40,"edit":-.03,"uncertainty":-.02}


def output_path(arm):
    if arm not in PRIOR:
        raise ValueError("Unknown validation arm")
    dest=inside(PROJECT,OUT/arm)
    if dest.exists():
        raise FileExistsError("Ranking benchmark requires new private destination")
    return dest


def source_hashes():
    return {**fb.source_hashes(),Path(__file__).name:sha256(Path(__file__))}


def load_prior(arm):
    root=inside(PROJECT,fb.OUT/arm)
    for name,expected in PRIOR[arm].items():
        p0._require_hash(root/name,expected)
    agg=fb.read_json(root/"aggregate.json")
    protocol=fb.read_json(root/"protocol.json")
    if (agg["arm"]!=arm or agg["split"]!="validation"
            or agg["test_scored"] or agg["production_changed"]
            or not agg["E2_candidate_and_F0_parity"] or protocol!=agg["protocol"]
            or protocol["arm"]!=arm or protocol["search"]!="E2 fixed"
            or protocol["policies"]["F0"]!=fb.policy_dict(fb.POLICIES["F0"])
            or protocol["threshold"]!=fb.THRESHOLD):
        raise ValueError("Filter benchmark lineage/configuration changed")
    expected=protocol["source_hashes"]
    now=fb.source_hashes()
    if set(expected)!=set(now):
        raise ValueError("Filter source receipt schema changed")
    converted=[]
    for name,receipt in expected.items():
        if receipt==now[name]:
            continue
        data=Path(__file__).with_name(name).read_bytes().replace(b"\r\n",b"\n")
        if receipt not in (fb.digest_bytes(data),fb.digest_bytes(data.replace(b"\n",b"\r\n"))):
            raise ValueError("Filter source receipt mismatch")
        converted.append(name)
    f0=fb.read_json(root/"private.json")["F0"]
    if set(f0)!=set(protocol["modes"]) or any(len(s)!=12 for s in f0.values()):
        raise ValueError("Expected three fixed twelve-song F0 traces")
    return agg,f0,converted


def complete_features(e):
    """Fail closed for missing/nonfinite/contradictory mathematical evidence."""
    try:
        values=[e[k] for k in ("delta","min_delta","prob","edit")]
    except (KeyError,TypeError):
        return False
    if any(isinstance(v,(bool,np.bool_)) or not isinstance(v,(int,float,np.integer,np.floating))
            for v in values):
        return False
    delta,minimum,prob,edit=values
    return (all(math.isfinite(x) for x in values) and minimum<=delta
            and 0<=prob<=1 and edit>=0)


def score(e):
    """Fixed inference-only improvement proxy; explicit keep-original utility 0."""
    if not complete_features(e):
        return None
    return float(.60*e["min_delta"]+.40*e["delta"]-.03*e["edit"]-.02*(1.-e["prob"]))


def gate_reason(e,cfg,variant):
    if not complete_features(e):
        return "missing_or_invalid_evidence"
    if variant!="R2" and e["delta"]<cfg["delta"]:
        return "delta_threshold"
    if e["min_delta"]<cfg["min_delta"]:
        return "min_delta_threshold"
    if e["prob"]<cfg["prob"]:
        return "prob_threshold"
    if e["edit"]>cfg["edit"]:
        return "edit_threshold"
    return None


def phrase_gate(line,cfg):
    return ("recovered" if line.get("recovered") else "flag_only"
            if cfg["flag_only"] and not line["review"] else None)


def _timing_evidence_reason(e, mode):
    """First verifiable malformed proposal; audit only, no rewrite policy."""
    units=e.get("units")
    if not (isinstance(units,list) and units and
            all(isinstance(u,str) and u and all(ch in dec.ALPHABET for ch in u) for u in units)):
        return "invalid_candidate_units"
    if mode!="aligned":
        return None
    if "spans" not in e:
        return "absent_ctc_spans"
    if type(e.get("clip")) is not int or e["clip"]<0:
        return "invalid_ctc_clip"
    spans=e["spans"]
    if spans is None:
        return None # new_line reports aligned_missing_spans
    if not isinstance(spans,(list,tuple)) or len(spans)!=sum(map(len,units)):
        return "invalid_ctc_span_count"
    if not all(isinstance(z,(list,tuple)) and len(z)==2
               and all(type(t) is int for t in z) and 0<=z[0]<z[1] for z in spans):
        return "invalid_ctc_span"
    if not all(x[1]<=y[0] for x,y in zip(spans,spans[1:])):
        return "overlapping_ctc_spans"
    return None


def _rewrite_invariant_reason(line, got, text, index):
    if got is None:return "unknown_rewrite_failure"
    if line.get("recovered"):return "recovered_protected"
    if not line["start"]<=got["start"]<got["end"]<=line["end"]:
        return "final_phrase_extent"
    if not got["words"]:return "final_empty_units"
    if "".join(latin(w["text"]) for w in got["words"])!=text:
        return "final_text_invariant"
    last=got["start"]
    for w in got["words"]:
        if w["start"]<last:return "final_overlap"
        if not last<=w["start"]<w["end"]<=got["end"]:
            return "final_unit_extent"
        if w["segment"]!=index:return "final_segment_invariant"
        last=w["end"]
    return "unknown_rewrite_failure"


def candidate_audit(line,pp,cfg,lex,index,variant, *, diagnose=False):
    """Determine timing-feasible and confidence-eligible subsets independently.

    Legal is a local same-mode rewrite check before gating. Invalid/missing
    ranking evidence is conservative ineligibility, never a favorable score.
    """
    result=[]
    block=phrase_gate(line,cfg)
    for i,e in enumerate(pp):
        utility=score(e)
        units=e.get("units")
        timing_present=(isinstance(units,list) and bool(units)
                        and all(isinstance(u,str) and bool(u)
                                and all(ch in dec.ALPHABET for ch in u) for u in units))
        if cfg["mode"]=="aligned":
            timing_present=timing_present and "spans" in e and type(e.get("clip")) is int and e["clip"]>=0
            spans=e.get("spans")
            if timing_present and spans is not None:
                timing_present=(isinstance(spans,(list,tuple)) and len(spans)==sum(map(len,units))
                    and all(isinstance(z,(list,tuple)) and len(z)==2
                            and all(type(t) is int for t in z) and 0<=z[0]<z[1] for z in spans)
                    and all(x[1]<=y[0] for x,y in zip(spans,spans[1:])))
        detail=dict(first_rejection=None,secondary_flags=[]) if diagnose else None
        if utility is None:
            legal=False; timing_failure="missing_or_invalid_evidence"
            if detail is not None:detail["first_rejection"]="missing_or_invalid_evidence"
        elif not timing_present:
            legal=False; timing_failure="missing_timing_evidence"
            if detail is not None:detail["first_rejection"]=_timing_evidence_reason(e,cfg["mode"]) or "unknown_missing_timing"
        else:
            failure={}
            got=dec.new_line(line,e,cfg["mode"],lex,index,failure=failure,diagnostic=detail)
            legal=fb.valid_rewrite(line,got,"".join(e["units"]),index)
            timing_failure=None if legal else failure.get("reason","invalid_rewrite")
            if detail is not None and not legal and detail["first_rejection"] is None:
                detail["first_rejection"]=_rewrite_invariant_reason(line,got,"".join(e["units"]),index)
        gate=block or gate_reason(e,cfg,variant)
        reason=gate or timing_failure
        result.append(dict(original_index=i,utility=utility,legal=legal,
                           timing_failure=timing_failure,
                           eligibility_reason=reason,eligible=reason is None))
        if detail is not None:
            # Keep gates separately observable: they are not timing failures.
            flags=[]
            if utility is None:flags.append("missing_or_invalid_evidence")
            else:
                if variant!="R2" and e["delta"]<cfg["delta"]:flags.append("delta_threshold")
                if e["min_delta"]<cfg["min_delta"]:flags.append("min_delta_threshold")
                if e["prob"]<cfg["prob"]:flags.append("prob_threshold")
                if e["edit"]>cfg["edit"]:flags.append("edit_threshold")
            detail.update(phrase_gate=block,confidence_gate=gate_reason(e,cfg,variant),
                          confidence_flags=flags)
            result[-1]["diagnostic"]=detail
    return result


def choose(audit,block=None):
    """A deterministic top utility plus explicit keep/abstention gate.

    Missing evidence on any survivor causes conservative phrase-level fallback.
    Exact ties are never broken into a rewrite by list order or candidate ID.
    """
    if block:
        return None,block
    if any(v["utility"] is None or v.get("timing_failure")=="missing_timing_evidence" for v in audit):
        return None,"missing_evidence"
    eligible=[v for v in audit if v["eligible"]]
    if not eligible:
        return None,"no_eligible"
    eligible.sort(key=lambda v:(-v["utility"],v["original_index"]))
    best=eligible[0]
    if best["utility"]<MIN_GAIN:
        return None,"abstain_min_gain"
    second=max(0.,eligible[1]["utility"] if len(eligible)>1 else 0.)
    if best["utility"]==second:
        return None,"abstain_tie"
    if best["utility"]-second<MIN_MARGIN:
        return None,"abstain_margin"
    return best["original_index"],None


def effect_config(cfg,variant):
    """R2 replaces only the historical mean-delta floor; preserve every other gate."""
    if variant=="R2":
        if cfg["min_delta"]<=0:
            raise ValueError("R2 requires a positive unchanged min-view floor")
        return {**cfg,"delta":0.}
    return dict(cfg)


def make_policy_trace(filtered,pp,base,result,flags,cfg,variant,audits):
    trace=deepcopy(filtered)
    rows=trace._design_rows(pp)
    for i,(row,(selected,reason),audit,line) in enumerate(
            zip(rows,flags,audits,result["lines"],strict=True)):
        candidates=row["candidates"]
        # Generation ranks and IDs stay frozen. Design ranks record the
        # inference-only utility order, annotated even for failed gates.
        ranked=sorted(audit,key=lambda v:(not v["eligible"],
                     v["utility"] is None,-(v["utility"] or 0.),v["original_index"]))
        ranks={v["original_index"]:rank+1 for rank,v in enumerate(ranked)}
        for j,(c,a) in enumerate(zip(candidates,audit,strict=True)):
            c.update(rank=ranks[j],utility=a["utility"],legal=a["legal"],eligible=a["eligible"])
            if selected==j:
                dec._trace_outcome(c,"applied")
                row["applied_candidate_id"]=c["candidate_id"]
            elif phrase_gate(dec.pre_calibration(base["lines"][i]),cfg):
                dec._trace_outcome(c,"not_evaluated",reason)
            elif not a["eligible"]:
                dec._trace_outcome(c,"rejected",a["eligibility_reason"])
            else:
                dec._trace_outcome(c,"not_evaluated","outranked" if selected is not None else reason)
        row.update(fallback_reason=reason if selected is None else None,
                   final_text=line["text"],final_start=line["start"],final_end=line["end"],
                   final_review=bool(line["review"]),final_review_reasons=sorted(dec.reasons(line)))
    trace._runs.append(dict(run_index=0,
        config={**effect_config(cfg,variant),"ranking_variant":variant,
                "minimum_gain":MIN_GAIN,"minimum_margin":MIN_MARGIN},
        phrases=rows))
    return trace.to_dict()


def rerank_design(base,a,b,pp,filtered,cfg,lex,variant):
    if variant not in ("R1","R2"):
        raise ValueError("Explicit rerank variant required")
    audits=[];flags=[];chosen=[]
    for i,(line,proposals) in enumerate(zip(base["lines"],pp,strict=True)):
        line=dec.pre_calibration(line)
        audit=candidate_audit(line,proposals,cfg,lex,i,variant)
        selected,reason=choose(audit,phrase_gate(line,cfg))
        audits.append(audit);flags.append((selected,reason))
        chosen.append([] if selected is None else [proposals[selected]])
    # Actual existing downstream implementation performs all rewrite/timing
    # and feature generation. Chosen-only dispatch is an explicit abstention;
    # the custom diagnostic trace still retains ALL unmodified F0 candidates.
    result,matrix=dec.design(base,a,b,chosen,effect_config(cfg,variant),lex)
    if result["v4"]["corrected_lines"]!=sum(s is not None for s,_ in flags):
        raise ValueError("Chosen legal proposal not applied by original design")
    for i,((s,_),line) in enumerate(zip(flags,result["lines"],strict=True)):
        expected=("".join(latin(w["text"]) for w in base["lines"][i]["words"]) if s is None
                  else "".join(pp[i][s]["units"]))
        if "".join(latin(w["text"]) for w in line["words"])!=expected:
            raise ValueError("Actual design disagrees with selected text")
    trace=make_policy_trace(filtered,pp,base,result,flags,cfg,variant,audits)
    dec.verify_result(result,base)
    return result,matrix,trace,audits


def subset_stats(trace,audits,scored):
    """Offline-only availability/ordering decomposition for a fixed matcher.

    Legal ignores confidence/review gates but still requires same-mode timing.
    Eligible retains the current variant's explicit pre-utility gate.
    Incumbent remains available at every nested oracle stage.
    """
    total=Counter();matched=Counter();blocked=Counter();timing_fail=Counter()
    lost_exact_before_eligible=Counter();fallback=Counter()
    srows={r["phrase_id"]:r for r in scored["private"]["phrases"]}
    for phrase,decision,audit in zip(trace["phrases"],trace["design_runs"][0]["phrases"],audits,strict=True):
        survivors=sorted((c for c in phrase["candidates"] if c["outcome"]=="survived"),
                         key=lambda c:c["rank"])
        if len(survivors)!=len(audit):
            raise ValueError("Subset audit differs from surviving IDs")
        mapping={c["candidate_id"]:v for c,v in zip(survivors,audit,strict=True)}
        legal={cid for cid,v in mapping.items() if v["legal"]}
        eligible={cid for cid,v in mapping.items() if v["eligible"]}
        if not eligible<=legal:
            raise ValueError("Confidence-eligible hypothesis violates timing")
        if decision["applied_candidate_id"] is not None and decision["applied_candidate_id"] not in eligible:
            raise ValueError("Actual selection outside audited eligible subset")
        total.update(phrases=1,survivors=len(mapping),legal=len(legal),eligible=len(eligible),
                     legal_phrases=int(bool(legal)),eligible_phrases=int(bool(eligible)),
                     multiple_eligible_phrases=int(len(eligible)>1),
                     applied=int(decision["applied_candidate_id"] is not None))
        blocked.update(v["eligibility_reason"] for v in mapping.values() if not v["eligible"])
        timing_fail.update(v["timing_failure"] for v in mapping.values() if not v["legal"])
        if decision["applied_candidate_id"] is None:
            fallback[decision["fallback_reason"]]+=1
        r=srows.get(phrase["phrase_id"])
        if r is None:
            continue
        edits={c["candidate_id"]:c["edits"] for c in r["candidates"]}
        incumbent=r["incumbent_edits"]
        surv=min([incumbent,*[edits[cid] for cid in mapping]])
        lmin=min([incumbent,*[edits[cid] for cid in legal]])
        emin=min([incumbent,*[edits[cid] for cid in eligible]])
        applied=r["applied_edits"]
        if not surv==r["surviving_min_edits"] or not surv<=lmin<=emin<=applied:
            raise ValueError("Invalid nested oracle accounting")
        wrong=incumbent>0
        elig_exact=wrong and any(edits[cid]==0 for cid in eligible)
        legal_exact=wrong and any(edits[cid]==0 for cid in legal)
        if legal_exact and not elig_exact:
            for cid in legal:
                if edits[cid]==0:
                    lost_exact_before_eligible[mapping[cid]["eligibility_reason"]]+=1
        matched.update(phrases=1,reference_chars=r["reference_chars"],incumbent_edits=incumbent,
                       erroneous_incumbents=int(wrong),surviving_min_edits=surv,
                       legal_min_edits=lmin,eligible_min_edits=emin,applied_edits=applied,
                       timing_loss=lmin-surv,confidence_eligibility_loss=emin-lmin,
                       selection_gap=applied-emin,legal_exact=int(legal_exact),
                       eligible_exact=int(elig_exact),
                       better_eligible_than_incumbent=int(emin<incumbent),
                       better_eligible_than_applied=int(emin<applied),
                       abstention_with_better_eligible=int(emin<incumbent and not r["changed"]),
                       nonbest_applied=int(r["changed"] and emin<applied),
                       no_better_eligible=int(emin==incumbent),
                       changed_without_better_eligible=int(r["changed"] and emin==incumbent))
    return dict(live=dict(total),matched=dict(matched),
                eligibility_reasons=dict(blocked),timing_reasons=dict(timing_fail),
                exact_legal_but_blocked_reasons=dict(lost_exact_before_eligible),
                fallback_reasons=dict(fallback))


def merge_subsets(rows):
    return {k:fb.sum_maps([r[k] for r in rows]) for k in
            ("live","matched","eligibility_reasons","timing_reasons",
             "exact_legal_but_blocked_reasons","fallback_reasons")}


def baseline_design(base,a,b,pp,filtered,cfg,lex):
    trace=deepcopy(filtered)
    result,matrix=dec.design(base,a,b,pp,cfg,lex,trace=trace)
    audits=[candidate_audit(dec.pre_calibration(line),p,cfg,lex,i,"R0")
            for i,(line,p) in enumerate(zip(base["lines"],pp,strict=True))]
    return result,matrix,trace.to_dict(),audits


def benchmark(arm):
    started=time.monotonic()
    dest=output_path(arm)
    spec=p0.ARMS[arm]
    run,rows,snapshot,_,lock,historical,current=p0.verify_history(spec)
    _,phase0=nb.verify_phase0(arm,lock,current)
    prior_nbest,frozen,_=fb.load_prior(arm)
    prior_filt,f0,converted=load_prior(arm)
    selected=ev.CONFIGS[lock["selection"]["config_index"]]
    modes={"sparse_diagnostic":ev.CONFIGS[3],"aligned_diagnostic":ev.CONFIGS[6]}
    if (prior_filt["protocol"]["modes"]!={"selected_none":selected,**modes}
            or selected["mode"]!="none" or prior_nbest["selected_config"]!=selected
            or prior_filt["baseline_counts"]!=historical["baseline"]):
        raise ValueError("Historical mode or baseline changed")
    if not torch.cuda.is_available() or torch.cuda.mem_get_info()[0]<4*fb.GIB:
        raise RuntimeError("CUDA unavailable or below 4 GiB free")
    random.seed(fb.SEED);np.random.seed(fb.SEED)
    torch.manual_seed(fb.SEED);torch.cuda.manual_seed_all(fb.SEED)
    protocol=dict(schema_version=1,arm=arm,split="validation",seed=fb.SEED,
        commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=PROJECT,text=True).strip(),
        hardware=torch.cuda.get_device_name(),python=platform.python_version(),torch=str(torch.__version__),
        source_hashes=source_hashes(),prior_receipts=PRIOR[arm],newline_only_sources=converted,
        candidate_set="E2/F0 survivors only; no F1b or other filter alternative",
        modes=modes,variants={"R0":"existing first eligible","R1":"fixed utility within historical gates",
          "R2":"replace historical mean-delta floor with fixed utility gate; other gates identical"},
        weights=SCORE_WEIGHTS,incumbent_score=0.,minimum_gain=MIN_GAIN,minimum_margin=MIN_MARGIN,
        missing_or_tied="abstain",threshold=fb.THRESHOLD,
        calibration="diagnostic F0 other-validation-song LOSO fits frozen for all variants; no rank fitting")
    dest.mkdir(parents=True,exist_ok=False)
    save_json(protocol,dest/"protocol.json")
    net,_,lex=ev.load(run,"cuda")
    timing,bundle,_=ev.load_v3()
    baseline_lock=ev.baseline_lock()
    lookup={str(r["id"]).zfill(3):r for r in rows}
    if set(lookup)!=set(frozen) or set(lookup)!=set(phase0) or any(set(s)!=set(lookup) for s in f0.values()):
        raise ValueError("Frozen validation cohort differs")
    scores={v:{m:{} for m in modes} for v in VARIANTS}
    subsets={v:{m:[] for m in modes} for v in VARIANTS}
    parts={v:{m:{} for m in modes} for v in VARIANTS}
    private={v:{m:{} for m in modes} for v in VARIANTS}
    baseline=Counter();seen=set()
    for sid,singing,raw,ref in ev.validation_stream(bundle,rows):
        if sid in seen or sid not in lookup:
            raise ValueError("Unexpected validation stream row")
        seen.add(sid);row=lookup[sid]
        if ref!=ev.make_reference(row,snapshot):
            raise ValueError("Validation reference identity changed")
        base=ev.v3_apply(singing,raw,timing,bundle,baseline_lock)
        baseline.update(ev.assessment(base,ref))
        fg=torch.from_numpy(np.load(ev.cache_path(row,ev.CACHE)))
        a,b,local=nb.extract(net,raw,fg,base)
        nb.freeze_evidence((a,b,local))
        old=frozen[sid]["trace"]
        original=dec.DecoderTrace()
        actual=[dec.proposals(dec.pre_calibration(line),a,b,lex,local=local[i],
                    trace=original,phrase_index=i,search_policy=SEARCH_POLICIES["E2"])
                for i,line in enumerate(base["lines"])]
        dec.design(base,a,b,actual,selected,lex,trace=original)
        if original.to_dict()!=old:
            raise ValueError("Actual frozen E2 trace differs")
        full=[fb.materialize(dec.pre_calibration(line),p,a,b,local[i],lex,i)
              for i,(line,p) in enumerate(zip(base["lines"],old["phrases"],strict=True))]
        pp,filtered=fb.replay_filter(old,full,fb.POLICIES["F0"])
        fb.check_baseline_filter(filtered.to_dict(),old)
        if pp!=actual:
            raise ValueError("F0 surviving proposal evidence differs")
        gold_windows,texts=p0.reference_windows(row,snapshot)
        predictions=[PhraseWindow(p["phrase_id"],p["start"],p["end"]) for p in old["phrases"]]
        matches=classify_coverage(gold_windows,predictions).matched_pairs()
        for mode,cfg in modes.items():
            # Evaluate both historical modes independently. No proposal or
            # reference content influences configuration choice.
            for variant in VARIANTS:
                if variant=="R0":
                    result,matrix,trace,audit=baseline_design(base,a,b,pp,filtered,cfg,lex)
                    if trace!=f0[mode][sid]["trace"]:
                        raise ValueError("R0 full historical F0 trace differs")
                else:
                    result,matrix,trace,audit=rerank_design(base,a,b,pp,filtered,cfg,lex,variant)
                if trace["phrases"]!=old["phrases"]:
                    raise ValueError("Frozen generation changed during ranking")
                scored=score_trace(trace,split="validation",matches=matches,references=texts)
                nb.verify_matches(scored["private"]["phrases"],f0[mode][sid]["score"]["private"]["phrases"])
                if variant=="R0" and scored!=f0[mode][sid]["score"]:
                    raise ValueError("R0 historical F0 oracle differs")
                scores[variant][mode][sid]=scored
                subsets[variant][mode].append(subset_stats(trace,audit,scored))
                parts[variant][mode][sid]=fb.part(result,matrix,ref)
                private[variant][mode][sid]=dict(trace=trace,score=scored,subset_audit=audit)
        del raw,fg,a,b,local,full
    if seen!=set(lookup) or dict(baseline)!=historical["baseline"]:
        raise ValueError("Incomplete or changed validation baseline")
    models={m:fb.fold_models(parts["R0"][m]) for m in modes}
    report={}
    for variant in VARIANTS:
        report[variant]={}
        for mode in modes:
            by_song=scores[variant][mode]
            oracle=aggregate_reports(by_song.values(),split="validation")
            counts=fb.calibrated_counts(parts[variant][mode],models[mode])
            gates,eligible=ev.eligibility(baseline,counts)
            o=oracle["aggregate"]["counts"]
            nb.require_counts(o,nb.FIXED)
            before=prior_filt["variants"]["F0"]["modes"][mode]
            for key in ("generated_min_edits","surviving_min_edits","generated_candidate_error_exact_hits",
                        "surviving_candidate_error_exact_hits","generated_candidates","surviving_candidates"):
                if o[key]!=before["oracle"]["aggregate"]["counts"][key]:
                    raise ValueError("Fixed candidate oracle changed")
            sub=merge_subsets(subsets[variant][mode])
            if (sub["matched"]["surviving_min_edits"]!=o["surviving_min_edits"]
                    or sub["matched"]["applied_edits"]!=o["applied_edits"]):
                raise ValueError("Subset and full oracle disagreement")
            if variant=="R0" and (counts!=before["counts"] or oracle["aggregate"]!=before["oracle"]["aggregate"]):
                raise ValueError("R0 whole-song F0 calibrated parity failed")
            report[variant][mode]=dict(oracle=oracle,subset=sub,counts=counts,metrics=ev.metrics(counts),
                                       stable_gates=gates,stable_eligible=eligible)
    for variant in ("R1","R2"):
        for mode in modes:
            previous=report["R0"][mode];out=report[variant][mode]
            old={sid:s["private"]["phrases"] for sid,s in scores["R0"][mode].items()}
            new={sid:s["private"]["phrases"] for sid,s in scores[variant][mode].items()}
            paired=fb.applied_paired(old,new)
            gates=fb.nonregression(previous["counts"],out["counts"])
            oldc,c=previous["oracle"]["aggregate"]["counts"],out["oracle"]["aggregate"]["counts"]
            harm_ok=(c["correct_incumbent_harmed_phrases"]<=oldc["correct_incumbent_harmed_phrases"]
                     and paired["new_damage_to_f0_exact"]==0 and paired["gross_lost"]==0)
            out.update(paired_applied=paired,R0_nonregression=gates,
                       correct_incumbent_harm_nonregression=harm_ok,
                       actual_matched_gain=paired["net_edits_saved"]>0,
                       development_followup_eligible=all(gates.values()) and harm_ok
                           and paired["net_edits_saved"]>0 and out["stable_eligible"])
    # R1 changes only ranking/abstention, not the eligible oracle subset.
    for mode in modes:
        left=report["R0"][mode]["subset"];right=report["R1"][mode]["subset"]
        for key in ("legal_min_edits","eligible_min_edits","legal_exact","eligible_exact",
                    "better_eligible_than_incumbent"):
            if left["matched"][key]!=right["matched"][key]:
                raise ValueError("R1 changed historical candidate eligibility")
    _,_,_,_,_,_,final=p0.verify_history(spec)
    nb.verify_phase0(arm,lock,final);fb.load_prior(arm);load_prior(arm)
    if current!=final or source_hashes()!=protocol["source_hashes"]:
        raise ValueError("Input or source identity changed during ranking")
    aggregate=dict(schema_version=1,arm=arm,split="validation",protocol=protocol,
        R0_candidate_and_calibrated_F0_parity=True,baseline_counts=dict(baseline),
        selected_none_prior=prior_filt["variants"]["F0"]["modes"]["selected_none"]["metrics"],
        variants=report,test_scored=False,production_changed=False,
        elapsed_seconds=time.monotonic()-started)
    save_json(aggregate,dest/"aggregate.json")
    save_json(private,dest/"private.json")
    print(dict(arm=arm,R0_candidate_and_calibrated_F0_parity=True,
               variants=list(VARIANTS),modes=list(modes),test_scored=False))
    return aggregate


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arm",required=True,choices=tuple(PRIOR))
    args=p.parse_args(argv)
    with ComputeLock():
        torch.set_num_threads(4)
        benchmark(args.arm)


if __name__=="__main__":
    main()
