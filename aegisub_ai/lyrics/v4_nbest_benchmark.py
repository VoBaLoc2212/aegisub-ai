"""Development-only fixed-validation N-best ablation (#39).

No test inference, tuning, release, training, or mutation of previous reports.
"""
import argparse
from collections import Counter
import csv
from copy import deepcopy
import json
from pathlib import Path
import platform
import random
import statistics
import subprocess
import time

import numpy as np
import torch

from ..backend.manager import ComputeLock
from ..checkpoints import save_json, sha256
from ..workspace_guard import PROJECT, inside
from . import v4_eval as ev
from . import v4_diagnostics_replay as p0
from .v4_coverage import PhraseWindow, classify_coverage
from .v4_decode import DecoderTrace, design, predict, pre_calibration, proposals
from .v4_nbest import SEARCH_POLICIES, TOKEN_TOP_K, INSERTION_PENALTY
from .v4_oracle import aggregate_reports, score_trace

OUT = p0.BASE / "phase1-nbest"
PHASE0 = {
    "control": (
        "d72b36d242d6a12e2ee5c5c076c0d9dda6fa11474f8dbf7c8bc86d165bc66f67",
        "f712f57e1c53b9bf63393cfb7cBCD8EC49311668959D68F43723E8BC4FEBF0F6".lower(),
        400, 3),
    "expanded": (
        "598c27b89b19259f307d0524b62f54465f36c96b0707b404dd81b7e320e8f1bc",
        "20d3c2abb2b0ae0b9801f526f5d3c0409b27f1862f7edcda9978c97b2d917683",
        397, 5),
}
RUNS = ("E0", "E1", "E2", "E3", "E4a", "E4b")
COMPARISONS = {"E1": "E0", "E2": "E0", "E3": "E2", "E4a": "E3", "E4b": "E4a"}
SEED = 931
WARMUP = 1
REPS = 3
GIB = 1024**3
GPU_LIMIT = 4*GIB
SLOWDOWN_LIMIT = 2.0
FIXED = dict(trace_phrases=507, matched_phrases=131, reference_chars=3773, incumbent_error_phrases=92,
             incumbent_edits=482)


def output_path(arm):
    if arm not in PHASE0:
        raise ValueError("Unknown validation arm")
    path = inside(PROJECT, OUT/arm)
    if path.exists():
        raise FileExistsError("N-best benchmark requires a new private destination")
    return path


def current_sources():
    return {name: sha256(Path(__file__).with_name(name)) for name in (
        "v4_nbest_benchmark.py", "v4_nbest.py", "v4_decode.py",
        "recognition_v2_char.py", "v4_diagnostics_replay.py", "v4_oracle.py",
        "v4_coverage.py", "v4_eval.py")}


def expected_e0(arm):
    _, _, survived, hits = PHASE0[arm]
    return dict(FIXED, generated_min_edits=377, surviving_min_edits=survived,
                generated_candidate_error_exact_hits=hits,
                surviving_candidate_error_exact_hits=hits, applied_edits=482)


def verify_phase0(arm, lock, current):
    source = inside(PROJECT, p0.OUT/arm)
    agg_hash, private_hash, _, _ = PHASE0[arm]
    p0._require_hash(source/"aggregate.json", agg_hash)
    p0._require_hash(source/"private.json", private_hash)
    agg = json.loads((source/"aggregate.json").read_text(encoding="utf8"))
    private = json.loads((source/"private.json").read_text(encoding="utf8"))
    spec = p0.ARMS[arm]
    idx = lock["selection"]["config_index"]
    if (agg["arm"] != arm or agg["split"] != "validation"
            or agg["test_scored"] or agg["production_changed"]
            or agg["historical_lock_sha256"] != spec["lock_hash"]
            or agg["model_sha256"] != spec["model_hash"]
            or agg["feature_receipt_sha256"] != spec["receipt_hash"]
            or agg["parent_sha256"] != p0.PARENT_HASH
            or agg["parity"]["matching"] != 104
            or agg["parity"]["selected_config_index"] != idx
            or agg["diagnostic_source_hashes"] != p0.diagnostic_hashes()
            or agg["configs"][idx]["config"] != ev.CONFIGS[idx]
            or set(agg["source_hashes"]) != set(current)
            or any(current[k] != v for k,v in agg["source_hashes"].items() if k != "decode")
            or len(private) != 12 or len({s["song_id"] for s in private}) != 12):
        raise ValueError("Phase 0 provenance changed")
    counts = agg["configs"][idx]["oracle"]["aggregate"]["counts"]
    require_counts(counts, expected_e0(arm))
    return agg, {s["song_id"]: s for s in private}


