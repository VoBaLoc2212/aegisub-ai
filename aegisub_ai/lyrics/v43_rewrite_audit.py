"""Roadmap #60/#64: validation-only cached rewrite constraint attribution.

No new V4 model inference, hypothesis generation, mapper, training or test
access. Historical R0 proposal/eligibility records are immutable inputs;
one registered baseline replay per arm recovers the missing original units.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import time

import numpy as np
import torch

from ..backend.manager import ComputeLock
from ..checkpoints import check_source, label_digest, sha256
from ..workspace_guard import PROJECT, inside
from ..v2.network import labels
from ..v2.units import latin
from ..v2.onset_eval import read_segments
from . import v43_protocol as vp
from . import v4_decode as dec
from . import v4_diagnostics_replay as p0
from . import v4_eval as ev
from . import v4_ranking_benchmark as rb
from . import segment_eval as se
from . import timing_eval as te

OUT=Path("outputs/training-v4/phase4-v43-rewrite")
RANK_PRIVATE={
    "control":"a77ebc45a03c8f1bb21f475b4441d595e09b9403c567bb5d76eaf2aab7e7474b",
    "expanded":"539f02c93fa342ad435af512eb96e880c46d02c8f4cac7b7c5edaa2099d30ff3",
}
EXPECTED={
    "control":dict(survivors=1395,union_legal=285,sparse_failed=1111,surviving_edits=393,
                   sparse_exact=2,exact_blockers={"flag_only":2}),
    "expanded":dict(survivors=1416,union_legal=309,sparse_failed=1107,surviving_edits=390,
                    sparse_exact=3,exact_blockers={"flag_only":2,"delta_threshold":1}),
}
MODES={"sparse":("sparse_diagnostic",3),"aligned":("aligned_diagnostic",6)}


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def validation_rows(root, manifest, snapshot):
    """Select and verify *metadata* before constructing any data/cache path."""
    expected={str(x["id"]):x for x in snapshot["splits"]["validation"]}
    rows=[]
    for raw in manifest:
        if raw["split"]!="validation":
            continue # no path resolution, reads or hashing for other splits
        sid=str(raw["id"]);entry=expected.get(sid)
        if entry is None or entry["audio"]!=raw["sha256"] or entry["group"]!=str(raw["group"]):
            raise ValueError("Original validation identity differs")
        root=inside(PROJECT,root)
        path=inside(PROJECT,root/raw["wav"].replace("\\","/"))
        if not path.is_relative_to(root) or path.suffix.lower()!=".wav":
            raise ValueError("Unapproved validation file")
        rows.append({**raw,"path":path,"manifest_sha256":snapshot["manifest_sha256"]})
    if len(rows)!=12 or {str(r["id"]) for r in rows}!=set(expected):
        raise ValueError("Exactly the original twelve validation rows required")
    return rows


def guard_row(row, allowed):
    if row.get("split")!="validation" or (str(row.get("id")),row.get("sha256")) not in allowed:
        raise ValueError("Refuse non-original-validation or frozen-test data access")


def metadata():
    # No inventory()/provenance()/verify() functions that hash frozen WAVs.
    vp.metadata_only()
    lineage=read(inside(PROJECT,"outputs/data-expansion-v3/corpus/lineage.json"))
    manifest=read(inside(PROJECT,ev.DATA/"manifest.json"))
    snap=lineage["legacy_snapshot"]
    rows=validation_rows(ev.DATA,manifest,snap)
    allowed={(str(r["id"]),r["sha256"]) for r in rows}
    # Historical predecessor manifest metadata and checkpoints are also pinned
    # in the stage receipt; validation labels checked against frozen identities.
    old_manifest=read(inside(PROJECT,se.ROOT/"manifest.json"))
    return rows,manifest,snap,allowed,old_manifest


def _paths(arm, rows, allowed, old_rows):
    spec=p0.ARMS[arm];rank=rb.OUT/arm
    files=[rank/"aggregate.json",rank/"protocol.json",rank/"private.json",
           spec["run"]/"model.pt",spec["run"]/"locked.json",spec["run"]/"validation.json",
           spec["receipt"],p0.PARENT,
           Path("outputs/data-expansion-v3/corpus/lineage.json"),
           ev.DATA/"manifest.json",se.ROOT/"manifest.json",ev.V3/"timing.pt",
           ev.V3/"locked.json",ev.V3/"validation.json",ev.SINGING/"ctc.pt",
           ev.SINGING/"locked.json",ev.SINGING/"readings.json",ev.SINGING/"paired/validation.json",
           te.PREVIOUS/"evaluation/frozen.json",te.PREVIOUS/"ctc.pt",te.PREVIOUS/"boundary.pt",
           se.PARENT,se.ROOT/"ctc.pt",se.ROOT/"duration.json",se.RECOVERY/"selected.json",
           se.RECOVERY/"validation-recovery.json"]
    for row in rows:
        guard_row(row,allowed)
        sid=str(row["id"]).zfill(3)
        files.extend([row["path"].with_suffix(".labels.jsonl"),
            ev.cache_path(row),ev.cache_path(row,ev.CACHE),
            se.RECOVERY/"validation"/(sid+".json"),se.RECOVERY/"validation"/(sid+".npz"),
            se.RECOVERY/"validation-retry"/(sid+".json"),ev.SINGING/"validation"/(sid+".json")])
    for row in old_rows:
        guard_row(row,allowed)
        files.append(row["path"].with_suffix(".labels.jsonl"))
    return sorted({inside(PROJECT,p) for p in files})


def input_manifest(arm):
    rows,manifest,snap,allowed,old_manifest=metadata()
    old_rows=validation_rows(se.ROOT,old_manifest,snap)
    pins={p.relative_to(PROJECT).as_posix():sha256(p) for p in _paths(arm,rows,allowed,old_rows)}
    rank=rb.OUT/arm;spec=p0.ARMS[arm]
    def verify(path,expected):
        if pins[inside(PROJECT,path).relative_to(PROJECT).as_posix()]!=expected:
            raise ValueError("Historical input receipt differs")
    for name in ("aggregate.json","protocol.json"):
        verify(rank/name,vp.PINS[(rank/name).as_posix()])
    verify(rank/"private.json",RANK_PRIVATE[arm])
    verify(spec["run"]/"model.pt",spec["model_hash"])
    verify(spec["run"]/"locked.json",spec["lock_hash"])
    verify(spec["receipt"],spec["receipt_hash"])
    verify(p0.PARENT,p0.PARENT_HASH)
    lock=read(inside(PROJECT,spec["run"]/"locked.json"))
    verify(spec["run"]/"validation.json",lock["validation"])
    if lock.get("selected_on")!="validation" or lock.get("eligible") is not False:
        raise ValueError("Fixed ineligible validation lock differs")
    upstream=read(inside(PROJECT,spec["receipt"]))
    lookup={str(r["id"]):r for r in upstream}
    for row in rows:
        guard_row(row,allowed)
        item=lookup[str(row["id"])]
        if item["audio"]!=row["sha256"]:
            raise ValueError("Cached validation identity differs")
        verify(row["path"].with_suffix(".labels.jsonl"),label_digest(snap,row))
        verify(ev.cache_path(row),item["mixed"])
        verify(ev.cache_path(row,ev.CACHE),item["foreground"])
    for row in old_rows:
        verify(row["path"].with_suffix(".labels.jsonl"),label_digest(snap,row))
    ev.baseline_lock()
    return dict(schema_version=1,arm=arm,split="validation",files=pins,
                validation_identity_sha256=vp.digest(sorted(allowed)))


def source_manifest(commit):
    if len(commit)!=40 or any(c not in "0123456789abcdef" for c in commit):
        raise ValueError("Expected exact source Git SHA")
    # Bind actual working source, including directly imported legacy replay,
    # mapper and gate modules; no Git write or environment outside workspace.
    paths=[Path(__file__),*(Path(__file__).with_name(n+".py") for n in
        ("recognition_v2_char_sparse","v4_decode","v4_ranking_benchmark","v4_filter_benchmark",
         "v4_eval","timing_eval","timing_refine","singing_live","singing","singing_eval",
         "segment","segment_eval","segment_train","sequence_train","foreground","encoder",
         "v43_protocol","recognition_v2_eval","recognition_v2","v4_oracle")),
        *(PROJECT/"aegisub_ai"/n for n in ("checkpoints.py","ass.py","v2/units.py","v2/review.py",
                                          "v2/network.py","v2/recovery.py","v2/onset_eval.py"))]
    return dict(commit=commit,files={inside(PROJECT,p).relative_to(PROJECT).as_posix():sha256(inside(PROJECT,p))
                                     for p in paths})


def old_validation_metadata(old_manifest, snapshot, old_meta):
    """Verify predecessor identities from manifest/checkpoint metadata only."""
    actual=sha256(inside(PROJECT,se.ROOT/"manifest.json"))
    previous=old_meta.get("provenance")
    if previous is not None:
        if previous["manifest_sha256"]!=actual:
            raise ValueError("Predecessor manifest changed")
        for split,entries in previous["splits"].items():
            got={(str(r["id"]),str(r["group"]),r["sha256"]) for r in old_manifest if r["split"]==split}
            if got!={(str(x["id"]),str(x["group"]),x["audio"]) for x in entries}:
                raise ValueError("Predecessor metadata changed")
        if previous["splits"]["validation"]!=snapshot["splits"]["validation"]:
            raise ValueError("Predecessor validation identities changed")
    else:
        # Legacy metadata lacks label receipts: compare manifest and used/group
        # order, then validate exact original validation label hashes below.
        check_source(old_meta,old_manifest,{"manifest_sha256":actual},allow_legacy=True)
    old_rows=validation_rows(se.ROOT,old_manifest,snapshot)
    allowed={(str(r["id"]),r["sha256"]) for r in old_rows}
    for row in old_rows:
        guard_row(row,allowed)
        if sha256(row["path"].with_suffix(".labels.jsonl"))!=label_digest(snapshot,row):
            raise ValueError("Historical predecessor validation label changed")


@torch.inference_mode()
def baseline_stream():
    """Validation-only analogue of segment_eval.cases -> validation_stream."""
    rows,manifest,snap,allowed,old_manifest=metadata()
    timing,bundle,_=ev.load_v3()
    torch.set_num_threads(3) # Historical segment_eval.cases thread setting.
    net,meta=se.load_sequence(te.PREVIOUS/"ctc.pt","cuda")
    bm=torch.load(te.PREVIOUS/"boundary.pt",map_location="cpu",weights_only=True)
    if bm["base"]!=se.REVISION or bm["version"]!="line-boundary-1" or meta["parent_sha256"]!=sha256(se.PARENT):
        raise ValueError("Segment model lineage changed")
    check_source(meta,manifest,snap,allow_legacy=True)
    check_source(bm,manifest,snap,allow_legacy=True)
    old_meta=torch.load(se.ROOT/"ctc.pt",map_location="cpu",weights_only=True)
    old_validation_metadata(old_manifest,snap,old_meta)
    boundary=se.boundary_net()
    boundary.load_state_dict(bm["state"]);boundary.eval().cuda()
    prior=se.Prior(read(se.ROOT/"duration.json"),6.)
    cfg=read(se.RECOVERY/"selected.json")["config"]
    recovery=read(se.RECOVERY/"validation-recovery.json")
    reference_counts=next(x for x in recovery["runs"] if x["config"]==cfg)
    frozen=read(te.PREVIOUS/"evaluation/frozen.json")["config"]
    singing_net,singing_meta,lex,singing_cfg=bundle
    lock=ev.baseline_lock()
    for row in rows:
        guard_row(row,allowed)
        sid=str(row["id"]).zfill(3)
        path=se.RECOVERY/"validation"/(sid+".json")
        data=read(path);retry=read(se.RECOVERY/"validation-retry"/(sid+".json"))
        groups=[[u for u in l["units"] if u["kind"]=="text"]
                for l in labels(row,label_digest(snap,row))]
        refs=[u for g in groups for u in g]
        if data["sha256"]!=row["sha256"] or retry["sha256"]!=row["sha256"] or data["refs"]!=refs:
            raise ValueError("Historical cached reference differs")
        ref=(refs,sorted(g[0]["start_cs"] for g in groups if g),
                  sorted(g[-1]["end_cs"] for g in groups if g))
        with np.load(path.with_suffix(".npz"),allow_pickle=False) as f:
            scores,vad=f["scores"],f["prob"]
        result=se.recover_result(data["result"],scores,vad,retry["decoded"],cfg,prior=prior,onset_scale=1.9)
        counts=se.score(result,*ref)
        if any(counts[k]!=reference_counts["songs"][sid][k] for k in ("errors","hit100","check","lines","chars")):
            raise ValueError("Recovery validation parity failed")
        x=torch.from_numpy(np.load(ev.cache_path(row),allow_pickle=False))
        y=torch.from_numpy(np.load(ev.cache_path(row,ev.CACHE),allow_pickle=False))
        edges,support,_=se.acoustic_evidence(result,x,net,meta["vocab"],boundary,vad)
        prev=te.regroup(result,edges,support,frozen,"kf")
        _,segments=read_segments(ev.SINGING/"validation"/(sid+".json"),row)
        evidence=te.prepare(prev,x,y,singing_net,singing_meta["vocab"],segments,scores,prior)
        singing=te.combine(prev,evidence,scores,lex,singing_cfg,prior)
        yield sid,ev.v3_apply(singing,x,timing,bundle,lock),ref


def frozen_proposals(line, row):
    if ("".join(latin(w["text"]) for w in line["words"])!=row["baseline_text"]
            or line["start"]!=row["start"] or line["end"]!=row["end"]):
        raise ValueError("Historical baseline phrase differs")
    survivors=sorted((c for c in row["candidates"] if c["outcome"]=="survived"),key=lambda c:c["rank"])
    items=[]
    for rank,c in enumerate(survivors,1):
        if c["rank"]!=rank or "".join(c["units"])!=c["text"]:
            raise ValueError("Frozen F0 candidate rank or text differs")
        items.append(dict(units=c["units"],delta=c["delta"],min_delta=c["min_delta"],prob=c["prob"],
                          edit=c["edit"],ratio=c["ratio"],flag=line["review"],clip=c["clip"],
                          spans=c["spans"]))
    return survivors,items


def structural_rescue(line,candidate):
    """Necessary #66 shape only; not a legal mapper or proof of recovery."""
    old="".join(latin(w["text"]) for w in line["words"]);new=candidate["text"]
    if line.get("recovered") or not old or dec.cer_distance(old,new)!=1:
        return False
    if max(0,len(new)-len(old))*5>len(old):
        return False
    spans=candidate.get("spans");views=candidate.get("view_deltas")
    if (not isinstance(spans,list) or len(spans)!=len(new)
            or any(not isinstance(s,list) or len(s)!=2 or any(type(v) is not int for v in s)
                   or not 0<=s[0]<s[1] for s in spans)
            or any(x[1]>y[0] for x,y in zip(spans,spans[1:]))
            or not isinstance(views,list) or len(views)!=2
            or any(not isinstance(x,(int,float)) or not math.isfinite(x) or x<-.025 for x in views)):
        return False
    # A single edit is localized by definition; distinct repeated-character
    # alignments, neighborhood tokenization and timing capacity are unresolved.
    return True


