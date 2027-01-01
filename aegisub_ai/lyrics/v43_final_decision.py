"""Final registered aggregate-only roadmap #60 decision (#73).

Verify only explicitly pinned public/aggregate/ledger receipts. No private
traces, model/media/feature bytes, frozen-test access or new inference.
"""
import argparse
from collections import Counter
from fractions import Fraction
import json
import math
from pathlib import Path
import subprocess

from ..workspace_guard import PROJECT,inside
from ..checkpoints import sha256
from . import v43_protocol as vp
from . import v43_scoring as sc

STAGE="73-decision"
PROTOCOL_SHA="e16c469044c11ecf54edbf5671038209185fe2aa739eabeed73eba617923eec6"
BASE=Path("outputs/training-v4")
OUT=BASE/"phase4-v43-final-decision/attempt-01"
A47=sc.HISTORICAL.as_posix()
R47=(sc.HISTORICAL.parent/"REPORT.md").as_posix()
PUBLIC47="docs/V4_VALIDATION_DECISION_REPORT.md"
A43=sc.BOUNDARY.as_posix()
A63=(sc.OUT/"aggregate.json").as_posix()
A64={arm:(BASE/"phase4-v43-rewrite"/arm/"attempt-01/aggregate.json").as_posix()
     for arm in ("control","expanded")}
A68=(BASE/"phase4-v43-endpoint/attempt-01/aggregate.json").as_posix()
A69=(BASE/"phase4-v43-fixed-tails/attempt-01/aggregate.json").as_posix()
A72=(BASE/"phase4-v43-evidence-audit/attempt-01/aggregate.json").as_posix()
S72=(Path(A72).parent/"source-receipt.json").as_posix()
I72=(Path(A72).parent/"input-receipt.json").as_posix()
P62=(vp.DEFAULT/"protocol.json").as_posix()
REG62=(vp.DEFAULT/"registration-receipt.json").as_posix()
ORIGINAL_REPORT_SHA="bc36628200eeb2c496f4578647fea8622d0814b4c39316b2ebcbcae80184d3e6"
PUBLIC_REPORT_SHA="d618e39e199142f442966807f6efaee516f3154d4d730c4fb42843e66a2d0627"
PINS={
    A47:"2d16f9763f866445065bcc42cbbc68d27a6acc784101c0066d32aa1706e6f80f",
    R47:ORIGINAL_REPORT_SHA,PUBLIC47:PUBLIC_REPORT_SHA,
    A43:"716cbb96d3f682c67c17d3c68742c7817b2b8c0ee5a4c433b0da81dee7b6fdea",
    A63:"43ee0f7ff56ae24a273ec7997e923163d95abbd2258f99c11634b4353a4e0623",
    A64["control"]:"d083d5fc430a4fc752180b4f69a8611441dff09ef85f4ba50051dfd3a6caca75",
    A64["expanded"]:"2517d3057efbffd5a636dad2af2f989ad97a031bc83759ad161b11a0448dfd5a",
    A68:"d59bb65bae77967bdbcfe3e75ce25050994da1aefa7030687e3e3710abf8618a",
    A69:"207add876c3e1c72db48a3dbec1c7f677e4330891012b9985779bd2c9db71af1",
    A72:"af3cc20e916800bd12c6f864563af2b3a8fed8e848738419046fb174befd6622",
    S72:"1de1724bb65d07c09dab66cd8069821b3f197c6b1c6a26cc8e50a920804931ce",
    I72:"c4a73bbc7fd380d2eb1c92b5e7eacbab56691a210a27ab621f8df5c0a1c8beee",
    P62:PROTOCOL_SHA,REG62:"98b1dbe835ee86f51eb973925562c5be010f86a472199890d0bc49d92fe5dc6d",
}
LEDGER={
    "61-evidence":{"01-start.json":"de366852e673f5f53d186dd06f37a7d65c03450eaedff05cf72f0f61543ceef8",
                   "01-result.json":"d97e81c88e9d73e38ce37e992c9c554d0b6951c758dd9baa5df4ac10d07d281b"},
    "63-scorer":{"01-start.json":"07b51e45e6ded8935ffdf376baae5a13c5b92b95d4341a023210cecf10f13f3f",
                 "01-result.json":"a99e5f131efcc6f2457b34e6f375d462210d988d0f2c5b0449e4c73f79695cf1"},
    "64-control":{"01-start.json":"f648e2bdae9d0416fc71e333cecf925848862dc77d4279d7e90edfd1c4c5f43b",
                  "01-result.json":"491562c4e65db59070d3a6867bab652be7e29fba89f4621d53184db3ce794d55"},
    "64-expanded":{"01-start.json":"09cecdc8be3bbcf67d57a53217e035e80d8cfdaf2d27fa8ceacba520883facec",
                   "01-result.json":"9d0351fb165afc4599393ad439bc56aa39fb619222a323b8f9e4892c8b7cdf47"},
    "65-coverage":{"01-start.json":"0b6aab65c8cdabfbb5b9ebfe217bc78c996ee38067290418473eb3788c15fe53",
                   "01-result.json":"ef41c9fcc25b6e897694d1f40dce08ac7f1675e86d78b389cafca1a131bdde28"},
    "66-mapper":{"00-disposition.json":"9649b08b4a7231161e8d49fe568f2f753f7b2eb29c4d9cdbc6324c05c6bdf493"},
    "67-control":{"00-disposition.json":"ed65254474cbfdbb6c685e618b6bc095345ee772410b8dae5059120de5aac637"},
    "67-expanded":{"00-disposition.json":"809e75b2a0bd8c87bf7117502a05c48e672f9d61c2db894e76deafe4df6e7b35"},
    "68-endpoint":{"01-start.json":"f578cf5e690ca95f793df4189bb0165b73164d3c3aa3e570f062bf0eea107519",
                   "01-result.json":"3ae207918f497793a2058df8ac2760d13b41418b5a65a84a15f3032e4a6bc8a3"},
    "69-fixed-tails":{"01-start.json":"3fedd3456e79ebd25c2a0a722b5f5be2289f4ccd19ebcad637524ba10273e582",
                      "01-result.json":"494b9aa88a5c48ca77972c25e1331fb1b48191247f557ed37f77571abad314a7"},
    "70-guards":{"00-disposition.json":"8934e6af9e6d774b75dbe3ebfe4e2ab95f82f92ada0d4fd59d3bbbf04699776e"},
    "71-EP-B4":{"00-disposition.json":"ff7c01968b29ae899135faac7566dec2574f088a59ea6492648cc7398256ddd2"},
    "71-EP-B5":{"00-disposition.json":"1f49d1db69b745a39a9d0df7480eed26d4b9ba9ed2599e806a177bf1756c7d8c"},
    "72-audit":{"01-start.json":"4446e325bf0d14a301f227734981bd52a7642b9dbd67a23c0ead26d1108dc78c",
                "01-result.json":"fa6e158f0f79b2eee6543c47c7c9bc819c342137785556e4248b1ff8b5110ad4"},
}
STATUS={stage:("deferred" if "00-disposition.json" in files else
               "blocked" if stage=="65-coverage" else "complete") for stage,files in LEDGER.items()}
