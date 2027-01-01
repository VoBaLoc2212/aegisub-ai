"""Metadata-only preregistration and append-only attempt ledger, Roadmap #60."""
import argparse
from collections import defaultdict
from copy import deepcopy
import hashlib
import json
import platform
from pathlib import Path
import subprocess

from ..checkpoints import sha256
from ..workspace_guard import PROJECT, inside
from . import v4_boundary_labels as labels_audit

OUT=Path("outputs/training-v4/phase4-v43-protocol")
DEFAULT=OUT/"run1"
SEED=931
FOLDS=5
BASE=Path("outputs/training-v4")
PARENT_SHA="2389f6d13d2712467564ca60f63f70c8862e39eaaa4bba52206e7fd764b93400"
HOLDOUT_DIGEST="ad16885c3e72eb3650993b557304bdadba08cc406aca9fe4838d8fd51d436a9b"
# Pin metadata files and aggregate/protocol receipts, never raw data, models,
# caches, test artifacts, individual prediction or private trace contents.
PINS={
    "outputs/data-expansion-v3/corpus/lineage.json":"17a364f90d48a2f00951e1e7644706d4f9bd64ffa9e3e7afd203895c5ff95b6c",
    "outputs/data-expansion-v3/corpus/dataset-timing/manifest.json":"39f0ec547a007ffdf9de61df5b9240fa97c502dec93d160292b82e54d48267e5",
    "outputs/data-expansion-v3/corpus/recognition-only/manifest.json":"4a7b708fb42aea3ee3512a2e3bd515776d61841edb5e8c90ad84ae96ae9d6217",
    "outputs/data-expansion-v3/corpus/pairs-verified.csv":"2e424599b11ce20e7590517c01bdf40bb6036bb97c36ab5958810aa94cd35e6a",
    "outputs/train100-v1/dataset-timing/manifest.json":"556bef4270a26b9e7da53fa0fd07b16305343112d87004ba50ea7afe0eec3634",
    "outputs/train100-v1/recognition-only/manifest.json":"3cee0eef1cb45b1f72850d3a510853fdb697f803ae5b4e32f691ec990925ed2f",
    "outputs/train100-v1/pairs-verified.csv":"a27ce88b91e064de2dbda32d7632f61df49afd0e35103b414b01c4e0711a2b1e",
    "outputs/data-expansion-v3/features-legacy.json":"221edd6f202fede8faff1b779cfc17c4548b1637b61b4aac8464eed66eec45d6",
    "outputs/data-expansion-v3/features-expanded.json":"71b21f3ed0b1f35d392e4d0ed521ecaf20c6530344147cee6f1b25aa5e89ac97",
    str(BASE/"phase0-diagnostic/control/aggregate.json").replace("\\","/"):"d72b36d242d6a12e2ee5c5c076c0d9dda6fa11474f8dbf7c8bc86d165bc66f67",
    str(BASE/"phase0-diagnostic/expanded/aggregate.json").replace("\\","/"):"598c27b89b19259f307d0524b62f54465f36c96b0707b404dd81b7e320e8f1bc",
    str(BASE/"phase1-nbest/control/aggregate.json").replace("\\","/"):"e0951c9cc7bdd7ee738342153ba0aead2c6a2e1d57357f0b63b09cf1b51d516a",
    str(BASE/"phase1-nbest/expanded/aggregate.json").replace("\\","/"):"2fe331e0e6265ac784b6b762e62c0242408247f8e189ae72bc6aebe4d1c7fb42",
    str(BASE/"phase1-nbest/control/protocol.json").replace("\\","/"):"0656fbad42295340506ffbc90b94a9fb419bc6420690984960e9bc83aaa4f7c9",
    str(BASE/"phase1-nbest/expanded/protocol.json").replace("\\","/"):"0053c4a66347b83cee894066d429f5166f9fe5d266c78a9c6dff4cc021503e0a",
    str(BASE/"phase1-filters/control/aggregate.json").replace("\\","/"):"2d0f7c90ce0ec63af478e9141eaf001474ad0564e5a0b733d8488843871e5288",
    str(BASE/"phase1-filters/expanded/aggregate.json").replace("\\","/"):"76506c3fa53a767d9088c9cd60fb2b9923de5c9326521ab8ab11040865c4c33a",
    str(BASE/"phase1-filters/control/protocol.json").replace("\\","/"):"c1746f1f4e9e52ea17d97549a3bba0b13d79b96ed749c24adf91d49988656b0c",
    str(BASE/"phase1-filters/expanded/protocol.json").replace("\\","/"):"67e7a6da20252d0333d01d00be4bf284a6abb014c79590e88fa52bd368a2a4f3",
    str(BASE/"phase1-ranking/control/aggregate.json").replace("\\","/"):"b9d9b39f9d6edd35116cf09d3670a4ff09d09d8890e2cbf1b9f6274e8fd92c19",
    str(BASE/"phase1-ranking/expanded/aggregate.json").replace("\\","/"):"dc11ef9a238900b5d121e8c68837756b7d021132a8a0c759fd3eee9a9d74264e",
    str(BASE/"phase1-ranking/control/protocol.json").replace("\\","/"):"aa315002178a2c6503e7754aa8028a9cba06527f627710636a37eb92f00a5c43",
    str(BASE/"phase1-ranking/expanded/protocol.json").replace("\\","/"):"2c1524370fd1d3eaf430ac239da864070a795a10257c6d9dbe288a86021b5970",
    str(BASE/"phase2-boundary-audit/labels/run1/summary.json").replace("\\","/"):"56d936ce933bd56083dbaa8757262cbbe72bb39e798a5dcc8f3484bd4f7d990a",
    str(BASE/"phase2-boundary-audit/sensitivity/aggregate.json").replace("\\","/"):"4da6708057a6efb1c9e9fc4694b21f9f46223e6e1de7fadcaa6867dabb4d56bb",
    str(BASE/"phase2-boundary-predictor/run1/aggregate.json").replace("\\","/"):"716cbb96d3f682c67c17d3c68742c7817b2b8c0ee5a4c433b0da81dee7b6fdea",
    str(BASE/"phase2-boundary-predictor/run1/protocol.json").replace("\\","/"):"922008c0f27a90d05a3a338c7640ef48fb0a0f78930af6a2634d878b64e56730",
    str(BASE/"phase2-boundary-predictor/run1/training.json").replace("\\","/"):"ab45339ee55f96298d3eb6d636c843febb2ebab0883e75d3cf09e1f0fb88d3d1",
    str(BASE/"phase3-expansion-audit/run1/aggregate.json").replace("\\","/"):"65be08c85d05de535012d17455c693b7ed7e2fe3e08a5338cf21dcf1385dc02f",
    str(BASE/"phase3-validation-decision/run1/aggregate.json").replace("\\","/"):"2d16f9763f866445065bcc42cbbc68d27a6acc784101c0066d32aa1706e6f80f",
}
BASELINE=dict(errors=1978,chars=11786,check=158,lines=507,hit100=4361,units=5920,
              severe_unchecked=18,unchecked_misses=877,unchecked=4431,reference_lines=363,
              review_units=1635,output_units=6066,hit50=3892)