def best(edits,survivors,incumbent,allowed):
    """Frozen deterministic oracle tie preference; incumbent then rank/text."""
    choices=[(incumbent,0,0,"",None)]
    for c in survivors:
        cid=c["candidate_id"]
        if cid in allowed:
            choices.append((edits[cid],1,c["rank"],c["text"],cid))
    value=min(choices)
    return value[0],value[-1]



def audit_song(base, previous, lex):
    trace=previous["sparse"]["trace"]
    if trace["phrases"]!=previous["aligned"]["trace"]["phrases"]:
        raise ValueError("Historical sparse/aligned candidate universes differ")
    scores={mode:{p["phrase_id"]:p for p in previous[mode]["score"]["private"]["phrases"]} for mode in MODES}
    if set(scores["sparse"])!=set(scores["aligned"]):
        raise ValueError("Historical matched subsets differ")
    counts=Counter();live={m:Counter() for m in (*MODES,"union")}
    reasons={m:Counter() for m in (*MODES,"union")}
    secondary={m:Counter() for m in MODES}
    matched={m:Counter() for m in (*MODES,"union")}
    opportunity={m:Counter() for m in (*MODES,"union")}
    exact=Counter();private=[]
    for i,(original,row) in enumerate(zip(base["lines"],trace["phrases"],strict=True)):
        if row["phrase_index"]!=i or row["phrase_id"]!=f"p{i}":
            raise ValueError("Frozen phrase order differs")
        line=dec.pre_calibration(original)
        survivors,items=frozen_proposals(line,row)
        ids={c["candidate_id"] for c in survivors}
        counts.update(phrases=1,survivors=len(ids))
        audit={};legal={};eligible={};why={}
        for mode,(historical,index) in MODES.items():
            cfg=ev.CONFIGS[index]
            prior=previous[mode]["subset_audit"][i]
            got=rb.candidate_audit(line,items,cfg,lex,i,"R0",diagnose=True)
            plain=rb.candidate_audit(line,items,cfg,lex,i,"R0")
            if [{k:v for k,v in a.items() if k!="diagnostic"} for a in got]!=plain or plain!=prior:
                raise ValueError("Exact historical R0 candidate audit parity failed")
            audit[mode]={c["candidate_id"]:a for c,a in zip(survivors,got,strict=True)}
            legal[mode]={cid for cid,a in audit[mode].items() if a["legal"]}
            eligible[mode]={cid for cid,a in audit[mode].items() if a["eligible"]}
            if not eligible[mode]<=legal[mode]:
                raise ValueError("Eligible candidates violate legal subset")
            old_decision=previous[mode]["trace"]["design_runs"][0]["phrases"][i]
            first=next((c["candidate_id"] for c in survivors if c["candidate_id"] in eligible[mode]),None)
            if old_decision["applied_candidate_id"]!=first:
                raise ValueError("Frozen R0 applied choice differs")
            why[mode]={cid:a["diagnostic"]["first_rejection"] for cid,a in audit[mode].items()}
            for cid,a in audit[mode].items():
                d=a["diagnostic"]
                if a["legal"]!=(d["first_rejection"] is None):
                    raise ValueError("Diagnostic first-rejection conservation failed")
                if not a["legal"]:reasons[mode][d["first_rejection"]]+=1
                secondary[mode].update(d["secondary_flags"])
            live[mode].update(legal=len(legal[mode]),eligible=len(eligible[mode]),
                              rejected=len(ids-legal[mode]),applied=int(first is not None))
        legal["union"]=legal["sparse"]|legal["aligned"]
        eligible["union"]=eligible["sparse"]|eligible["aligned"]
        why["union"]={cid:f'{why["sparse"][cid]}|{why["aligned"][cid]}' for cid in ids-legal["union"]}
        reasons["union"].update(why["union"].values())
        live["union"].update(legal=len(legal["union"]),eligible=len(eligible["union"]),
                             rejected=len(ids-legal["union"]))
        structural={c["candidate_id"] for c in survivors if c["candidate_id"] not in legal["sparse"]
                    and structural_rescue(line,c)}
        counts["structural_candidate_upper_bound"]+=len(structural)
        rs=scores["sparse"].get(row["phrase_id"])
        if rs is not None:
            ra=scores["aligned"][row["phrase_id"]]
            edits={c["candidate_id"]:c["edits"] for c in rs["candidates"]}
            if edits!={c["candidate_id"]:c["edits"] for c in ra["candidates"]} or any(cid not in edits for cid in ids):
                raise ValueError("Frozen matched candidate edit evidence differs")
            if any(rs[k]!=ra[k] for k in ("reference_id","reference_chars","incumbent_edits","surviving_min_edits")):
                raise ValueError("Frozen matched pair differs")
            inc=rs["incumbent_edits"]
            surv,sid=best(edits,survivors,inc,ids)
            if surv!=rs["surviving_min_edits"]:
                raise ValueError("Surviving oracle parity failed")
            counts.update(matches=1,reference_chars=rs["reference_chars"],incumbent_edits=inc,
                          erroneous_incumbents=int(inc>0),surviving_edits=surv)
            lo=best(edits,survivors,inc,legal["sparse"]|structural)[0]
            counts["structural_edits_upper_bound"]+=best(edits,survivors,inc,legal["sparse"])[0]-lo
            for mode in (*MODES,"union"):
                lmin,lid=best(edits,survivors,inc,legal[mode])
                emin,eid=best(edits,survivors,inc,eligible[mode])
                applied=scores[mode][row["phrase_id"]]["applied_edits"] if mode!="union" else None
                if not surv<=lmin<=emin or (applied is not None and emin>applied):
                    raise ValueError("Non-nested fixed oracle")
                lost=lmin-surv
                if lost:
                    if sid is None or sid in legal[mode] or not why[mode].get(sid):
                        raise ValueError("Unaccounted best-candidate legal loss")
                    opportunity[mode][why[mode][sid]]+=lost
                matched[mode].update(legal_edits=lmin,eligible_edits=emin,
                    legal_exact=int(inc>0 and lmin==0),eligible_exact=int(inc>0 and emin==0),
                    mapping_loss=lost,eligibility_loss=emin-lmin)
                if applied is not None:
                    matched[mode].update(applied_edits=applied,ordering_gap=applied-emin)
                if mode=="sparse" and inc>0 and lmin==0 and emin>0:
                    exact[audit[mode][lid]["eligibility_reason"]]+=1
        private.append(dict(phrase_id=row["phrase_id"],baseline=original,diagnostics=audit))
    for mode in live:
        if live[mode]["legal"]+live[mode]["rejected"]!=counts["survivors"] or sum(reasons[mode].values())!=live[mode]["rejected"]:
            raise ValueError("Candidate rejection counts do not conserve")
        if sum(opportunity[mode].values())!=matched[mode]["mapping_loss"]:
            raise ValueError("Matched legal-loss attribution does not conserve")
    return dict(counts=dict(counts),live={m:dict(x) for m,x in live.items()},
                reasons={m:dict(x) for m,x in reasons.items()},secondary={m:dict(x) for m,x in secondary.items()},
                matched={m:dict(x) for m,x in matched.items()},opportunity={m:dict(x) for m,x in opportunity.items()},
                sparse_exact_blockers=dict(exact)),private