ARTIFACT={"61-evidence":PUBLIC47,"63-scorer":A63,"64-control":A64["control"],
          "64-expanded":A64["expanded"],"68-endpoint":A68,"69-fixed-tails":A69,"72-audit":A72}
for _stage,_files in LEDGER.items():
    for _name,_sha in _files.items():
        PINS[(vp.DEFAULT/"attempts"/_stage/_name).as_posix()]=_sha
JSON_PINS={p for p in PINS if p.endswith(".json")}
SOURCE72_FILES={
    "aegisub_ai/lyrics/v43_evidence_audit.py","aegisub_ai/lyrics/v43_protocol.py",
    "aegisub_ai/lyrics/v43_scoring.py","aegisub_ai/lyrics/v4_validation_decision.py",
    "aegisub_ai/lyrics/v4_eval.py","tests/test_v43_evidence_audit.py",
}
MODES=("B0","B1","B2","B3")


def need(ok,message):
    if not ok:
        raise ValueError(message)


def verify_pin(path):
    """Only compiled-in approved paths. Never follow embedded input paths."""
    need(path in PINS,"Path is not in final-decision allowlist")
    p=inside(PROJECT,path)
    need(p.is_file(),"Missing required final-decision receipt")
    need(sha256(p)==PINS[path],"Final-decision receipt digest mismatch")
    return p


def read_pin(path):
    need(path in JSON_PINS,"Not an approved aggregate/metadata JSON receipt")
    p=verify_pin(path)
    return json.loads(p.read_text(encoding="utf-8-sig"))


def source_manifest(commit):
    need(isinstance(commit,str) and len(commit)==40 and all(c in "0123456789abcdef" for c in commit),
         "Exact base Git SHA required")
    files=[Path(__file__),Path(__file__).with_name("v43_scoring.py"),
           Path(__file__).with_name("v43_protocol.py"),Path(__file__).with_name("v4_eval.py"),
           Path(__file__).with_name("v4_validation_decision.py"),
           PROJECT/"tests/test_v43_final_decision.py"]
    return dict(schema_version=1,stage=STAGE,commit=commit,
                files={p.resolve().relative_to(PROJECT.resolve()).as_posix():sha256(inside(PROJECT,p))
                       for p in files},
                tie_rule="errors, absolute CHECK, descending joint hits, severe unchecked, exact unchecked miss ratio, row ID")


def input_manifest(protocol_sha):
    need(protocol_sha==PROTOCOL_SHA,"Not the registered final protocol")
    # This preparation hashes approved inputs only; it does not parse
    # any outcome, private geometry, weight bytes or heldout artifacts.
    for p in PINS:
        verify_pin(p)
    # Source manifest is permitted metadata, not an outcome. Check code
    # availability before registering the non-retryable decision stage.
    verify_audit_source(read_pin(S72))
    coverage=inside(PROJECT,BASE/"phase4-v43-coverage/run1/aggregate.json")
    need(not coverage.exists(),"Unexpected unregistered #65 outcome")
    return dict(schema_version=1,stage=STAGE,protocol_sha256=protocol_sha,
                split="validation",files=dict(PINS),private_or_model_opened=False,
                original_report_hash_only=True,coverage65_persisted_aggregate=False)


def prepare(protocol_sha,commit):
    dest=inside(PROJECT,OUT)
    need(not dest.exists(),"Fresh final-decision destination required")
    source=source_manifest(commit);inputs=input_manifest(protocol_sha)
    need(source==source_manifest(commit),"Source changed during preparation")
    dest.mkdir(parents=True,exist_ok=False)
    vp.write_json(dest/"source-receipt.json",source)
    vp.write_json(dest/"input-receipt.json",inputs)
    return dict(stage=STAGE,source_receipt_sha256=vp.digest(source),
                input_receipt_sha256=vp.digest(inputs),outcomes_parsed=False)


def ledger_open(protocol_sha,source_sha,input_sha):
    folder=inside(PROJECT,vp.DEFAULT/"attempts"/STAGE)
    row,_=vp.load_canonical(folder/"01-start.json")
    need(row["stage"]==STAGE and row["attempt"]==1 and row["protocol_sha256"]==protocol_sha
         and row["planned_rows"]==vp.STAGES[STAGE]["rows"]
         and row["source_receipt_sha256"]==source_sha and row["input_receipt_sha256"]==input_sha
         and row["previous_attempt_result_sha256"] is None
         and not (folder/"01-result.json").exists(),"No matching open final-decision ledger")


def load_ledger():
    result={}
    for stage,files in LEDGER.items():
        rows={n:read_pin((vp.DEFAULT/"attempts"/stage/n).as_posix()) for n in files}
        result[stage]=rows
    return result


def verify_ledger(ledger,audit):
    index=audit["evidence_index"]["stages"]
    need(set(ledger)==set(LEDGER) and set(index)==set(LEDGER)-{"72-audit"},
         "Missing or unexpected prerequisite stage")
    for stage,rows in ledger.items():
        expected=STATUS[stage]
        need(set(rows)==set(LEDGER[stage]),"Unexpected prerequisite ledger files")
        def common(r):
            need(r["schema_version"]==1 and r["stage"]==stage and r["protocol_sha256"]==PROTOCOL_SHA,
                 "Ledger scope mismatch")
        if "00-disposition.json" in rows:
            r=rows["00-disposition.json"];common(r)
            need(r["status"]==expected and r["planned_rows"]==vp.STAGES[stage]["rows"],
                 "No-attempt disposition differs")
        else:
            start=rows["01-start.json"];end=rows["01-result.json"]
            common(start);common(end)
            need(start["attempt"]==end["attempt"]==1 and start["planned_rows"]==vp.STAGES[stage]["rows"]
                 and start["previous_attempt_result_sha256"] is None
                 and end["started_sha256"]==vp.digest(start) and end["status"]==expected,
                 "Broken prerequisite attempt chain")
            if stage in ARTIFACT:
                need(end["artifact_sha256"]==PINS[ARTIFACT[stage]] and end["usable_outcome_accessed"] is True,
                     "Completed artifact receipt differs")
            else:
                need(stage=="65-coverage" and end["artifact_sha256"] is None,
                     "Unexpected candidate artifact")
            if stage=="72-audit":
                need(start["source_receipt_sha256"]==PINS[S72] and start["input_receipt_sha256"]==PINS[I72],
                     "Audit receipt differs from registered ledger")
            else:
                info=index[stage]["attempts"]
                need(len(info)==1 and info[0]["attempt"]==1 and info[0]["status"]==expected
                     and all(info[0][k]==start[k] for k in ("source_receipt_sha256","input_receipt_sha256"))
                     and info[0]["artifact_sha256"]==end["artifact_sha256"]
                     and info[0]["usable_outcome_accessed"]==end["usable_outcome_accessed"],
                     "Audit prerequisite registration differs")
        if stage!="72-audit":
            a=index[stage]
            need(a["status"]==expected and a["registered_rows"]==vp.STAGES[stage]["rows"]
                 and a["ledger_receipts"]==LEDGER[stage],"Audit prerequisite disposition differs")
    return True


