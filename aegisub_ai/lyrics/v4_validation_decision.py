"""Aggregate-only validation decision for roadmap #33 / Issue #47.

No inference, weights, raw/private artifacts, candidate generation, features,
training, frozen-test scoring, or production change. Exact pinned receipts.
"""
import argparse
import hashlib
import json
from fractions import Fraction
from pathlib import Path
import subprocess

from ..checkpoints import save_json
from ..workspace_guard import PROJECT, inside
from . import v4_eval as ev

BASE=Path("outputs/training-v4")
OUT=BASE/"phase3-validation-decision"/"run1"
ARMS=("control","expanded")
PHASE0={
    "control":"d72b36d242d6a12e2ee5c5c076c0d9dda6fa11474f8dbf7c8bc86d165bc66f67",
    "expanded":"598c27b89b19259f307d0524b62f54465f36c96b0707b404dd81b7e320e8f1bc",
}
NBEST={
    "control":"e0951c9cc7bdd7ee738342153ba0aead2c6a2e1d57357f0b63b09cf1b51d516a",
    "expanded":"2fe331e0e6265ac784b6b762e62c0242408247f8e189ae72bc6aebe4d1c7fb42",
}
FILTER={
    "control":"2d0f7c90ce0ec63af478e9141eaf001474ad0564e5a0b733d8488843871e5288",
    "expanded":"76506c3fa53a767d9088c9cd60fb2b9923de5c9326521ab8ab11040865c4c33a",
}
RANK={
    "control":"b9d9b39f9d6edd35116cf09d3670a4ff09d09d8890e2cbf1b9f6274e8fd92c19",
    "expanded":"dc11ef9a238900b5d121e8c68837756b7d021132a8a0c759fd3eee9a9d74264e",
}
PARENT="2389f6d13d2712467564ca60f63f70c8862e39eaaa4bba52206e7fd764b93400"
MODEL={
    "control":"e87c818029ebbffeec8a5fa91ace25964a77509c8482ad39991c74442b937b23",
    "expanded":"769d4924b169399982b3ab55b84e73f2a49c6c6bf1ed0adceef73396dac17e47",
}
FEATURE={
    "control":"221edd6f202fede8faff1b779cfc17c4548b1637b61b4aac8464eed66eec45d6",
    "expanded":"71b21f3ed0b1f35d392e4d0ed521ecaf20c6530344147cee6f1b25aa5e89ac97",
}
LOCK={
    "control":"b09f6e90070d708906f623ff4c9087cd16bcd397aa895d64d3d035c677e71f04",
    "expanded":"661946a3fce040722795bc80ce21fe94e1ee74dbe3c07316e020a71dfd1301ab",
}
LABEL_SUMMARY="56d936ce933bd56083dbaa8757262cbbe72bb39e798a5dcc8f3484bd4f7d990a"
SENSITIVITY="4da6708057a6efb1c9e9fc4694b21f9f46223e6e1de7fadcaa6867dabb4d56bb"
BOUNDARY="716cbb96d3f682c67c17d3c68742c7817b2b8c0ee5a4c433b0da81dee7b6fdea"
BOUNDARY_PROTOCOL="922008c0f27a90d05a3a338c7640ef48fb0a0f78930af6a2634d878b64e56730"
BOUNDARY_TRAINING="ab45339ee55f96298d3eb6d636c843febb2ebab0883e75d3cf09e1f0fb88d3d1"
BOUNDARY_MODEL="9a2262335a17d1c14fc73afd2744af1fcb6743150a27fe475b5da323cf4d0a1e"
EXPANSION="65be08c85d05de535012d17455c693b7ed7e2fe3e08a5338cf21dcf1385dc02f"
REFERENCE_DENOMINATORS={"chars":11786,"units":5920,"reference_lines":363}
STABLE_COUNTS={"errors":1978,"chars":11786,"check":158,"lines":507,"hit100":4361,
               "units":5920,"severe_unchecked":18,"unchecked":4431,"unchecked_misses":877,
               "reference_lines":363}