MAPPER=dict(legacy_first=True,max_char_edits=1,max_inserted_chars=1,max_deleted_chars=1,
            max_char_expansion_ratio="1/5",max_contiguous_incumbent_units=2,
            max_replacement_units=3,max_changed_neighborhoods=1,
            candidate_mappings_per_survivor=1,min_changed_unit_cs=8,
            fixed_outer_phrase_bounds=True,exact_normalized_candidate_text=True,
            evidence="existing valid CTC spans and independent-view support; no reference",
            ties="abstain on equal-cost distinct valid mapping",
            missing_conflicting_or_invalid="legacy/incumbent fallback")
ENDPOINT=dict(radius_cs=30,grid_cs=2,min_score=".60",min_gain=".15",
              min_word_cs=8,min_line_cs=20,split_merge=False,gap_recovery=False,
              recovered="unchanged",tie="closest to incumbent then earlier frame")
END_GUARDS={
    "EP-B4":dict(base="B2",only_guard="confidence margin",
                 threshold=".05",comparison="chosen score - max(incumbent score, second-best feasible distinct grid score)",
                 equality="inclusive",ties="distinct best-score tie abstains; missing score abstains"),
    "EP-B5":dict(base="B2",only_guard="absolute displacement",
                 max_abs_delta_cs=16,equality="inclusive",selection="keep B2's original selection; reject rather than clip/reselect"),
}
MODES={
    "selected_none":dict(control_config_index=2,expanded_config_index=1,
                         control=dict(mode="none",radius=3,delta=0,min_delta=0,prob=0,edit=0,flag_only=True),
                         expanded=dict(mode="none",radius=2,delta=0,min_delta=0,prob=0,edit=0,flag_only=True)),
    "sparse":dict(config_index=3,mode="sparse",radius=2,delta=".06",min_delta=".005",prob=".36",edit=".30",flag_only=True),
    "aligned":dict(config_index=6,mode="aligned",radius=2,delta=".10",min_delta=".02",prob=".42",edit=".35",flag_only=True),
}
MODEL_RECEIPTS={
    "V3_parent":PARENT_SHA,
    "Control100":"e87c818029ebbffeec8a5fa91ace25964a77509c8482ad39991c74442b937b23",
    "Expanded108":"769d4924b169399982b3ab55b84e73f2a49c6c6bf1ed0adceef73396dac17e47",
    "Control100_lock":"b09f6e90070d708906f623ff4c9087cd16bcd397aa895d64d3d035c677e71f04",
    "Expanded108_lock":"661946a3fce040722795bc80ce21fe94e1ee74dbe3c07316e020a71dfd1301ab",
    "boundary43":"9a2262335a17d1c14fc73afd2744af1fcb6743150a27fe475b5da323cf4d0a1e"
}
def _stage(issue, rows, *, replay=False, conditional=False, prerequisites=()):
    return dict(issue=issue,rows=list(rows),may_replay_validation=replay,conditional=conditional,
                prerequisites=list(prerequisites),max_initial_attempts=1,
                max_technical_retry=1 if replay else 0)