def verify_audit_source(source):
    need(source.get("schema_version")==1 and source.get("stage")=="72-audit"
         and set(source["files"])==SOURCE72_FILES,"Unexpected #72 source manifest")
    commit=source.get("commit")
    need(isinstance(commit,str) and len(commit)==40 and all(c in "0123456789abcdef" for c in commit),
         "Invalid #72 source base")
    evidence={}
    for p,h in source["files"].items():
        # Known source paths only, no archive/raw/embedded input traversal.
        vp.require_sha(h)
        got=sha256(inside(PROJECT,p))
        need(got==h,"Current #72 source bytes differ from measured receipt")
        evidence[p]="exact"
    return evidence


def verify_protocol_and_audit(protocol,registration,audit,source,inputs):
    need(vp.digest(protocol)==PROTOCOL_SHA and protocol.get("schema_version")==1
         and protocol.get("roadmap")==60 and protocol.get("decision_protocol")==vp.protocol_definition(),
         "Registered protocol differs")
    need(registration.get("protocol_sha256")==PROTOCOL_SHA
         and registration.get("fold_manifest_sha256")==protocol.get("fold_manifest_sha256"),
         "Registration metadata receipt differs")
    need(audit.get("schema_version")==1 and audit.get("stage")=="72-audit" and audit.get("split")=="validation"
         and audit.get("protocol_sha256")==PROTOCOL_SHA and audit.get("source_receipt_sha256")==PINS[S72]
         and audit.get("input_receipt_sha256")==PINS[I72] and audit.get("evidence_index")==inputs
         and all(audit.get(k) is False for k in ("new_inference","test_scored","production_changed","private_artifacts_opened"))
         and audit.get("final_candidate_count")==0,"Audit aggregate lineage differs")
    split=inputs["split_metadata"]
    need(split["train_pairs"]==108 and split["train_groups"]==104 and split["validation_songs"]==12
         and split["frozen_test_songs"]==12
         and split["holdout_snapshot_sha256"]==protocol["holdout_snapshot_sha256"]
         and inputs["model_identities_from_registered_receipts"]==protocol["model_receipts_from_historical_metadata"],
         "Frozen split/model metadata receipts differ")
    counts=Counter();opaque=Counter()
    for item in inputs["stages"].values():
        for a in item["attempts"]:
            counts.update(a["source_evidence"]["counts"])
            opaque.update(a["input_evidence"]["counts"])
            need(not a["source_evidence"]["unresolved_source_paths"],"Unresolved measured source")
    exact=counts["exact_local"]+counts["exact_git"]
    need(exact==121 and counts["unresolved"]==0,"Audit source census differs")
    deviation=inputs["documented_deviations"]["stage69"]
    need(deviation["registered_strata"]==protocol["decision_protocol"]["fixed_pair_bins"]
         and deviation["registered_strata"]!=deviation["measured_strata"],
         "Missing #69 exploratory stratum disclosure")
    return dict(exact_sources=exact,normalized_sources=counts["normalized_reconstruction"],
                unresolved_sources=counts["unresolved"],input_evidence_counts=dict(opaque),
                audit_source_manifest=verify_audit_source(source),split_metadata=split,
                documented_deviations=inputs["documented_deviations"],
                raw_receipt_limitation="Recorded opaque input/model/cache/raw receipts not independently rehashed.")


def event_f1(event):
    tp,fp,fn=(event[k] for k in ("tp","fp","fn"))
    need(all(type(v) is int and v>=0 for v in (tp,fp,fn)),"Invalid endpoint event counts")
    denom=2*tp+fp+fn
    return None if denom==0 else Fraction(2*tp,denom)


def endpoint_diagnostic_gates(base,row,protocol):
    """Registered #71 targets evaluated descriptively on #68 attribution only."""
    target=protocol["decision_protocol"]["conditional_rules"]["endpoint_target"]
    c=row["counts"]
    oe=base["boundaries"]["endpoint_events"];ne=row["boundaries"]["endpoint_events"]
    need(set(oe)==set(ne)=={"start_cs_50ms","start_cs_100ms","end_cs_50ms","end_cs_100ms"},
         "Endpoint event set differs")
    old={k:event_f1(v) for k,v in oe.items()};new={k:event_f1(v) for k,v in ne.items()}
    if any(v is None for v in (*old.values(),*new.values())):
        event_nonregression=None;meaningful_f1=None
    else:
        event_nonregression=all(new[k]>=old[k] for k in old)
        meaningful_f1=any(new[k]-old[k]>=Fraction(1,50) for k in ("start_cs_100ms","end_cs_100ms"))
    ob=base["boundaries"]["variants"]["B0"]["counts"];nb=row["boundaries"]["variants"]["B0"]["counts"]
    old_frag=sum(ob[k] for k in ("split","merged","ambiguous"))
    new_frag=sum(nb[k] for k in ("split","merged","ambiguous"))
    unchecked=None if c["unchecked"]==0 else Fraction(c["unchecked_misses"],c["unchecked"])
    max_unchecked=Fraction(*target["unchecked_rate_max"])
    ratio=Fraction(str(row["stage_ratio"]))
    return dict(errors_target=c["errors"]<=target["errors_max"],
        absolute_check_target=c["check"]<=target["check_max"],
        joint_target=c["hit100"]>=target["joint100_min"],
        severe_target=c["severe_unchecked"]<=target["severe_unchecked_max"],
        unchecked_target=None if unchecked is None else unchecked<=max_unchecked,
        end100_target=None if new["end_cs_100ms"] is None else new["end_cs_100ms"]>=Fraction(target["end_f1_100_min"]),
        invalid_final_songs_target=row["operations"]["invalid_final_songs"]<=target["invalid_final_songs_max"],
        stage_ratio_target=ratio<=Fraction(target["stage_ratio_max"]),
        all_four_event_f1_nonregression=event_nonregression,
        b0_fragmentation_nonregression=new_frag<=old_frag,
        b0_true_uncovered_nonregression=nb["zero_overlap_references"]<=ob["zero_overlap_references"],
        b5_assignment_nonregression=row["boundaries"]["assignment"]["matched"]>=base["boundaries"]["assignment"]["matched"],
        meaningful_boundary_gain=(old_frag-new_frag>=5 or meaningful_f1) if meaningful_f1 is not None else
                                 True if old_frag-new_frag>=5 else None)