def require_counts(actual, expected):
    if any(actual.get(k) != v for k,v in expected.items()):
        raise ValueError("Fixed denominator or E0 oracle parity failure")


def identity(rows):
    return {(r["phrase_id"], r["reference_id"]): (r["reference_chars"], r["incumbent_edits"])
            for r in rows}


def verify_matches(current, historic):
    if len(identity(current)) != len(current) or len(identity(historic)) != len(historic):
        raise ValueError("Duplicate fixed match")
    if identity(current) != identity(historic):
        raise ValueError("Matched identities, character denominator or incumbent changed")


def verify_e0_trace(trace, historic, selected_index):
    """Remove additive instrumentation only; compare every live phrase/decision."""
    now=deepcopy(trace)
    previous=deepcopy(historic)
    previous["design_runs"]=[previous["design_runs"][selected_index]]
    previous["design_runs"][0]["run_index"]=0
    for phrase in now["phrases"]:
        phrase.pop("search")
        for c in phrase["candidates"]:
            c.pop("beam_rank",None); c.pop("beam_score",None)
    if now!=previous:
        raise ValueError("E0 full phrase/selected design trace changed")


def paired(previous, current, stage):
    """Positive savings are improvements, not applied recognition precision."""
    verify_matches(current, previous)
    a = {(r["phrase_id"],r["reference_id"]):r for r in previous}
    key = stage+"_min_edits"
    hit = stage+"_candidate_exact_hit" if stage == "generated" else "surviving_candidate_exact_hit"
    # Generated and surviving exact alternatives are corrective only when old was wrong.
    c = Counter()
    for r in current:
        old = a[(r["phrase_id"],r["reference_id"])]
        delta = old[key]-r[key]
        c.update(dict(net_edits_saved=delta, improved=int(delta>0), unchanged=int(delta==0),
                      worsened=int(delta<0), gross_saved=max(0,delta), gross_lost=max(0,-delta),
                      newly_exact=int(r["incumbent_edits"]>0 and r[hit] and not old[hit]),
                      lost_exact=int(r["incumbent_edits"]>0 and old[hit] and not r[hit])))
    return dict(c)


def distribution(values):
    if not values:
        return dict(samples=0, median=None, p95=None, minimum=None, maximum=None)
    return dict(samples=len(values), median=float(statistics.median(values)),
                p95=float(np.percentile(values,95)), minimum=float(min(values)),
                maximum=float(max(values)))


def paired_summary(old, new, stage):
    if set(old)!=set(new):
        raise ValueError("Song cohort differs")
    per_song = {sid: paired(old[sid],new[sid],stage) for sid in old}
    counts = Counter()
    for song in per_song.values(): counts.update(song)
    saves = [r["net_edits_saved"] for r in per_song.values()]
    return dict(counts=dict(counts), song_variation=dict(distribution(saves),
                positive_songs=sum(v>0 for v in saves), negative_songs=sum(v<0 for v in saves))), per_song


