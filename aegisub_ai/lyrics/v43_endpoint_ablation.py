"""#68 preregistered fixed endpoint-side attribution using existing #43 model."""
import argparse
from collections import Counter
from copy import deepcopy
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import shutil
import time

import numpy as np
import torch

from ..backend.manager import ComputeLock
from ..checkpoints import label_digest,sha256
from ..workspace_guard import PROJECT,inside
from ..v2.review import reasons
from . import v4_boundary_benchmark as bb
from . import v4_boundary_predictor as bp
from . import v4_boundary_sensitivity as sensitivity
from . import v43_protocol as vp
from . import v43_scoring as sc
from .v4_coverage import PhraseWindow

OUT=Path("outputs/training-v4/phase4-v43-endpoint")
HIST=Path("outputs/training-v4/phase2-boundary-predictor/run1")
MODEL_SHA=vp.MODEL_RECEIPTS["boundary43"]
STAGE="68-endpoint"
MODES=("B0","B1","B2","B3")
SIDES={"B0":(False,False),"B1":(True,False),"B2":(False,True),"B3":(True,True)}
GIB=1024**3
TIMEOUT=3600


def read(path):
    return json.loads(inside(PROJECT,path).read_text(encoding="utf-8-sig"))


def file(path):
    p=inside(PROJECT,path)
    if not p.is_file():
        raise FileNotFoundError("Required local input unavailable")
    return p


def rel(path):
    return inside(PROJECT,path).relative_to(PROJECT).as_posix()


def checked(path,expected):
    p=file(path)
    if sha256(p)!=expected:
        raise ValueError("Historical input receipt differs")
    return p


def folder(attempt):
    if attempt not in (1,2):
        raise ValueError("Only registered initial attempt or technical retry")
    return inside(PROJECT,OUT/f"attempt-{attempt:02}")


def validation_rows():
    """Metadata-only selection; resolve/cache/hash only original validation rows."""
    identities,_,_,_=vp.metadata_only()
    lineage=read(bb.audit.CORPUS/"lineage.json")
    snap=lineage["legacy_snapshot"]
    manifest=read(bb.DATA/"manifest.json")
    expected={str(v["id"]):v for v in snap["splits"]["validation"]}
    root=inside(PROJECT,bb.DATA)
    rows=[]
    for raw in manifest:
        if raw["split"]!="validation":
            continue
        sid=str(raw["id"])
        e=expected.get(sid)
        expanded=identities.get(sid)
        if (e is None or expanded is None or expanded["split"]!="validation"
                or e["audio"]!=raw["sha256"] or e["group"]!=str(raw["group"])
                or expanded["audio"]!=e["audio"] or expanded["labels"]!=e["labels"]):
            raise ValueError("Original validation metadata differs")
        path=inside(PROJECT,root/raw["wav"].replace("\\","/"))
        if not path.is_relative_to(root) or path.suffix.lower()!=".wav":
            raise ValueError("Unapproved validation path")
        # The WAV is never opened. Only the derived validation label path
        # and already staged cached feature receipt will be consumed.
        rows.append(dict(raw,path=path,manifest_sha256=snap["manifest_sha256"]))
    if len(rows)!=12 or {str(r["id"]) for r in rows}!=set(expected):
        raise ValueError("Expected exactly twelve validation rows")
    index={str(v["id"]):v for v in read(bb.FEATURES)}
    return rows,snap,index


def guard(row,allowed):
    if row.get("split")!="validation" or (str(row.get("id")),row.get("sha256")) not in allowed:
        raise ValueError("Refuse non-original-validation data access")


def source_matches(path,expected):
    data=file(path).read_bytes()
    lf=data.replace(b"\r\n",b"\n")
    return expected in {hashlib.sha256(v).hexdigest() for v in (data,lf,lf.replace(b"\n",b"\r\n"))}


