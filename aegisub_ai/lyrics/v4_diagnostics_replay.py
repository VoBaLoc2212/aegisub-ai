"""Private validation-only replay of the two frozen #30 development arms.

No training, test feature preparation, test inference, release, or lock changes.
"""
import argparse
from collections import Counter
from copy import deepcopy
import csv
from dataclasses import asdict
import json
from pathlib import Path
import statistics
import time

import numpy as np
import torch

from ..backend.manager import ComputeLock
from ..checkpoints import label_digest, save_json, sha256
from ..v2.network import labels
from ..v2.units import latin
from ..workspace_guard import PROJECT, inside
from . import v4_eval as ev
from .v4_decode import DecoderTrace, design, predict, pre_calibration, proposals
from .v4_expanded import PARENT
from .v4_coverage import PhraseWindow, classify_coverage, paired_boundary_diagnostic
from .v4_oracle import score_trace, aggregate_reports

# Published aggregate provenance: docs/V4_CONTROLLED_COMPARISON.md.
BASE=Path("outputs/training-v4")
OUT=BASE/"phase0-diagnostic"
PARENT_HASH="2389f6d13d2712467564ca60f63f70c8862e39eaaa4bba52206e7fd764b93400"
ARMS={
    "control":dict(run=BASE/"control100", root=None,
        receipt=Path("outputs/data-expansion-v3/features-legacy.json"),
        receipt_hash="221edd6f202fede8faff1b779cfc17c4548b1637b61b4aac8464eed66eec45d6",
        model_hash="e87c818029ebbffeec8a5fa91ace25964a77509c8482ad39991c74442b937b23",
        lock_hash="b09f6e90070d708906f623ff4c9087cd16bcd397aa895d64d3d035c677e71f04"),
    "expanded":dict(run=BASE/"expanded108",root=Path("outputs/data-expansion-v3/corpus"),
        receipt=Path("outputs/data-expansion-v3/features-expanded.json"),
        receipt_hash="71b21f3ed0b1f35d392e4d0ed521ecaf20c6530344147cee6f1b25aa5e89ac97",
        model_hash="769d4924b169399982b3ab55b84e73f2a49c6c6bf1ed0adceef73396dac17e47",
        lock_hash="661946a3fce040722795bc80ce21fe94e1ee74dbE3C07316E020A71DFD1301AB".lower()),
}
# Historical decoder/evaluator source hashes from the immutable locks. Only
# these two source files may change for the opt-in Phase 0 instrumentation.
HISTORICAL_CODE={
    "decode":"da96de544e3cebb1ed116e002fe792bf79579ab15bf4ffc615f2fcc1349c8d38",
    "evaluator":"14f45be3a41ee4eef7da84a436c0ed1e5840b10c95317ba1de09385be580e9be",
}
EXPECTED_BASE=dict(errors=1978,chars=11786,check=158,lines=507,hit100=4361,units=5920,
                   severe_unchecked=18,unchecked_misses=877,unchecked=4431)


def output_path(arm):
    if arm not in ARMS:
        raise ValueError("Unknown fixed comparison arm")
    path=inside(PROJECT,OUT/arm)
    if path.exists():
        raise FileExistsError("Use an unused diagnostic destination; historical artifacts remain immutable")
    return path


def _require_hash(path, expected):
    if sha256(path)!=expected:
        raise ValueError("Historical artifact identity mismatch")