def search_stats(trace):
    c=Counter()
    reasons=Counter()
    sources=Counter()
    exclusive=Counter()
    survivors=Counter()
    unique=[]
    for phrase in trace["phrases"]:
        s=phrase["search"]
        c.update(dict(phrases=1, triggered=int(s["triggered"]), attempted=int(s["attempted"]),
                      skipped=int(not s["attempted"]), returned=s["returned"],
                      short_lists=int(s["short_list"]), ties=s["ties"],
                      returned_ties=s["returned_ties"], duplicate_beam_returns=s["duplicates"],
                      unique_beam_additions=s["unique_added"]))
        reason = s["trigger_reason"] if s["attempted"] else s["skip_reason"]
        if not reason: raise ValueError("Unaccounted search decision")
        reasons[("attempted:" if s["attempted"] else "skipped:")+reason]+=1
        candidates=phrase["candidates"]
        unique.append(len(candidates))
        for candidate in candidates:
            src=set(candidate["sources"])
            if not src: raise ValueError("Missing candidate attribution")
            sources.update(src)
            if len(src)==1: exclusive.update(src)
            if candidate["outcome"]=="survived": survivors.update(src)
            c["duplicate_source_attributions"]+=len(candidate["sources"])-1
        c["unique_candidates"]+=len(candidates)
    c["fallback_phrases"]=trace["design_runs"][0]["counts"]["fallback_phrases"]
    if c["attempted"]+c["skipped"]!=c["phrases"]:
        raise ValueError("Search counts do not conserve workload")
    return dict(counts=dict(c), reasons=dict(reasons), source_attributions=dict(sources),
                exclusive_source_candidates=dict(exclusive), surviving_source_attributions=dict(survivors),
                unique_per_phrase=unique)


def aggregate_search(items):
    result={}
    for key in ("counts","reasons","source_attributions","exclusive_source_candidates",
                "surviving_source_attributions"):
        counts=Counter()
        for row in items: counts.update(row[key])
        result[key]=dict(counts)
    result["unique_per_phrase"]=distribution([n for row in items for n in row["unique_per_phrase"]])
    return result