def qualifying(row):
    """Do not let oracle/comparator or historical rows masquerade as candidates."""
    if (row.get("kind")!="actual_intervention" or row.get("registered_candidate_stage") is not True
            or row.get("receipt_complete") is not True):
        return False
    score=row.get("score") or {};quality=score.get("quality") or {}
    exact=quality.get("exact_gates");legacy=quality.get("legacy_gates")
    work=(score.get("workload") or {}).get("gates")
    branch=row.get("branch_gates")
    required_branch=row.get("required_branch_gates")
    if not isinstance(required_branch,(list,tuple)) or not required_branch or not branch or set(branch)!=set(required_branch):
        return False
    try:
        recomputed=sc.score_counts(score["base_counts"],score["new_counts"],
            fixed_windows=score["fixed_windows"],base_workload=score["workload"]["before"],
            new_workload=score["workload"]["after"],stage_admissible=score["stage_admissible"])
    except (KeyError,ValueError,TypeError):
        return False
    if recomputed!=score:
        return False
    expected_quality={"cer_nonregression","check_nonregression","joint_nonregression",
                      "severe_unchecked_nonregression","unchecked_rate_nonregression","meaningful"}
    expected_work={"check_nonregression","review_units_nonregression","flagged_duration_cs_nonregression"}
    return bool(quality.get("comparable") is True and quality.get("eligible") is True
                and quality.get("legacy_conformance") is True and exact==legacy and exact
                and set(exact)==expected_quality and all(v is True for v in exact.values())
                and work and set(work)==expected_work and all(v is True for v in work.values())
                and branch and all(v is True for v in branch.values())
                and score.get("stage_admissible") is True and score.get("candidate_eligible") is True)


def choose(rows):
    rows=list(rows)
    if len({r.get("row_id") for r in rows})!=len(rows):
        raise ValueError("Duplicate candidate row ID")
    eligible=[r for r in rows if qualifying(r)]
    def key(row):
        c=row["score"]["new_counts"]
        return (c["errors"],c["check"],-c["hit100"],c["severe_unchecked"],
                Fraction(c["unchecked_misses"],c["unchecked"]),row["row_id"])
    if not eligible:
        return dict(status="retain-stable",selected=None,eligible_count=0,
                    reason="No fully eligible registered actual intervention; do not combine rejected or deferred policies.",
                    separate_owner_review_required=False,automatic_regression=False)
    winner=min(eligible,key=key)
    return dict(status="separate-review-only",selected=winner["row_id"],eligible_count=len(eligible),
                reason="One validation-eligible intervention may be proposed for separate owner review only.",
                separate_owner_review_required=True,automatic_regression=False)


def quality_vector(counts):
    sc.validate_totals(counts)
    return tuple(sc.value(counts,s) for s in sc.METRIC_SPECS.values())


def census(rows):
    groups={}
    seen=set()
    for row in rows:
        ident=row["row_id"]
        need(ident not in seen,"Duplicate actual decision row")
        seen.add(ident)
        v=quality_vector(row["score"]["new_counts"])
        groups.setdefault(v,[]).append(ident)
    return dict(rows=len(rows),distinct_vectors=len(groups),duplicates=len(rows)-len(groups),
                groups=[dict(vector=[str(v) if v is not None else None for v in key],rows=ids)
                        for key,ids in groups.items()])


def row_reasons(row):
    reasons=[]
    if row.get("kind")!="actual_intervention" or not row.get("registered_candidate_stage"):
        reasons.append(row["scope_reason"])
    if not row.get("receipt_complete"):
        reasons.append("Missing or incomplete required receipt")
    q=row["score"]["quality"]
    if q["legacy_conformance"] is not True:
        reasons.append("Undefined ratio or exact/legacy disagreement")
    if q["exact_gates"] is not None:
        reasons.extend("quality:"+k for k,v in q["exact_gates"].items() if v is not True)
    reasons.extend("workload:"+k+(":N/A" if v is None else "") for k,v in row["score"]["workload"]["gates"].items() if v is not True)
    reasons.extend("branch:"+k+(":N/A" if v is None else "") for k,v in row["branch_gates"].items() if v is not True)
    if not row["score"]["stage_admissible"]:
        reasons.append("Original stage does not admit candidate")
    return reasons


def verify_paired(paired,score,group_count):
    """Validate carried aggregate shape and pooled values, never bootstrap raw rows."""
    need(paired.get("available") is True and paired["songs"]==12 and paired["groups"]==group_count
         and paired["seed"]==vp.SEED and paired["bootstrap_replicates"]==sc.BOOTSTRAP_REPS
         and set(paired["metrics"])==set(sc.ALL_SPECS),"Paired uncertainty metadata differs")
    for key,record in paired["metrics"].items():
        expected=(score["metrics"] if key in sc.METRIC_SPECS else score["workload"]["metrics"])[key]
        need(record["full_comparison"]==expected,"Paired pooled effect differs")
        for desc,n in ((record["macro_song"],12),(record["leave_one_group_out"],group_count if group_count>1 else 0)):
            need(desc["pairs_total"]==n and desc["pairs_defined"]+desc["undefined"]==n
                 and sum(desc[k] for k in ("better","same","worse"))==desc["pairs_defined"],
                 "Paired summary count conservation differs")
        boot=record["bootstrap"]
        need(boot["replicates"]==sc.BOOTSTRAP_REPS and 0<=boot["defined_replicates"]<=sc.BOOTSTRAP_REPS,
             "Bootstrap count differs")
        interval=boot["percentile_95_improvement"]
        need((interval is None and boot["defined_replicates"]<sc.BOOTSTRAP_REPS) or
             (isinstance(interval,list) and len(interval)==2 and all(math.isfinite(v) for v in interval) and interval[0]<=interval[1]
              and boot["defined_replicates"]==sc.BOOTSTRAP_REPS),"Paired interval scope differs")
    return dict(paired,verification="Carried approved aggregate, independently matched pooled counts; no private resampling")