def source_manifest(commit):
    if not isinstance(commit,str) or len(commit)!=40 or any(c not in "0123456789abcdef" for c in commit):
        raise ValueError("Expected exact base Git SHA")
    paths=[Path(__file__)]
    paths += [Path(__file__).with_name(n+".py") for n in (
        "v43_protocol","v43_scoring","v4_boundary_predictor","v4_boundary_benchmark",
        "v4_boundary_labels","v4_boundary_sensitivity","v4_coverage","v4_oracle",
        "v4_diagnostics_replay","v4_eval","timing_eval","timing_refine",
        "singing_live","singing","singing_eval","segment","segment_eval","segment_train",
        "sequence_train","foreground","encoder","recognition_v2","recognition_v2_eval")]
    paths += [PROJECT/"aegisub_ai"/n for n in
              ("checkpoints.py","workspace_guard.py","backend/manager.py","ass.py","v2/units.py",
               "v2/review.py","v2/network.py","v2/recovery.py","v2/onset_eval.py","v2/align.py",
               "v2/automatic.py","v2/duration.py","v2/confidence.py")]
    return dict(schema_version=1,stage=STAGE,commit=commit,
                files={rel(p):sha256(file(p)) for p in paths})


def validate_historical_payload(historic,previous_protocol,training):
    """Require the exact #43 writer-shaped aggregate/protocol/training schema."""
    if (historic.get("schema_version")!=1 or historic.get("split")!="validation"
            or historic.get("validation_songs")!=12 or historic.get("e0_parity") is not True
            or historic.get("test_scored") is not False or historic.get("production_changed") is not False
            or set(historic.get("variants",{}))!={"baseline","endpoint","split_merge"}
            or historic.get("training")!=training or training.get("model_sha256")!=MODEL_SHA):
        raise ValueError("Historical endpoint aggregate/training writer schema differs")
    if (previous_protocol.get("schema_version")!=1 or previous_protocol.get("seed")!=vp.SEED
            or previous_protocol.get("test_scored") is not False
            or previous_protocol.get("policy")!=bp.POLICY
            or not isinstance(previous_protocol.get("source_hashes"),dict)):
        raise ValueError("Historical endpoint protocol writer schema differs")
    geometry=historic.get("source_aggregate_receipts")
    if not isinstance(geometry,dict) or set(geometry)!={"control","expanded"}:
        raise ValueError("Historical baseline geometry receipts unavailable")
    for arm,item in geometry.items():
        if set(item)!={"aggregate_sha256","private_sha256"}:
            raise ValueError("Historical geometry receipt schema differs")
        vp.require_sha(item["aggregate_sha256"]);vp.require_sha(item["private_sha256"])
    for mode in ("baseline","endpoint"):
        row=historic["variants"][mode]
        if (not isinstance(row.get("counts"),dict) or not isinstance(row.get("boundaries"),dict)
                or not isinstance(row["boundaries"].get("endpoint_events"),dict)
                or not isinstance(row["boundaries"].get("assignment"),dict)
                or not isinstance(row["boundaries"].get("variants",{}).get("B0",{}).get("counts"),dict)):
            raise ValueError("Historical geometry writer schema differs")
    return True

def input_manifest(protocol_sha):
    vp.verify_registration(vp.DEFAULT,protocol_sha)
    rows,snap,index=validation_rows()
    allowed={(str(r["id"]),r["sha256"]) for r in rows}
    historic=read(checked(HIST/"aggregate.json",vp.PINS[(HIST/"aggregate.json").as_posix()]))
    previous_protocol=read(checked(HIST/"protocol.json",vp.PINS[(HIST/"protocol.json").as_posix()]))
    historical_training=read(checked(HIST/"training.json",vp.PINS[(HIST/"training.json").as_posix()]))
    validate_historical_payload(historic,previous_protocol,historical_training)
    pins={rel(HIST/"model.pt"):sha256(checked(HIST/"model.pt",MODEL_SHA))}
    def add(path,expected=None):
        p=checked(path,expected) if expected is not None else file(path)
        pins[rel(p)]=sha256(p)
    for name in ("aggregate.json","protocol.json","training.json"):
        p=HIST/name
        add(p,vp.PINS[p.as_posix()])
    for name,expected in previous_protocol["source_hashes"].items():
        if name.startswith("aegisub_ai/"):
            if not source_matches(name,expected):
                raise ValueError("Historical recognizer/boundary source changed beyond newline conversion")
        else:
            # These are historical model/lock/metadata paths, not heldout data.
            add(name,expected)
    # Pin the exact historical baseline-window projections; no raw test
    # path enters this list. The private files are only used later for
    # permitted validation-time geometry/identity parity.
    for arm,receipts in historic["source_aggregate_receipts"].items():
        if arm not in ("control","expanded"):
            raise ValueError("Unexpected historical arm")
        for name,key in (("aggregate.json","aggregate_sha256"),("private.json","private_sha256")):
            add(sensitivity.SOURCE/arm/name,receipts[key])
    for p in (bb.FEATURES,bb.DATA/"manifest.json",bb.audit.CORPUS/"lineage.json",sensitivity.DEST/"aggregate.json"):
        add(p,vp.PINS[p.as_posix()])
    for p in (bb.SEGMENT_PARENT,bb.RUN/"readings.json",bb.RUN/"paired/validation.json"):
        add(p)
    for row in rows:
        guard(row,allowed)
        sid=str(row["id"]).zfill(3)
        expected=index[str(row["id"])]
        if expected["audio"]!=row["sha256"]:
            raise ValueError("Validation cache identity differs")
        add(row["path"].with_suffix(".labels.jsonl"),label_digest(snap,row))
        add(bb.cache_path(row,bb.MIXED),expected["mixed"])
        add(bb.cache_path(row,bb.FOREGROUND),expected["foreground"])
        for p in (bb.RECOVERY/"validation"/(sid+".json"),bb.RECOVERY/"validation"/(sid+".npz"),
                  bb.RECOVERY/"validation-retry"/(sid+".json"),bb.RUN/"validation"/(sid+".json")):
            add(p)
    bb.ev.baseline_lock()
    return dict(schema_version=1,stage=STAGE,split="validation",protocol_sha256=protocol_sha,
                validation_identity_sha256=vp.digest(snap["splits"]["validation"]),files=pins,
                model_retrained=False,raw_wav_opened=False,test_features_read=False)