@torch.inference_mode()
def extract(net, raw, fg, base):
    """Exact v4_eval evidence extraction, deliberately independent of labels."""
    if raw.shape!=fg.shape: raise ValueError("Feature clocks differ")
    a,b=predict(net,raw),predict(net,fg)
    device=next(net.parameters()).device
    local=[]
    for line in base["lines"]:
        left=max(0,line["start"]//2-4)
        right=min(len(raw),(line["end"]+1)//2+4)
        lp=None
        if not line.get("recovered") and 4<=right-left<=650:
            x=torch.stack([raw[left:right],fg[left:right]]).to(device,dtype=torch.float32)
            z=net(x)["char_logits"].float().log_softmax(-1).cpu().numpy()
            lp=(z[0],z[1])
        local.append(lp)
    return a,b,local


def acoustic_arrays(evidence):
    a,b,local=evidence
    return list(a.values())+list(b.values())+[z for pair in local if pair is not None for z in pair]


def freeze_evidence(evidence):
    for z in acoustic_arrays(evidence): z.flags.writeable=False


def same_acoustic(a,b):
    x,y=acoustic_arrays(a),acoustic_arrays(b)
    return len(x)==len(y) and all(np.array_equal(i,j) for i,j in zip(x,y))


def sync():
    torch.cuda.synchronize()


def timed(call):
    sync()
    start=time.perf_counter()
    result=call()
    sync()
    return result,time.perf_counter()-start


def gpu_record():
    free,total=torch.cuda.mem_get_info()
    peak=torch.cuda.max_memory_allocated()
    if peak>GPU_LIMIT:
        raise RuntimeError("Predeclared peak allocated GPU budget exceeded")
    return dict(peak_allocated_bytes=peak, device_wide_used_bytes_at_sample=total-free,
                device_total_bytes=total)


def workload(base,a,b,local,lex,cfg,policy):
    trace=DecoderTrace()
    beams=[]
    def search():
        return [proposals(pre_calibration(line),a,b,lex,local=local[i],
                          trace=trace,phrase_index=i,search_policy=policy,
                          search_observer=beams.append) for i,line in enumerate(base["lines"])]
    items,search_seconds=timed(search)
    designed,design_seconds=timed(lambda:design(base,a,b,items,cfg,lex,trace=trace))
    result,_=designed
    return (trace.to_dict(),result,dict(proposal_seconds=search_seconds,
        beam_seconds=sum(beams),beam_attempts=len(beams),design_seconds=design_seconds))


def freeze_protocol(arm):
    return dict(schema_version=1,arm=arm,split="validation",seed=SEED,warmups=WARMUP,repetitions=REPS,
                policies={name:dict(width=SEARCH_POLICIES[name].width,n=SEARCH_POLICIES[name].n,
                  bypass_agreement=SEARCH_POLICIES[name].bypass_agreement) for name in RUNS},
                E5="Omitted: optional interaction not independently preregistered",
                search_constants=dict(token_top_k=TOKEN_TOP_K,insertion_penalty=INSERTION_PENALTY,
                    tie_breaking="Stable legacy prefix traversal and insertion order; descending complete score; deterministic source order"),
                resource_budget=dict(cuda_free_before_load_bytes=GPU_LIMIT,
                    peak_allocated_bytes=GPU_LIMIT, median_e2e_ratio_to_E0=SLOWDOWN_LIMIT),
                timing_scope="Common V4 acoustic extraction + cached-logit proposal generation/filters + selected design; no V3, disk, oracle or trace serialization",
                commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=PROJECT,text=True).strip(),
                environment=dict(python=platform.python_version(),os=platform.platform(),
                    torch=str(torch.__version__),cuda=torch.version.cuda,numpy=np.__version__,
                    device=torch.cuda.get_device_name()),
                source_hashes=current_sources())


def benchmark(arm):
    dest=output_path(arm)
    spec=p0.ARMS[arm]
    run,rows,snapshot,context,lock,historical,current=p0.verify_history(spec)
    _,prior=verify_phase0(arm,lock,current)
    cfg=ev.CONFIGS[lock["selection"]["config_index"]]
    if cfg["mode"]!="none" or lock["selection"]["threshold"]!=.32:
        raise ValueError("Unexpected historical selected design")
    if not torch.cuda.is_available() or torch.cuda.mem_get_info()[0]<GPU_LIMIT:
        raise RuntimeError("CUDA device unavailable or below preregistered 4 GiB free")
    random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)
    torch.cuda.manual_seed_all(SEED)
    protocol=freeze_protocol(arm)
    dest.mkdir(parents=True,exist_ok=False)
    save_json(protocol,dest/"protocol.json")
    net,_,lex=ev.load(run,"cuda")
    timing,bundle,_=ev.load_v3()
    baseline_lock=ev.baseline_lock()
    lookup={str(r["id"]).zfill(3):r for r in rows}
    if set(lookup)!=set(prior): raise ValueError("P0 validation identities differ")
    reports={name:[] for name in RUNS}
    private={name:{} for name in RUNS}
    seconds={name:[Counter() for _ in range(REPS)] for name in RUNS}
    peaks={name:[] for name in RUNS}
    common=[0.]*REPS
    seen=set()
    cached=[]
    baseline_counts=Counter()
    # Complete E0 across the full cohort before any alternative. Cache only
    # derived acoustic outputs and frozen baseline metadata, not input features.
    for sid,singing,raw,ref in ev.validation_stream(bundle,rows):
        if sid in seen or sid not in lookup: raise ValueError("Unexpected validation stream row")
        seen.add(sid)
        row=lookup[sid]
        if ref!=ev.make_reference(row,snapshot): raise ValueError("Reference changed")
        base=ev.v3_apply(singing,raw,timing,bundle,baseline_lock)
        baseline_counts.update(ev.assessment(base,ref))
        fg=torch.from_numpy(np.load(ev.cache_path(row,ev.CACHE)))
        # Warm one extraction. Timed extractions validate identical acoustic outputs.
        first=extract(net,raw,fg,base); freeze_evidence(first)
        torch.cuda.reset_peak_memory_stats()
        common_gpu=[]
        for rep in range(REPS):
            extra,sec=timed(lambda:extract(net,raw,fg,base))
            if not same_acoustic(first,extra): raise ValueError("Frozen acoustic outputs changed")
            common[rep]+=sec; common_gpu.append(gpu_record())
            del extra
        a,b,local=first
        windows,texts=p0.reference_windows(row,snapshot)
        old_score=prior[sid]["score_reports"][lock["selection"]["config_index"]]
        old_rows=old_score["private"]["phrases"]
        old_trace=prior[sid]["trace"]
        predictions=[PhraseWindow(p["phrase_id"],p["start"],p["end"]) for p in old_trace["phrases"]]
        coverage=classify_coverage(windows,predictions)
        matches=coverage.matched_pairs()
        cached.append((sid,base,a,b,local,texts,old_score,old_rows,old_trace,matches,common_gpu))
        del first,a,b,local,raw,fg
    if seen!=set(lookup): raise ValueError("Incomplete validation workload")
    if dict(baseline_counts)!=historical["baseline"] or any(baseline_counts[k]!=v for k,v in p0.EXPECTED_BASE.items()):
        raise ValueError("Historical whole-song baseline changed")
    for name in RUNS:
        policy=SEARCH_POLICIES[name]
        for sid,base,a,b,local,texts,old_score,old_rows,old_trace,matches,common_gpu in cached:
            # One warm-up per song/policy; three timed full song workloads.
            expected,_,_=workload(base,a,b,local,lex,cfg,policy)
            live=[(p["phrase_id"],p["start"],p["end"],p["baseline_text"]) for p in expected["phrases"]]
            old_live=[(p["phrase_id"],p["start"],p["end"],p["baseline_text"]) for p in old_trace["phrases"]]
            if live!=old_live: raise ValueError("Live windows or incumbent changed")
            stats=search_stats(expected)
            scored=score_trace(expected,split="validation",matches=matches,references=texts)
            private_rows=scored["private"]["phrases"]
            verify_matches(private_rows,old_rows)
            if name=="E0":
                verify_e0_trace(expected,old_trace,lock["selection"]["config_index"])
                if scored["aggregate"]!=old_score["aggregate"] or private_rows!=old_rows:
                    raise ValueError("E0 per-song oracle differs from pinned Phase 0")
            timed_rows=[]
            for rep in range(REPS):
                torch.cuda.reset_peak_memory_stats()
                trace,result,elapsed=workload(base,a,b,local,lex,cfg,policy)
                if trace!=expected: raise ValueError("Repeated candidate ordering/outcomes changed")
                if elapsed["beam_attempts"]!=stats["counts"]["attempted"]:
                    raise ValueError("Beam timing/counts disagree")
                if result["v4"]["corrected_lines"]!=0:
                    raise ValueError("Frozen selected design unexpectedly rewrote text")
                seconds[name][rep].update(elapsed)
                g=gpu_record()
                peaks[name].extend([g,common_gpu[rep]])
                timed_rows.append(elapsed)
            reports[name].append(scored)
            private[name][sid]=dict(trace=expected,score=scored,search=stats,timing=timed_rows)
        if name=="E0":
            # Abort before E1-E4 in case any aggregate parity check fails.
            require_counts(aggregate_reports(reports[name],split="validation")["aggregate"]["counts"],
                           expected_e0(arm))
    result={}
    for name in RUNS:
        oracle=aggregate_reports(reports[name],split="validation")
        require_counts(oracle["aggregate"]["counts"],expected_e0(arm) if name=="E0" else FIXED)
        elapsed=seconds[name]
        e2e=[common[i]+r["proposal_seconds"]+r["design_seconds"] for i,r in enumerate(elapsed)]
        result[name]=dict(oracle=oracle,search=aggregate_search([s["search"] for s in private[name].values()]),
            timing=dict(sample_unit="full 12-song validation workload",common_acoustic_seconds=distribution(common),
                        beam_seconds=distribution([r["beam_seconds"] for r in elapsed]),
                        proposal_seconds=distribution([r["proposal_seconds"] for r in elapsed]),
                        design_seconds=distribution([r["design_seconds"] for r in elapsed]),
                        e2e_seconds=distribution(e2e)),
            gpu=dict(peak_allocated_bytes=max(g["peak_allocated_bytes"] for g in peaks[name]),
                     maximum_sampled_device_wide_used_bytes=max(g["device_wide_used_bytes_at_sample"] for g in peaks[name]),
                     device_total_bytes=peaks[name][0]["device_total_bytes"]))
        counts=oracle["aggregate"]["counts"]
        changes=counts["changed_phrases"]
        result[name]["applied_safety"]=dict(changed=changes,harmful=counts["harmful_phrases"],
            correct_incumbent_harmed=counts["correct_incumbent_harmed_phrases"],
            correction_precision=counts["improved_phrases"]/changes if changes else None)
    pair_private={}
    for name in RUNS[1:]:
        row=result[name]
        row["comparisons"]={}
        for comparator in dict.fromkeys(("E0",COMPARISONS[name])):
            old={sid:s["score"]["private"]["phrases"] for sid,s in private[comparator].items()}
            new={sid:s["score"]["private"]["phrases"] for sid,s in private[name].items()}
            by_stage={}
            for stage in ("generated","surviving"):
                agg,details=paired_summary(old,new,stage)
                by_stage[stage]=agg
                pair_private[f"{name}:{comparator}:{stage}"]=details
            extra=row["timing"]["e2e_seconds"]["median"]-result[comparator]["timing"]["e2e_seconds"]["median"]
            saved=by_stage["surviving"]["counts"]["net_edits_saved"]
            row["comparisons"][comparator]=dict(by_stage,extra_seconds=extra,
                extra_seconds_per_net_surviving_edit=extra/saved if saved>0 else None)
        c=row["comparisons"]["E0"]
        g=c["generated"]["counts"]; s=c["surviving"]["counts"]
        ratio=row["timing"]["e2e_seconds"]["median"]/result["E0"]["timing"]["e2e_seconds"]["median"]
        row["decision"]=dict(e2e_ratio=ratio,resource_budget_pass=ratio<=SLOWDOWN_LIMIT,
            useful_before_filters=g["net_edits_saved"]>0 or g["newly_exact"]>g["lost_exact"],
            useful_after_filters=s["net_edits_saved"]>0 or s["newly_exact"]>s["lost_exact"])
        row["decision"]["followup_eligible"]=all(row["decision"][k] for k in (
            "resource_budget_pass","useful_before_filters","useful_after_filters"))
    _,_,_,_,_,_,verified=p0.verify_history(spec)
    verify_phase0(arm,lock,verified)
    if current!=verified or protocol["source_hashes"]!=current_sources():
        raise ValueError("Input/source identity changed during benchmark")
    aggregate=dict(schema_version=1,arm=arm,split="validation",protocol=protocol,
        historical_lock_sha256=spec["lock_hash"],phase0_aggregate_sha256=PHASE0[arm][0],
        E0_parity=True,baseline_counts=dict(baseline_counts),selected_config=cfg,runs=result,
        test_scored=False,production_changed=False)
    save_json(aggregate,dest/"aggregate.json")
    save_json(dict(runs=private,paired=pair_private),dest/"private.json")
    fields=["variant","song_id","phrase_id","reference_id","reference_chars","incumbent_edits",
            "generated_min_edits","surviving_min_edits","applied_edits"]
    with (dest/"private-phrases.csv").open("x",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fields);w.writeheader()
        for name,songs in private.items():
            for sid,song in songs.items():
                for r in song["score"]["private"]["phrases"]:
                    w.writerow(dict(variant=name,song_id=sid,**{k:r[k] for k in fields[2:]}))
    print(json.dumps(dict(arm=arm,E0_parity=True,variants=list(result),test_scored=False)))
    return aggregate


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arm",required=True,choices=tuple(PHASE0))
    args=p.parse_args(argv)
    with ComputeLock():
        torch.set_num_threads(4)
        benchmark(args.arm)


if __name__=="__main__":
    main()