def verify_rewrite(rewrite,audit,protocol):
    result={}
    for arm in ("control","expanded"):
        obj=rewrite[arm];prior=audit["rewrite"][arm]
        need(obj["arm"]==arm and obj["split"]=="validation" and obj["historical_parity"] is True
             and all(obj[k] is False for k in ("test_scored","production_changed","trained")),
             "Rewrite diagnostic scope differs")
        c=obj["counts"];m=obj["matched"];live=obj["live"]
        expected=protocol["decision_protocol"]["expected_diagnostic_counts"][arm]
        need((c["phrases"],c["matches"],c["reference_chars"],c["incumbent_edits"],c["erroneous_incumbents"])==
             (507,131,3773,482,92),"Rewrite matched denominator differs")
        need(c["survivors"]==expected["survivors"] and live["union"]["legal"]==expected["legal_union"]
             and c["surviving_edits"]==expected["surviving_oracle"]
             and live["sparse"]["rejected"]==expected["sparse_failures"]
             and m["sparse"]["legal_edits"]==expected["sparse_legal_oracle"]
             and m["sparse"]["eligible_edits"]==expected["eligible_oracle"],
             "Rewrite historical parity differs")
        target=protocol["decision_protocol"]["conditional_rules"]["mapper_target"][arm+"_legal_max"]
        upper=c["structural_edits_upper_bound"]
        need(type(upper) is int and upper>=0,"Invalid optimistic structural ceiling")
        legal=m["sparse"]["legal_edits"];optimistic=legal-upper
        need(prior["counts"]==c and prior["legal"]==live and prior["matched"]==m
             and prior["legal_loss_attribution"]==obj["opportunity"]
             and prior["target_max_edits"]==target and prior["optimistic_legal_edits"]==optimistic
             and prior["target_not_reached_even_optimistically"] is True and optimistic>target,
             "Audit rewrite bound differs")
        result[arm]=dict(kind="conditional_matched_oracle_not_actual",counts=c,legal=live,
                         matched=m,legal_loss_attribution=obj["opportunity"],
                         optimistic_legal_edits=optimistic,target_max_edits=target,
                         candidate_eligible=False,reason="Optimistic one-edit mapper ceiling misses target; no measured actual correction.")
    return result


def verify_tails(tails,audit):
    need(tails["split"]=="validation" and tails["validation_songs"]==12 and tails["reference_total"]==363
         and tails["fixed_baseline_pairs"]==349 and tails["paired_evidence_complete"] is True
         and all(tails[k] is False for k in ("new_inference","test_scored","production_changed"))
         and all(tails[k] is True for k in ("historical_B0_B3_rematched_parity",
                   "independent_B0_B3_event_parity","independent_all_variant_rematched_parity")),
         "Fixed-pair diagnostic scope differs")
    guards=tails["guard_risk_support"]
    need(set(guards)=={"EP-B4","EP-B5"} and not any(r["supported"] for r in guards.values())
         and guards==audit["analysis"]["guard_risk_support"],"Guard disposition differs")
    risk=tails["end_only_risk_strata"]
    need(risk==audit["analysis"]["risk_strata"],"Guard aggregate evidence differs")
    for name in MODES:
        t=tails["variants"][name];old=audit["analysis"]["fixed_tails"][name]
        for k in ("fixed","rematched","rematch_churn","endpoint_events"):
            need(t[k]==old[k],"Fixed-tail audit comparison differs")
        need(all(v["expected_pairs"]==v["measured_pairs"]==349 and v["complete"]
                 for v in t["fixed"].values()),"Untrackable fixed-pair denominator")
    b2=tails["variants"]["B2"]["fixed"]["end"]
    return dict(guard_support=guards,risk_strata=risk,
        b2_fixed_end=b2,b2_rematched_end=tails["variants"]["B2"]["rematched"]["end"],
        b2_churn=tails["variants"]["B2"]["rematch_churn"],
        auxiliary_strata_exploratory=True,annotation_proxy_only=True)


def actual_rows(old,scored,boundary,endpoint,audit,protocol):
    reproduced=sc.historical_reproduction(old,boundary)
    need(reproduced==scored,"Historical #63 reproduction differs")
    base=scored["stable_counts"]
    need(endpoint["split"]=="validation" and endpoint["validation_songs"]==12
         and endpoint["B0_B3_parity"] is True and set(endpoint["variants"])==set(MODES)
         and all(endpoint[k] is False for k in ("test_scored","production_changed","model_retrained")),
         "Endpoint attribution scope differs")
    erows=endpoint["variants"]
    need(erows["B0"]["counts"]==base and erows["B3"]["counts"]==boundary["variants"]["endpoint"]["counts"],
         "Historical shared baseline/endpoint counts differ")
    result=[]
    for r in reproduced["rows"]:
        score={k:r[k] for k in ("kind","reference_denominators","fixed_windows","base_counts","new_counts",
                               "quality","metrics","workload","stage_admissible","candidate_eligible")}
        row=dict(row_id=r["id"],kind="historical_actual",issue=r["issue"],arm=r["arm"],variant=r["variant"],
                 mode=r["mode"],registered_candidate_stage=False,receipt_complete=True,score=score,
                 branch_gates={},scope_reason="Historical #47 row, not a new roadmap #60 candidate.",
                 paired_uncertainty=reproduced["paired_uncertainty"])
        row["candidate_eligible"]=qualifying(row);row["blocked_reasons"]=row_reasons(row);result.append(row)
    for mode in MODES:
        r=erows[mode];prior=audit["analysis"]["endpoints"][mode]
        score=sc.score_counts(base,r["counts"],fixed_windows=True,base_workload=erows["B0"]["workload"],
                              new_workload=r["workload"],stage_admissible=False)
        need(score==prior["score"] and r["counts"]==prior["counts"]
             and r["stage_ratio"]==prior["stage_ratio"] and r["operations"]==prior["operations"],
             "Independent endpoint recomputation differs from #72")
        if mode=="B0":
            paired=dict(available=False,reason="Shared comparator, not intervention",metrics=None)
            need(prior["paired"]==paired,"B0 uncertainty classification differs")
            branch={};scope="Shared B0 comparator, not an intervention."
        else:
            need(score==r["shared_score"],"Endpoint recorded score differs")
            groups=prior["paired"]["groups"]
            need(type(groups) is int and 1<=groups<=12,"Audit recording-group count invalid")
            paired=verify_paired(r["paired_uncertainty"],score,groups)
            # #72 used independently verified metadata song groups. Its
            # carried summary must match the original #68 aggregate.
            for k,v in r["paired_uncertainty"].items():
                need(prior["paired"][k]==v,"Audit carried uncertainty differs")
            branch=endpoint_diagnostic_gates(erows["B0"],r,protocol)
            branch.update(guard_supported=False,guarded_same_mode_comparison_available=False,
                          registered_guard_candidate_measured=False)
            scope="Measured #68 attribution only; no supported guard or registered #71 actual candidate."
        row=dict(row_id="68:"+mode,kind="shared_comparator" if mode=="B0" else "actual_attribution",
            issue=68,arm="stable-verified108",variant=mode,mode="fixed-recognizer",
            registered_candidate_stage=False,receipt_complete=True,score=score,
            branch_gates=branch,scope_reason=scope,paired_uncertainty=paired,
            endpoint_events=r["boundaries"]["endpoint_events"],stage_ratio=r["stage_ratio"])
        row["candidate_eligible"]=qualifying(row);row["blocked_reasons"]=row_reasons(row);result.append(row)
    old_vectors=census(result[:52]);combined=census(result)
    need((old_vectors["rows"],old_vectors["distinct_vectors"])==(52,11)
         and (combined["rows"],combined["distinct_vectors"])==(56,14)
         and combined==audit["analysis"]["combined_actual_vectors"]
         and old_vectors==audit["analysis"]["historical"]["census"]
         and len(reproduced["excluded_oracle_rows"])==12
         and reproduced["excluded_oracle_rows"]==audit["analysis"]["historical"]["excluded_oracle_rows"],
         "Final actual/oracle/vector census differs")
    return result,combined,reproduced["excluded_oracle_rows"]


