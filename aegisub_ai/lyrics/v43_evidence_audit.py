"""#72: Aggregate-only retrospective registered evidence audit.

Never reads or hashes raw/media/model/feature/test files or private traces.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import subprocess

from ..workspace_guard import PROJECT, inside
from ..checkpoints import sha256
from . import v43_protocol as vp
from . import v43_scoring as sc

STAGE="72-audit"
PROTOCOL_SHA="e16c469044c11ecf54edbf5671038209185fe2aa739eabeed73eba617923eec6"
BASE=Path("outputs/training-v4")
OUT=BASE/"phase4-v43-evidence-audit/attempt-01"
ARCHIVE=Path("outputs/agentloop-worktrees")
PRIOR=tuple(k for k in vp.STAGES if vp.STAGES[k]["issue"]<72)
EXPECTED_STATUS={
    "61-evidence":"complete","63-scorer":"complete","64-control":"complete",
    "64-expanded":"complete","65-coverage":"blocked","66-mapper":"deferred",
    "67-control":"deferred","67-expanded":"deferred","68-endpoint":"complete",
    "69-fixed-tails":"complete","70-guards":"deferred","71-EP-B4":"deferred",
    "71-EP-B5":"deferred"}
AGG63=sc.OUT/"aggregate.json"
AGG_HIST=sc.HISTORICAL
BOUNDARY=sc.BOUNDARY
CANDIDATE_RECEIPTS={
    "outputs/training-v4/control100/model.pt":vp.MODEL_RECEIPTS["Control100"],
    "outputs/training-v4/expanded108/model.pt":vp.MODEL_RECEIPTS["Expanded108"],
    "outputs/training-v4/control100/locked.json":vp.MODEL_RECEIPTS["Control100_lock"],
    "outputs/training-v4/expanded108/locked.json":vp.MODEL_RECEIPTS["Expanded108_lock"],
    "outputs/training-v4/phase2-boundary-predictor/run1/model.pt":vp.MODEL_RECEIPTS["boundary43"],
    "outputs/singing-v3/ctc.pt":vp.PARENT_SHA,
}
# Only filenames with explicit provenance authority may be rehashed. Hashes
# recorded *inside* an input manifest are NOT permission to open those files.
SAFE_METADATA={**vp.PINS, **{p:h for p,h in CANDIDATE_RECEIPTS.items() if p.endswith("/locked.json")}}
SOURCE_ROOTS={"aegisub_ai","tests","scripts","docs",".github"}
MODELS=("B0","B1","B2","B3")


def need(condition,message):
    if not condition: raise ValueError(message)


def _sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def checked_path(path):
    return inside(PROJECT,path)


def verify_file(path, expected):
    vp.require_sha(expected)
    p=checked_path(path)
    need(sha256(p)==expected,"Receipt digest mismatch")
    return p


def read_verified(path, expected):
    return json.loads(verify_file(path,expected).read_text(encoding="utf-8-sig"))


def receipt_map(raw):
    if isinstance(raw,list):
        need(all(isinstance(r,dict) and "path" in r and "sha256" in r for r in raw),
             "Invalid receipt manifest")
        out={r["path"]:r["sha256"] for r in raw}
        need(len(out)==len(raw),"Duplicate manifest path")
    else:
        need(isinstance(raw,dict),"Invalid receipt map")
        out=raw
    for path,digest in out.items():
        relative(path);vp.require_sha(digest)
    return out


def relative(path):
    p=PurePosixPath(path)
    need(not p.is_absolute() and ":" not in path and "\\" not in path and
         ".." not in p.parts and str(p)==path and bool(p.parts),"Noncanonical receipt path")
    return p


def manifests(stage,n):
    if stage in ("61-evidence","63-scorer"):
        prefix=vp.DEFAULT/"receipts"/stage
        return prefix/"source.json",prefix/"input.json",(
            Path("docs/V4_VALIDATION_DECISION_REPORT.md") if stage=="61-evidence" else AGG63)
    if stage.startswith("64-"):
        prefix=BASE/"phase4-v43-rewrite"/stage.split("-")[1]/f"attempt-{n:02}"
    elif stage=="65-coverage":
        prefix=BASE/"phase4-v43-coverage/run1"
    elif stage=="68-endpoint":
        prefix=BASE/"phase4-v43-endpoint"/f"attempt-{n:02}"
    elif stage=="69-fixed-tails":
        prefix=BASE/"phase4-v43-fixed-tails"/f"attempt-{n:02}"
    else:
        raise ValueError("No-attempt row has no manifests")
    return prefix/"source-receipt.json",prefix/"input-receipt.json",prefix/"aggregate.json"


def validate_stage(stage,records,protocol_sha):
    """Strict append-only sequence, registered row and retry accounting."""
    spec=vp.STAGES[stage]
    expected={"00-disposition.json"} if "00-disposition.json" in records else None
    def common(row):
        need(row.get("schema_version")==1 and row.get("stage")==stage and
             row.get("protocol_sha256")==protocol_sha,"Ledger stage/protocol differs")
        need(isinstance(row.get("reason"),str) and row["reason"].strip(),"Missing reason")
    if expected is not None:
        need(set(records)==expected,"Disposition plus actual attempt")
        d=records["00-disposition.json"];common(d)
        need(d["planned_rows"]==spec["rows"] and d["status"] in ("blocked","deferred"),
             "No-attempt disposition differs")
        return dict(status=d["status"],attempts=[],rows=spec["rows"],reason=d["reason"])
    attempts=[]
    prev=None
    for n in (1,2):
        sk,rk=f"{n:02}-start.json",f"{n:02}-result.json"
        if sk not in records:
            need(rk not in records and n!=1,"Missing attempt")
            break
        need(rk in records,"Unresolved prerequisite attempt")
        s,r=records[sk],records[rk];common(s);common(r)
        need(s["attempt"]==r["attempt"]==n and s["planned_rows"]==spec["rows"] and
             r["started_sha256"]==vp.digest(s) and s["previous_attempt_result_sha256"]==
             (vp.digest(prev["result"]) if prev else None),"Broken attempt chain")
        if n==2:
            need(spec["max_technical_retry"]==1 and prev["result"]["status"]=="technical_failure" and
                 prev["result"]["usable_outcome_accessed"] is False and
                 prev["start"]["input_receipt_sha256"]==s["input_receipt_sha256"],"Unregistered retry")
        for key in ("source_receipt_sha256","input_receipt_sha256"): vp.require_sha(s[key])
        need(type(r["usable_outcome_accessed"]) is bool and r["status"] in
             ("complete","blocked","technical_failure","deferred"),"Invalid recorded status")
        if r["artifact_sha256"] is not None: vp.require_sha(r["artifact_sha256"])
        need(r["status"]!="complete" or (r["artifact_sha256"] and r["usable_outcome_accessed"]),
             "Completed attempt missing usable artifact")
        prev=dict(start=s,result=r);attempts.append(prev)
    need(len(records)==2*len(attempts),"Unknown attempt file")
    return dict(status=prev["result"]["status"],attempts=attempts,rows=spec["rows"],
                reason=prev["result"]["reason"])


def ledger_index(protocol_sha):
    root=checked_path(vp.DEFAULT/"attempts")
    actual={p.name for p in root.iterdir() if p.is_dir()}
    need(set(PRIOR)<=actual and actual<=set(PRIOR)|{STAGE},"Missing prerequisite or unexpected stage")
    report={}
    for stage in PRIOR:
        folder=root/stage
        paths=sorted(folder.iterdir())
        need(all(p.is_file() for p in paths),"Unexpected ledger item")
        rows={};receipts={}
        for path in paths:
            rows[path.name],receipts[path.name]=vp.load_canonical(path)
        audit=validate_stage(stage,rows,protocol_sha)
        need(audit["status"]==EXPECTED_STATUS[stage],"Unexpected prerequisite disposition")
        audit["ledger_receipts"]=receipts
        report[stage]=audit
    return report


def source_receipt_files(manifest):
    return receipt_map(manifest.get("files",manifest.get("source_pins")))


def git_bytes(commit,path):
    if commit is None:return None
    need(len(commit)==40 and all(c in "0123456789abcdef" for c in commit),"Invalid base commit")
    proc=subprocess.run(["git","show",f"{commit}:{path}"],cwd=PROJECT,
                        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,check=False)
    return proc.stdout if proc.returncode==0 else None


def _source_evidence(raw,expected):
    if raw is None:return None
    if _sha_bytes(raw)==expected:return "exact"
    lf=raw.replace(b"\r\n",b"\n")
    if any(_sha_bytes(b)==expected for b in (lf,lf.replace(b"\n",b"\r\n"))):
        return "normalized_reconstruction"
    return None


def verify_sources(stage,manifest):
    files=source_receipt_files(manifest)
    base=manifest.get("commit",manifest.get("base",manifest.get("head")))
    if stage=="65-coverage":
        need(base is None,"Unexpected historical source format")
        base="b849b83596e0eecfb221056d19de0e10b609479c"
    need(isinstance(base,str) and len(base)==40 and all(c in "0123456789abcdef" for c in base),
         "Missing historical source base")
    # Distinguish bytes directly present from exact digest reproduced by EOL
    # conversion of a Git blob. No arbitrary source roots or raw artifacts.
    counts=Counter();unresolved=[];normalized=[]
    for key,expected in files.items():
        rel=relative(key)
        need(rel.parts[0] in SOURCE_ROOTS,"Non-source manifest entry")
        candidates=[]
        if stage=="65-coverage" and key=="aegisub_ai/lyrics/v43_component_coverage.py":
            candidates.append(BASE/"phase4-v43-coverage/run1/attempted-v43_component_coverage.py")
        for issue in (vp.STAGES[stage]["issue"],61,63,64,65,68,69):
            candidates.append(ARCHIVE/f"archive{issue}"/key)
        candidates.append(Path(key))
        evidence=[]
        for candidate in dict.fromkeys(candidates):
            p=checked_path(candidate)
            if p.is_file():
                status=_source_evidence(p.read_bytes(),expected)
                if status=="exact":
                    evidence.append("exact_local");break
                if status:evidence.append(status)
        if "exact_local" not in evidence:
            status=_source_evidence(git_bytes(base,key),expected)
            if status:evidence.append("exact_git" if status=="exact" else status)
        selected=next((v for v in ("exact_local","exact_git","normalized_reconstruction") if v in evidence),None)
        counts[selected or "unresolved"]+=1
        if selected is None:unresolved.append(key)
        elif selected=="normalized_reconstruction":normalized.append(key)
    return dict(base_commit=base,base_commit_from_manifest="commit" in manifest or "base" in manifest or "head" in manifest,
                files=len(files),counts=dict(counts),unresolved_source_paths=unresolved,
                normalized_source_paths=normalized)


def verify_inputs(stage,manifest,protocol,ids,ledger):
    if "stage" in manifest:need(manifest["stage"]==stage,"Input stage differs")
    if "schema_version" in manifest:need(manifest["schema_version"]==1,"Input schema differs")
    if "split" in manifest:need(manifest["split"]=="validation","Non-validation receipt")
    if "protocol_sha256" in manifest:need(manifest["protocol_sha256"]==PROTOCOL_SHA,"Wrong input protocol")
    for key in ("model_retrained","raw_wav_opened","test_features_read","raw_opened","test_scored"):
        if key in manifest:need(manifest[key] is False,"Input scope differs")
    pending={}
    extra=Counter()
    if stage=="61-evidence":
        need(manifest["original_aggregate_sha256"]==sc.HISTORICAL_SHA and
             manifest["original_report_sha256"]=="bc36628200eeb2c496f4578647fea8622d0814b4c39316b2ebcbcae80184d3e6",
             "Original documentation lineage differs")
        pending[AGG_HIST.as_posix()]=sc.HISTORICAL_SHA
        extra["historical_report_receipt_only"]+=1
    elif stage=="65-coverage":
        expected_labels={str(v["id"]).zfill(3):v["labels"] for v in ids.values() if v["split"]=="validation"}
        need(set(manifest["labels"])==set(expected_labels),"Validation label cohort differs")
        for sid,receipt in manifest["labels"].items():
            need(receipt["sha256"]==receipt["expected_sha256"]==expected_labels[sid],
                 "Validation label metadata differs")
            relative(receipt["path"])  # receipt only: never open label payload
        extra["label_metadata_identity_only"]+=len(expected_labels)
        for arm in ("control","expanded"):
            for kind,item in manifest["historical"][arm].items():
                pending[item["path"]]=item["sha256"]
    elif stage=="69-fixed-tails":
        ep=manifest["endpoint"]
        attempts=ledger["68-endpoint"]["attempts"]
        need(len(attempts)==1 and ep["attempt"]==1,"Endpoint attempt changed")
        s,r=attempts[0]["start"],attempts[0]["result"]
        need(ep["aggregate_sha256"]==r["artifact_sha256"] and ep["started_sha256"]==vp.digest(s)
             and ep["result_sha256"]==vp.digest(r) and all(ep[k]==s[k] for k in
             ("input_receipt_sha256","source_receipt_sha256")),"Endpoint ledger link changed")
        vp.require_sha(ep["private_sha256"]);extra["private_projection_receipt_only"]+=1
        pending.update(receipt_map(manifest["historical_aggregate_receipts"]))
    else:
        pending.update(receipt_map(manifest["files"]))
    if stage.startswith("64-"):
        arm=stage.split("-")[1]
        allowed=sorted((str(v["id"]),v["audio"]) for v in ids.values() if v["split"]=="validation")
        need(manifest["arm"]==arm and manifest["validation_identity_sha256"]==vp.digest(allowed),
             "Rewrite cohort differs")
        run="control100" if arm=="control" else "expanded108"
        mandatory=[f"outputs/training-v4/{run}/model.pt",f"outputs/training-v4/{run}/locked.json",
            "outputs/singing-v3/ctc.pt",f"outputs/data-expansion-v3/features-{'legacy' if arm=='control' else 'expanded'}.json"]
        need(all(p in pending for p in mandatory),"Missing candidate receipt")
    elif stage in ("65-coverage","68-endpoint"):
        need(manifest["validation_identity_sha256"]==protocol["holdout_snapshot_sha256"]["validation"],
             "Validation snapshot digest differs")
    if stage=="68-endpoint":
        need(all(p in pending for p in ("outputs/training-v4/phase2-boundary-predictor/run1/model.pt",
             "outputs/singing-v3/ctc.pt")),"Missing endpoint model receipt")
    for key,expected in pending.items():
        relative(key);vp.require_sha(expected)
        if key in SAFE_METADATA:
            need(expected==SAFE_METADATA[key],"Registered safe metadata pin differs")
            verify_file(key,expected);extra["direct_metadata_or_aggregate"]+=1
        elif key in CANDIDATE_RECEIPTS:
            need(expected==CANDIDATE_RECEIPTS[key],"Candidate identity receipt differs")
            extra["model_identity_receipt_only"]+=1
        else:
            # No raw/private/cache or test access of any kind, even hashing.
            extra["other_input_receipt_only"]+=1
    return dict(entries=sum(extra.values()),counts=dict(extra),
                note="Receipt file byte hash verified; only explicit safe metadata and aggregates rehashed. Other recorded inputs not independently re-opened.")


def collect_metadata(protocol_sha):
    need(protocol_sha==PROTOCOL_SHA,"Unknown registered protocol")
    protocol=vp.verify_registration(vp.DEFAULT,protocol_sha)
    ids,_,_,_=vp.metadata_only()
    ledger=ledger_index(protocol_sha)
    index={}
    for stage,entry in ledger.items():
        attempts=[]
        for a in entry["attempts"]:
            s,r=a["start"],a["result"]
            n=s["attempt"]
            source_path,input_path,artifact_path=manifests(stage,n)
            source=read_verified(source_path,s["source_receipt_sha256"])
            inputs=read_verified(input_path,s["input_receipt_sha256"])
            if "stage" in source:need(source["stage"]==stage,"Wrong source manifest")
            evidence=verify_sources(stage,source)
            input_info=verify_inputs(stage,inputs,protocol,ids,ledger)
            artifact=r["artifact_sha256"]
            if artifact is not None:
                verify_file(artifact_path,artifact)
            elif checked_path(artifact_path).exists():
                raise ValueError("Unregistered aggregate present")
            attempts.append(dict(attempt=n,status=r["status"],usable_outcome_accessed=r["usable_outcome_accessed"],
                source_receipt_sha256=s["source_receipt_sha256"],input_receipt_sha256=s["input_receipt_sha256"],
                artifact_sha256=artifact,artifact_available=artifact is not None,source_evidence=evidence,
                input_evidence=input_info,reason=r["reason"]))
        index[stage]=dict(status=entry["status"],registered_rows=entry["rows"],attempts=attempts,
            ledger_receipts=entry["ledger_receipts"],reason=entry["reason"])
    # #69 aggregate-level comparisons are valid; actual auxiliary stratum
    # boundaries differ from the original #62 declarations. Do not silently
    # treat the stratified findings as preregistered confirmation.
    source69=read_verified(manifests("69-fixed-tails",1)[0],index["69-fixed-tails"]["attempts"][0]["source_receipt_sha256"])
    return dict(protocol_sha256=protocol_sha,stages=index,
                documented_deviations=dict(stage69=dict(registered_strata=protocol["decision_protocol"]["fixed_pair_bins"],
                    measured_strata=source69["fixed_policy"],interpretation="Observed bins differ from registered IoU boundaries, durations and neighboring gaps; fixed-cohort overall results and guard risk thresholds remain descriptive, no positive guard recommendation")),
                split_metadata=dict(train_pairs=108,train_groups=104,validation_songs=12,
                    frozen_test_songs=12,holdout_snapshot_sha256=protocol["holdout_snapshot_sha256"]),
                model_identities_from_registered_receipts=protocol["model_receipts_from_historical_metadata"])


def quality_vector(counts):
    sc.validate_totals(counts)
    return tuple(sc.value(counts,s) for s in sc.METRIC_SPECS.values())


def vector_census(rows):
    groups={}
    for r in rows:
        v=quality_vector(r["counts"])
        groups.setdefault(v,[]).append(r["row"])
    return dict(rows=len(rows),distinct_vectors=len(groups),duplicates=len(rows)-len(groups),
                groups=[dict(vector=[str(v) if v is not None else None for v in key],rows=ids)
                        for key,ids in groups.items()])


def validate_paired(summary,score,group_count):
    """Audit existing aggregate estimates; no attempt to manufacture paired rows."""
    if not summary.get("available"):
        return dict(available=False,reason="Approved paired aggregate unavailable",metrics=None)
    need(summary["songs"]==12 and summary["groups"]==group_count and summary["seed"]==vp.SEED
         and summary["bootstrap_replicates"]==sc.BOOTSTRAP_REPS,"Paired cohort/resampling differs")
    need(set(summary["metrics"])==set(sc.ALL_SPECS),"Paired metrics differ")
    for k,row in summary["metrics"].items():
        expected=(score["metrics"] if k in sc.METRIC_SPECS else score["workload"]["metrics"])[k]
        need(row["full_comparison"]==expected,"Paired pooled comparison differs")
        macro,boot,loo=row["macro_song"],row["bootstrap"],row["leave_one_group_out"]
        for desc,n in ((macro,12),(loo,group_count if group_count>1 else 0)):
            need(desc["pairs_total"]==n and desc["pairs_defined"]+desc["undefined"]==n and
                 sum(desc[k] for k in ("better","same","worse"))==desc["pairs_defined"],
                 "Paired summary counts do not conserve")
        need(boot["replicates"]==sc.BOOTSTRAP_REPS and 0<=boot["defined_replicates"]<=boot["replicates"],
             "Bootstrap count invalid")
        interval=boot["percentile_95_improvement"]
        need((interval is None and boot["defined_replicates"]<boot["replicates"]) or
             (isinstance(interval,list) and len(interval)==2 and all(math.isfinite(v) for v in interval)
              and interval[0]<=interval[1] and boot["defined_replicates"]==boot["replicates"]),
             "Invalid bootstrap interval")
    return dict(summary,verification="Existing approved #68 aggregate: pooled/count parity verified; macro/bootstrap/LOO carried, not recomputed without paired source rows")


def read_stage(index,stage):
    attempts=index["stages"][stage]["attempts"]
    done=[r for r in attempts if r["status"]=="complete"]
    need(len(done)==1,"No unique completed aggregate")
    row=done[0]
    _,_,path=manifests(stage,row["attempt"])
    obj=read_verified(path,row["artifact_sha256"])
    if stage not in ("61-evidence","63-scorer"):
        need(obj.get("protocol_sha256")==PROTOCOL_SHA and
             all(obj.get(k)==row[k] for k in ("source_receipt_sha256","input_receipt_sha256")),
             "Aggregate registration mismatch")
    return obj


def actual_analysis(hist,prior,boundary,endpoint,tails,protocol):
    recomputed=sc.historical_reproduction(hist,boundary)
    need(recomputed==prior,"#63 historical aggregate recomputation drift")
    base=prior["stable_counts"]
    need(endpoint["split"]=="validation" and endpoint["validation_songs"]==12 and
         endpoint["B0_B3_parity"] is True and endpoint["test_scored"] is False and
         endpoint["production_changed"] is False and endpoint["model_retrained"] is False and
         set(endpoint["variants"])==set(MODELS),"Endpoint scope differs")
    erows=endpoint["variants"]
    need(erows["B0"]["counts"]==base and erows["B3"]["counts"]==boundary["variants"]["endpoint"]["counts"],
         "Shared historical baseline/endpoint counts differ")
    vectors=[dict(row=r["id"],counts=r["new_counts"]) for r in prior["rows"]]
    historical_census=vector_census(vectors)
    need((historical_census["rows"],historical_census["distinct_vectors"])==(52,11),"Historical census differs")
    out={}
    group_count=protocol["validation_groups"]
    for name in MODELS:
        r=erows[name];counts=r["counts"]
        score=sc.score_counts(base,counts,fixed_windows=True,base_workload=erows["B0"]["workload"],
                              new_workload=r["workload"],stage_admissible=False)
        if name!="B0":
            need(score==r["shared_score"],"Endpoint score/gate mismatch")
            paired=validate_paired(r["paired_uncertainty"],score,group_count)
        else:paired=dict(available=False,reason="Shared comparator, not intervention",metrics=None)
        need(not score["candidate_eligible"],"An attribution row is not a candidate")
        out[name]=dict(counts=counts,score=score,paired=paired,stage_ratio=r["stage_ratio"],
                       operations=r["operations"])
        vectors.append(dict(row="68:"+name,counts=counts))
    need(tails["validation_songs"]==12 and tails["split"]=="validation" and
         tails["test_scored"] is False and tails["production_changed"] is False and
         tails["new_inference"] is False and tails["fixed_baseline_pairs"]==349 and
         tails["reference_total"]==363 and tails["paired_evidence_complete"] is True and
         all(tails[k] is True for k in ("historical_B0_B3_rematched_parity",
             "independent_B0_B3_event_parity","independent_all_variant_rematched_parity")),
         "Fixed-pair diagnostic scope differs")
    trows={}
    for name in MODELS:
        r=tails["variants"][name];fixed=r["fixed"]
        for edge,comparison in fixed.items():
            need(comparison["expected_pairs"]==comparison["measured_pairs"]==349 and comparison["complete"],
                 "Fixed-pair denominator differs")
        trows[name]=dict(fixed=fixed,rematched=r["rematched"],rematch_churn=r["rematch_churn"],
                         endpoint_events=r["endpoint_events"])
    guards=tails["guard_risk_support"]
    need(set(guards)=={"EP-B4","EP-B5"} and not any(v["supported"] for v in guards.values()),
         "Unexpected guard support; do not silently defer")
    return dict(historical=dict(census=historical_census,excluded_oracle_rows=prior["excluded_oracle_rows"],
              paired_uncertainty=prior["paired_uncertainty"],candidate_count=0),
              combined_actual_vectors=vector_census(vectors),endpoints=out,fixed_tails=trows,
              risk_strata=tails["end_only_risk_strata"],guard_risk_support=guards,
              endpoint_integer_effects=endpoint["paired_integer_effects"])


def rewrite_analysis(obj,arm):
    need(obj["arm"]==arm and obj["split"]=="validation" and obj["historical_parity"] is True and
         obj["test_scored"] is False and obj["production_changed"] is False and obj["trained"] is False,
         "Rewrite diagnostic scope differs")
    c=obj["counts"];m=obj["matched"];live=obj["live"]
    expected=vp.protocol_definition()["expected_diagnostic_counts"][arm]
    need((c["phrases"],c["matches"],c["reference_chars"],c["incumbent_edits"],c["erroneous_incumbents"])==
         (507,131,3773,482,92),"Rewrite oracle denominator differs")
    need(c["survivors"]==expected["survivors"] and live["union"]["legal"]==expected["legal_union"] and
         c["surviving_edits"]==expected["surviving_oracle"] and
         live["sparse"]["rejected"]==expected["sparse_failures"] and
         m["sparse"]["legal_edits"]==expected["sparse_legal_oracle"] and
         m["sparse"]["eligible_edits"]==expected["eligible_oracle"] and
         m["sparse"]["legal_exact"]==expected["exact_legal"],"Rewrite diagnostic parity differs")
    for k in ("errors","chars","check","lines","hit100","units","severe_unchecked","unchecked_misses","unchecked"):
        need(obj["baseline_counts"].get(k)==vp.BASELINE[k],"Rewrite baseline changed")
    for mode in ("sparse","aligned","union"):
        need(live[mode]["legal"]+live[mode]["rejected"]==c["survivors"] and
             sum(obj["opportunity"][mode].values())==m[mode]["mapping_loss"] and
             c["surviving_edits"]<=m[mode]["legal_edits"]<=m[mode]["eligible_edits"],
             "Rewrite oracle accounting differs")
    target=vp.protocol_definition()["conditional_rules"]["mapper_target"][arm+"_legal_max"]
    upper=c["structural_edits_upper_bound"]
    need(upper is not None and type(upper) is int and upper>=0,"Invalid bounded mapper ceiling")
    return dict(kind="conditional_matched_oracle_not_actual",counts=c,legal=live,matched=m,
                legal_loss_attribution=obj["opportunity"],optimistic_legal_edits=m["sparse"]["legal_edits"]-upper,
                target_max_edits=target,target_not_reached_even_optimistically=m["sparse"]["legal_edits"]-upper>target)


def source_manifest(commit):
    need(isinstance(commit,str) and len(commit)==40 and all(c in "0123456789abcdef" for c in commit),
         "Exact base commit required")
    names=("v43_evidence_audit.py","v43_protocol.py","v43_scoring.py","v4_validation_decision.py","v4_eval.py")
    files={f"aegisub_ai/lyrics/{p}":sha256(checked_path(f"aegisub_ai/lyrics/{p}")) for p in names}
    files["tests/test_v43_evidence_audit.py"]=sha256(checked_path("tests/test_v43_evidence_audit.py"))
    return dict(schema_version=1,stage=STAGE,commit=commit,files=files)


def prepare(protocol_sha,commit):
    dest=checked_path(OUT)
    need(not dest.exists(),"Fresh audit destination required")
    src=source_manifest(commit)
    inputs=collect_metadata(protocol_sha)
    dest.mkdir(parents=True,exist_ok=False)
    vp.write_json(dest/"source-receipt.json",src);vp.write_json(dest/"input-receipt.json",inputs)
    return dict(source_receipt_sha256=vp.digest(src),input_receipt_sha256=vp.digest(inputs))


def run(protocol_sha):
    dest=checked_path(OUT)
    src,source_sha=vp.load_canonical(dest/"source-receipt.json")
    inputs,input_sha=vp.load_canonical(dest/"input-receipt.json")
    folder=checked_path(vp.DEFAULT/"attempts"/STAGE)
    start,_=vp.load_canonical(folder/"01-start.json")
    need(start["stage"]==STAGE and start["attempt"]==1 and start["protocol_sha256"]==protocol_sha and
         start["planned_rows"]==vp.STAGES[STAGE]["rows"] and
         start["source_receipt_sha256"]==source_sha and start["input_receipt_sha256"]==input_sha and
         not (folder/"01-result.json").exists(),"No matching open audit ledger")
    need(not (dest/"aggregate.json").exists() and not (dest/"REPORT.md").exists(),"Audit already exists")
    need(src==source_manifest(src["commit"]) and inputs==collect_metadata(protocol_sha),"Prospective audit inputs changed")
    # Outcomes may only be parsed *after* the open #72 attempt check above.
    old=read_verified(AGG_HIST,sc.HISTORICAL_SHA)
    boundary=read_verified(BOUNDARY,sc.BOUNDARY_SHA)
    prev=read_stage(inputs,"63-scorer")
    endpoint=read_stage(inputs,"68-endpoint");tails=read_stage(inputs,"69-fixed-tails")
    ids,_,_,_=vp.metadata_only()
    groups=len({v["group"] for v in ids.values() if v["split"]=="validation"})
    analysis=actual_analysis(old,prev,boundary,endpoint,tails,dict(validation_groups=groups))
    rewrite={arm:rewrite_analysis(read_stage(inputs,"64-"+arm),arm) for arm in ("control","expanded")}
    need(src==source_manifest(src["commit"]) and inputs==collect_metadata(protocol_sha),"Audit inputs changed during review")
    result=dict(schema_version=1,stage=STAGE,split="validation",protocol_sha256=protocol_sha,
        source_receipt_sha256=source_sha,input_receipt_sha256=input_sha,evidence_index=inputs,
        analysis=analysis,rewrite=rewrite,final_candidate_count=0,
        audit_status="completed; retain stable pending separate #73 decision",
        validation_reuse="12 repeated development songs, not independent generalization; ASR checkpoints fit training folds already, #43 fit 107 timed pairs, historical LOSO calibration not independent selection",
        exclusions=dict(coverage65="blocked, no persisted usable aggregate; in-memory outcome access cannot be ruled out; no retry",
            mapper66_67="conditional no-attempt deferral",guards70_71="conditional no-attempt deferral",
            stage73="pending separate registered aggregate decision"),
        new_inference=False,test_scored=False,production_changed=False,private_artifacts_opened=False)
    vp.write_json(dest/"aggregate.json",result)
    (dest/"REPORT.md").write_text(render_report(result),encoding="utf8")
    return dict(stage=STAGE,aggregate_sha256=sha256(dest/"aggregate.json"),
                historical_actual=52,endpoint_actual=4,candidate_count=0,test_scored=False)


def render_report(result):
    a=result["analysis"];rows=["# Issue #72 — Independent aggregate evidence audit","",
        "Scope: approved aggregate evidence, no replay, training, test access or production change.",
        "Historical 52 actual rows / 12 oracle rows / 11 distinct five-metric vectors; four new endpoint attribution rows including shared B0; equal vectors do not imply identical predictions.",
        f"Combined actual row count {a['combined_actual_vectors']['rows']}; distinct exact vectors {a['combined_actual_vectors']['distinct_vectors']}. No candidate eligible.",
        "", "## Ledger and reproducibility", "",
        "| Stage | Registered rows | Disposition | Attempts | Source files exact / normalized / unresolved | Input metadata directly rehashed / receipt-only |",
        "|---|---:|---|---:|---|---|"]
    for stage,r in result["evidence_index"]["stages"].items():
        if r["attempts"]:
            attempt=r["attempts"][-1];c=attempt["source_evidence"]["counts"];i=attempt["input_evidence"]
            sources=f"{c.get('exact_local',0)+c.get('exact_git',0)} / {c.get('normalized_reconstruction',0)} / {c.get('unresolved',0)}"
            direct=i["counts"].get("direct_metadata_or_aggregate",0)
            inputs=f"{direct} / {i['entries']-direct}"
        else:sources=inputs="N/A"
        rows.append(f"| {stage} | {len(r['registered_rows'])} | {r['status']} | {len(r['attempts'])} | {sources} | {inputs} |")
    rows.extend(["","Receipt-only is not independent verification of raw bytes; no private/raw/model/feature/test inputs were opened. Normalized reconstruction matches the recorded digest after line-ending conversion, not proof of archived exact bytes.",
        "Historical #61 is retrospective, not a prospectively measured stage. #65 blocked after a schema KeyError; no usable aggregate persisted, in-memory access cannot be ruled out; no retry. #66/#67 and #70/#71 deferred without attempts; #73 pending.",
        "", "## Actual endpoint comparison (not candidate selection)","",
        "| Policy | Edits/chars | CHECK/lines | Joint hits/units | Severe unchecked | Unchecked misses/units | Review units | Flagged interval union cs |",
        "|---|---:|---:|---:|---:|---:|---:|---:|"])
    for name,r in a["endpoints"].items():
        c=r["counts"];w=r["score"]["workload"]["after"]
        rows.append(f"| {name} | {c['errors']}/{c['chars']} | {c['check']}/{c['lines']} | {c['hit100']}/{c['units']} | {c['severe_unchecked']} | {c['unchecked_misses']}/{c['unchecked']} | {c['review_units']} | {w['unique_flagged_duration_cs']} |")
    rows.extend(["","Positive paired improvement means a favorable change. Pooled exact metrics were independently recalculated. Macro/group bootstrap/leave-one-group-out summaries are carried from approved #68 aggregate and checked against pooled metrics, not rerun on private song rows. Historical paired uncertainty unavailable.",
        "", "| Policy / metric | Pooled improvement | Macro | Better/same/worse | Group-bootstrap 95% | LOO min/max |",
        "|---|---:|---:|---|---|---|"])
    for name,r in a["endpoints"].items():
        if not r["paired"]["available"]:continue
        for metric in ("cer","check_pct","joint100_pct","unchecked_miss_pct","unique_flagged_duration_cs"):
            p=r["paired"]["metrics"][metric];m=p["macro_song"];l=p["leave_one_group_out"]
            rows.append(f"| {name} / {metric} | {p['full_comparison']['improvement']} | {m['mean_improvement']} | {m['better']}/{m['same']}/{m['worse']} | {p['bootstrap']['percentile_95_improvement']} | {l['minimum']} / {l['maximum']} |")
    rows.extend(["", "## Oracle diagnostics and adverse timing tails",""])
    for arm,r in result["rewrite"].items():
        rows.append(f"- {arm}: generated/surviving context not actual outcome; surviving edits {r['counts']['surviving_edits']}, sparse legal {r['matched']['sparse']['legal_edits']}, eligible {r['matched']['sparse']['eligible_edits']}; even optimistic {r['optimistic_legal_edits']} misses target {r['target_max_edits']}.")
    b2=a["endpoints"]["B2"]["counts"];b0=a["endpoints"]["B0"]["counts"]
    rows.append(f"- B2 isolated end CER change: {b2['errors']-b0['errors']:+} edits; both guard-risk checks unsupported. Do not combine failed interventions.")
    rows.extend(["","| Fixed-pair policy / edge | Improved / unchanged / worsened | Gross gain / harm ms | Worsened while >500 / >1000 / >2000ms |",
                 "|---|---|---|---|"])
    for name,r in a["fixed_tails"].items():
        for edge,p in r["fixed"].items():
            t=p["tail_transitions"]
            rows.append(f"| {name} / {edge} | {p['improved']}/{p['unchanged']}/{p['worsened']} | {p['gross_gain_ms']}/{p['gross_harm_ms']} | "+"/".join(str(t[k]["worsened_while_above"]) for k in ("500","1000","2000"))+" |")
    rows.append("\nFixed B0 pair tails are not rematched results; each edge uses 349 fixed pairs. #69 auxiliary stratum bins differ from preregistration: IoU inclusivity, duration cuts (200/500/1000 ms instead of 500/1000/3000 ms), neighboring gap cuts (0/200/500 ms instead of overlap/touching/1–8/9–45/>45 cs). These strata are exploratory, not preregistered confirmation. No guard passed its observed support check.")
    for guard,status in a["guard_risk_support"].items():rows.append(f"- {guard}: {status['reason']}.")
    rows.extend(["","## Decision limitations","",result["validation_reuse"]+". Repeated development exposure invalidates independent generalization claims. Fixed matched oracle denominators cannot be extrapolated to whole songs. Missing #65 paired evidence blocks rewrite recovery conclusion. No eligible intervention to advance; #73 remains separate.",""])
    return "\n".join(rows)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("command",choices=("prepare","run"));p.add_argument("--protocol-sha256",required=True)
    p.add_argument("--commit");a=p.parse_args(argv)
    if a.command=="prepare":
        if not a.commit:p.error("prepare requires exact base commit")
        result=prepare(a.protocol_sha256,a.commit)
    else:
        if a.commit:p.error("run uses frozen commit")
        result=run(a.protocol_sha256)
    print(json.dumps(result,sort_keys=True))


if __name__=="__main__":
    main()