STAGES={
    "61-evidence":_stage(61,["public-receipt-repair"]),
    "63-scorer":_stage(63,["historical-gate-parity"],prerequisites=(62,)),
    "64-control":_stage(64,["E2-F0-sparse-legal","E2-F0-aligned-legal","E2-F0-union-legal"],replay=True,prerequisites=(62,)),
    "64-expanded":_stage(64,["E2-F0-sparse-legal","E2-F0-aligned-legal","E2-F0-union-legal"],replay=True,prerequisites=(62,)),
    "65-coverage":_stage(65,["fixed-component-baseline","Control100-R0","Expanded108-R0","Expanded108-R2-if-available"],prerequisites=(62,63)),
    "66-mapper":_stage(66,["single-frozen-mapper-synthetic"],conditional=True,prerequisites=(64,)),
    "67-control":_stage(67,[f"{m}-{v}" for m in MODES for v in ("legacy","mapper")],replay=True,
                        conditional=True,prerequisites=(63,64,65,66)),
    "67-expanded":_stage(67,[f"{m}-{v}" for m in MODES for v in ("legacy","mapper")],replay=True,
                         conditional=True,prerequisites=(63,64,65,66)),
    "68-endpoint":_stage(68,["B0","B1-start-only","B2-end-only","B3-both"],replay=True,prerequisites=(62,63)),
    "69-fixed-tails":_stage(69,["B0-fixed-pairs","B1-fixed-and-rematched","B2-fixed-and-rematched","B3-fixed-and-rematched"],
                           prerequisites=(68,)),
    "70-guards":_stage(70,["EP-B4-synthetic-if-supported","EP-B5-synthetic-if-supported"],conditional=True,prerequisites=(68,69)),
    "71-EP-B4":_stage(71,["B0-control","B2-control","EP-B4"],replay=True,conditional=True,prerequisites=(63,68,69,70)),
    "71-EP-B5":_stage(71,["B0-control","B2-control","EP-B5"],replay=True,conditional=True,prerequisites=(63,68,69,70)),
    "72-audit":_stage(72,["aggregate-comparability-audit"],prerequisites=(63,67,71)),
    "73-decision":_stage(73,["aggregate-only-final-decision"],prerequisites=(72,)),
}


def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()


def require_sha(value):
    if not isinstance(value,str) or len(value)!=64 or any(c not in "0123456789abcdef" for c in value):
        raise ValueError("Expected lowercase SHA-256")
    return value


def verify_pins(pins, resolve):
    for name,h in pins.items():
        require_sha(h)
        if sha256(resolve(name))!=h:
            raise ValueError("Stale protocol input receipt")


def checked_inputs():
    verify_pins(PINS,lambda p:inside(PROJECT,p))
    return dict(PINS)


def feature_metadata(path,identities):
    rows=json.loads(inside(PROJECT,path).read_text(encoding="utf-8-sig"))
    indexed={str(v["id"]):v for v in rows}
    expected={str(v["id"]):v for v in identities.values() if v["split"]!="test"}
    if len(indexed)!=len(rows) or set(indexed)!=set(expected):
        raise ValueError("Feature metadata split differs")
    for k,v in indexed.items():
        if v["audio"]!=expected[k]["audio"]:
            raise ValueError("Feature metadata audio differs")
        require_sha(v["mixed"]);require_sha(v["foreground"])
    return len(rows)