def verify_history(spec):
    """Check published immutable artifacts and exact development provenance."""
    run=inside(PROJECT,spec["run"])
    receipt=inside(PROJECT,spec["receipt"])
    root=None if spec["root"] is None else inside(PROJECT,spec["root"])
    _require_hash(run/"model.pt",spec["model_hash"])
    _require_hash(run/"locked.json",spec["lock_hash"])
    _require_hash(receipt,spec["receipt_hash"])
    _require_hash(inside(PROJECT,PARENT),PARENT_HASH)
    if (run/"test.json").exists() or (run/"test-exports").exists():
        raise ValueError("Unexpected regression artifacts; Phase 0 requires untested comparison arms")
    lock=json.loads((run/"locked.json").read_text(encoding="utf8"))
    if lock.get("selected_on")!="validation" or lock.get("eligible") is not False or lock.get("diagnostic"):
        raise ValueError("Expected original ineligible validation lock")
    _require_hash(run/"validation.json",lock["validation"])
    report=json.loads((run/"validation.json").read_text(encoding="utf8"))
    if (report["split"]!="validation" or report["evaluated_songs"]!=12
            or report["selection"]!=lock["selection"] or report["calibrator"]!=lock["model"]
            or report["hashes"]!=lock["hashes"] or report["eligible"]!=lock["eligible"]
            or report["diagnostic"]!=lock["diagnostic"]):
        raise ValueError("Historical validation lock/report mismatch")
    if any(report["baseline"][k]!=v for k,v in EXPECTED_BASE.items()):
        raise ValueError("Unexpected historical baseline")
    # Only load candidate metadata on CPU; verify before any acoustic inference.
    meta=torch.load(run/"model.pt",map_location="cpu",weights_only=True)
    if meta.get("parent_sha256")!=PARENT_HASH:
        raise ValueError("Parent checkpoint mismatch")
    rows,snapshot,context=ev.evaluation_context(meta,"validation",root,receipt)
    if (len(rows)!=12 or any(r["split"]!="validation" for r in rows)
            or len({str(r["id"]).zfill(3) for r in rows})!=12
            or context!=lock.get("dataset_context") or context!=report.get("dataset_context")
            or snapshot["manifest_sha256"]!=report["manifest"]):
        raise ValueError("Frozen validation identities or dataset context changed")
    current=ev.source_hashes(run,context)
    historical=lock["hashes"]
    if (set(current)!=set(historical)
            or any(historical[k]!=v for k,v in HISTORICAL_CODE.items())
            or any(current[k]!=v for k,v in historical.items() if k not in HISTORICAL_CODE)):
        raise ValueError("Historical source/baseline provenance mismatch")
    ev.baseline_lock()
    return run,rows,snapshot,context,lock,report,current