def stage_aggregate(stage,obj,ledger):
    start=ledger[stage]["01-start.json"]
    need(obj.get("protocol_sha256")==PROTOCOL_SHA and obj.get("split")=="validation"
         and all(obj.get(k)==start[k] for k in ("source_receipt_sha256","input_receipt_sha256")),
         "Aggregate-to-stage receipt mismatch")


def issue_status(rewrites,tail):
    return [
        dict(issue=61,status="completed",pr=74,reason="Corrected the public report receipt byte; original report hash unchanged."),
        dict(issue=62,status="completed",pr=75,reason="Registered prospective budgets, splits, gates and append-only protocol."),
        dict(issue=63,status="completed",pr=76,reason="Historical 52 actual / 12 oracle / 11 distinct / zero winner parity; workload scorer."),
        dict(issue=64,status="completed — diagnostic only",pr=77,
             reason=f"Both arms' optimistic legal minima {rewrites['control']['optimistic_legal_edits']}/{rewrites['expanded']['optimistic_legal_edits']} miss registered targets; no demonstrated actual rewrite."),
        dict(issue=65,status="blocked",pr=78,reason="Historical writer schema KeyError; no persisted usable aggregate, in-memory outcome access cannot be ruled out; no retry. Corrected source synthetic only."),
        dict(issue=66,status="deferred",pr=79,reason="Optimistic mapper ceiling misses both targets and paired component prerequisite blocked; no attempt."),
        dict(issue=67,status="deferred",pr=79,reason="Both arm comparisons never attempted; insufficient bounded mapper and component evidence."),
        dict(issue=68,status="completed — attribution only",pr=81,reason="B0–B3 actual validation; B0/B3 parity, no eligible attribution, no guarded candidate."),
        dict(issue=69,status="completed — exploratory strata",pr=80,reason="349/349 persistent fixed pairs; rematch churn separated. Auxiliary bin deviation disclosed; both frozen guard-risk checks unsupported."),
        dict(issue=70,status="deferred",pr=82,reason="Neither prespecified guard supported by measured end-only risk evidence; no implementation attempt."),
        dict(issue=71,status="deferred",pr=82,reason="Both EP-B4/EP-B5 no-attempt dispositions; no guarded candidate benchmark."),
        dict(issue=72,status="completed",pr=83,reason="Registered aggregate audit: 121 exact source entries, zero unresolved; opaque recorded inputs not rehashed."),
        dict(issue=73,status="completed — retain stable",pr=None,reason="No fully eligible actual intervention; no regression evaluation or serving change."),
        dict(issue=44,status="remains deferred",pr=None,reason="Annotation zero overlap is not independent evidence of omitted vocals."),
        dict(issue=46,status="remains deferred",pr=None,reason="No new verified pairs; 43 short of 151. Protected 108-pair pool unchanged."),
    ]


def final_analysis():
    protocol=read_pin(P62);registration=read_pin(REG62)
    audit=read_pin(A72);source=read_pin(S72);inputs=read_pin(I72)
    verification=verify_protocol_and_audit(protocol,registration,audit,source,inputs)
    ledger=load_ledger();verify_ledger(ledger,audit)
    # Original generated report is hash-only. Corrected public copy is
    # compiled-in public Markdown; confirm the exact declaration.
    verify_pin(R47)
    public=verify_pin(PUBLIC47).read_bytes()
    need(("Original generated report SHA-256 "+ORIGINAL_REPORT_SHA).encode("ascii") in public
         and b"\x08" not in public,"Corrected public original-report receipt differs")
    old=read_pin(A47);historical=read_pin(A43);scored=read_pin(A63)
    for name,digest in old["aggregate_receipts"].items():
        full=(BASE/name).as_posix()
        need(protocol["input_receipts"].get(full)==digest,"Historical published receipt not registered")
    endpoint=read_pin(A68);tails=read_pin(A69)
    rewrite={a:read_pin(p) for a,p in A64.items()}
    for a,obj in rewrite.items():stage_aggregate("64-"+a,obj,ledger)
    stage_aggregate("68-endpoint",endpoint,ledger);stage_aggregate("69-fixed-tails",tails,ledger)
    rows,vectors,excluded=actual_rows(old,scored,historical,endpoint,audit,protocol)
    rewrites=verify_rewrite(rewrite,audit,protocol);tail=verify_tails(tails,audit)
    decision=choose(rows)
    need(decision["status"]=="retain-stable" and decision["eligible_count"]==0,
         "Unexpected final candidate; stop for separate decision")
    return dict(schema_version=1,stage=STAGE,split="validation",validation_songs=12,
        reference_denominators=sc.REFERENCE_DENOMINATORS,stable_counts=scored["stable_counts"],
        receipts=dict(PINS),original_report_sha256=ORIGINAL_REPORT_SHA,corrected_public_report_sha256=PUBLIC_REPORT_SHA,
        original_report_content_opened=False,verification=verification,
        historical_actual_rows=52,new_attribution_rows=4,historical_oracle_excluded=len(excluded),
        vector_census=vectors,actual_rows=rows,excluded_oracle_rows=excluded,
        rewrite_diagnostics=rewrites,fixed_tail_evidence=tail,issue_dispositions=issue_status(rewrites,tail),
        decision=decision,validation_reuse=audit["validation_reuse"],
        no_pooling_arms=True,no_combined_interventions=True,
        raw_or_private_opened=False,model_bytes_opened=False,test_scored=False,
        new_inference=False,production_changed=False,release=False)