def metadata_only():
    """Reconcile verified source metadata; no model or acoustic byte access."""
    checked_inputs()
    root=inside(PROJECT,labels_audit.CORPUS)
    old=inside(PROJECT,labels_audit.LEGACY_CORPUS)
    recorded=labels_audit._read_json_receipt(root/"lineage.json")
    if (recorded["lineage_sha256"]!=labels_audit.EXPECTED_LINEAGE
            or digest({k:v for k,v in recorded.items() if k!="lineage_sha256"})!=labels_audit.EXPECTED_LINEAGE
            or recorded["parent_sha256"]!=PARENT_SHA):
        raise ValueError("Stale canonical lineage")
    rows,weak,_,identities=labels_audit._metadata_rows(
        root,recorded["expanded_snapshot"],weak_hash=recorded["weak_manifest_sha256"],
        pair_hash=recorded["pair_index_sha256"])
    _,_,_,legacy=labels_audit._metadata_rows(old,recorded["legacy_snapshot"],legacy=True)
    if (digest(identities)!=recorded["expanded_sources_sha256"]
            or digest(legacy)!=recorded["legacy_sources_sha256"]
            or any(identities.get(k)!=v for k,v in legacy.items())):
        raise ValueError("Source metadata lineage differs")
    receipt=labels_audit.verify_partition(rows,weak,recorded["expanded_snapshot"],recorded,recorded)
    if receipt["holdout_identity_sha256"]!=HOLDOUT_DIGEST:
        raise ValueError("Frozen holdout metadata mismatch")
    feature_counts={
        "legacy":feature_metadata("outputs/data-expansion-v3/features-legacy.json",legacy),
        "expanded":feature_metadata("outputs/data-expansion-v3/features-expanded.json",identities),
    }
    if feature_counts!={"legacy":112,"expanded":120}:
        raise ValueError("Development feature metadata count changed")
    return identities,recorded["expanded_snapshot"],receipt,feature_counts


def grouped_manifest(rows, *, seed=SEED, folds=FOLDS):
    if type(folds) is not int or folds<2 or type(seed) is not int:
        raise ValueError("Invalid fold protocol")
    groups=defaultdict(list)
    seen_id=set();seen_audio=set();group_splits={}
    partitions=defaultdict(list)
    for row in rows:
        identifier=str(row["id"]);family=str(row["group"]);split=row["split"]
        audio=require_sha(row["audio"]);label=require_sha(row["labels"]);scope=row["scope"]
        if (not identifier.strip() or not family.strip() or split not in ("train","validation","test")
                or identifier in seen_id or audio in seen_audio
                or group_splits.setdefault(family,split)!=split
                or scope not in ("timing_and_recognition","recognition_only")
                or (scope=="recognition_only" and split!="train")):
            raise ValueError("Duplicate identity or held-out group leakage")
        seen_id.add(identifier);seen_audio.add(audio)
        ident=dict(id=identifier,group=family,audio=audio,labels=label,scope=scope)
        partitions[split].append(ident)
        if split=="train":
            groups[family].append(ident)
    if len(groups)<folds or not partitions["validation"] or not partitions["test"]:
        raise ValueError("Incomplete fold scope")
    def order(family):
        return (-len(groups[family]),hashlib.sha256(f"{seed}\0{family}".encode("utf-8")).hexdigest(),family)
    assigned=[[] for _ in range(folds)]
    loads=[0]*folds;counts=[0]*folds
    for family in sorted(groups,key=order):
        j=min(range(folds),key=lambda i:(loads[i],counts[i],i))
        members=sorted(groups[family],key=lambda v:v["id"])
        assigned[j].append(dict(group=family,pairs=members))
        loads[j]+=len(members);counts[j]+=1
    result=[]
    for i,members in enumerate(assigned):
        n=sum(len(v["pairs"]) for v in members)
        weak=sum(p["scope"]=="recognition_only" for g in members for p in g["pairs"])
        result.append(dict(fold=i,groups=members,pairs=n,group_count=len(members),
                           timing_pairs=n-weak,recognition_only_pairs=weak))
    # Private fold artifact contains only training identities; heldouts are
    # separate digest/count receipts, not candidates for group assignment.
    holdouts={s:dict(pairs=len(partitions[s]),
                     groups=len({v["group"] for v in partitions[s]}),
                     identity_sha256=digest(sorted(partitions[s],key=lambda v:v["id"])))
              for s in ("validation","test")}
    return dict(schema_version=1,seed=seed,fold_count=folds,folds=result,
                train_pairs=len(partitions["train"]),train_groups=len(groups),
                holdouts=holdouts,
                boundary_targets="timing_and_recognition only")


def validate_folds(manifest, rows):
    expected=grouped_manifest(rows,seed=manifest["seed"],folds=manifest["fold_count"])
    if canonical(expected)!=canonical(manifest):
        raise ValueError("Fold membership changed, duplicate or invalid assignment")
    return True