@torch.inference_mode()
def phrase_proposals(net,raw,fg,a,b,line,lex,*,trace,index):
    # Same bounds, paired local logits and preprocessing as v4_eval.evidence.
    left=max(0,line["start"]//2-4)
    right=min(len(raw),(line["end"]+1)//2+4)
    local=None
    if not line.get("recovered") and 4<=right-left<=650:
        device=next(net.parameters()).device
        x=torch.stack([raw[left:right],fg[left:right]]).to(device,dtype=torch.float32)
        lp=net(x)["char_logits"].float().log_softmax(-1).cpu().numpy()
        local=(lp[0],lp[1])
    return proposals(pre_calibration(line),a,b,lex,local=local,trace=trace,phrase_index=index)


@torch.inference_mode()
def traced_evidence(net,raw,fg,base,lex):
    if raw.shape!=fg.shape:
        raise ValueError("Foreground and original features differ in length")
    a,b=predict(net,raw),predict(net,fg)
    trace=DecoderTrace()
    items=[phrase_proposals(net,raw,fg,a,b,line,lex,trace=trace,index=i)
           for i,line in enumerate(base["lines"])]
    return a,b,items,trace


def reference_windows(row,snapshot):
    windows=[];texts={}
    for i,line in enumerate(labels(row,label_digest(snapshot,row))):
        units=[u for u in line["units"] if u["kind"]=="text"]
        if not units: continue
        rid=f"r{i}"
        windows.append(PhraseWindow(rid,units[0]["start_cs"],units[-1]["end_cs"]))
        texts[rid]="".join(latin(u["label"]) for u in units)
    return windows,texts


def boundary_search(net,raw,fg,a,b,base,lex):
    # No reference IDs or text enter the closure.
    def search(pid,start,end):
        index=int(pid[1:])
        if pid!=f"p{index}" or not 0<=index<len(base["lines"]):
            raise ValueError("Unknown live phrase")
        line=deepcopy(base["lines"][index])
        line["start"],line["end"]=start,end
        trace=DecoderTrace()
        phrase_proposals(net,raw,fg,a,b,line,lex,trace=trace,index=index)
        row=trace.to_dict()["phrases"][0]
        return [row["baseline_text"]]+[c["text"] for c in row["candidates"]]
    return search


def reconcile(report,lock,baseline,candidates):
    if any(baseline[k]!=v for k,v in EXPECTED_BASE.items()) or dict(baseline)!=report["baseline"]:
        raise ValueError("Baseline replay differs from frozen reference; stop before interpretation")
    old={(c["config_index"],c["threshold"]):c for c in report["candidates"]}
    new={(c["config_index"],c["threshold"]):c for c in candidates}
    if len(old)!=len(report["candidates"]) or len(new)!=len(candidates) or set(old)!=set(new):
        raise ValueError("Historical config/threshold grid mismatch")
    mismatches=[]
    for key,previous in old.items():
        current=new[key]
        # Additional P0.1 operation counters are diagnostic, not old metrics.
        differing=[k for k in ("config","metrics","gates","eligible","aspirations") if previous[k]!=current[k]]
        differing+=["counts."+k for k,v in previous["counts"].items() if current["counts"].get(k)!=v]
        if differing:
            mismatches.append(dict(config_index=key[0],threshold=key[1],fields=differing))
    chosen_key=(lock["selection"]["config_index"],lock["selection"]["threshold"])
    selected=new[chosen_key]
    if mismatches:
        # No diagnostic attribution based on a changed prediction protocol.
        raise ValueError("Historical validation replay parity failed (%d configurations)"%len(mismatches))
    return selected,dict(configurations=len(new),matching=len(new),selected_config_index=chosen_key[0],
                         selected_threshold=chosen_key[1],calibration="leave-one-song-out")


def _sum_dict(items):
    tally=Counter()
    for item in items:tally.update(item)
    return dict(tally)


def uncertainty(reports,field):
    values=[r["aggregate"]["counts"][field] for r in reports]
    return dict(songs=len(values),positive_songs=sum(v>0 for v in values),
                minimum=min(values),median=statistics.median(values),maximum=max(values))


def diagnostic_hashes():
    return {p.name:sha256(p) for p in (Path(__file__),Path(__file__).with_name("v4_oracle.py"),Path(__file__).with_name("v4_coverage.py"))}


def replay(arm):
    start=time.monotonic()
    diagnostics_source=diagnostic_hashes()
    dest=output_path(arm)
    spec=ARMS[arm]
    run,rows,snapshot,context,lock,historical,current=verify_history(spec)
    # Fixed current configs and thresholds must equal historical grid.
    for candidate in historical["candidates"]:
        idx=candidate["config_index"]
        if not 0<=idx<len(ev.CONFIGS) or candidate["config"]!=ev.CONFIGS[idx] or candidate["threshold"] not in ev.THRESHOLDS:
            raise ValueError("Original decode configuration changed")
    net,_,lex=ev.load(run,"cuda")
    timing,bundle,_=ev.load_v3()
    baseline_lock=ev.baseline_lock()
    lookup={str(r["id"]).zfill(3):r for r in rows}
    records=[];private=[];by_config=[[] for _ in ev.CONFIGS];coverages=[];boundaries=[]
    baseline=Counter()
    selected_index=lock["selection"]["config_index"]
    for sid,singing,raw,ref in ev.validation_stream(bundle,rows):
        row=lookup[sid]
        if ref!=ev.make_reference(row,snapshot):
            raise ValueError("Baseline reference differs from verified context")
        base=ev.v3_apply(singing,raw,timing,bundle,baseline_lock)
        fg=torch.from_numpy(np.load(ev.cache_path(row,ev.CACHE)))
        a,b,items,trace=traced_evidence(net,raw,fg,base,lex)
        baseline.update(ev.assessment(base,ref))
        records.append((sid,base,ref,(a,b,items)))
        for cfg in ev.CONFIGS:
            design(base,a,b,items,cfg,lex,trace=trace)
        traced=trace.to_dict()
        windows,texts=reference_windows(row,snapshot)
        predictions=[PhraseWindow(p["phrase_id"],p["start"],p["end"]) for p in traced["phrases"]]
        coverage=classify_coverage(windows,predictions)
        coverages.append(coverage.aggregate())
        song_reports=[]
        for idx in range(len(ev.CONFIGS)):
            scored=score_trace(traced,split="validation",matches=coverage.matched_pairs(),
                               references=texts,run_index=idx)
            by_config[idx].append(scored);song_reports.append(scored)
        selected_rows=song_reports[selected_index]["private"]["phrases"]
        unresolved=[r["reference_id"] for r in selected_rows if r["generated_min_edits"]>0 and r["reference_chars"]>0]
        boundary=paired_boundary_diagnostic(split="validation",coverage=coverage,reference_text=texts,
                    search=boundary_search(net,raw,fg,a,b,base,lex),unresolved_reference_ids=unresolved)
        expected={r["reference_id"]:r["generated_min_edits"] for r in selected_rows if r["reference_id"] in unresolved}
        if {r.reference.phrase_id:r.live_edits for r in boundary.rows}!=expected:
            raise ValueError("Paired live window oracle differs from original search")
        boundaries.append(boundary.aggregate())
        private.append(dict(song_id=sid,trace=traced,coverage=asdict(coverage),
                            score_reports=song_reports,boundary=asdict(boundary)))
    if len(records)!=12 or {r[0] for r in records}!=set(lookup):
        raise ValueError("Incomplete or duplicate development replay")
    candidates,_,counts=ev.validation_candidates(records,lex,baseline,ev.CONFIGS,ev.THRESHOLDS)
    selected,parity=reconcile(historical,lock,baseline,candidates)
    # Re-verify every historical artifact, feature receipt and current source
    # hash after replay, before publishing any diagnostic outputs.
    _,_,_,_,_,_,verified=verify_history(spec)
    if verified!=current or diagnostic_hashes()!=diagnostics_source:
        raise ValueError("Current diagnostic source changed during replay")
    config_reports=[]
    for idx,reports in enumerate(by_config):
        aggregate=aggregate_reports(reports,split="validation",run_index=idx)
        config_reports.append(dict(config_index=idx,config=ev.CONFIGS[idx],oracle=aggregate,
            decode_counts=counts[idx]["counts"],song_variation={
                k:uncertainty(reports,k) for k in ("generated_min_edits","generation_filter_loss_edits",
                                                   "design_selection_gap_edits","harmful_edits")}))
    selected_oracle=config_reports[selected_index]["oracle"]["aggregate"]["counts"]
    boundary_total=_sum_dict(boundaries)
    boundary_gain=[r["live_edits"]-r["reference_edits"] for r in boundaries]
    decision_inputs=dict(matched_reference_chars=selected_oracle["reference_chars"],
        incumbent_edits=selected_oracle["incumbent_edits"],
        generation_oracle_remaining_edits=selected_oracle["generated_min_edits"],
        filtering_loss_edits=selected_oracle["generation_filter_loss_edits"],
        design_selection_gap_edits=selected_oracle["design_selection_gap_edits"],
        harmful_edits=selected_oracle["harmful_edits"],
        paired_boundary_net_gain_edits=boundary_total["live_edits"]-boundary_total["reference_edits"],
        paired_boundary_song_variation=dict(positive_songs=sum(v>0 for v in boundary_gain),
            negative_songs=sum(v<0 for v in boundary_gain),minimum=min(boundary_gain),
            median=statistics.median(boundary_gain),maximum=max(boundary_gain)))
    result=dict(schema_version=1,split="validation",arm=arm,parity=parity,
        historical_lock_sha256=spec["lock_hash"],model_sha256=spec["model_hash"],
        feature_receipt_sha256=spec["receipt_hash"],parent_sha256=PARENT_HASH,
        source_hashes=current,diagnostic_source_hashes=diagnostics_source,historical_source_hashes=HISTORICAL_CODE,
        baseline_counts=dict(baseline),selected_counts=selected["counts"],selected_metrics=selected["metrics"],
        selected_eligible=selected["eligible"],configs=config_reports,
        coverage=_sum_dict(coverages),paired_boundary=boundary_total,decision_inputs=decision_inputs,
        runtime_seconds=round(time.monotonic()-start,2),test_scored=False,
        production_changed=False)
    dest.mkdir(parents=True,exist_ok=False)
    save_json(result,dest/"aggregate.json")
    save_json(private,dest/"private.json")
    with (dest/"private-phrases.csv").open("x",encoding="utf-8-sig",newline="") as f:
        fields=["song_id","config_index","phrase_id","reference_id","reference_chars","incumbent_edits",
                "generated_min_edits","surviving_min_edits","applied_edits"]
        writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
        for song in private:
            for idx,score in enumerate(song["score_reports"]):
                for row in score["private"]["phrases"]:
                    writer.writerow(dict(song_id=song["song_id"],config_index=idx,
                                         **{k:row[k] for k in fields[2:]}))
    print(json.dumps(dict(arm=arm,parity=parity,coverage=result["coverage"],
                          paired_boundary=result["paired_boundary"],runtime_seconds=result["runtime_seconds"])))
    return result


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arm",required=True,choices=tuple(ARMS))
    args=p.parse_args(argv)
    with ComputeLock():
        torch.set_num_threads(4)
        replay(args.arm)


if __name__=="__main__":
    main()
