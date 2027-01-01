"""Validation-locked V4 decoder and grouped risk calibration; regression test only."""
import argparse
from collections import Counter
from pathlib import Path
import csv
import json
import math
import wave

import numpy as np
import torch

from ..backend.manager import ComputeLock
from ..checkpoints import evaluation_split, label_digest, save_json, sha256
from ..v2.features import inventory
from ..v2.network import labels
from ..workspace_guard import PROJECT, inside
from .encoder import cache_path, frontend, features
from .foreground import CACHE, RUN as SINGING, separate
from .segment_train import DATA
from .singing_live import export, recognize
from .singing_report import validate as audit_export
from .timing_eval import (OUT as V3, load as load_v3, validation_stream,
                         fingerprint as v3_fingerprint, apply as v3_apply,
                         assessment, outcomes)
from .v4_decode import predict, proposals, design, fit, risk, mandatory, calibrate, pre_calibration
from .v4_model import load_model

DEFAULT = Path("outputs/training-v4/run1")
# Defined before evaluating the test partition. Only one validation-selected
# combination is allowed into the fixed regression benchmark.
CONFIGS = [
    dict(mode="none", radius=0, delta=0., min_delta=0., prob=0., edit=0., flag_only=True),
    dict(mode="none", radius=2, delta=0., min_delta=0., prob=0., edit=0., flag_only=True),
    dict(mode="none", radius=3, delta=0., min_delta=0., prob=0., edit=0., flag_only=True),
    dict(mode="sparse", radius=2, delta=.06, min_delta=.005, prob=.36, edit=.30, flag_only=True),
    dict(mode="sparse", radius=2, delta=.11, min_delta=.025, prob=.45, edit=.35, flag_only=False),
    dict(mode="sparse", radius=0, delta=.04, min_delta=0., prob=.30, edit=.30, flag_only=True),
    dict(mode="aligned", radius=2, delta=.10, min_delta=.02, prob=.42, edit=.35, flag_only=True),
    dict(mode="aligned", radius=0, delta=.17, min_delta=.05, prob=.50, edit=.40, flag_only=False),
]
THRESHOLDS = [i/100. for i in range(24,49,2)]


def evaluation_context(meta, split, expanded_root=None, feature_index=None):
    """One explicit verified dataset supplies both rows and lock fingerprints."""
    if meta.get("expanded_context") is not None:
        from .v4_context import verified_context
        rows,snapshot,receipt=verified_context(meta,expanded_root,feature_index)
        return [r for r in rows if r["split"]==split],snapshot,receipt
    if expanded_root is not None:
        raise ValueError("Legacy candidate cannot use an expanded corpus")
    rows,snapshot=evaluation_split(inventory(DATA),split,meta)
    recorded=meta.get("legacy_feature_receipt")
    if recorded is not None:
        from .v4_data import load_corpus
        from .v4_expanded import verify_feature_index
        if feature_index is None:
            raise ValueError("Fixed-budget legacy candidate requires explicit feature receipt")
        path=inside(PROJECT,feature_index)
        if recorded!={"path":path.relative_to(PROJECT).as_posix(),"sha256":sha256(path)}:
            raise ValueError("Legacy feature receipt changed")
        from .v4_expanded import PARENT
        all_rows,_,weak=load_corpus(parent=PARENT)
        if meta.get("parent_sha256")!=sha256(inside(PROJECT,PARENT)):
            raise ValueError("Legacy comparison parent changed")
        if verify_feature_index(all_rows,[weak],path)!=recorded["sha256"]:
            raise ValueError("Legacy feature receipt changed")
        return rows,snapshot,recorded
    if feature_index is not None:
        raise ValueError("Candidate did not record a feature receipt")
    return rows,snapshot,None