def protocol_definition():
    actual_stages=deepcopy(STAGES)
    replay_stages=[k for k,v in actual_stages.items() if v["may_replay_validation"]]
    return dict(
        hypothesis={"rewrite":"bounded mapping can recover legal text without downstream confidence/timing/harm regression",
                    "endpoint":"separate original start/end effects; a single stricter guard may preserve end benefit safely"},
        baseline=deepcopy(BASELINE),fixed_reference_totals=dict(chars=11786,units=5920,phrases=363),
        fixed_window_lines=507,original_matched=dict(phrases=131,chars=3773,incumbent_edits=482,erroneous_incumbents=92),
        policies=dict(search=dict(name="E2",beam_width=5,returned_n=3,token_top_k=5,insertion_penalty=".25",early_agreement=True),
                      filter=dict(name="F0",length_min=".70",length_max="1.12",edit_max=".45",
                                  min_view_delta="-.025",timing_eligibility="historical"),
                      modes=deepcopy(MODES),ranking="R0 historical first eligible, no threshold/ordering changes",
                      calibration="historical #40 F0 per-mode LOSO fits on other eleven validation songs, frozen .32 threshold; stable V3 locked calibrator unchanged",
                      mapper=deepcopy(MAPPER),endpoint=deepcopy(ENDPOINT),end_guards=deepcopy(END_GUARDS)),
        expected_diagnostic_counts=dict(control=dict(survivors=1395,legal_union=285,sparse_failures=1111,
                  surviving_oracle=393,sparse_legal_oracle=475,eligible_oracle=482,exact_legal=2),
                  expanded=dict(survivors=1416,legal_union=309,sparse_failures=1107,
                  surviving_oracle=390,sparse_legal_oracle=475,eligible_oracle=482,exact_legal=3)),
        expected_endpoint_parity=dict(B0=dict(B5_assignments=349,B0_matched=131,
                    event_tp=dict(start50=206,start100=271,end50=87,end100=152)),
                B3=dict(errors=1934,chars=11786,check=161,lines=507,hit100=4355,hit50=3883,
                        units=5920,unchecked_misses=865,unchecked=4393,severe_unchecked=17,
                        review_units=1656,output_units=6049,reference_lines=363,
                        start_moved=48,end_moved=163,B5_assignments=349,
                        event_tp=dict(start50=211,start100=273,end50=102,end100=172))),
        stage_matrix=actual_stages,max_validation_replay_stages=len(replay_stages),
        max_registered_replay_rows=sum(len(actual_stages[k]["rows"]) for k in replay_stages),
        max_validation_initial_replays=len(replay_stages),max_validation_failure_retries=len(replay_stages),
        max_validation_total_attempts=2*len(replay_stages),
        retry_policy="one technical failure-only retry per replay stage, before any usable outcome accessed; preserve failed attempt, identical registered policy, immutable input receipts; no retry for safety failure or score",
        timing={"rewrite":"same cached-acoustic V4-stage scope; one warm-up + three synchronized timed workloads, median/p95, shared extraction once; no new acoustic cache",
                "endpoints":"#43 scope, one measured synchronized full comparison with no extra model warm-up; include intervention, shared predictor and locked recognizer, exclude common I/O/recovery/scoring; repeat identical policy only technical failure",
                "hardware":"same local RTX 3070 8 GiB, staged CUDA, CUDA free >=4 GiB, Torch allocated <=4 GiB, disk free >=15 GiB; one ComputeLock and one GPU stage at a time",
                "limits":{"gpu_free_bytes":4*1024**3,"peak_torch_allocated_bytes":4*1024**3,"disk_free_bytes":15*1024**3,
                          "per_replay_timeout_seconds":3600,"max_rewrite_stage_ratio":2,"max_endpoint_stage_ratio":1.5}},
        score_contract=dict(
            baseline_comparator="stable V3+TimingV2; same-mode R0/B2 separate",
            five_gates="exact integer ratios, own predicted-line/unchecked counts, all five nonregression plus existing meaningful gain; fail on evaluator disagreement",
            meaningful={"cer_pp_down":"0.10","check_pp_down":"1","joint_pp_up":"0.20","severe_unchecked_down":2},
            review=["CHECK_abs_count","CHECK_line_rate","CHECK_lines_per_song","CHECK_lines_per_recording_minute","review_units",
                    "unique_flagged_duration_cs_per_song_interval_union","severe_unchecked",
                    "rewrites_cross_stable_final_CHECK","rewrites_cross_same_mode_legacy_CHECK","V4_RECOGNITION_CHANGE_hard_reason",
                    "mandatory_flag_before_after_calibration","review_reason_frequency"],
            workload_gate="No increased absolute CHECK count, review units or unique flagged duration versus applicable same-mode and stable comparator; missing required evidence blocks candidate review, not zero",
            undefined="N/A when denominator zero or required historical fields absent; no imputation",
            paired_uncertainty={"seed":SEED,"bootstrap_recording_groups_replicates":2000,
                "interval":"paired percentile 2.5/97.5 with whole recording-group resampling and within-replicate paired numerator/denominator sums",
                "also":"macro song deltas, better/same/worse, leave-one-group-out; not independent generalization",
                "sparse_bin_n_lt":5},
            separate_arms=True,oracle_rows_not_candidates=True),
        conditional_rules={
            "mapper":"Proceed only if #64 shows measured legal-gap failures compatible with frozen bounds, #65 complete paired/cohort evidence and #63 scorer; otherwise defer; no relaxation",
            "mapper_target":{"control_legal_max":454,"expanded_legal_max":453,
                "both_arms":"at least 25% legal gap reduction; actual positive applied gain, no invalid timing or added correct-incumbent damage, same-mode and stable gates + workload"},
            "endpoint_guards":"Only after #68 isolates end effect and #69 supports corresponding risk pattern; defer unsupported guard; do not combine or select a different threshold",
            "endpoint_target":{"errors_max":1948,"check_max":158,"joint100_min":4361,
                "severe_unchecked_max":18,"unchecked_rate_max":[877,4431],"end_f1_100_min":"0.39",
                "invalid_final_songs_max":0,"stage_ratio_max":"1.5",
                "branch":"preserve #43 four event-F1 nonregression, B0 fragmentation and zero-uncovered nonregression, B5 assignment nonregression and meaningful boundary gain"},
            "no_combine_failed":True},
        fixed_pair_bins=dict(iou=["<1/4","[1/4,1/2)","[1/2,3/4)",">=3/4"],
                            reference_duration_ms=["<=500","501-1000","1001-3000",">3000"],
                            b0_component=["one-to-one","one-to-many","many-to-one","many-to-many"],
                            neighboring_gap_cs=["overlap","touching","1-8","9-45",">45"],
                            tails_strictly_above_ms=[500,1000,2000],sparse_bin_n_lt=5,
                            quantiles="nearest rank p90/p95; signed prediction minus reference; no unmatched imputation"),
        tie_rules={"oracle":"Min edit distance with incumbent fallback; if equal prefer incumbent, then immutable generation rank, then normalized candidate text; no summed overlapping counterfactual gains",
                   "component":"Temporal order by start,end,immutable local identity; positive overlap graph and #42 max cardinality, max exact IoU, stable IDs; never reference text in matching",
                   "mapper":"equal-cost distinct valid mapping abstains",
                   "final":"among qualifying actual interventions only, fewest character errors, lower absolute CHECK count, higher joint hit count, lower severe unchecked, lower exact unchecked miss ratio, smaller fixed row identifier; no pooling arms"},
        stop_rules="stop on baseline, identity or protocol mismatch; no frozen test, source scan, expansion, ASR fitting, release, deployment, #44/#46; negative measured result completes task",
        amendments={"allowed":"at most one prospectively registered amendment per conditional mapper or guard before its first outcome/attempt; only synthetic implementation constraint or valid grouped-train-only evidence, not validation-derived thresholds",
                    "must":"new versioned receipt binds base hash, exact setting/affected stage, rationale, evidence digest, unchanged matrix/denominators/gates/other policies, owner-approved PR before affected stage starts; never overwrite base",
                    "no_opportunistic":"validation outcomes may justify conditional deferral, never parameter sweep or broaden attempt budget; if no independent evidence, retain fixed engineering definitions or defer",
                    "enforcement":"base ledger rejects arbitrary amendments; a separately versioned verifier/receipt must be explicitly registered in a new reviewed PR before any affected comparison; otherwise base policy only"},
    )