CORE_COMMIT="ae8b6fd5a775f56415b64b07f9330662aca232f6"
SEARCH_COMMIT="96e06ead37c7123c597d33c1a802509138d066b3"
BOUNDARY_MERGE="3cc05dd80e9449bc2b99499410f717bcaf865d73"
FILTER_VARIANTS=("F0","F1a","F1b","F2","F3","F4")
RANK_VARIANTS=("R0","R1","R2")
ACTIVE_MODES=("sparse_diagnostic","aligned_diagnostic")
FILTER_MODES=("selected_none",*ACTIVE_MODES)
SEARCH_VARIANTS=("E0","E1","E2","E3","E4a","E4b")
METRIC_KEYS=("cer","check_pct","joint100_pct","severe_unchecked","unchecked_miss_pct")
AGGREGATE_RECEIPTS={
    **{f"phase0-diagnostic/{a}/aggregate.json":PHASE0[a] for a in ARMS},
    **{f"phase1-nbest/{a}/aggregate.json":NBEST[a] for a in ARMS},
    **{f"phase1-filters/{a}/aggregate.json":FILTER[a] for a in ARMS},
    **{f"phase1-ranking/{a}/aggregate.json":RANK[a] for a in ARMS},
    "phase2-boundary-audit/labels/run1/summary.json":LABEL_SUMMARY,
    "phase2-boundary-audit/sensitivity/aggregate.json":SENSITIVITY,
    "phase2-boundary-predictor/run1/aggregate.json":BOUNDARY,
    "phase2-boundary-predictor/run1/protocol.json":BOUNDARY_PROTOCOL,
    "phase2-boundary-predictor/run1/training.json":BOUNDARY_TRAINING,
    "phase3-expansion-audit/run1/aggregate.json":EXPANSION,
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_aggregate(relative):
    """Only compiled-in aggregate/protocol/summary paths, no private inputs."""
    if relative not in AGGREGATE_RECEIPTS:
        raise ValueError("Unapproved aggregate input")
    data=inside(PROJECT,BASE/relative).read_bytes()
    if digest(data)!=AGGREGATE_RECEIPTS[relative]:
        raise ValueError("Aggregate receipt mismatch")
    return json.loads(data)


def verify_source(path,expected,*,commit=None):
    # Read only repository source, never the outputs paths embedded in
    # historical protocols (those are reported receipts, not opened files).
    p=Path(path)
    if p.is_absolute() or p.parts[:2]!=("aegisub_ai","lyrics") or p.suffix!=".py" or ".." in p.parts:
        raise ValueError("Refusing non-source path")
    if commit:
        data=subprocess.check_output(["git","show",f"{commit}:{p.as_posix()}"],cwd=PROJECT)
    else:
        data=inside(PROJECT,p).read_bytes()
    if digest(data)==expected:
        return "exact"
    lf=data.replace(b"\r\n",b"\n")
    if expected in (digest(lf),digest(lf.replace(b"\n",b"\r\n"))):
        return "newline_normalized"
    raise ValueError("Source revision receipt mismatch")


def verify_protocol_sources(protocol,commit):
    if protocol["commit"]!=commit:
        raise ValueError("Unexpected benchmark base commit")
    verified={}
    for name,value in protocol["source_hashes"].items():
        p=Path(name)
        if len(p.parts)==1:
            p=Path("aegisub_ai/lyrics")/p
        if p.parts[:2]!=("aegisub_ai","lyrics"):
            continue # recorded external-to-source receipts; never opened
        verified[str(p.as_posix())]=verify_source(p,value)
    if not verified:
        raise ValueError("No historical source fingerprints")
    return verified


def verify_validation(obj,*,arm=None):
    if (obj.get("schema_version")!=1 or obj.get("split")!="validation"
            or obj.get("test_scored") is not False
            or obj.get("production_changed",False) is not False
            or (arm is not None and obj.get("arm")!=arm)):
        raise ValueError("Incomparable validation lineage")


def validate_counts(counts,expected=REFERENCE_DENOMINATORS,*,fixed_lines=None):
    keys=("errors","chars","check","lines","hit100","units","severe_unchecked",
          "unchecked","unchecked_misses","reference_lines")
    if any(type(counts.get(k)) is not int or counts[k]<0 for k in keys):
        raise ValueError("Quality metrics require raw nonnegative integer counts")
    if any(counts[k]<=0 for k in ("chars","lines","units","unchecked")):
        raise ValueError("Undefined denominator")
    if any(counts.get(k)!=v for k,v in expected.items()):
        raise ValueError("Incomparable reference denominator")
    if fixed_lines is not None and counts["lines"]!=fixed_lines:
        raise ValueError("Unexpected predicted line change for fixed-window experiment")
    if (counts["check"]>counts["lines"] or counts["hit100"]>counts["units"]
            or counts["unchecked_misses"]>counts["unchecked"]
            or counts["severe_unchecked"]>counts["lines"]-counts["check"]):
        raise ValueError("Impossible metric totals")
    if "review_units" in counts and "output_units" in counts:
        if counts["review_units"]+counts["unchecked"]!=counts["output_units"]:
            raise ValueError("Review denominator does not conserve output units")
    return counts


def rates(c):
    return dict(cer=Fraction(100*c["errors"],c["chars"]),
        check_pct=Fraction(100*c["check"],c["lines"]),
        joint100_pct=Fraction(100*c["hit100"],c["units"]),
        severe_unchecked=Fraction(c["severe_unchecked"]),
        unchecked_miss_pct=Fraction(100*c["unchecked_misses"],c["unchecked"]))


def exact_gates(base,new):
    """Same mathematical, unrounded v4_eval.eligibility rules at exact equality."""
    b,n=rates(base),rates(new)
    improvement={k:(n[k]-b[k] if k=="joint100_pct" else b[k]-n[k]) for k in METRIC_KEYS}
    thresholds={"cer":Fraction(1,10),"check_pct":Fraction(1),"joint100_pct":Fraction(1,5),
                "severe_unchecked":Fraction(2)}
    meaningful={k:improvement[k]>=v for k,v in thresholds.items()}
    gates=dict(cer_nonregression=improvement["cer"]>=0,
        check_nonregression=improvement["check_pct"]>=0,
        joint_nonregression=improvement["joint100_pct"]>=0,
        severe_unchecked_nonregression=improvement["severe_unchecked"]>=0,
        unchecked_rate_nonregression=improvement["unchecked_miss_pct"]>=0,
        meaningful=any(meaningful.values()))
    return gates,meaningful,improvement


def quality_decision(base,new,expected=REFERENCE_DENOMINATORS,*,fixed_lines=None):
    validate_counts(base,expected)
    validate_counts(new,expected,fixed_lines=fixed_lines)
    gates,meaningful,improvement=exact_gates(base,new)
    legacy,legacy_ok=ev.eligibility(base,new)
    conformance=legacy==gates and legacy_ok==all(gates.values())
    # Fail closed at a possible floating-point threshold disagreement. The
    # mathematically exact decision is exposed; never change serving gates.
    return dict(metrics=ev.metrics(new),gates=gates,meaningful_thresholds=meaningful,
                improvement_exact={k:str(v) for k,v in improvement.items()},
                improvement_pp_or_count={k:float(v) for k,v in improvement.items()},
                exact_rates={k:str(v) for k,v in rates(new).items()},
                legacy_gates=legacy,legacy_conformance=conformance,
                quality_eligible=all(gates.values()) and conformance)


def actual_row(name,issue,arm,variant,mode,base,counts,*,stage_admissible,
               stage_reason,recorded_metrics=None,recorded_gates=None,recorded_eligible=None,
               fixed_lines=None,checkpoint=None,additional=None):
    q=quality_decision(base,counts,fixed_lines=fixed_lines)
    if not q["legacy_conformance"]:
        raise ValueError("Exact and original evaluator gates disagree; refuse handoff")
    if recorded_metrics is not None and recorded_metrics!=q["metrics"]:
        raise ValueError("Recorded metrics differ from raw totals")
    if recorded_gates is not None and recorded_gates!=q["legacy_gates"]:
        raise ValueError("Recorded gates differ from original evaluator")
    if recorded_eligible is not None and recorded_eligible!=q["quality_eligible"]:
        raise ValueError("Recorded eligibility differs from original evaluator")
    return dict(id=name,issue=issue,arm=arm,variant=variant,mode=mode,kind="actual_full_validation",
        checkpoint_sha256=checkpoint,counts=counts,**q,stage_admissible=stage_admissible,
        stage_reason=stage_reason,regression_candidate=stage_admissible and q["quality_eligible"],
        additional=additional or {})


def choose(rows):
    eligible=[r for r in rows if r.get("kind")=="actual_full_validation" and r.get("regression_candidate") is True]
    if not eligible:
        return dict(status="retain_stable",selected=None,eligible_count=0,
                    reason="No complete comparable intervention passes all quality and branch-specific gates.")
    # Preserve the evaluator's deterministic quality ranking for a distinct
    # single candidate, never combine interventions or choose on test.
    def key(row):
        m=rates(row["counts"])
        return (m["cer"],m["severe_unchecked"],m["unchecked_miss_pct"],m["check_pct"],-m["joint100_pct"],row["id"])
    winner=min(eligible,key=key)
    return dict(status="separate_review_only",selected=winner["id"],eligible_count=len(eligible),
                reason="Only validation-eligible; regression evaluation requires separate authorization.")


def oracle_row(name,arm,variant,row):
    c=row["oracle"]["aggregate"]["counts"]
    expected={"trace_phrases":507,"matched_phrases":131,"reference_chars":3773,
              "incumbent_error_phrases":92,"incumbent_edits":482}
    if any(c.get(k)!=v for k,v in expected.items()) or c["applied_edits"]!=482 or c["changed_phrases"]!=0:
        raise ValueError("Incomparable or changed N-best matched oracle")
    return dict(id=name,issue=39,arm=arm,variant=variant,mode="selected_none",
        kind="oracle_only",checkpoint_sha256=MODEL[arm],stage_admissible=False,
        stage_reason="Fixed mode-none matched oracle; no full intervention or rewrite safety.",
        regression_candidate=False,matched_counts={k:c[k] for k in (
            *expected,"generated_min_edits","surviving_min_edits","applied_edits",
            "generated_candidate_error_exact_hits","surviving_candidate_error_exact_hits")},
        e2e_seconds=row["timing"]["e2e_seconds"]["median"],search_decision=row.get("decision"))


def ensure_keys(obj,expected,message):
    if set(obj)!=set(expected):
        raise ValueError(message)


def check_phase0(arm,p):
    verify_validation(p,arm=arm)
    if (p["historical_lock_sha256"]!=LOCK[arm] or p["model_sha256"]!=MODEL[arm]
            or p["feature_receipt_sha256"]!=FEATURE[arm] or p["parent_sha256"]!=PARENT
            or p["source_hashes"]["model"]!=MODEL[arm]
            or p["parity"]["matching"]!=104 or p["parity"]["configurations"]!=104):
        raise ValueError("Phase 0 lineage/candidate receipt mismatch")
    validate_counts(p["baseline_counts"],fixed_lines=507)
    if any(p["baseline_counts"].get(k)!=v for k,v in STABLE_COUNTS.items()):
        raise ValueError("Stable validation baseline changed")
    sources=dict()
    sources["aegisub_ai/lyrics/v4_decode.py"]=verify_source(
        "aegisub_ai/lyrics/v4_decode.py",p["source_hashes"]["decode"],commit=CORE_COMMIT)
    sources["aegisub_ai/lyrics/v4_eval.py"]=verify_source(
        "aegisub_ai/lyrics/v4_eval.py",p["source_hashes"]["evaluator"],commit=CORE_COMMIT)
    for filename,sha in p["diagnostic_source_hashes"].items():
        path=f"aegisub_ai/lyrics/{filename}"
        sources[path]=verify_source(path,sha,commit=CORE_COMMIT)
    return sources


def require_same_baseline(obj,baseline):
    if obj["baseline_counts"]!=baseline:
        raise ValueError("Incomparable stable replay counts")


def check_chain(arm,phase0,nbest,filters,ranking):
    for r in (nbest,filters,ranking):
        verify_validation(r,arm=arm);require_same_baseline(r,phase0["baseline_counts"])
        if r["protocol"].get("split")!="validation" or r["protocol"].get("arm")!=arm:
            raise ValueError("Protocol split mismatch")
    if (not nbest["E0_parity"] or nbest["historical_lock_sha256"]!=LOCK[arm]
            or nbest["phase0_aggregate_sha256"]!=PHASE0[arm]
            or not filters["E2_candidate_and_F0_parity"]
            or filters["protocol"]["prior_receipts"]["aggregate.json"]!=NBEST[arm]
            or not ranking["R0_candidate_and_calibrated_F0_parity"]
            or ranking["protocol"]["prior_receipts"]["aggregate.json"]!=FILTER[arm]):
        raise ValueError("Broken Phase 1 aggregate lineage")
    ensure_keys(nbest["runs"],SEARCH_VARIANTS,"Missing N-best configuration")
    ensure_keys(filters["variants"],FILTER_VARIANTS,"Missing filter configuration")
    ensure_keys(ranking["variants"],RANK_VARIANTS,"Missing ranking configuration")
    return dict(nbest=verify_protocol_sources(nbest["protocol"],CORE_COMMIT),
                filters=verify_protocol_sources(filters["protocol"],SEARCH_COMMIT),
                ranking=verify_protocol_sources(ranking["protocol"],SEARCH_COMMIT))


def check_boundary(label,sensitivity,boundary,protocol,training,phase0,baseline):
    verify_validation(sensitivity);verify_validation(boundary)
    if (sensitivity["source_aggregate_sha256"]!=PHASE0 or sensitivity["new_inference"]
            or sensitivity["song_count"]!=12 or not sensitivity["arms_identical_windows_and_known_char_counts"]
            or not boundary["e0_parity"] or boundary["validation_songs"]!=12
            or boundary["protocol_sha256"]!=BOUNDARY_PROTOCOL
            or boundary["training"]!=training or training["model_sha256"]!=BOUNDARY_MODEL
            or protocol["summary_sha256"]!=LABEL_SUMMARY
            or protocol["sensitivity_sha256"]!=SENSITIVITY
            or training["manifest_sha256"]!=label["manifest_sha256"]
            or protocol["manifest_sha256"]!=label["manifest_sha256"]
            or protocol["lineage_sha256"]!=label["receipt"]["lineage_sha256"]
            or training["feature_index_sha256"]!=FEATURE["expanded"]
            or protocol["feature_index_sha256"]!=FEATURE["expanded"]
            or protocol["test_scored"] is not False):
        raise ValueError("Boundary aggregate model/label lineage mismatch")
    if (set(boundary["source_aggregate_receipts"])!=set(ARMS)
            or any(boundary["source_aggregate_receipts"][a]["aggregate_sha256"]!=PHASE0[a] for a in ARMS)):
        raise ValueError("Boundary Phase 0 cohort mismatch")
    if boundary["variants"]["baseline"]["counts"]!=baseline:
        raise ValueError("Boundary replay baseline mismatch")
    ensure_keys(boundary["variants"],("baseline","endpoint","split_merge"),"Missing boundary ablation")
    # Model files are not opened: cross-check recorded public fingerprints
    # against the independently pinned aggregate provenance.
    old=phase0["control"]["source_hashes"]
    external_links={"outputs/singing-v3/ctc.pt":PARENT,
       "outputs/singing-v3/locked.json":old["singing"],
       "outputs/singing-timing-v2/timing.pt":old["baseline_model"],
       "outputs/singing-timing-v2/locked.json":old["baseline_lock"],
       "outputs/singing-timing-v2/validation.json":old["baseline_validation"]}
    if any(protocol["source_hashes"].get(path)!=sha for path,sha in external_links.items()):
        raise ValueError("Boundary stable model receipt differs")
    if (label["event_counts"]["retained_labels"]!=3147
            or label["pair_count"]!=108 or label["pairs_with_retained"]!=107):
        raise ValueError("Unexpected approved label audit scope")
    return verify_protocol_sources(protocol,SEARCH_COMMIT)


def check_expansion(expansion,label):
    if (expansion["schema_version"]!=1 or expansion["commit"]!=BOUNDARY_MERGE
            or expansion["existing_corpus"]!=label["receipt"]
            or expansion["input_receipt_sha256"]["outputs/data-expansion-v3/features-expanded.json"]!=FEATURE["expanded"]
            or expansion["new_verified_train_pairs"]!=0
            or expansion["ready_for_matched_corpus_comparison"] is not False
            or expansion["target_met"] is not False or expansion["target_minimum"]!=151
            or expansion["pairs_short_of_target"]!=43
            or expansion["verified_non_test_feature_rows"]!=120
            or any(expansion[k] is not False for k in
                   ("raw_heldout_opened","test_features_read","training_started","features_created",
                    "external_media_rescanned","source_material_copied"))):
        raise ValueError("Expansion prerequisites or no-train conclusion changed")
    inv=expansion["inventory"]
    if (inv["archive_total"]!=306 or inv["staged_ass"]!=132 or inv["remaining_ass"]!=174
            or not inv["archive_names_unchanged"] or inv["additional_verified_pairs"]!=0
            or sum(inv["remaining_prior_reasons"].values())!=174):
        raise ValueError("Expansion aggregate inventory does not reconcile")
    return verify_source("aegisub_ai/lyrics/v4_expansion_feasibility.py",expansion["source_sha256"])


def gather():
    phase0={a:read_aggregate(f"phase0-diagnostic/{a}/aggregate.json") for a in ARMS}
    nbest={a:read_aggregate(f"phase1-nbest/{a}/aggregate.json") for a in ARMS}
    filters={a:read_aggregate(f"phase1-filters/{a}/aggregate.json") for a in ARMS}
    ranking={a:read_aggregate(f"phase1-ranking/{a}/aggregate.json") for a in ARMS}
    label=read_aggregate("phase2-boundary-audit/labels/run1/summary.json")
    sensitivity=read_aggregate("phase2-boundary-audit/sensitivity/aggregate.json")
    boundary=read_aggregate("phase2-boundary-predictor/run1/aggregate.json")
    protocol=read_aggregate("phase2-boundary-predictor/run1/protocol.json")
    training=read_aggregate("phase2-boundary-predictor/run1/training.json")
    expansion=read_aggregate("phase3-expansion-audit/run1/aggregate.json")
    receipts={a:{"phase0":check_phase0(a,phase0[a]),
                 **check_chain(a,phase0[a],nbest[a],filters[a],ranking[a])} for a in ARMS}
    baseline=phase0["control"]["baseline_counts"]
    require_same_baseline(phase0["expanded"],baseline)
    for key in ("baseline_model","baseline_lock","baseline_validation","singing"):
        if phase0["control"]["source_hashes"][key]!=phase0["expanded"]["source_hashes"][key]:
            raise ValueError("Control and expanded stable model receipts differ")
    receipts["boundary"]=check_boundary(label,sensitivity,boundary,protocol,training,phase0,baseline)
    receipts["expansion"]=check_expansion(expansion,label)
    rows=[]
    for a in ARMS:
        p=phase0[a];idx=p["parity"]["selected_config_index"]
        rows.append(actual_row(f"phase0:{a}:selected",38,a,"selected",p["configs"][idx]["config"]["mode"],
            baseline,p["selected_counts"],stage_admissible=p["selected_eligible"],
            stage_reason="Original Phase 0 locked selection; not a new combined intervention.",
            recorded_metrics=p["selected_metrics"],recorded_eligible=p["selected_eligible"],
            fixed_lines=507,checkpoint=MODEL[a]))
        for variant in SEARCH_VARIANTS:
            rows.append(oracle_row(f"nbest:{a}:{variant}",a,variant,nbest[a]["runs"][variant]))
        for variant in FILTER_VARIANTS:
            v=filters[a]["variants"][variant]
            ensure_keys(v["modes"],FILTER_MODES,"Missing filter mode")
            for mode in FILTER_MODES:
                r=v["modes"][mode]
                stage=(variant!="F0" and mode!="selected_none" and v["decision"]["eligible_for_followup"])
                reason=("F0 comparator, not a new intervention." if variant=="F0" else
                        "Mode none diagnostic; zero rewrites." if mode=="selected_none" else
                        "All branch-specific filter safety/actual-gain gates passed." if stage else
                        "Filter diagnostic failed its active-gain/safety decision.")
                rows.append(actual_row(f"filter:{a}:{variant}:{mode}",40,a,variant,mode,
                    baseline,r["counts"],stage_admissible=stage,stage_reason=reason,
                    recorded_metrics=r["metrics"],recorded_gates=r["stable_gates"],
                    recorded_eligible=r["stable_eligible"],fixed_lines=507,checkpoint=MODEL[a],
                    additional={"filter_decision":v.get("decision"),"matched_actual_edits":r["oracle"]["aggregate"]["counts"]["applied_edits"]}))
        for variant in RANK_VARIANTS:
            v=ranking[a]["variants"][variant]
            ensure_keys(v,ACTIVE_MODES,"Missing ranking mode")
            for mode in ACTIVE_MODES:
                r=v[mode]
                stage=variant!="R0" and r["development_followup_eligible"]
                reason=("R0 comparator, not a new intervention." if variant=="R0" else
                        "Ranking diagnostic passed all branch gates." if stage else
                        "Ranking diagnostic failed its paired-gain/safety decision.")
                rows.append(actual_row(f"ranking:{a}:{variant}:{mode}",41,a,variant,mode,
                    baseline,r["counts"],stage_admissible=stage,stage_reason=reason,
                    recorded_metrics=r["metrics"],recorded_gates=r["stable_gates"],
                    recorded_eligible=r["stable_eligible"],fixed_lines=507,checkpoint=MODEL[a],
                    additional={"matched_actual_edits":r["oracle"]["aggregate"]["counts"]["applied_edits"],
                                "matched_subset":r["subset"]["matched"]}))
    for variant in ("endpoint","split_merge"):
        r=boundary["variants"][variant]
        rows.append(actual_row(f"boundary:{variant}",43,"verified108",variant,"fixed_recognizer",
            baseline,r["counts"],stage_admissible=r["decision"]["eligible"],
            stage_reason="Endpoint or split/merge measured full pipeline; separate boundary gates required.",
            recorded_metrics=r["metrics"],recorded_gates=r["decision"]["quality_gates"],
            fixed_lines=507 if variant=="endpoint" else None,checkpoint=BOUNDARY_MODEL,
            additional={"boundary_gates":r["decision"]["boundary_gates"],"stage_ratio":r["stage_ratio"]}))
    decision=choose(rows)
    branches=[
        {"issue":38,"state":"completed","decision":"Original two locked selections ineligible."},
        {"issue":39,"state":"completed","decision":"E2 lowest-cost useful oracle-only search; no applied gain."},
        {"issue":40,"state":"completed","decision":"F1b recovered one exact candidate per arm without active gain; retain original filters."},
        {"issue":41,"state":"completed","decision":"No active ranking/abstention alternative eligible; no demonstrated correction winner."},
        {"issue":42,"state":"completed","decision":"3,147 timed labels retained, boundary taxonomy audited; not an end-to-end candidate."},
        {"issue":43,"state":"completed","decision":"Endpoint-only and split/merge actual validations fail quality/branch gates."},
        {"issue":44,"state":"deferred","decision":"Two zero-overlap references do not establish acoustic omission; recovery not justified."},
        {"issue":45,"state":"completed","decision":"306 unchanged ASS, 108 verified train/104 groups; zero additional verified train pairs."},
        {"issue":46,"state":"deferred","decision":"Insufficient new verified pairs (43 short of minimum 151); matched training not justified."},
    ]
    return dict(schema_version=1,split="validation",validation_songs=12,
        baseline_counts=baseline,baseline_metrics=ev.metrics(baseline),
        reference_denominators=REFERENCE_DENOMINATORS,aggregate_receipts=AGGREGATE_RECEIPTS,
        source_receipts_verified=receipts,recorded_model_receipts={**MODEL,"parent":PARENT,"boundary":BOUNDARY_MODEL},
        counts={"actual_rows":sum(r["kind"]=="actual_full_validation" for r in rows),
                "oracle_only_rows":sum(r["kind"]=="oracle_only" for r in rows)},
        rows=rows,branches=branches,decision=decision,
        model_bytes_opened=False,private_artifacts_opened=False,
        training_started=False,test_scored=False,production_changed=False)


def render_report(result):
    b=result["baseline_counts"];m=result["baseline_metrics"];d=result["decision"]
    lines=["# Issue #47 — Consolidated V4 validation decision","",
        "## Executive decision","",
        ("**Retain Singing V3 + Timing V2; no candidate warrants frozen regression evaluation.**"
         if d["status"]=="retain_stable" else
         f"**{d['selected']} warrants separate review only; no regression execution authorized.**"),
        "",d["reason"],"",
        f"Verified {result['counts']['actual_rows']} actual full-validation rows and "
        f"{result['counts']['oracle_only_rows']} matched oracle-only search rows. Each arm is separate; "
        "no failed changes are combined. This decision is derived from pinned aggregate evidence only.",
        "", "## Stable original 12-song validation comparator","",
        "| Metric | Integer count and denominator | Rate |","|---|---:|---:|",
        f"| CER | {b['errors']}/{b['chars']} | {m['cer']:.4f}% |",
        f"| CHECK | {b['check']}/{b['lines']} | {m['check_pct']:.4f}% |",
        f"| Joint text/onset within 100 ms | {b['hit100']}/{b['units']} | {m['joint100_pct']:.4f}% |",
        f"| Severe unchecked | {b['severe_unchecked']} | {m['severe_unchecked']} |",
        f"| Unchecked miss | {b['unchecked_misses']}/{b['unchecked']} | {m['unchecked_miss_pct']:.4f}% |",
        "",
        "Reference denominators are exactly 11,786 characters, 5,920 timed units, 363 reference phrases. "
        "The predicted-line denominator varies only where segmentation changes; unchecked units may also vary by review/calibration or text changes. "
        "The actual counts remain explicit. The original baseline has 507 predictions.",
        "", "## Gate method","",
        "From raw counts, the exact rational gate recomputation checks CER/CHECK/unchecked rate no rise, "
        "joint hits no fall, severe unchecked no rise, and at least one meaningful gain "
        "(CER >=0.10 percentage points lower, CHECK >=1 pp lower, joint >=0.20 pp higher, "
        "or severe unchecked >=2 fewer). Equality is accepted. Production evaluator floats are also "
        "recomputed and must agree for an actual decision; any boundary discrepancy fails closed. "
        "All recorded full-validation metrics and supplied gates matched. Rows with additional branch "
        "safety or actual-gain prerequisites must pass those too. Historical comparators and mode-none "
        "diagnostics are not new regression candidates.",
        "", "## Actual full-validation gate table","",
        "In the Gate column, the order is **CER / CHECK / joint / severe / unchecked / meaningful**; "
        "P=pass, F=fail. Metrics shown rounded for readability, never used for decisions. "
        "The final branch column means admissible for regression review after all stage and quality gates.",
        "",
        "| Row (arm / variant / mode) | CER % (edits) | CHECK % (count/lines) | Joint % (hits) | Severe | Unchecked % (miss/count) | Gates | Admissible |",
        "|---|---:|---:|---:|---:|---:|---|---|"]
    keys=("cer_nonregression","check_nonregression","joint_nonregression",
          "severe_unchecked_nonregression","unchecked_rate_nonregression","meaningful")
    for r in result["rows"]:
        if r["kind"]!="actual_full_validation":
            continue
        c,m=r["counts"],r["metrics"]
        gs="/".join("P" if r["gates"][k] else "F" for k in keys)
        lines.append(f"| {r['id']} | {m['cer']:.4f} ({c['errors']}) | "
            f"{m['check_pct']:.4f} ({c['check']}/{c['lines']}) | "
            f"{m['joint100_pct']:.4f} ({c['hit100']}) | {c['severe_unchecked']} | "
            f"{m['unchecked_miss_pct']:.4f} ({c['unchecked_misses']}/{c['unchecked']}) | "
            f"{gs} | {'yes' if r['regression_candidate'] else 'no'} |")
    lines.extend(["","## Search-only oracle diagnostics (#39)","",
        "Fixed 131 matched phrases / 3,773 characters / 92 erroneous incumbents / 482 incumbent edits. "
        "These are lower bounds conditional on candidates, not full-song achieved CER or safety. "
        "All selected mode-none rows retain 482 applied matched edits; no full validation candidate is inferred.",
        "","| Arm | Variant | Generated min | Surviving min | Exact generated / surviving | V4-stage median seconds |",
        "|---|---|---:|---:|---:|---:|"])
    for r in result["rows"]:
        if r["kind"]!="oracle_only":
            continue
        c=r["matched_counts"]
        lines.append(f"| {r['arm']} | {r['variant']} | {c['generated_min_edits']} | "
                     f"{c['surviving_min_edits']} | {c['generated_candidate_error_exact_hits']} / "
                     f"{c['surviving_candidate_error_exact_hits']} | {r['e2e_seconds']:.2f} |")
    lines.extend(["","## Branch disposition","",
        "| Issue | State | Decision |","|---|---|---|"])
    for branch in result["branches"]:
        lines.append(f"| #{branch['issue']} | {branch['state']} | {branch['decision']} |")
    lines.extend(["",
        "The boundary endpoint variant demonstrates a meaningful CER improvement (1,978 to 1,934 edits) "
        "without meeting the stability gate: CHECK rises from 158/507 to 161/507 and joint hits fall "
        "from 4,361 to 4,355. Split/merge also fails quality and boundary gates. Do not combine with "
        "ineligible search or ranking changes. #44 remains deferred: only two validation references have "
        "zero prediction overlap and there is no independent omitted-vocal evidence. The #45 bounded "
        "inventory reconciles 306 ASS: 132 admitted across splits, 174 unadmitted, no fresh media scan, "
        "and no new verified pair. 27 prior proposals yielded no new pair; 11 owner aliases resolved "
        "to eight previously admitted and three duplicate/already represented. 108 train pairs remain "
        "(107 timing-supervised and one recognition-only, 104 groups), 43 short of 151; #46 is deferred.",
        "", "## Historical regression metrics — separate cohort, no new scoring","",
        "Previously published fixed regression results in [Training V4](TRAINING_V4.md) and "
        "[controlled comparison](V4_CONTROLLED_COMPARISON.md), not part of this validation decision:",
        "", "| Historical metric | Stable V3 + Timing V2 | Prior V4 run1 |","|---|---:|---:|",
        "| CER | 18.01% | 18.01% |","| CHECK | 176/584 (30.14%) | 176/584 (30.14%) |",
        "| Joint within 100 ms | 5,070/6,800 (74.56%) | 74.56% |",
        "| Severe unchecked | 26 | 25 |","| Unchecked miss | 20.32% | 20.72% |","",
        "The prior V4 run1 was rejected despite headline metrics because unchecked miss regressed. "
        "Those historical regression results are not comparable to the 12 validation-song figures above; "
        "they were not recomputed, used for selection, or used for tuning. Both controlled V4 arms "
        "remain untested on the frozen regression set.",
        "", "## Evidence and privacy","",
        "Prior implementation reports: [Phase 0](V4_PHASE0_DIAGNOSTIC_REPORT.md), "
        "[N-best](V4_NBEST_BENCHMARK_REPORT.md), [filter diagnostic](V4_FILTER_BENCHMARK_REPORT.md), "
        "[ranking](V4_RANKING_BENCHMARK_REPORT.md), [boundary audit](V4_BOUNDARY_AUDIT_REPORT.md), "
        "[boundary predictor](V4_BOUNDARY_PREDICTOR_REPORT.md), [expansion feasibility](V4_EXPANSION_FEASIBILITY_REPORT.md). "
        "See [ADR 0029](adr/0029-v4-validation-decision.md) for exact decision protocol.",
        "", "All permitted aggregate receipts (SHA-256):",""])
    for path,sha in result["aggregate_receipts"].items():
        lines.append(f"- `{path}`: `{sha}`")
    lines.extend(["","Candidate/parent model SHA-256 values are cross-checked from independently "
                  "pinned reports; this check does not read or hash model bytes. Historical measured "
                  "source fingerprints match code bytes, allowing only pure LF/CRLF conversion. "
                  "No raw/private trace, lyrics, audio, features, labels, model bytes, test features, "
                  "or test results were opened. No new training or inference and no release or deployment.",
                  "", "The complete aggregate JSON includes unrounded integer inputs, exact rational rates, "
                  "all per-row branch reasons, stage prerequisites and exact/evaluator gate conformance. "
                  "Retain the private evidence and stable Studio; a future frozen regression run "
                  "requires a separate decision.", ""])
    return "\n".join(lines)


def run():
    dest=inside(PROJECT,OUT)
    if dest.exists():
        raise FileExistsError("Decision report requires a fresh destination")
    result=gather()
    dest.mkdir(parents=True,exist_ok=False)
    save_json(result,dest/"aggregate.json")
    (dest/"REPORT.md").write_text(render_report(result),encoding="utf8")
    print(json.dumps(dict(decision=result["decision"],counts=result["counts"],
                          test_scored=False,production_changed=False)))
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    run()


if __name__=="__main__":
    main()