def source_hashes(run, context=None):
    files = dict(model=run/"model.pt", decode=Path(__file__).with_name("v4_decode.py"),
                 evaluator=Path(__file__), v4_model=Path(__file__).with_name("v4_model.py"),
                 baseline_model=V3/"timing.pt", baseline_lock=V3/"locked.json",
                 baseline_validation=V3/"validation.json",
                 singing=SINGING/"locked.json", lexicon=SINGING/"readings.json",
                 manifest=DATA/"manifest.json")
    if context is not None:
        from .v4_cohort import digest
        if "root" in context:
            files["manifest"]=inside(PROJECT,context["root"])/"dataset-timing/manifest.json"
        files["context_code"]=Path(__file__).with_name("v4_context.py")
        files["expanded_verifier"]=Path(__file__).with_name("v4_expanded.py")
        return {**{k:sha256(p) for k,p in files.items()},"dataset_context":digest(context)}
    return {k:sha256(p) for k,p in files.items()}


def baseline_lock():
    d=json.loads((V3/"locked.json").read_text())
    if d["hashes"]!=v3_fingerprint() or d["validation"]!=sha256(V3/"validation.json"):
        raise ValueError("Singing V3 lock changed")
    return d


def checked_run(run):
    run=inside(PROJECT,run)
    if not run.is_relative_to(PROJECT/"outputs") or not (run/"model.pt").is_file():
        raise ValueError("Choose a trained candidate directory below outputs")
    return run


def load(run,device):
    net,meta=load_model(run/"model.pt",device)
    lexicon=json.loads((SINGING/"readings.json").read_text())["units"]
    return net,meta,lexicon


def metrics(c):
    return dict(cer=100*c["errors"]/max(1,c["chars"]),
                check_pct=100*c["check"]/max(1,c["lines"]),
                joint100_pct=100*c["hit100"]/max(1,c["units"]),
                unchecked_miss_pct=100*c["unchecked_misses"]/max(1,c["unchecked"]),
                severe_unchecked=int(c["severe_unchecked"]))


def aspirations(c):
    m=metrics(c)
    return dict(cer_below_15=m["cer"]<15, check_below_25=m["check_pct"]<25,
                severe_unchecked_at_most_18=m["severe_unchecked"]<=18,
                joint_above_80=m["joint100_pct"]>80)


def eligibility(base,new):
    b,n=metrics(base),metrics(new)
    gates=dict(cer_nonregression=n["cer"]<=b["cer"],
               check_nonregression=n["check_pct"]<=b["check_pct"],
               joint_nonregression=n["joint100_pct"]>=b["joint100_pct"],
               severe_unchecked_nonregression=n["severe_unchecked"]<=b["severe_unchecked"],
               unchecked_rate_nonregression=n["unchecked_miss_pct"]<=b["unchecked_miss_pct"],
               meaningful=(b["cer"]-n["cer"]>=.10 or b["check_pct"]-n["check_pct"]>=1.
                           or n["joint100_pct"]-b["joint100_pct"]>=.20
                           or b["severe_unchecked"]-n["severe_unchecked"]>=2))
    return gates, all(gates.values())


def make_reference(row,snapshot):
    groups=[[u for u in l["units"] if u["kind"]=="text"]
            for l in labels(row,label_digest(snapshot,row))]
    return ([u for g in groups for u in g], sorted(g[0]["start_cs"] for g in groups if g),
            sorted(g[-1]["end_cs"] for g in groups if g))