def aggregate(rows,arm):
    def merge(seq):
        out=Counter()
        for row in seq:out.update(row)
        return dict(out)
    out={"counts":merge(r["counts"] for r in rows),
         "sparse_exact_blockers":merge(r["sparse_exact_blockers"] for r in rows)}
    for key in ("live","reasons","secondary","matched","opportunity"):
        out[key]={m:merge(r[key][m] for r in rows) for m in rows[0][key]}
    fixed=EXPECTED[arm];c=out["counts"];live=out["live"];m=out["matched"]
    if (len(rows)!=12 or c["phrases"]!=507 or c["matches"]!=131 or c["reference_chars"]!=3773
            or c["incumbent_edits"]!=482 or c["erroneous_incumbents"]!=92
            or c["survivors"]!=fixed["survivors"] or c["surviving_edits"]!=fixed["surviving_edits"]
            or live["union"]["legal"]!=fixed["union_legal"] or live["sparse"]["rejected"]!=fixed["sparse_failed"]
            or m["sparse"]["legal_edits"]!=475 or m["sparse"]["eligible_edits"]!=482
            or m["sparse"]["ordering_gap"]!=0 or m["aligned"]["ordering_gap"]!=0
            or m["sparse"]["legal_exact"]!=fixed["sparse_exact"]
            or out["sparse_exact_blockers"]!=fixed["exact_blockers"]):
        raise ValueError("Unexplained fixed #41 denominator or R0 decision drift")
    out["historical_parity"]=True
    return out