def prepare(attempt,protocol_sha,commit):
    vp.verify_registration(vp.DEFAULT,protocol_sha)
    dest=folder(attempt)
    if dest.exists():
        raise FileExistsError("Use fresh attempt output")
    src=source_manifest(commit)
    inputs=input_manifest(protocol_sha)
    if src!=source_manifest(commit):
        raise ValueError("Stage source changed during receipt")
    dest.mkdir(parents=True,exist_ok=False)
    vp.write_json(dest/"source-receipt.json",src)
    vp.write_json(dest/"input-receipt.json",inputs)
    return dict(stage=STAGE,source_receipt_sha256=vp.digest(src),input_receipt_sha256=vp.digest(inputs),
                validation_inputs=12,no_inference=True)


def ledger_open(attempt,protocol_sha,source_sha,input_sha):
    led=inside(PROJECT,vp.attempt_dir(vp.DEFAULT,STAGE))
    item,_=vp.load_canonical(led/f"{attempt:02}-start.json")
    if ((led/f"{attempt:02}-result.json").exists() or item["stage"]!=STAGE
            or item["attempt"]!=attempt or item["protocol_sha256"]!=protocol_sha
            or item["source_receipt_sha256"]!=source_sha or item["input_receipt_sha256"]!=input_sha
            or item["planned_rows"]!=vp.STAGES[STAGE]["rows"]):
        raise ValueError("No matching preregistered open stage")


def disabled(cs,reason):
    return dict(original_cs=cs,proposal_cs=None,accepted_cs=cs,reason=reason,
                current_score=None,proposal_score=None,second_best_score=None)