def verify_source_hash(expected):
    raw=Path(__file__).read_bytes()
    variants=(raw,raw.replace(b"\r\n",b"\n"),raw.replace(b"\r\n",b"\n").replace(b"\n",b"\r\n"))
    if expected not in {hashlib.sha256(x).hexdigest() for x in variants}:
        raise ValueError("Registered source differs")


def write_json(path,obj):
    with path.open("xb") as f:
        f.write(canonical(obj))


def load_canonical(path):
    raw=path.read_bytes()
    obj=json.loads(raw)
    if canonical(obj)!=raw:
        raise ValueError("Noncanonical or changed registration")
    return obj,hashlib.sha256(raw).hexdigest()


def registration_bundle(identities,snapshot,receipt,feature_counts,commit,source,pins):
    folds=grouped_manifest(list(identities.values()))
    if (folds["train_pairs"]!=108 or folds["train_groups"]!=104
            or sum(v["recognition_only_pairs"] for v in folds["folds"])!=1
            or any(folds["holdouts"][s]["pairs"]!=12 for s in ("validation","test"))):
        raise ValueError("Unexpected current frozen cohort")
    validate_folds(folds,list(identities.values()))
    protocol=dict(schema_version=1,roadmap=60,issue=62,registration_commit=commit,
                  registration_source_sha256=source,input_receipts=pins,
                  lineage_receipt=receipt,feature_receipt_metadata_rows=feature_counts,
                  holdout_snapshot_sha256={s:digest(snapshot["splits"][s]) for s in ("validation","test")},
                  fold_manifest_sha256=digest(folds),fold_counts=[{k:v[k] for k in
                    ("fold","pairs","group_count","timing_pairs","recognition_only_pairs")} for v in folds["folds"]],
                  registration_host=dict(os=platform.system(),python=platform.python_version()),
                  seed=SEED,model_receipts_from_historical_metadata=deepcopy(MODEL_RECEIPTS),
                  prior_exposure=dict(
                    control="Control100 already optimized original 100 training pairs; 12 validation used repeatedly",
                    expanded="Expanded108 already optimized approved 108 training pairs; 12 validation used repeatedly",
                    boundary="Existing #43 boundary classifier already fit all 107 timing train pairs; no unbiased held-out estimate from any registered fold",
                    calibration="Historical V3 locked CHECK and #40/#41 validation LOSO fits have validation exposure; LOSO not independence across repeated policy choices",
                    fold_use="Grouping is a prospective optimization partition only; no trained checkpoint evaluated on its previously seen groups can claim out-of-fold model generalization; no new fitting here",
                    inference="All #60 actual validation results remain exploratory repeated development comparisons, not fresh/generalization test"),
                  raw_heldout_opened=False,feature_arrays_opened=False,model_bytes_opened=False,
                  decision_protocol=protocol_definition())
    registration=dict(schema_version=1,protocol_sha256=digest(protocol),fold_manifest_sha256=digest(folds))
    return protocol,folds,registration


