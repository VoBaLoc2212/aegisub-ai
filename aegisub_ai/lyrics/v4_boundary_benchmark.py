"""Issue #43 controlled train-only proxy model, validation-only pipeline ablation."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import time

import numpy as np
import torch

from ..backend.manager import ComputeLock
from ..checkpoints import sha256, label_digest
from ..workspace_guard import PROJECT, inside
from ..v2.duration import Prior
from ..v2.network import labels
from ..v2.onset_eval import read_segments
from ..v2.recovery import recover_result
from . import v4_boundary_predictor as bp
from . import v4_boundary_labels as audit
from . import v4_boundary_sensitivity as sensitivity
from . import v4_eval as ev
from .encoder import cache_path, CACHE as MIXED, REVISION
from .foreground import CACHE as FOREGROUND, RUN, PREVIOUS
from .recognition_v2_eval import RECOVERY, ROOT
from .segment_train import DATA, PARENT as SEGMENT_PARENT, boundary_net
from .segment_eval import score as old_score
from .segment import acoustic_evidence, regroup
from .sequence_train import load_sequence
from .singing import prepare, combine
from .timing_eval import load as load_timing, apply as timing_apply, assessment
from .v4_coverage import PhraseWindow
from .v4_diagnostics_replay import reference_windows, EXPECTED_BASE

OUT = Path("outputs/training-v4/phase2-boundary-predictor")
AUDIT = Path("outputs/training-v4/phase2-boundary-audit/labels/run1")
MANIFEST_SHA = "965a94fbb3bd1a08247fefa9825a0bbe4c283665ec6f2849a58cbfc7a20da726"
SUMMARY_SHA = "56d936ce933bd56083dbaa8757262cbbe72bb39e798a5dcc8f3484bd4f7d990a"
FEATURES = Path("outputs/data-expansion-v3/features-expanded.json")
FEATURE_SHA = "71b21f3ed0b1f35d392e4d0ed521ecaf20c6530344147cee6f1b25aa5e89ac97"
SENSITIVITY_SHA = "4da6708057a6efb1c9e9fc4694b21f9f46223e6e1de7fadcaa6867dabb4d56bb"
GIB = 1024**3
MAX_EXAMPLES = 25176
MODES = ("baseline","endpoint","split_merge")


def checked(path, expected):
    p=inside(PROJECT,path)
    if sha256(p)!=expected:
        raise ValueError("Frozen private artifact changed")
    return p


def read_json(path):
    return json.loads(inside(PROJECT,path).read_text(encoding="utf-8-sig"))


def write_json(path, data):
    with path.open("x",encoding="utf-8") as f:
        json.dump(data,f,sort_keys=True,indent=2,allow_nan=False)
        f.write("\n")


def source_hashes():
    paths = [Path(__file__),Path(bp.__file__),Path(audit.__file__),Path(sensitivity.__file__),
             Path(ev.__file__),PREVIOUS/"evaluation/frozen.json",PREVIOUS/"ctc.pt",
             PREVIOUS/"boundary.pt",RUN/"locked.json",RUN/"ctc.pt",
             ev.V3/"locked.json",ev.V3/"timing.pt",ev.V3/"validation.json",
             ROOT/"duration.json",RECOVERY/"selected.json",RECOVERY/"validation-recovery.json"]
    return {inside(PROJECT,p).relative_to(PROJECT).as_posix():sha256(inside(PROJECT,p)) for p in paths}


def feature_receipt(rows, weak):
    entries=read_json(checked(FEATURES,FEATURE_SHA))
    lookup={str(e["id"]):e for e in entries}
    non_test={str(r["id"]):r for r in [*rows,*weak] if r["split"]!="test"}
    if len(lookup)!=len(entries) or set(lookup)!=set(non_test):
        raise ValueError("Unexpected feature receipt scope")
    if any(lookup[k]["audio"]!=r["sha256"] for k,r in non_test.items()):
        raise ValueError("Feature receipt/audio binding mismatch")
    return lookup


def paired_features(row, index, *, split, mmap="r"):
    if split not in ("train","validation") or row["split"]!=split:
        raise ValueError("Only explicitly selected train or validation features")
    entry=index[str(row["id"])]
    paths=[checked(cache_path(row,cache),entry[key])
           for cache,key in ((MIXED,"mixed"),(FOREGROUND,"foreground"))]
    raw,fg=[np.load(path,mmap_mode=mmap,allow_pickle=False) for path in paths]
    if (raw.ndim!=2 or raw.shape!=fg.shape or raw.shape[1]!=bp.DIM
            or abs(len(raw)-float(row["audio_seconds"])*50)>2):
        raise ValueError("Feature clock or shape differs")
    return raw,fg


def collect_training(rows,weak,pairs,index):
    manifest=checked(AUDIT/"manifest.json",MANIFEST_SHA)
    summary=read_json(checked(AUDIT/"summary.json",SUMMARY_SHA))
    if summary["manifest_sha256"]!=MANIFEST_SHA:
        raise ValueError("Audit summary/manifest mismatch")
    expected={str(r["id"]):r for r in [*rows,*weak] if r["split"]=="train"}
    if len(expected)!=108:
        raise ValueError("Expected 108 audited train pairs")
    seen=set()
    xparts,hparts,tparts=[],[],[]
    count=Counter()
    rng=np.random.default_rng(bp.SEED)
    with manifest.open("r",encoding="utf-8") as f:
        for pair in bp.audited_pairs(f,retain_only=True):
            key=pair["pair_id"]
            if key not in expected or key in seen or pair["split"]!="train":
                raise ValueError("Unknown or duplicate audit identity")
            row=expected[key]
            private_binding=pairs[key]
            if (pair["recording_group"]!=str(row["group"])
                    or pair["scope"]!=private_binding["scope"]
                    or pair["source_sha256"]!=private_binding["ass_sha256"]
                    or abs(pair["audio_duration_cs"]/100-float(row["audio_seconds"]))>.02):
                raise ValueError("Train audit identity not bound to current receipt")
            seen.add(key)
            retained=[e for e in pair["events"] if e["disposition"]=="retained"]
            count.update(events=pair["_event_count"],pairs=1,retained=len(retained),
                         eligible_start=sum(e["start_eligible"] for e in retained),
                         eligible_end=sum(e["end_eligible"] for e in retained),
                         eligible_gap=sum(e["gap_eligible"] for e in retained))
            if pair["scope"]!="timing_and_recognition":
                if retained or pair["scope"]!="recognition_only":
                    raise ValueError("Untrusted weak supervision")
                count["weak_pairs"]+=1
                continue
            raw,fg=paired_features(row,index,split="train")
            samples=bp.training_indices(pair,len(raw),rng)
            if not retained or not samples:
                raise ValueError("Missing retained supervision")
            count["timed_pairs"]+=1
            for ch,pos,neg in samples:
                ids=np.concatenate((pos,neg))
                xparts.append(bp.features_at(raw,fg,ids))
                hparts.append(np.full(len(ids),ch,dtype=np.int64))
                tparts.append(np.concatenate((np.ones(len(pos),dtype=np.float32),
                                               np.zeros(len(neg),dtype=np.float32))))
            del raw,fg
    if (seen!=set(expected) or count["timed_pairs"]!=107 or count["weak_pairs"]!=1
            or count["events"]!=754186 or count["retained"]!=3147
            or count["eligible_start"]!=3147 or count["eligible_end"]!=3147
            or count["eligible_gap"]!=2717):
        raise ValueError("Training scope/eligibility totals differ from #42")
    if sum(map(len,xparts))>MAX_EXAMPLES:
        raise ValueError("Predeclared training sample bound exceeded")
    return np.concatenate(xparts),np.concatenate(hparts),np.concatenate(tparts),dict(count)


def legacy_validation_rows(rows,snapshot):
    """Resolve only validation WAVs/label files, held-out test remains metadata."""
    original=read_json(checked(DATA/"manifest.json",snapshot["manifest_sha256"]))
    expanded=[r for r in rows if r["split"]=="validation"]
    lookup={str(r["id"]):r for r in expanded}
    selected=[]
    for row in original:
        if row["split"]!="validation":
            continue
        key=str(row["id"])
        other=lookup[key]
        if any(str(row[k])!=str(other[k]) for k in ("sha256","group","audio_seconds")):
            raise ValueError("Validation row identity differs")
        root=inside(PROJECT,DATA)
        path=inside(PROJECT,root/row["wav"].replace(chr(92),"/"))
        if not path.is_relative_to(root) or path.suffix.lower()!=".wav":
            raise ValueError("Unexpected validation media location")
        if sha256(path)!=row["sha256"]:
            raise ValueError("Validation audio identity changed")
        row=dict(row,path=path,manifest_sha256=snapshot["manifest_sha256"])
        checked(path.with_suffix(".labels.jsonl"),label_digest(snapshot,row))
        selected.append(row)
    if len(selected)!=12 or set(map(lambda r:str(r["id"]),selected))!=set(lookup):
        raise ValueError("Incomplete validation adapter")
    return selected


def old_validation_model(snapshot):
    # Same fixed recognition segment model and acoustic functions as
    # segment_eval.cases(), avoiding its all-splits WAV/label inventory.
    torch.set_num_threads(3)
    net,meta=load_sequence(PREVIOUS/"ctc.pt","cuda")
    bm=torch.load(PREVIOUS/"boundary.pt",map_location="cpu",weights_only=True)
    if (bm["base"]!=REVISION or bm["version"]!="line-boundary-1"
            or meta["parent_sha256"]!=sha256(SEGMENT_PARENT)
            or meta.get("provenance")!=snapshot
            or bm.get("provenance")!=snapshot):
        raise ValueError("Previous segmentation model provenance changed")
    boundary=boundary_net()
    boundary.load_state_dict(bm["state"])
    return net,boundary.eval().cuda(),meta


def validation_inputs(rows,snapshot,index,net,boundary,meta):
    prior=Prior(read_json(ROOT/"duration.json"),6.)
    cfg=read_json(RECOVERY/"selected.json")["config"]
    recorded=read_json(RECOVERY/"validation-recovery.json")
    historic=next(x for x in recorded["runs"] if x["config"]==cfg)
    before=read_json(PREVIOUS/"evaluation/frozen.json")["config"]
    for row in rows:
        if row["split"]!="validation":
            raise ValueError("Invalid validation row")
        sid=str(row["id"]).zfill(3)
        path=inside(PROJECT,RECOVERY/"validation"/(sid+".json"))
        data=read_json(path)
        retry=read_json(RECOVERY/"validation-retry"/(sid+".json"))
        groups=[[u for u in line["units"] if u["kind"]=="text"]
                for line in labels(row,label_digest(snapshot,row))]
        refs=[u for g in groups for u in g]
        reference=(refs,sorted(g[0]["start_cs"] for g in groups if g),
                    sorted(g[-1]["end_cs"] for g in groups if g))
        if (data["sha256"]!=row["sha256"] or retry["sha256"]!=row["sha256"]
                or data["refs"]!=refs):
            raise ValueError("Validation-only recovery fixture changed")
        with np.load(path.with_suffix(".npz"),allow_pickle=False) as f:
            scores,vad=f["scores"],f["prob"]
        result=recover_result(data["result"],scores,vad,retry["decoded"],cfg,
                              prior=prior,onset_scale=1.9)
        counts=old_score(result,*reference)
        if any(counts[k]!=historic["songs"][sid][k] for k in
               ("errors","hit100","check","lines","chars")):
            raise ValueError("Pre-Singing recovery baseline drift")
        raw,fg=paired_features(row,index,split="validation",mmap=None)
        x,y=torch.from_numpy(raw),torch.from_numpy(fg)
        edges,support,_=acoustic_evidence(result,x,net,meta["vocab"],boundary,vad)
        prev=regroup(result,edges,support,before,"kf")
        _,segments=read_segments(RUN/"validation"/(sid+".json"),row)
        yield sid,row,prev,x,y,segments,scores,prior,reference


def apply_locked_recognizer(prev,x,y,segments,scores,prior,timing,bundle,lock):
    """Identical locked Singing V3 token views/combine + Timing V2, no references."""
    net,meta,lex,cfg=bundle
    evidence=prepare(prev,x,y,net,meta["vocab"],segments,scores,prior)
    singing=combine(prev,evidence,scores,lex,cfg,prior)
    return timing_apply(singing,x,timing,bundle,lock)


def windows(result):
    return tuple(sorted((PhraseWindow(f"p{i}",l["start"],l["end"])
                         for i,l in enumerate(result["lines"])),
                         key=lambda w:w.phrase_id))


def all_pair_error(songs):
    """Signed full positive-overlap B5 assignment errors, not tolerance-truncated."""
    start,end=[],[]
    for row in songs:
        refs={w.phrase_id:w for w in row.references}
        preds={w.phrase_id:w for w in row.predictions}
        edges=sensitivity.overlap_edges(row.references,row.predictions)
        pairs=sensitivity.optimal_assignment(refs,preds,{k:-v for k,v in edges.items()})
        for r,p in pairs:
            start.append(10*(preds[p].start_cs-refs[r].start_cs))
            end.append(10*(preds[p].end_cs-refs[r].end_cs))
    return dict(start_signed_ms=sensitivity._distribution(start),
                end_signed_ms=sensitivity._distribution(end),
                start_absolute_ms=sensitivity._distribution([abs(v) for v in start]),
                end_absolute_ms=sensitivity._distribution([abs(v) for v in end]))


def decision(base,new,old_boundary,new_boundary,seconds_ratio):
    gates,eligible=ev.eligibility(base,new)
    b0=old_boundary["variants"]["B0"]["counts"]
    n0=new_boundary["variants"]["B0"]["counts"]
    old_errors=sum(b0[k] for k in ("split","merged","ambiguous"))
    new_errors=sum(n0[k] for k in ("split","merged","ambiguous"))
    old_events=old_boundary["endpoint_events"]
    new_events=new_boundary["endpoint_events"]
    endpoint_names=("start_cs_50ms","start_cs_100ms","end_cs_50ms","end_cs_100ms")
    boundary_gates={
        "all_endpoint_f1_nonregression":all(new_events[k]["f1"]>=old_events[k]["f1"]
                                               for k in endpoint_names),
        "b0_fragmentation_nonregression":new_errors<=old_errors,
        "b0_true_uncovered_nonregression":n0["zero_overlap_references"]<=b0["zero_overlap_references"],
        "b5_assignment_nonregression":new_boundary["assignment"]["matched"]>=old_boundary["assignment"]["matched"],
        "boundary_meaningful": (
            new_events["end_cs_100ms"]["f1"]-old_events["end_cs_100ms"]["f1"]>=.02
            or new_events["start_cs_100ms"]["f1"]-old_events["start_cs_100ms"]["f1"]>=.02
            or old_errors-new_errors>=5),
        "resource_ratio_le_2":seconds_ratio<=2.,
    }
    return dict(quality_gates=gates,boundary_gates=boundary_gates,
                eligible=eligible and all(boundary_gates.values()))


def sync():
    torch.cuda.synchronize()


def measured(call):
    sync()
    begin=time.perf_counter()
    result=call()
    sync()
    return result,time.perf_counter()-begin


def evaluate(rows,snapshot,index,model,center,scale, *, training_done):
    if not training_done:
        raise ValueError("Validation only after fixed train fit")
    original,input_receipts=sensitivity.verified_input()
    expected=read_json(checked(sensitivity.SOURCE/"control"/"aggregate.json",
                               sensitivity.AGGREGATE_SHA["control"]))["baseline_counts"]
    timing,bundle,_=load_timing()
    previous,boundary,meta=old_validation_model(snapshot)
    lock=ev.baseline_lock()
    # Freeze the serving recognizer independently of the experimental model.
    if bundle[1].get("provenance")!=snapshot:
        raise ValueError("Serving recognizer metadata differs")
    cases={}
    for sid,row,prev,x,y,segments,scores,prior,reference in validation_inputs(
            rows,snapshot,index,previous,boundary,meta):
        if sid in cases:
            raise ValueError("Duplicate validation case")
        got,seconds=measured(lambda:apply_locked_recognizer(
            prev,x,y,segments,scores,prior,timing,bundle,lock))
        # Keep all baseline inputs fixed for both interventions, only 12 verified rows.
        refs,_=reference_windows(row,snapshot)
        cases[sid]=dict(prev=prev,x=x,y=y,segments=segments,scores=scores,prior=prior,
                        reference=reference,refs=tuple(sorted(refs,key=lambda w:w.phrase_id)),
                        got=got,seconds=seconds)
    if len(cases)!=12:
        raise ValueError("Incomplete validation replay")
    totals={m:Counter() for m in MODES}
    song_windows={m:[] for m in MODES}
    operations={m:Counter() for m in MODES[1:]}
    elapsed={m:0. for m in MODES}
    anonymous=[]
    baseline_invalid=0
    # Baseline parity must hold before any modified window enters recognizer.
    for historic,(sid,c) in zip(original,sorted(cases.items()),strict=True):
        got=c["got"]
        if historic.references!=c["refs"] or historic.predictions!=windows(got):
            raise ValueError("Exact historical validation windows drift")
        baseline_invalid+=int(not bp.valid_result(got))
        c["historic"]=historic
        totals["baseline"].update(assessment(got,c["reference"]))
        elapsed["baseline"]+=c["seconds"]
        song_windows["baseline"].append(historic)
    if dict(totals["baseline"])!=expected or any(totals["baseline"][k]!=v for k,v in EXPECTED_BASE.items()):
        raise ValueError("Full frozen Serving baseline count mismatch")
    baseline_report,_=sensitivity.analyze(song_windows["baseline"],split="validation",
                                          total_reference_chars=11786)
    sensitivity._verify_b0(baseline_report)
    original_audit=read_json(checked(sensitivity.DEST/"aggregate.json",SENSITIVITY_SHA))
    if (baseline_report["endpoint_events"]!=original_audit["endpoint_events"]
            or baseline_report["assignment"]!=original_audit["assignment"]):
        raise ValueError("Historical endpoint/B5 baseline drift")
    for ix,(sid,c) in enumerate(sorted(cases.items()),1):
        prev,x,y=c["prev"],c["x"],c["y"]
        base,ref=c["got"],c["reference"]
        probs,pred_seconds=measured(lambda:bp.predict_boundary(model,center,scale,x.numpy(),y.numpy()))
        one=dict(song_index=ix,baseline=assessment(base,ref),candidates={})
        for mode in MODES[1:]:
            (modified,counts),seconds=measured(lambda:bp.intervene(prev,probs,mode))
            changed=modified is not prev
            if changed:
                def candidate_call():
                    try:
                        return apply_locked_recognizer(modified,x,y,c["segments"],c["scores"],
                                                       c["prior"],timing,bundle,lock)
                    except ValueError:
                        return None
                candidate,run_seconds=measured(candidate_call)
                seconds+=run_seconds
                if candidate is None or not bp.valid_result(candidate):
                    counts["post_pipeline_fallback"]+=1
                    candidate=base
            else:
                candidate=base
                counts["post_pipeline_unchanged"]+=1
            # Report actual changed window count as separate from proposed edits.
            counts["actual_pipeline_changed_songs"]+=int(windows(candidate)!=windows(base))
            counts["invalid_final_songs"]+=int(not bp.valid_result(candidate))
            elapsed[mode]+=seconds+pred_seconds
            operations[mode].update(counts)
            cnt=assessment(candidate,ref)
            totals[mode].update(cnt)
            song_windows[mode].append(sensitivity.SongWindows(
                c["refs"],windows(candidate),c["historic"].chars))
            one["candidates"][mode]=dict(counts=cnt,operations=dict(counts))
        anonymous.append(one)
    reports={"baseline":baseline_report}
    for mode in MODES[1:]:
        reports[mode],_=sensitivity.analyze(song_windows[mode],split="validation",
                                           total_reference_chars=11786)
        if any(totals[mode][k]!=totals["baseline"][k] for k in ("chars","units","reference_lines")):
            raise ValueError("Candidate reference denominators changed")
    result={}
    for mode in MODES:
        ratio=elapsed[mode]/elapsed["baseline"]
        result[mode]=dict(counts=dict(totals[mode]),metrics=ev.metrics(totals[mode]),
                          boundaries=reports[mode],full_b5_errors=all_pair_error(song_windows[mode]),
                          stage_seconds=elapsed[mode],stage_ratio=ratio)
        if mode!="baseline":
            result[mode]["operations"]=dict(operations[mode])
            result[mode]["decision"]=decision(totals["baseline"],totals[mode],baseline_report,reports[mode],ratio)
            valid=operations[mode]["invalid_final_songs"]==0
            result[mode]["decision"]["boundary_gates"]["all_final_windows_valid"]=valid
            result[mode]["decision"]["eligible"] &= valid
    max_alloc=torch.cuda.max_memory_allocated()
    if max_alloc>4*GIB:
        for mode in MODES[1:]:
            result[mode]["decision"]["eligible"]=False
            result[mode]["decision"]["resource_peak_exceeded"]=True
    return dict(variants=result,e0_parity=True,validation_songs=12,
                baseline_invalid_songs=baseline_invalid,
                test_scored=False,production_changed=False,
                peak_allocated_bytes=max_alloc,source_aggregate_receipts=input_receipts),anonymous


def run(out):
    out=inside(PROJECT,out)
    base=inside(PROJECT,OUT)
    if out==base or not out.is_relative_to(base) or out.exists():
        raise ValueError("Use unused private boundary predictor run child")
    if not torch.cuda.is_available() or torch.cuda.mem_get_info()[0]<4*GIB:
        raise ValueError("Require staged CUDA runtime and at least 4 GiB free GPU memory")
    torch.cuda.reset_peak_memory_stats()
    checked(AUDIT/"manifest.json",MANIFEST_SHA)
    checked(AUDIT/"summary.json",SUMMARY_SHA)
    checked(FEATURES,FEATURE_SHA)
    checked(sensitivity.DEST/"aggregate.json",SENSITIVITY_SHA)
    rows,weak,pairs,receipt=audit.verify_metadata(audit.CORPUS,audit.PARENT)
    lineage=read_json(audit.CORPUS/"lineage.json")
    snapshot=lineage["legacy_snapshot"]
    index=feature_receipt(rows,weak)
    sources=source_hashes()
    protocol=dict(schema_version=1,train_scope="verified #42 train labels only",
                  validation_scope="original 12 validation",test_scored=False,
                  commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=PROJECT,text=True).strip(),
                  source_hashes=sources,manifest_sha256=MANIFEST_SHA,summary_sha256=SUMMARY_SHA,
                  feature_index_sha256=FEATURE_SHA,sensitivity_sha256=SENSITIVITY_SHA,
                  lineage_sha256=receipt["lineage_sha256"],seed=bp.SEED,epochs=bp.EPOCHS,
                  batch=bp.BATCH,policy=bp.POLICY,variants=MODES,
                  max_examples=MAX_EXAMPLES,gpu_peak_allocated_bytes=4*GIB,
                  max_pipeline_time_ratio=2.,torch_version=str(torch.__version__),
                  cuda_version=torch.version.cuda,device=torch.cuda.get_device_name())
    out.mkdir(parents=True,exist_ok=False)
    write_json(out/"protocol.json",protocol)
    start=time.perf_counter()
    x,h,t,train_scope=collect_training(rows,weak,pairs,index)
    det=torch.are_deterministic_algorithms_enabled()
    try:
        model,center,scale,training=bp.fit_boundary(x,h,t)
    finally:
        torch.use_deterministic_algorithms(det)
    del x,h,t
    training.update(scope=train_scope,seconds=time.perf_counter()-start,
                    feature_index_sha256=FEATURE_SHA,manifest_sha256=MANIFEST_SHA)
    # Model is private, never copied outside workspace.
    with (out/"model.pt").open("xb") as f:
        torch.save(dict(schema_version=1,state=model.state_dict(),center=torch.from_numpy(center),
                        scale=torch.from_numpy(scale),manifest_sha256=MANIFEST_SHA,
                        feature_index_sha256=FEATURE_SHA,policy=bp.POLICY),f)
    training["model_sha256"]=sha256(out/"model.pt")
    write_json(out/"training.json",training)
    validation_rows=legacy_validation_rows(rows,snapshot)
    report,anonymous=evaluate(validation_rows,snapshot,index,model,center,scale,training_done=True)
    if source_hashes()!=sources:
        raise ValueError("Source revisions changed during benchmark")
    checked(AUDIT/"manifest.json",MANIFEST_SHA)
    checked(AUDIT/"summary.json",SUMMARY_SHA)
    checked(FEATURES,FEATURE_SHA)
    checked(sensitivity.DEST/"aggregate.json",SENSITIVITY_SHA)
    report.update(training=training,protocol_sha256=sha256(out/"protocol.json"),schema_version=1,
                  split="validation",production_changed=False)
    write_json(out/"aggregate.json",report)
    write_json(out/"private-per-song.json",anonymous)
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=OUT/"run1")
    parser.add_argument("--split",choices=("validation",),default="validation")
    args=parser.parse_args(argv)
    try:
        with ComputeLock():
            report=run(args.out)
    except Exception as exc:
        # Privacy: exception arguments may contain local IDs or source text.
        raise SystemExit("Boundary predictor benchmark failed: "+type(exc).__name__) from None
    print(json.dumps(dict(validation_songs=report["validation_songs"],
                          parity=report["e0_parity"],test_scored=False,
                          decisions={k:v["decision"]["eligible"] for k,v in report["variants"].items()
                                     if k!="baseline"}),sort_keys=True))


if __name__=="__main__":
    main()