def render_report(obj):
    def fmt(v,digits=4):
        return "N/A" if v is None else f"{v:.{digits}f}" if isinstance(v,float) else str(v)
    def delta(v,digits=4):
        return "N/A" if v is None else f"{v:+.{digits}f}"
    def metric_cell(row,key):
        m=row["score"]["metrics"][key];a=m["after"]
        if a["denominator"] is None:
            return f"{a['numerator']} ({m['numerator_change']:+})"
        return f"{a['numerator']}/{a['denominator']} ({fmt(a['value'])}%; {m['numerator_change']:+}; {delta(m['percentage_point_change'])} pp)"
    def gates(values):
        if values is None:return "N/A"
        return "/".join("P" if v is True else "F" if v is False else "N/A" for v in values)
    quality_keys=("cer_nonregression","check_nonregression","joint_nonregression",
                  "severe_unchecked_nonregression","unchecked_rate_nonregression","meaningful")
    workload_keys=("check_nonregression","review_units_nonregression","flagged_duration_cs_nonregression")
    b=obj["stable_counts"];v=obj["vector_census"];decision=obj["decision"]
    lines=["# Issue #73 — Final registered validation decision (Roadmap #60)","",
        "**Retain Singing V3 + Timing V2. No fully eligible actual intervention warrants separate regression review.**",
        "",decision["reason"],"",
        f"Verified {obj['historical_actual_rows']} prior actual validation rows plus "
        f"{obj['new_attribution_rows']} endpoint attribution rows (including shared B0) = {v['rows']} "
        f"actual rows, {v['distinct_vectors']} distinct exact five-metric outcomes; "
        f"{obj['historical_oracle_excluded']} historic matched oracle rows excluded. Equal quality vectors "
        "do not imply identical predictions or independent evidence. No pooling between Control100 and Expanded108.",
        "", "## Common stable validation comparator","",
        "| CER edits / chars | CHECK / predictions | Joint hits / units | Severe unchecked | Unchecked misses / predicted unchecked units | Review units |",
        "|---:|---:|---:|---:|---:|---:|",
        f"| {b['errors']}/{b['chars']} | {b['check']}/{b['lines']} | {b['hit100']}/{b['units']} | "
        f"{b['severe_unchecked']} | {b['unchecked_misses']}/{b['unchecked']} | {b['review_units']} |",
        "", "Fixed reference denominators: 11,786 characters, 5,920 timing units, 363 reference phrases; "
        "507 predicted lines for fixed-window trials. Variable predicted line/unchecked denominators remain actual. "
        "All five unrounded exact non-regression gates and one meaningful gain are required, plus original branch "
        "and absolute workload protections. The exact gate recomputation matches the unchanged production evaluator. "
        "Unknown evidence cannot qualify. The tie rule is errors, absolute CHECK, descending joint hits, severe "
        "unchecked, exact unchecked miss ratio, then row ID, among qualifying actual interventions only. It was not used.",
        "", "## Complete actual-row decision table","",
        "Each rate cell is raw numerator/denominator (percent; signed numerator delta; signed percentage-point delta). "
        "Severe is count (signed change). P/F/N/A indicate pass/fail/unavailable. Q order: CER, CHECK, joint, "
        "severe unchecked, unchecked miss, meaningful gain. W order: absolute CHECK, review units, flagged interval union. "
        "All deltas are candidate minus stable; joint increase is favorable, other decreases favorable.",
        "", "| Row | CER | CHECK | Joint | Severe | Unchecked | Q | W | Disposition |",
        "|---|---:|---:|---:|---:|---:|---|---|---|"]
    for row in obj["actual_rows"]:
        q=row["score"]["quality"]["exact_gates"];w=row["score"]["workload"]["gates"]
        qstr=gates([q[k] for k in quality_keys] if q else None)
        wstr=gates([w[k] for k in workload_keys])
        lines.append(f"| {row['row_id']} | {metric_cell(row,'cer')} | {metric_cell(row,'check_pct')} | "
                     f"{metric_cell(row,'joint100_pct')} | {metric_cell(row,'severe_unchecked')} | "
                     f"{metric_cell(row,'unchecked_miss_pct')} | {qstr} | {wstr} | "
                     f"{'eligible' if row['candidate_eligible'] else 'excluded: '+row['kind']} |")
    lines.extend(["","Historical rows are preserved as evidence, not newly eligible candidates; historical flagged "
        "interval union and paired uncertainty remain N/A. Newly measured #68 rows are attribution, not the "
        "conditionally registered guarded candidate stage. Per-row exact rates, raw counts and individual blocked "
        "reasons are in the aggregate JSON. No oracle is counted as an actual result.",
        "", "## Endpoint attribution — actual burden and branch diagnostics","",
        "| Variant | CHECK delta | Review-unit delta | Flagged interval union cs (delta) | End ±100 ms F1 | Stage ratio | Failed/unknown #71 diagnostic branches |",
        "|---|---:|---:|---:|---:|---:|---|"])
    endpoints=[r for r in obj["actual_rows"] if r["issue"]==68]
    for r in endpoints:
        w=r["score"]["workload"];fm=w["metrics"]["unique_flagged_duration_cs"]
        branches=", ".join(k+(" (N/A)" if v is None else "") for k,v in r["branch_gates"].items() if v is not True) or "shared comparator"
        f1=r["endpoint_events"]["end_cs_100ms"]["f1"]
        lines.append(f"| {r['variant']} | {w['metrics']['check_count']['value_change']:+.0f} | "
                     f"{w['metrics']['review_units']['value_change']:+.0f} | {fm['after']['numerator']} "
                     f"({fm['value_change']:+.0f}) | {fmt(f1)} | {fmt(r['stage_ratio'])} | {branches} |")
    lines.extend(["","The target diagnostics do not make B1/B2/B3 into #71 candidates. B0 is the shared comparator. "
        "No guard has been supported or measured with its applicable same-mode control.",
        "", "### Carried paired uncertainty — approved #68 aggregate","",
        "Positive paired improvement is favorable. Whole-group bootstrap and leave-one-group-out are carried "
        "from the prior aggregate; pooled counts and summary conservation independently verified. They are not "
        "recomputed from private song rows, and these repeatedly used development songs are not independent test evidence.",
        "", "| Variant / metric | Pooled improvement | Macro song improvement | Better / same / worse / undefined | Group bootstrap 95% | LOO min / max |",
        "|---|---:|---:|---:|---:|---:|"])
    for r in endpoints:
        p=r["paired_uncertainty"]
        if not p.get("available"):continue
        for key,m in p["metrics"].items():
            macro=m["macro_song"];boot=m["bootstrap"];loo=m["leave_one_group_out"]
            interval=boot["percentile_95_improvement"]
            ci="N/A" if interval is None else " / ".join(fmt(x) for x in interval)
            lines.append(f"| {r['variant']} / {key} | {fmt(m['full_comparison']['improvement'])} | "
                         f"{fmt(macro['mean_improvement'])} | {macro['better']} / {macro['same']} / "
                         f"{macro['worse']} / {macro['undefined']} | {ci} | {fmt(loo['minimum'])} / {fmt(loo['maximum'])} |")
    lines.extend(["","## Rewrite feasibility and coverage disposition","",
        "| Arm | Surviving matched oracle edits | Sparse legal edits | Optimistic legal minimum | Target max | Eligible actual candidate |",
        "|---|---:|---:|---:|---:|---|"])
    for arm,d in obj["rewrite_diagnostics"].items():
        lines.append(f"| {arm} | {d['counts']['surviving_edits']} | {d['matched']['sparse']['legal_edits']} | "
                     f"{d['optimistic_legal_edits']} | {d['target_max_edits']} | no |")
    lines.extend(["","Conditional matched oracle improvements are not actual applied corrections. #65 was blocked "
        "by a historical writer schema mismatch; no usable aggregate was persisted, and in-memory outcome exposure "
        "cannot be ruled out. The corrected source has synthetic verification only, no retry. The mapper and both "
        "actual comparison arms remain deferred.",
        "", "## Fixed-pair endpoint-tail and guard disposition",""])
    tail=obj["fixed_tail_evidence"];b2=tail["b2_fixed_end"]
    old=b2["paired_baseline"]["absolute_ms"];new=b2["variant"]["absolute_ms"]
    rem=tail["b2_rematched_end"]["absolute_ms"]
    lines.extend([f"B2 preserves {b2['measured_pairs']}/{b2['expected_pairs']} fixed pairs. Fixed end median "
        f"{fmt(old['median'],0)}→{fmt(new['median'],0)} ms, fixed p90 {fmt(old['p90'],0)}→{fmt(new['p90'],0)} ms; "
        f"rematched p90 {fmt(rem['p90'],0)} ms. Fixed better/same/worse "
        f"{b2['improved']}/{b2['unchanged']}/{b2['worsened']}, net absolute error delta "
        f"{b2['net_absolute_delta_ms']} ms (negative improvement). The rematch difference is not independent acoustic truth.",
        "", "| Guard risk bin | Measured/expected | Net absolute delta ms | Support |",
        "|---|---:|---:|---|"])
    for guard,group,bin_name in (("EP-B4","margin","below_005"),("EP-B5","displacement","above_16cs")):
        r=tail["risk_strata"][group][bin_name]
        lines.append(f"| {guard} / {bin_name} | {r['measured_pairs']}/{r['expected_pairs']} | "
                     f"{r['net_absolute_delta_ms']} | {'yes' if tail['guard_support'][guard]['supported'] else 'no'} |")
    lines.extend(["","Both guards stay deferred. #72 documented auxiliary #69 stratum-boundary differences from "
        "the original registration (IoU boundaries, durations and neighboring gaps): those auxiliary stratified "
        "results are exploratory only, not preregistered confirmation. Overall fixed/rematched results and "
        "guard thresholds (.05 and 16 cs) are unchanged. Annotation agreement does not establish missed vocals or "
        "independent acoustic onset/offset truth; #44 remains deferred.",
        "", "## Task dispositions and evidence links","",
        "| Issue | Status | Evidence / rationale | PR |","|---|---|---|---|"])
    for issue in obj["issue_dispositions"]:
        n=issue["issue"];pr=issue["pr"]
        link=f"[#{n}](https://github.com/VoBaLoc2212/auto-subtitle-timing/issues/{n})"
        plink=f"[#{pr}](https://github.com/VoBaLoc2212/auto-subtitle-timing/pull/{pr})" if pr else "N/A"
        lines.append(f"| {link} | {issue['status']} | {issue['reason']} | {plink} |")
    ver=obj["verification"]
    lines.extend(["","## Immutable evidence and limits","",
        f"#72 measured source audit: {ver['exact_sources']} exact source entries, "
        f"{ver['normalized_sources']} normalized-reconstruction entries, "
        f"{ver['unresolved_sources']} unresolved. Its own source, input and aggregate receipt hashes were verified "
        "against the completed registered ledger and its source manifest matched current code bytes. "
        "Recorded opaque raw/cache/model/feature receipts were not independently rehashed or opened. "
        "The protocol/split metadata bind 108 verified training pairs / 104 groups, 12 validation songs and "
        "12 frozen-test songs; no training-pool expansion or held-out access.",
        "", obj["validation_reuse"]+".",
        "", f"Original generated #47 report SHA-256: `{obj['original_report_sha256']}`.",
        f"Corrected public #47 report SHA-256: `{obj['corrected_public_report_sha256']}`.",
        "The original was hash-verified only; the public copy's corrected declaration was independently confirmed. "
        "Every final-decision allowlisted receipt was rehashed; historical underlying declared aggregate digests "
        "were reconciled to the registered protocol and the completed #72 audit. No raw/private traces or "
        "model bytes were opened.",
        "", "Approved aggregate, report and ledger receipts (SHA-256):",""])
    for path,digest in obj["receipts"].items():
        lines.append(f"- `{path}`: `{digest}`")
    lines.extend(["","Evidence reports: [historical decision](V4_VALIDATION_DECISION_REPORT.md), "
        "[shared scorer](V43_SCORING_REPORT.md), [rewrite diagnostic](V43_REWRITE_FAILURE_REPORT.md), "
        "[endpoint attribution](V43_ENDPOINT_ATTRIBUTION.md), [fixed tails](V43_FIXED_TAILS_REPORT.md), "
        "[evidence audit](V43_EVIDENCE_AUDIT_REPORT.md). See [final decision protocol](V43_FINAL_DECISION.md) "
        "and [ADR 0042](adr/0042-v43-final-retain-stable.md).",
        "", "**No frozen regression execution, production change, promotion, release or deployment.** "
        "No combined failed intervention and no new training. Future work needs separately authorized independent "
        "evidence or a genuinely new verified corpus mapping, not further tuning on these reused validation songs.",
        ""])
    return "\n".join(lines)