def register(out=DEFAULT):
    path=inside(PROJECT,out);root=inside(PROJECT,OUT)
    if path==root or not path.is_relative_to(root) or path.exists():
        raise ValueError("Choose fresh private protocol child")
    ids,snapshot,receipt,features=metadata_only()
    pins=checked_inputs()
    protocol,folds,registration=registration_bundle(ids,snapshot,receipt,features,
            subprocess.check_output(["git","rev-parse","HEAD"],cwd=PROJECT,text=True).strip(),
            sha256(Path(__file__)),pins)
    if checked_inputs()!=pins:
        raise ValueError("Metadata changed during registration")
    path.mkdir(parents=True,exist_ok=False)
    write_json(path/"protocol.json",protocol)
    write_json(path/"private-folds.json",folds)
    write_json(path/"registration-receipt.json",registration)
    return registration,protocol["fold_counts"]


def verify_bundle(protocol,folds,registration,expected_sha,*,current_pins):
    require_sha(expected_sha)
    if (registration!={"schema_version":1,"protocol_sha256":digest(protocol),"fold_manifest_sha256":digest(folds)}
            or digest(protocol)!=expected_sha or protocol["fold_manifest_sha256"]!=digest(folds)
            or protocol["input_receipts"]!=current_pins
            or protocol["decision_protocol"]!=protocol_definition()):
        raise ValueError("Stale, changed or unregistered protocol")
    return True


def verify_registration(out,expected_sha):
    path=inside(PROJECT,out);root=inside(PROJECT,OUT)
    if path==root or not path.is_relative_to(root):
        raise ValueError("Invalid protocol path")
    protocol,_=load_canonical(path/"protocol.json")
    folds,_=load_canonical(path/"private-folds.json")
    receipt,_=load_canonical(path/"registration-receipt.json")
    ids,snapshot,meta,features=metadata_only()
    verify_bundle(protocol,folds,receipt,expected_sha,current_pins=checked_inputs())
    verify_source_hash(protocol["registration_source_sha256"])
    validate_folds(folds,list(ids.values()))
    if (protocol["lineage_receipt"]!=meta or protocol["feature_receipt_metadata_rows"]!=features
            or protocol["holdout_snapshot_sha256"]!={s:digest(snapshot["splits"][s]) for s in ("validation","test")}):
        raise ValueError("Registered metadata changed")
    return protocol


def attempt_dir(path,stage):
    if stage not in STAGES:
        raise ValueError("Unregistered stage")
    return path/"attempts"/stage


def begin_attempt(path,stage,protocol_sha,source_receipt_sha,input_receipt_sha,reason):
    """Append immutable pre-execution record; callers pin exact inputs/row IDs."""
    require_sha(protocol_sha);require_sha(source_receipt_sha);require_sha(input_receipt_sha)
    if not isinstance(reason,str) or not reason.strip():
        raise ValueError("Attempt reason required")
    folder=attempt_dir(path,stage)
    if (folder/"00-disposition.json").exists():
        raise ValueError("Stage already deferred/blocked")
    folder.mkdir(parents=True,exist_ok=True)
    n=1
    previous_hash=None
    if (folder/"01-start.json").exists():
        first,_=load_canonical(folder/"01-start.json")
        if not (folder/"01-result.json").exists():
            raise ValueError("Unresolved attempt")
        previous,previous_hash=load_canonical(folder/"01-result.json")
        if (STAGES[stage]["max_technical_retry"]!=1
                or previous["status"]!="technical_failure" or previous["usable_outcome_accessed"]
                or first["protocol_sha256"]!=protocol_sha or previous["protocol_sha256"]!=protocol_sha
                or previous["started_sha256"]!=digest(first)
                or first["planned_rows"]!=STAGES[stage]["rows"]
                or first["input_receipt_sha256"]!=input_receipt_sha
                or (folder/"02-start.json").exists()):
            raise ValueError("No registered retry available")
        n=2
    record=dict(schema_version=1,stage=stage,attempt=n,protocol_sha256=protocol_sha,
                source_receipt_sha256=source_receipt_sha,input_receipt_sha256=input_receipt_sha,
                planned_rows=STAGES[stage]["rows"],reason=reason,previous_attempt_result_sha256=previous_hash)
    write_json(folder/f"{n:02}-start.json",record)
    return record