@torch.inference_mode()
def evidence(net,raw,fg,base,lex):
    if raw.shape!=fg.shape:
        raise ValueError("Foreground and original features differ in length")
    a,b=predict(net,raw),predict(net,fg)
    items=[]
    device=next(net.parameters()).device
    for l in base["lines"]:
        left=max(0,l["start"]//2-4);right=min(len(raw),(l["end"]+1)//2+4)
        # Match the local phrase context used for CTC training. The separate
        # whole-song timing heads remain on the original acoustic grid.
        local=None
        if not l.get("recovered") and 4<=right-left<=650:
            x=torch.stack([raw[left:right],fg[left:right]]).to(device,dtype=torch.float32)
            lp=net(x)["char_logits"].float().log_softmax(-1).cpu().numpy()
            local=(lp[0],lp[1])
        items.append(proposals(pre_calibration(l),a,b,lex,local=local))
    return a,b,items


def validation_cases(rows,net,lex,snapshot=None):
    lock=baseline_lock()
    timing,bundle,_=load_v3()
    lookup={str(r["id"]).zfill(3):r for r in rows}
    # Evaluate the actual deployable V3 lock, not its optimistic or
    # pessimistic out-of-fold count, alongside candidate out-of-fold risk.
    for sid,singing,x,reference in validation_stream(bundle,rows):
        r=lookup[sid]
        if snapshot is not None and reference!=make_reference(r,snapshot):
            raise ValueError("Baseline reference differs from verified context")
        base=v3_apply(singing,x,timing,bundle,lock)
        y=torch.from_numpy(np.load(cache_path(r,CACHE)))
        yield sid,base,reference,evidence(net,x,y,base,lex)
        print("V4 validation evidence",sid,flush=True)
    del timing,bundle


def counts_for_flags(total, misses, sizes, flags):
    total=dict(total)
    total.update(check=int(flags.sum()),review_units=int(sizes[flags].sum()),
                 unchecked=int(sizes[~flags].sum()),unchecked_misses=int(misses[~flags].sum()),
                 severe_unchecked=int(((misses>.5*sizes)&~flags).sum()))
    return total


V4_COUNT_FIELDS={"v4_corrected_lines":"corrected_lines","v4_moved_lines":"moved_lines"}


def decode_counts(result):
    """Read operation counts from V4 design, not legacy recognition metrics."""
    metadata=result.get("v4")
    if not isinstance(metadata,dict):
        metadata={}
    counts={}
    for field,key in V4_COUNT_FIELDS.items():
        value=metadata.get(key)
        if value is not None and (type(value) is not int or value<0 or value>len(result["lines"])):
            raise ValueError("Invalid V4 decoder count: "+key)
        counts[field]=value
    return counts


def summarize_decode_counts(songs):
    """Null means incomplete metadata, never inferred zero; retain coverage."""
    totals={};measured={}
    for field in V4_COUNT_FIELDS:
        observed=[c[field] for c in songs.values() if c[field] is not None]
        measured[field]=len(observed)
        totals[field]=sum(observed) if observed and len(observed)==len(songs) else None
    return totals,measured


def validation_candidates(records,lex,baseline,configs,thresholds):
    """Replay one decode per song/config, independent of CHECK thresholds."""
    candidates=[];calibrators={};diagnostics=[]
    for idx,cfg in enumerate(configs):
        parts=[];total=Counter();songs={}
        for sid,base,ref,(a,b,p) in records:
            got,matrix=design(base,a,b,p,cfg,lex)
            if sid in songs:
                raise ValueError("Duplicate validation song")
            songs[sid]=decode_counts(got)
            misses,sizes=outcomes(got,ref)
            parts.append((matrix,misses,sizes,np.array([mandatory(l) for l in got["lines"]])))
            total.update(assessment(got,ref))
        decoded,measured=summarize_decode_counts(songs)
        diagnostics.append(dict(config_index=idx,config=cfg,counts=decoded,
                                measured_songs=measured,songs=songs))
        x,m,n,protected=[np.concatenate(v) for v in zip(*parts)]
        # Leave an entire song out of calibrator training for each
        # validation prediction; no reference-based decode or test labels.
        groups=np.repeat(np.arange(len(parts)),[len(p[0]) for p in parts])
        pred=np.empty(len(x))
        for g in np.unique(groups):
            keep=groups!=g
            pred[~keep]=risk(fit(x[keep],m[keep],n[keep]),x[~keep])
        calibrators[idx]=fit(x,m,n)
        for threshold in thresholds:
            flags=protected|(pred>=threshold)
            counts=counts_for_flags(total,m,n,flags)
            counts.update(decoded)
            gates,eligible=eligibility(baseline,counts)
            candidates.append(dict(config_index=idx,config=cfg,threshold=threshold,
                                   counts=counts,metrics=metrics(counts),gates=gates,
                                   eligible=eligible,aspirations=aspirations(counts)))
        print("V4 config",idx,cfg["mode"],metrics(total),flush=True)
    return candidates,calibrators,diagnostics


def validate(run,device,diagnostic=False,expanded_root=None,feature_index=None):
    if device!="cuda":
        raise ValueError("Existing Singing V3 baseline replay requires the staged CUDA runtime")
    if any((run/name).exists() for name in ("validation.json","locked.json","validation-decode-counts.json")):
        raise FileExistsError("Validation results already frozen")
    net,meta,lex=load(run,device)
    rows,snapshot,context=evaluation_context(meta,"validation",expanded_root,feature_index)
    if meta.get("expanded_context") and diagnostic:
        raise ValueError("Expanded test requires eligible validation; diagnostic test disabled")
    hashes=source_hashes(run,context) if context is not None else source_hashes(run)
    if len(rows)!=12:
        raise ValueError("Expected 12 validation songs")
    records=list(validation_cases(rows,net,lex,snapshot) if context is not None else validation_cases(rows,net,lex))
    if len(records)!=12 or sorted(r[0] for r in records)!=sorted(str(r["id"]).zfill(3) for r in rows):
        raise ValueError("Incomplete validation replay")
    baseline=Counter()
    for sid,base,ref,ev in records:
        baseline.update(assessment(base,ref))
    print("V4 validation baseline",metrics(baseline),flush=True)
    candidates,calibrators,diagnostics=validation_candidates(records,lex,baseline,CONFIGS,THRESHOLDS)
    ok=[r for r in candidates if r["eligible"]]
    def rank(r):
        v=r["metrics"]
        return (v["cer"],v["severe_unchecked"],v["unchecked_miss_pct"],
                v["check_pct"],-v["joint100_pct"])
    def diagnostic_rank(r):
        # Minimize normalized safety violations before ranking target
        # accuracy. This is chosen entirely on validation.
        m0=metrics(baseline);m1=r["metrics"]
        violation=sum(max(0.,v) for v in (
            (m1["cer"]-m0["cer"])*4,
            (m1["check_pct"]-m0["check_pct"]),
            (m0["joint100_pct"]-m1["joint100_pct"])*2,
            (m1["severe_unchecked"]-m0["severe_unchecked"])*.5,
            (m1["unchecked_miss_pct"]-m0["unchecked_miss_pct"])*2))
        return (violation,*rank(r))
    chosen=min(ok,key=rank) if ok else min(candidates,key=diagnostic_rank)
    if context is not None:
        _,_,current=evaluation_context(meta,"validation",expanded_root,feature_index)
        if current!=context or source_hashes(run,current)!=hashes:
            raise ValueError("Dataset or baseline changed during validation")
    else:
        hashes=source_hashes(run)
    v3_pub=json.loads((V3/"locked.json").read_text())["selection"]["counts"]
    report=dict(split="validation",baseline=dict(baseline),baseline_metrics=metrics(baseline),
                previous_published_oof_metrics=metrics(v3_pub),
                candidates=candidates,selection=chosen,eligible=bool(ok),
                hashes=hashes,manifest=snapshot["manifest_sha256"],
                evaluated_songs=len(records),calibration="leave-one-song-out",
                calibrator=calibrators[chosen["config_index"]],
                diagnostic=bool(not ok and diagnostic))
    if context is not None:
        report["dataset_context"]=context
    # Separate aggregate diagnostic artifact; never overwrite historical locks or reports.
    diagnostic_path=run/"validation-decode-counts.json"
    save_json(dict(schema=1,split="validation",hashes=hashes,
                   evaluated_songs=len(records),configs=diagnostics),diagnostic_path)
    report["decode_counts_artifact"]={"file":diagnostic_path.name,"sha256":sha256(diagnostic_path)}
    save_json(report,run/"validation.json")
    lock=dict(schema=1,selected_on="validation",eligible=bool(ok),
              diagnostic=bool(not ok and diagnostic), selection=chosen,
              model=calibrators[chosen["config_index"]],hashes=hashes,
              validation=sha256(run/"validation.json"))
    if context is not None:
        lock["dataset_context"]=context
    save_json(lock,run/"locked.json")
    print("V4 validation selected",bool(ok),chosen["metrics"],chosen["gates"],flush=True)
    return lock


def frozen(run,diagnostic,expanded_root=None,feature_index=None):
    lock=json.loads((run/"locked.json").read_text())
    # Reject ineligible candidate before verifying any test context or cache.
    if not lock["eligible"] and ("dataset_context" in lock or not (diagnostic and lock["diagnostic"])):
        raise ValueError("No eligible V4 validation candidate; test blocked")
    if (lock["selected_on"]!="validation"
            or lock["validation"]!=sha256(run/"validation.json")):
        raise ValueError("V4 frozen selection changed")
    report=json.loads((run/"validation.json").read_text())
    if (lock["selection"]!=report["selection"] or lock["model"]!=report["calibrator"]
            or lock["eligible"]!=report["eligible"] or lock["diagnostic"]!=report["diagnostic"]):
        raise ValueError("Locked calibration differs from validation result")
    explicit="dataset_context" in lock or expanded_root is not None or feature_index is not None
    if explicit:
        meta=torch.load(run/"model.pt",map_location="cpu",weights_only=True)
        _,_,context=evaluation_context(meta,"validation",expanded_root,feature_index)
        if context!=lock.get("dataset_context") or context!=report.get("dataset_context"):
            raise ValueError("Frozen dataset context changed")
        if lock["hashes"]!=source_hashes(run,context):
            raise ValueError("V4 frozen selection changed")
    elif lock["hashes"]!=source_hashes(run):
        raise ValueError("V4 frozen selection changed")
    return lock


def wav_audio(row):
    with wave.open(str(row["path"]),"rb") as f:
        if f.getparams()[:3]!=(1,2,16000):
            raise ValueError("Invalid staged training WAV")
        audio=np.frombuffer(f.readframes(f.getnframes()),"<i2").astype(np.float32)/32768
    return audio


def foreground_hidden(row,encoder,device):
    p=cache_path(row,CACHE)
    if p.exists():
        return torch.from_numpy(np.load(p))
    # Fresh feature extraction from the exact held-out WAV, not from
    # external media or any test transcript, and only after lock verification.
    return features(separate(wav_audio(row),device),encoder).cpu()


def apply(base,raw,fg,net,lex,lock):
    a,b,p=evidence(net,raw,fg,base,lex)
    selected=lock["selection"]
    got,matrix=design(base,a,b,p,selected["config"],lex)
    return calibrate(got,risk(lock["model"],matrix),selected["threshold"],base)


def test(run,device,diagnostic=False,expanded_root=None,feature_index=None):
    lock=frozen(run,diagnostic,expanded_root,feature_index)
    if (run/"test.json").exists() or (run/"test-exports").exists():
        raise FileExistsError("V4 test output already exists")
    net,meta,lex=load(run,device)
    rows,snapshot,context=evaluation_context(meta,"test",expanded_root,feature_index)
    if context!=lock.get("dataset_context"):
        raise ValueError("Frozen test dataset changed")
    if len(rows)!=12:
        raise ValueError("Expected 12 frozen test songs")
    baseline_lock()
    known=json.loads((V3/"test/summary.json").read_text())
    if known["lock"]!=sha256(V3/"locked.json"):
        raise ValueError("V3 live regression changed")
    totals={"baseline":Counter(),"v4":Counter()};songs={}
    dest=run/"test-exports";dest.mkdir(exist_ok=False)
    encoder=None;exports=0
    for r in rows:
        sid=str(r["id"]).zfill(3)
        base=json.loads((V3/"test/refined"/(sid+".json")).read_text())
        ref=make_reference(r,snapshot)
        old=assessment(base,ref)
        if any(old[k]!=known["songs"][sid]["refined"][k] for k in
               ("errors","chars","check","lines","hit100","hit50","severe_unchecked")):
            raise ValueError("V3 regression baseline drift "+sid)
        audit_export(V3/"test/refined",sid,old)
        x=torch.from_numpy(np.load(cache_path(r)))
        if not cache_path(r,CACHE).exists() and encoder is None:
            encoder=frontend(device)
        y=foreground_hidden(r,encoder,device)
        got=apply(base,x,y,net,lex,lock)
        m=assessment(got,ref)
        export({"baseline":base,"v4":got},dest,sid)
        exports+=audit_export(dest/"baseline",sid,old)+audit_export(dest/"v4",sid,m)
        songs[sid]={"baseline":old,"v4":m,"corrected_lines":got["v4"]["corrected_lines"],
                    "moved_lines":got["v4"]["moved_lines"]}
        totals["baseline"].update(old);totals["v4"].update(m)
        print("V4 test",sid,metrics(m),flush=True)
    old,new=totals["baseline"],totals["v4"]
    gates,relative=eligibility(old,new)
    goals=aspirations(new)
    result=dict(split="test",benchmark="fixed 12-song historical regression; not new blind holdout",
                validation_eligible=lock["eligible"],diagnostic_only=not lock["eligible"],
                release_eligible=bool(lock["eligible"] and relative and all(goals.values())),
                relative_gate=relative,gates=gates,aspirations=goals,
                totals={k:dict(v) for k,v in totals.items()},
                metrics={k:metrics(v) for k,v in totals.items()},songs=songs,
                lock=sha256(run/"locked.json"),exports={"files":24,"events":exports})
    save_json(result,run/"test.json")
    with (run/"comparison.csv").open("x",encoding="utf-8-sig",newline="") as f:
        fieldnames=["id","baseline_cer","v4_cer","baseline_check","v4_check",
                    "baseline_joint100","v4_joint100","baseline_severe_unchecked",
                    "v4_severe_unchecked","corrected_lines","moved_lines"]
        writer=csv.DictWriter(f,fieldnames=fieldnames);writer.writeheader()
        for sid,v in songs.items():
            row=dict(id=sid,corrected_lines=v["corrected_lines"],moved_lines=v["moved_lines"])
            for k in ("baseline","v4"):
                row[k+"_cer"]=metrics(v[k])["cer"]
                row[k+"_check"]=v[k]["check"]
                row[k+"_joint100"]=v[k]["hit100"]
                row[k+"_severe_unchecked"]=v[k]["severe_unchecked"]
            writer.writerow(row)
    print("V4 test result",result["metrics"],result["gates"],goals,flush=True)
    return result


def preview(run,device,media,output,diagnostic=False):
    if device!="cuda":
        raise ValueError("Singing V3 preview requires staged CUDA runtime")
    # Diagnostic preview is explicit, never the Studio default.
    lock=frozen(run,diagnostic)
    p,dest=inside(PROJECT,media),inside(PROJECT,output)
    if not dest.is_relative_to(PROJECT/"outputs") or dest.exists():
        raise ValueError("Choose a fresh output folder")
    net,meta,lex=load(run,device)
    timing,bundle,_=load_v3()
    from ..recognize import decode
    base=recognize(p,0,bundle)["singing"]
    audio=decode(p);encoder=frontend(device)
    x=features(audio,encoder);y=features(separate(audio,device),encoder)
    base=v3_apply(base,x,timing,bundle,baseline_lock())
    got=apply(base,x,y,net,lex,lock)
    dest.mkdir(exist_ok=False)
    export({"baseline":base,"v4":got},dest,"preview")


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("validation","test","preview"))
    p.add_argument("--run",type=Path,default=DEFAULT)
    p.add_argument("--expanded-root",type=Path)
    p.add_argument("--feature-index",type=Path)
    p.add_argument("--device",choices=("cpu","cuda"),default="cuda")
    p.add_argument("--diagnostic-failed-validation",action="store_true")
    p.add_argument("--media",type=Path)
    p.add_argument("--output",type=Path)
    args=p.parse_args(argv)
    with ComputeLock():
        run=checked_run(args.run)
        torch.set_num_threads(4)
        if args.action=="validation":
            return validate(run,args.device,args.diagnostic_failed_validation,args.expanded_root,args.feature_index)
        if args.action=="test":
            return test(run,args.device,args.diagnostic_failed_validation,args.expanded_root,args.feature_index)
        if args.expanded_root or args.feature_index:
            p.error("Explicit dataset candidates support validation/test only, not preview")
        if not args.media or not args.output:
            p.error("Provide --media and --output")
        return preview(run,args.device,args.media,args.output,args.diagnostic_failed_validation)


if __name__=="__main__":
    main()