def run(protocol_sha):
    dest=inside(PROJECT,OUT)
    source,source_sha=vp.load_canonical(dest/"source-receipt.json")
    inputs,input_sha=vp.load_canonical(dest/"input-receipt.json")
    ledger_open(protocol_sha,source_sha,input_sha)
    need(not (dest/"aggregate.json").exists() and not (dest/"REPORT.md").exists(),"Final result already exists")
    need(source==source_manifest(source["commit"]) and inputs==input_manifest(protocol_sha),
         "Prospective final-decision receipts changed")
    # This is the first outcome read. Inputs are all explicitly allowlisted.
    obj=final_analysis()
    need(source==source_manifest(source["commit"]) and inputs==input_manifest(protocol_sha),
         "Final-decision receipts changed during verification")
    obj.update(protocol_sha256=protocol_sha,source_receipt_sha256=source_sha,input_receipt_sha256=input_sha)
    vp.write_json(dest/"aggregate.json",obj)
    (dest/"REPORT.md").write_text(render_report(obj),encoding="utf8")
    return dict(stage=STAGE,decision=obj["decision"],actual_rows=obj["vector_census"]["rows"],
                distinct_quality_vectors=obj["vector_census"]["distinct_vectors"],
                oracle_excluded=obj["historical_oracle_excluded"],
                aggregate_sha256=sha256(dest/"aggregate.json"),test_scored=False)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("command",choices=("prepare","run"))
    p.add_argument("--protocol-sha256",required=True)
    p.add_argument("--commit")
    a=p.parse_args(argv)
    if a.command=="prepare":
        need(bool(a.commit),"Prepare requires actual source base commit")
        result=prepare(a.protocol_sha256,a.commit)
    else:
        need(a.commit is None,"Run uses frozen source receipt")
        result=run(a.protocol_sha256)
    print(json.dumps(result,sort_keys=True))


if __name__=="__main__":
    main()