def finish_attempt(path,stage,number,protocol_sha,status,usable_outcome_accessed,artifact_sha,reason):
    if status not in ("complete","technical_failure","blocked","deferred") or type(usable_outcome_accessed) is not bool:
        raise ValueError("Invalid attempt disposition")
    require_sha(protocol_sha)
    if artifact_sha is not None:
        require_sha(artifact_sha)
    if status=="complete" and not artifact_sha:
        raise ValueError("Completed attempt requires artifact receipt")
    if not reason.strip() or number not in (1,2):
        raise ValueError("Missing attempt disposition reason")
    folder=attempt_dir(path,stage)
    started,_=load_canonical(folder/f"{number:02}-start.json")
    if started["protocol_sha256"]!=protocol_sha or started["attempt"]!=number:
        raise ValueError("Attempt registration mismatch")
    record=dict(schema_version=1,stage=stage,attempt=number,protocol_sha256=protocol_sha,
                status=status,usable_outcome_accessed=usable_outcome_accessed,
                artifact_sha256=artifact_sha,reason=reason,started_sha256=digest(started))
    write_json(folder/f"{number:02}-result.json",record)
    return record


def defer_stage(path,stage,protocol_sha,status,reason):
    if status not in ("blocked","deferred") or not reason.strip():
        raise ValueError("Invalid no-attempt disposition")
    require_sha(protocol_sha)
    folder=attempt_dir(path,stage)
    folder.mkdir(parents=True,exist_ok=True)
    if any(folder.glob("*-start.json")):
        raise ValueError("Resolve existing attempt instead")
    record=dict(schema_version=1,stage=stage,protocol_sha256=protocol_sha,
                status=status,reason=reason,planned_rows=STAGES[stage]["rows"])
    write_json(folder/"00-disposition.json",record)
    return record


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",nargs="?",default="register",choices=(
        "register","verify","attempt-start","attempt-finish","defer"))
    p.add_argument("--out",type=Path,default=DEFAULT)
    p.add_argument("--protocol-sha256")
    p.add_argument("--stage",choices=tuple(STAGES))
    p.add_argument("--source-receipt-sha256")
    p.add_argument("--input-receipt-sha256")
    p.add_argument("--attempt",type=int)
    p.add_argument("--status",choices=("complete","technical_failure","blocked","deferred"))
    p.add_argument("--usable-outcome-accessed",choices=("yes","no"))
    p.add_argument("--artifact-sha256")
    p.add_argument("--reason",default="")
    args=p.parse_args(argv)
    try:
        if args.action=="register":
            registration,counts=register(args.out)
            report=dict(**registration,fold_counts=counts,train_pairs=108,train_groups=104,
                        frozen_validation=12,frozen_test=12,metadata_only=True)
        else:
            protocol=verify_registration(args.out,args.protocol_sha256)
            path=inside(PROJECT,args.out)
            if args.action=="verify":
                report=dict(verified=True,protocol_sha256=args.protocol_sha256,metadata_only=True)
            elif args.action=="attempt-start":
                record=begin_attempt(path,args.stage,args.protocol_sha256,args.source_receipt_sha256,
                                     args.input_receipt_sha256,args.reason)
                report=dict(stage=record["stage"],attempt=record["attempt"],record_sha256=digest(record))
            elif args.action=="attempt-finish":
                if args.usable_outcome_accessed is None:
                    raise ValueError("Explicit outcome access status required")
                record=finish_attempt(path,args.stage,args.attempt,args.protocol_sha256,args.status,
                                      args.usable_outcome_accessed=="yes",args.artifact_sha256,args.reason)
                report=dict(stage=record["stage"],attempt=record["attempt"],record_sha256=digest(record))
            else:
                record=defer_stage(path,args.stage,args.protocol_sha256,args.status,args.reason)
                report=dict(stage=record["stage"],status=record["status"],record_sha256=digest(record))
    except Exception as exc:
        raise SystemExit("V4.3 protocol operation failed: "+type(exc).__name__) from None
    print(json.dumps(report,sort_keys=True))


if __name__=="__main__":
    main()