def folder(arm,attempt):
    if arm not in EXPECTED or attempt not in (1,2):
        raise ValueError("Unknown fixed arm/attempt")
    return inside(PROJECT,OUT/arm/f"attempt-{attempt:02}")


def prepare(arm,attempt,protocol,commit):
    vp.verify_registration(vp.DEFAULT,protocol)
    dest=folder(arm,attempt);dest.mkdir(parents=True,exist_ok=False)
    source=source_manifest(commit);inputs=input_manifest(arm)
    vp.write_json(dest/"source-receipt.json",source);vp.write_json(dest/"input-receipt.json",inputs)
    print(json.dumps(dict(source_receipt_sha256=vp.digest(source),input_receipt_sha256=vp.digest(inputs))))


def run(arm,attempt,protocol):
    started=time.monotonic();vp.verify_registration(vp.DEFAULT,protocol)
    dest=folder(arm,attempt)
    source,source_sha=vp.load_canonical(dest/"source-receipt.json")
    inputs,input_sha=vp.load_canonical(dest/"input-receipt.json")
    ledger=vp.attempt_dir(vp.DEFAULT,"64-"+arm)
    start,_=vp.load_canonical(ledger/f"{attempt:02}-start.json")
    if ((ledger/f"{attempt:02}-result.json").exists() or start["protocol_sha256"]!=protocol
            or start["source_receipt_sha256"]!=source_sha or start["input_receipt_sha256"]!=input_sha
            or start["stage"]!="64-"+arm or start["attempt"]!=attempt):
        raise ValueError("No matching registered open stage attempt")
    if source!=source_manifest(source["commit"]) or inputs!=input_manifest(arm):
        raise ValueError("Stage source/input receipt changed")
    if (dest/"aggregate.json").exists() or (dest/"private.json").exists():
        raise FileExistsError("Require fresh diagnostic output")
    if not torch.cuda.is_available() or torch.cuda.mem_get_info()[0]<4*(1024**3):
        raise RuntimeError("CUDA unavailable or below registered 4 GiB free minimum")
    prior=read(inside(PROJECT,rb.OUT/arm/"private.json"))["R0"]
    modes={m:prior[n] for m,(n,_) in MODES.items()}
    if len(modes["sparse"])!=12 or set(modes["sparse"])!=set(modes["aligned"]):
        raise ValueError("Expected original twelve-song R0 evidence")
    lex=read(ev.SINGING/"readings.json")["units"]
    rows=[];private=[];base_counts=Counter();seen=set()
    with ComputeLock():
        torch.set_num_threads(4);torch.manual_seed(931);torch.cuda.manual_seed_all(931)
        torch.cuda.reset_peak_memory_stats()
        for sid,base,ref in baseline_stream():
            if sid in seen or sid not in modes["sparse"]:
                raise ValueError("Validation stream differs")
            seen.add(sid);base_counts.update(ev.assessment(base,ref))
            agg,detail=audit_song(base,{m:x[sid] for m,x in modes.items()},lex)
            rows.append(agg);private.append(dict(song_id=sid,diagnostics=detail))
            if time.monotonic()-started>3600:
                raise TimeoutError("Registered experiment runtime exceeded")
        torch.cuda.synchronize()
        peak=int(torch.cuda.max_memory_allocated())
    if seen!=set(modes["sparse"]) or any(base_counts[k]!=v for k,v in p0.EXPECTED_BASE.items()):
        raise ValueError("Stable baseline replay differs")
    report=aggregate(rows,arm)
    if source!=source_manifest(source["commit"]) or inputs!=input_manifest(arm):
        raise ValueError("Stage source/input receipt changed during execution")
    report.update(schema_version=1,arm=arm,split="validation",protocol_sha256=protocol,
                  source_receipt_sha256=source_sha,input_receipt_sha256=input_sha,
                  baseline_counts=dict(base_counts),peak_allocated_gpu_bytes=peak,
                  elapsed_seconds=time.monotonic()-started,trained=False,test_scored=False,
                  production_changed=False,new_v4_inference=False)
    vp.write_json(dest/"private.json",private);vp.write_json(dest/"aggregate.json",report)
    print(json.dumps(dict(arm=arm,aggregate_sha256=sha256(dest/"aggregate.json"),historical_parity=True)))


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("command",choices=("prepare","run"))
    p.add_argument("--arm",required=True,choices=tuple(EXPECTED))
    p.add_argument("--attempt",required=True,type=int,choices=(1,2))
    p.add_argument("--protocol-sha256",required=True)
    p.add_argument("--commit")
    a=p.parse_args(argv)
    if a.command=="prepare":
        if not a.commit:p.error("prepare requires --commit")
        prepare(a.arm,a.attempt,a.protocol_sha256,a.commit)
    else:
        if a.commit:p.error("run uses frozen source receipt, not a new commit")
        run(a.arm,a.attempt,a.protocol_sha256)


if __name__=="__main__":
    main()