def pick_trace(p,channel,cs,lo,hi):
    """Trace precisely the historical feasible-grid score/selection policy."""
    result=disabled(cs,"no_feasible_grid")
    cfg=bp.POLICY
    lo=max(lo,cs-cfg["radius_cs"],0)
    hi=min(hi,cs+cfg["radius_cs"],2*(len(p)-1))
    if lo>hi:
        return result
    candidates=list(range((lo+1)//2,hi//2+1))
    if not candidates:
        return result
    best=max(candidates,key=lambda t:(float(p[t,channel]),-abs(2*t-cs),-t))
    score=float(p[best,channel])
    current=bp._score(p,channel,cs)
    second=max((float(p[t,channel]) for t in candidates if t!=best),default=None)
    result["current_score"]=current
    result["proposal_score"]=score
    result["second_best_score"]=second
    if 2*best==cs:
        result["reason"]="incumbent_best"
        return result
    result["proposal_cs"]=2*best
    if score<cfg["min_prob"]:
        result["reason"]="score_below_floor"
    elif score-current<cfg["min_gain"]:
        result["reason"]="gain_below_floor"
    else:
        result["accepted_cs"]=2*best
        result["reason"]="accepted"
    if result["accepted_cs"]!=bp._pick(p,channel,cs,lo,hi):
        raise ValueError("Endpoint trace changed historical pick")
    return result


def source_links(result):
    """Slot and source lineage, never lyric similarity for identity."""
    links=[]
    for line in result["lines"]:
        ids=line.get("source_indices")
        if ids is None:
            ids=[line["source_index"]] if "source_index" in line else []
        links.append(tuple(ids) if isinstance(ids,(tuple,list)) and ids
                     and all(type(i) is int and i>=0 for i in ids) else None)
    return links


def input_windows(result):
    return [{"phrase_id":f"p{i}","start_cs":l["start"],"end_cs":l["end"]}
            for i,l in enumerate(result["lines"])]


def _fallback_records(records):
    for r in records:
        for k in ("start","end"):
            s=r[k]
            if s["accepted_cs"]!=s["original_cs"]:
                s["accepted_cs"]=s["original_cs"]
                s["reason"]="invalid_rebuild_fallback"


def intervene(result,p,mode):
    """Only registered endpoint-side switches, with original #43 operation order."""
    if mode not in SIDES:
        raise ValueError("Unregistered endpoint mode")
    start_on,end_on=SIDES[mode]
    records=[]
    if mode!="B0" and (p is None or p.ndim!=2 or p.shape[1]!=2 or not len(p)
            or not np.isfinite(p).all() or np.any((p<0)|(p>1))):
        raise ValueError("Malformed inference probabilities")
    initially_valid=bp.valid_result(result)
    lines=deepcopy(result["lines"])
    for i,line in enumerate(lines):
        oa,ob=line["start"],line["end"]
        rec=dict(phrase_id=f"p{i}",start=disabled(oa,"disabled"),end=disabled(ob,"disabled"))
        records.append(rec)
        if mode=="B0":
            continue
        if not initially_valid:
            for k,on in zip(("start","end"),(start_on,end_on)):
                if on:rec[k]["reason"]="invalid_incumbent"
            continue
        if line.get("recovered"):
            for k,on in zip(("start","end"),(start_on,end_on)):
                if on:rec[k]["reason"]="recovered_protected"
            continue
        w=line["words"]
        prev=lines[i-1]["end"] if i else 0
        nxt=lines[i+1]["start"] if i+1<len(lines) else result["duration"]
        if start_on:
            rec["start"]=pick_trace(p,0,oa,prev,w[0]["end"]-bp.POLICY["min_word_cs"])
        if end_on:
            rec["end"]=pick_trace(p,1,ob,w[-1]["start"]+bp.POLICY["min_word_cs"],nxt)
        a,b=rec["start"]["accepted_cs"],rec["end"]["accepted_cs"]
        if a==oa and b==ob:
            continue
        trial=deepcopy(line)
        trial["words"][0]["start"]=a
        trial["words"][-1]["end"]=b
        bp._finalize(trial)
        trial_result=dict(result,lines=[*lines[:i],trial,*lines[i+1:]])
        if trial["end"]-trial["start"]<bp.POLICY["min_line_cs"] or not bp.valid_result(trial_result):
            for k in ("start","end"):
                s=rec[k]
                if s["accepted_cs"]!=s["original_cs"]:
                    s["accepted_cs"]=s["original_cs"]
                    s["reason"]="invalid_trial_fallback"
            continue
        lines[i]=trial
    changed=any(s["accepted_cs"]!=s["original_cs"] for r in records for s in (r["start"],r["end"]))
    if changed:
        try:
            out=bp._rebuild(result,lines)
        except (KeyError,ValueError):
            out=None
        if (out is None or not bp.valid_result(out) or bp._tokens(out["lines"])!=bp._tokens(result["lines"])
                or source_links(out)!=source_links(result)):
            _fallback_records(records)
            out=result
    else:
        out=result
    if len(out["lines"])!=len(result["lines"]):
        raise ValueError("Endpoint switch changed grouping")
    for i,(old,new) in enumerate(zip(result["lines"],out["lines"],strict=True)):
        rec=records[i]
        if (new["start"]!=rec["start"]["accepted_cs"] or new["end"]!=rec["end"]["accepted_cs"]
                or not start_on and old["start"]!=new["start"] or not end_on and old["end"]!=new["end"]):
            raise ValueError("Opposite input endpoint or trace changed")
        if old.get("recovered") and (old["start"]!=new["start"] or old["end"]!=new["end"]):
            raise ValueError("Recovered line changed")
    return out,records


def operation_counts(records):
    counts=Counter()
    for row in records:
        for k in ("start","end"):
            s=row[k]
            proposed=s["proposal_cs"] is not None and s["proposal_cs"]!=s["original_cs"]
            accepted=s["accepted_cs"]!=s["original_cs"]
            if accepted and (not proposed or s["accepted_cs"]!=s["proposal_cs"]):
                raise ValueError("Unreconciled endpoint acceptance")
            counts[f"{k}_proposed"]+=int(proposed)
            counts[f"{k}_accepted"]+=int(accepted)
            counts[f"{k}_rejected"]+=int(proposed and not accepted)
            counts[f"{k}_no_proposal"]+=int(not proposed)
            counts[f"{k}_reason:{s['reason']}"]+=1
    return counts


def persistent_predictions(base,variant,pre,mode):
    """Retain fixed prediction identity only when slot and source lineage agree."""
    if len(base["lines"])!=len(variant["lines"]) or len(pre["lines"])!=len(base["lines"]):
        raise ValueError("Fixed grouping changed after recognition")
    bl,vl,pl=(source_links(v) for v in (base,variant,pre))
    rows=[]
    for i,(a,b) in enumerate(zip(base["lines"],variant["lines"],strict=True)):
        # B0's own identity is always p{i}; a candidate needs same source
        # linkage as both baseline and fixed input to claim persistence.
        trackable=(mode=="B0" or pl[i] is not None and pl[i]==bl[i]==vl[i])
        rows.append(dict(phrase_id=f"p{i}" if trackable else f"untracked-{mode}-{i}",
                         baseline_phrase_id=f"p{i}" if trackable else None,
                         trackable=trackable,start_cs=b["start"],end_cs=b["end"],
                         review=bool(b["review"]),
                         start_delta_cs=b["start"]-a["start"] if trackable else None,
                         end_delta_cs=b["end"]-a["end"] if trackable else None))
    return rows


def _valid_score_row(sid,group,result,ref):
    counts=bb.assessment(result,ref)
    sc.validate_totals(counts,expected=None)
    flagged=[[l["start"],l["end"]] for l in result["lines"] if l["review"]]
    duration=result["duration"]
    sc.interval_union(flagged,duration)
    return dict(song_id=sid,group_id=group,duration_cs=duration,counts=counts,flagged_intervals=flagged)


def report_row(sid,group,base,pre,candidate,ref,mode,records,elapsed,fallback):
    score=_valid_score_row(sid,group,candidate,ref)
    predictions=persistent_predictions(base,candidate,pre,mode)
    by_id={r["baseline_phrase_id"]:r for r in predictions if r["trackable"]}
    if len(records)!=len(predictions):
        raise ValueError("Endpoint trace/final cohort drift")
    counts=operation_counts(records)
    for i,r in enumerate(records):
        q=by_id.get(r["phrase_id"])
        r.update(final_start_cs=q["start_cs"] if q else None,
                 final_end_cs=q["end_cs"] if q else None,trackable=q is not None)
    counts["final_trackable"]+=len(by_id)
    counts["final_untrackable"]+=len(predictions)-len(by_id)
    counts["final_start_moved"]+=sum(v["start_delta_cs"] not in (None,0) for v in predictions)
    counts["final_end_moved"]+=sum(v["end_delta_cs"] not in (None,0) for v in predictions)
    counts["post_pipeline_fallback"]+=int(fallback)
    counts["invalid_final_songs"]+=int(not bp.valid_result(candidate))
    counts["actual_pipeline_changed_songs"]+=int(any(v["start_delta_cs"] not in (None,0)
                                                    or v["end_delta_cs"] not in (None,0) for v in predictions))
    reason_counts=Counter()
    for line in candidate["lines"]:
        codes=reasons(line)
        if any(not isinstance(v,str) or sc.REASON_CODE.fullmatch(v) is None for v in codes):
            raise ValueError("Unapproved aggregate review reason code")
        reason_counts.update(codes)
    return dict(**score,predictions=predictions,movements=records,operations=dict(counts),
                review_reason_counts=dict(reason_counts),stage_seconds=elapsed)


def totals(rows):
    counts=Counter()
    for r in rows:
        counts.update(r["counts"])
    sc.validate_totals(dict(counts),fixed_lines=sc.FIXED_LINES)
    return dict(counts)


def windows_from_rows(rows,reference_rows,historical):
    result=[]
    for row,refs,hist in zip(rows,reference_rows,historical,strict=True):
        preds=tuple(sorted((PhraseWindow(v["phrase_id"],v["start_cs"],v["end_cs"])
                            for v in row["predictions"]),key=lambda v:v.phrase_id))
        result.append(sensitivity.SongWindows(refs,preds,hist.chars))
    return result


def compare_historical(counts,boundaries,hist,mode):
    if counts!=hist["counts"]:
        raise ValueError("Historical endpoint-side count parity failed")
    if (boundaries["endpoint_events"]!=hist["boundaries"]["endpoint_events"]
            or boundaries["assignment"]!=hist["boundaries"]["assignment"]
            or boundaries["variants"]["B0"]["counts"]!=hist["boundaries"]["variants"]["B0"]["counts"]):
        raise ValueError("Historical endpoint event/assignment parity failed")


def contrast(counts):
    return {k:dict(B1_minus_B0=counts["B1"][k]-counts["B0"][k],
                   B2_minus_B0=counts["B2"][k]-counts["B0"][k],
                   B3_minus_B0=counts["B3"][k]-counts["B0"][k],
                   interaction=counts["B3"][k]-counts["B1"][k]-counts["B2"][k]+counts["B0"][k])
            for k in ("errors","check","hit100","hit50","severe_unchecked","unchecked_misses")}


def load_boundary():
    path=checked(HIST/"model.pt",MODEL_SHA)
    meta=torch.load(path,map_location="cpu",weights_only=True)
    if (meta.get("schema_version")!=1 or meta.get("manifest_sha256")!=bb.MANIFEST_SHA
            or meta.get("feature_index_sha256")!=bb.FEATURE_SHA or meta.get("policy")!=bp.POLICY):
        raise ValueError("Existing #43 predictor provenance mismatch")
    model=bp.BoundaryNet()
    model.load_state_dict(meta["state"])
    center=meta["center"].numpy()
    scale=meta["scale"].numpy()
    if (center.shape!=(bp.INPUT_DIM,) or scale.shape!=(bp.INPUT_DIM,)
            or not np.isfinite(center).all() or not np.isfinite(scale).all() or np.any(scale<=0)):
        raise ValueError("Malformed existing predictor normalization")
    return model.eval(),center,scale


def _preflight():
    if (shutil.disk_usage(PROJECT).free<15*GIB or not torch.cuda.is_available()
            or torch.cuda.mem_get_info()[0]<4*GIB or "RTX 3070" not in torch.cuda.get_device_name()):
        raise RuntimeError("Registered hardware/resource preflight failed")


def _elapsed(start):
    if time.monotonic()-start>TIMEOUT:
        raise TimeoutError("Registered endpoint comparison timeout")


def evaluate(start):
    rows,snapshot,index=validation_rows()
    allowed={(str(r["id"]),r["sha256"]) for r in rows}
    historic=read(checked(HIST/"aggregate.json",vp.PINS[(HIST/"aggregate.json").as_posix()]))
    original,input_receipts=sensitivity.verified_input()
    if input_receipts!=historic["source_aggregate_receipts"]:
        raise ValueError("Historical baseline geometry input receipt differs")
    model,center,scale=load_boundary()
    timing,bundle,_=bb.load_timing()
    previous,boundary,meta=bb.old_validation_model(snapshot)
    lock=bb.ev.baseline_lock()
    if bundle[1].get("provenance")!=snapshot:
        raise ValueError("Serving recognizer metadata differs")
    cases={}
    for sid,row,prev,x,y,segments,scores,prior,ref in bb.validation_inputs(
            rows,snapshot,index,previous,boundary,meta):
        guard(row,allowed)
        if sid in cases:
            raise ValueError("Duplicate validation input")
        got,seconds=bb.measured(lambda:bb.apply_locked_recognizer(
            prev,x,y,segments,scores,prior,timing,bundle,lock))
        if not bp.valid_result(got):
            raise ValueError("Historical baseline invalid")
        refs,_=bb.reference_windows(row,snapshot)
        cases[sid]=dict(group=str(row["group"]),prev=prev,x=x,y=y,segments=segments,scores=scores,
                        prior=prior,reference=ref,refs=tuple(sorted(refs,key=lambda w:w.phrase_id)),
                        base=got,base_seconds=seconds)
        _elapsed(start)
    if len(cases)!=12:
        raise ValueError("Expected complete twelve-song validation replay")
    ordered=sorted(cases.items())
    reports={m:[] for m in MODES}
    reference_rows=[c["refs"] for _,c in ordered]
    for historical,(sid,c) in zip(original,ordered,strict=True):
        if historical.references!=c["refs"] or historical.predictions!=bb.windows(c["base"]):
            raise ValueError("Exact historical baseline window identity drift")
        pre=c["prev"];base=c["base"]
        _,records=intervene(pre,None,"B0")
        reports["B0"].append(report_row(sid,c["group"],base,pre,base,c["reference"],"B0",
                                         records,c["base_seconds"],False))
    baseline_counts=totals(reports["B0"])
    baseline_windows=windows_from_rows(reports["B0"],reference_rows,original)
    baseline_boundaries,_=sensitivity.analyze(baseline_windows,split="validation",total_reference_chars=11786)
    compare_historical(baseline_counts,baseline_boundaries,historic["variants"]["baseline"],"B0")
    sensitivity._verify_b0(baseline_boundaries)
    # Compute shared frozen endpoint scores once per song, no retraining.
    for sid,c in ordered:
        p,seconds=bb.measured(lambda:bp.predict_boundary(model,center,scale,c["x"].numpy(),c["y"].numpy()))
        c["probs"]=p
        c["prediction_seconds"]=seconds
    boundaries={"B0":baseline_boundaries}
    count_rows={"B0":baseline_counts}
    song_windows={"B0":baseline_windows}
    # Historical B3 parity is a prerequisite before any new single-side
    # outcomes are evaluated; one paired comparison only.
    for mode in ("B3","B1","B2"):
        for sid,c in ordered:
            pre,base=c["prev"],c["base"]
            (changed,records),elapsed=bb.measured(lambda:intervene(pre,c["probs"],mode))
            if mode=="B3":
                old,_=bp.intervene(pre,c["probs"],"endpoint")
                if old!=changed:
                    raise ValueError("Opt-in B3 input intervention differs from original #43")
            fallback=False
            if changed is pre:
                candidate=base
            else:
                def call():
                    try:
                        return bb.apply_locked_recognizer(changed,c["x"],c["y"],c["segments"],
                            c["scores"],c["prior"],timing,bundle,lock)
                    except ValueError:
                        return None
                candidate,t=bb.measured(call)
                elapsed+=t
                if candidate is None or not bp.valid_result(candidate) or len(candidate["lines"])!=len(base["lines"]):
                    fallback=True
                    candidate=base
            if not bp.valid_result(candidate):
                raise ValueError("Invalid final endpoint output")
            reports[mode].append(report_row(sid,c["group"],base,pre,candidate,c["reference"],mode,
                                             records,elapsed+c["prediction_seconds"],fallback))
            _elapsed(start)
        count_rows[mode]=totals(reports[mode])
        song_windows[mode]=windows_from_rows(reports[mode],reference_rows,original)
        boundaries[mode],_=sensitivity.analyze(song_windows[mode],split="validation",total_reference_chars=11786)
        if mode=="B3":
            compare_historical(count_rows[mode],boundaries[mode],historic["variants"]["endpoint"],"B3")
            ops=Counter()
            for r in reports[mode]:ops.update(r["operations"])
            if ops["start_accepted"]!=48 or ops["end_accepted"]!=163:
                raise ValueError("Historical endpoint move counts drift")
    base_seconds=sum(v["stage_seconds"] for v in reports["B0"])
    if base_seconds<=0:
        raise ValueError("Undefined baseline stage timing")
    base_work=sc.review_workload(reports["B0"])
    result={}
    for mode in MODES:
        work=sc.review_workload(reports[mode])
        elapsed=sum(r["stage_seconds"] for r in reports[mode])
        ops=Counter();reason_counts=Counter()
        for r in reports[mode]:
            ops.update(r["operations"]);reason_counts.update(r["review_reason_counts"])
        result[mode]=dict(counts=count_rows[mode],metrics=bb.ev.metrics(count_rows[mode]),
                          workload=work,boundaries=boundaries[mode],
                          full_b5_errors=bb.all_pair_error(song_windows[mode]),
                          operations=dict(ops),review_reason_counts=dict(reason_counts),
                          stage_seconds=elapsed,stage_ratio=elapsed/base_seconds)
        if mode!="B0":
            result[mode]["shared_score"]=sc.score_counts(count_rows["B0"],count_rows[mode],
                fixed_windows=True,base_workload=base_work,new_workload=work,stage_admissible=False)
            result[mode]["paired_uncertainty"]=sc.paired_uncertainty(reports["B0"],reports[mode],fixed_windows=True)
    priv=[]
    for i,(sid,c) in enumerate(ordered):
        # Private timing projection only, no lyric or model evidence.
        priv.append(dict(song_id=sid,group_id=c["group"],duration_cs=c["base"]["duration"],
                         references=[asdict(w) for w in c["refs"]],
                         input_windows=input_windows(c["prev"]),
                         variants={m:reports[m][i] for m in MODES}))
    return dict(schema_version=1,split="validation",validation_songs=12,B0_B3_parity=True,
                variants=result,paired_integer_effects=contrast(count_rows),
                historical_source_aggregate_receipts=input_receipts,
                test_scored=False,production_changed=False,model_retrained=False,
                interpretation="exploratory repeated development attribution, not a candidate decision"),priv


def run(attempt,protocol_sha):
    started=time.monotonic()
    vp.verify_registration(vp.DEFAULT,protocol_sha)
    dest=folder(attempt)
    src,source_sha=vp.load_canonical(dest/"source-receipt.json")
    inputs,input_sha=vp.load_canonical(dest/"input-receipt.json")
    ledger_open(attempt,protocol_sha,source_sha,input_sha)
    if src!=source_manifest(src["commit"]) or inputs!=input_manifest(protocol_sha):
        raise ValueError("Preregistered stage receipt drift")
    if (dest/"aggregate.json").exists() or (dest/"private.json").exists():
        raise FileExistsError("Use fresh attempt output")
    with ComputeLock():
        _preflight()
        torch.manual_seed(vp.SEED)
        torch.cuda.manual_seed_all(vp.SEED)
        torch.cuda.reset_peak_memory_stats()
        result,private=evaluate(started)
        torch.cuda.synchronize()
        peak=int(torch.cuda.max_memory_allocated())
        hardware=dict(device=torch.cuda.get_device_name(),torch_version=str(torch.__version__),
                      cuda_version=torch.version.cuda,peak_allocated_bytes=peak,peak_le_4GiB=peak<=4*GIB)
        if peak>4*GIB:
            raise RuntimeError("Registered peak allocation exceeded")
    if src!=source_manifest(src["commit"]) or inputs!=input_manifest(protocol_sha):
        raise ValueError("Stage receipts changed after comparison")
    _elapsed(started)
    result.update(protocol_sha256=protocol_sha,source_receipt_sha256=source_sha,input_receipt_sha256=input_sha,
                  hardware=hardware,elapsed_seconds=time.monotonic()-started)
    vp.write_json(dest/"aggregate.json",result)
    vp.write_json(dest/"private.json",dict(schema_version=1,split="validation",protocol_sha256=protocol_sha,
                                             source_receipt_sha256=source_sha,input_receipt_sha256=input_sha,
                                             songs=private))
    return dict(stage=STAGE,B0_B3_parity=True,validation_songs=12,
                aggregate_sha256=sha256(dest/"aggregate.json"),private_sha256=sha256(dest/"private.json"))


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("command",choices=("prepare","run"))
    p.add_argument("--attempt",required=True,type=int,choices=(1,2))
    p.add_argument("--protocol-sha256",required=True)
    p.add_argument("--commit")
    a=p.parse_args(argv)
    try:
        if a.command=="prepare":
            if not a.commit:
                raise ValueError("Prepare requires actual source commit")
            result=prepare(a.attempt,a.protocol_sha256,a.commit)
        else:
            if a.commit:
                raise ValueError("Run uses frozen source receipt")
            result=run(a.attempt,a.protocol_sha256)
    except Exception as e:
        raise SystemExit("Endpoint attribution failed: "+type(e).__name__) from None
    print(json.dumps(result,sort_keys=True))


if __name__=="__main__":
    main()
