"""KA08 synthetic-only personalization comparison; no model or media reader."""
from collections import defaultdict
from copy import deepcopy
from fractions import Fraction
import json
from pathlib import Path
import subprocess

from . import ka09_protocol as k
from .ka08_fixtures import confirmed_examples, evaluation_fixtures

ROOT=Path(__file__).resolve().parents[2]
VARIANT="bounded_personal_unit_table_v1"
DAY=10
MIN_RESIDUAL_REDUCTION_PERCENT=10


def request_for(fit, bases):
    if set(fit["fit_families"]) & {r["family_id"] for r in bases}:
        raise ValueError("family_overlap")
    # No target timing, reference rows or real input paths cross this boundary.
    return {"day":DAY,"evidence":"synthetic_only","fit_families":fit["fit_families"],
            "line_snapshots":fit["line_snapshots"],"unit_confirmations":fit["unit_confirmations"],
            "evaluation_baselines":bases}


def run_node(request):
    proc=subprocess.run(["node",str(ROOT/"aegisub_ai/v2/ka08_runner.cjs")],
                        input=json.dumps(request,ensure_ascii=True,separators=(",",":")),
                        cwd=ROOT,text=True,capture_output=True,timeout=60,check=False)
    if proc.returncode:
        raise RuntimeError("synthetic_node_harness_failed")
    value=json.loads(proc.stdout)
    if value["scope"]!="synthetic_only" or value["lock"]["minimum_residual_edit_reduction_percent"]!=MIN_RESIDUAL_REDUCTION_PERCENT:
        raise ValueError("lock_mismatch")
    if [x["original"] for x in value["outputs"]]!=request["evaluation_baselines"]:
        raise ValueError("baseline_changed")
    return value


def accumulation(refs, predictions):
    if len(refs)!=len(predictions):
        raise ValueError("cohort_length")
    total=k._new_acc()
    families=defaultdict(k._new_acc)
    for ref,pred in zip(refs,predictions,strict=True):
        if ref["recording_id"]!=pred["recording_id"]:
            raise ValueError("recording_order")
        part=k._record(ref,pred,expected_path="default",expected_fusion="applied")
        k._merge(total,part);k._merge(families[ref["family_id"]],part)
    return total,families


def residual(ref, pred):
    """One edit per line edge or shared unit cut; no duplicated contiguous cut."""
    line_edges=unit_edges=0
    for a,b in zip(ref["lines"],pred["lines"],strict=True):
        if a["id"]!=b["id"] or a["text"]!=b["text"]:
            raise ValueError("identity")
        line_edges+=sum(a[s]!=b[s] for s in ("start_cs","end_cs"))
        for i,(u,v) in enumerate(zip(a["units"],b["units"],strict=True)):
            if (u["id"],u["text"],u["rest"])!=(v["id"],v["text"],v["rest"]):
                raise ValueError("unit_identity")
            # If both timelines share the preceding boundary, count only
            # the preceding unit's end, not this unit's start again.
            if not (i and a["units"][i-1]["end_cs"]==u["start_cs"] and b["units"][i-1]["end_cs"]==v["start_cs"]):
                unit_edges+=u["start_cs"]!=v["start_cs"]
            unit_edges+=u["end_cs"]!=v["end_cs"]
    return {"line_edges":line_edges,"unit_edges":unit_edges,"total":line_edges+unit_edges}


def residuals(refs,preds):
    rows=[residual(r,p) for r,p in zip(refs,preds,strict=True)]
    return {"aggregate":{key:sum(x[key] for x in rows) for key in ("line_edges","unit_edges","total")},
            "families":[{"family":i+1,**row} for i,row in enumerate(rows)]}


def paired_incremental(refs,line_predictions,unit_predictions):
    """Same locked metrics/gates vs #106, diagnostic only, not the registered default."""
    b,bf=accumulation(refs,line_predictions);n,nf=accumulation(refs,unit_predictions)
    paired=k._paired(bf,nf)
    gates={"structural_integrity":not b["problems"] and not n["problems"],"minimum_family_support":len(bf)>=2}
    meaningful={}
    for level in k.LEVELS:
        x,y=b[level],n[level]
        for metric in k.HITS:
            a,c=k._ratio(100*x[metric],x["reference"]),k._ratio(100*y[metric],y["reference"])
            gates[level+"_"+metric]=k._less_equal(a,c)
            if metric.startswith("joint"):
                meaningful[level+"_"+metric]=None if a is None or c is None else c-a>=Fraction(1,5)
        for side in ("start","end"):
            for q in (50,90):
                gates[f"{level}_{side}_q{q}"]=k._less_equal(k._quantile(n["errors"][level][side],q),k._quantile(b["errors"][level][side],q))
        p=paired[level+"_joint100"]
        gates[level+"_paired_family_joint100"]=None if p["undefined"] or not p["support"] else not p["worse"]
    x,y=b["workload"],n["workload"]
    a,c=k._ratio(100*x["check"],x["predicted_lines"]),k._ratio(100*y["check"],y["predicted_lines"])
    gates["check_rate"]=k._less_equal(c,a)
    meaningful["check"]=None if a is None or c is None else a-c>=1 and x["check"]-y["check"]>=1
    for field in ("check","review_units","flagged_cs","severe_unchecked"):
        gates[field]=y[field]<=x[field]
    gates["unchecked_miss_rate"]=k._less_equal(k._ratio(y["unchecked_misses"],y["unchecked"]),k._ratio(x["unchecked_misses"],x["unchecked"]))
    meaningful["review_units"]=x["review_units"]>0 and x["review_units"]-y["review_units"]>=1 and Fraction(x["review_units"]-y["review_units"],x["review_units"])>=Fraction(1,20)
    meaningful["severe_unchecked"]=x["severe_unchecked"]-y["severe_unchecked"]>=2
    j,z=b["jobs"],n["jobs"]
    gates["fixture_runtime"]=None if j["runtime_support"]!=j["expected"] or z["runtime_support"]!=z["expected"] or not j["runtime_ms"] else 10*z["runtime_ms"]<=11*j["runtime_ms"]
    gates["fallback"]=None if j["fallback_support"]!=j["expected"] or z["fallback_support"]!=z["expected"] else z["fallback"]<=j["fallback"]
    old,new=residuals(refs,line_predictions),residuals(refs,unit_predictions)
    a,c=old["aggregate"]["total"],new["aggregate"]["total"]
    gates["minimum_residual_reduction"]=bool(a and 100*(a-c)>=MIN_RESIDUAL_REDUCTION_PERCENT*a)
    gates["no_family_residual_harm"]=all(y["total"]<=x["total"] for x,y in zip(old["families"],new["families"],strict=True))
    # This diagnostic never claims the old-skill or runtime evidence for a
    # real pipeline. Current root tests verify compatibility independently.
    gates["arm_specific_old_skill_evidence"]=None
    gates["actual_model_runtime_evidence"]=None
    return {"status":"diagnostic_only","gates":gates,"meaningful":meaningful,"paired_families":paired,
            "before":k._summary(b),"after":k._summary(n),"residual_before":old,"residual_after":new,
            "recommendation":"retain_simpler_106" if not all(v is True for v in gates.values()) or not any(v is True for v in meaningful.values()) else "synthetic_followup_only"}


def report(source_commit):
    fit=confirmed_examples();refs,bases=evaluation_fixtures()
    request=request_for(fit,bases)
    model_receipt=k.digest({"fixture":"ka08-toy-no-profile-v1","actual_model":False})
    input_receipt=k.digest({"bases":bases,"fit_family_split":fit["fit_families"],"variant":VARIANT})
    registration=k.register(refs,model_receipt=model_receipt,normalization_id="ka08-fixed-unit-fixture-v1",input_receipt=input_receipt,
               family_splits={r["family_id"]:"synthetic_development" for r in refs},
               effective_fusion_by_recording={r["recording_id"]:"applied" for r in refs},
               registered_variants={137:VARIANT},
               input_audit={"expected":len(refs),"scored_reference_cases":len(refs),"expected_rejected":0,"unscorable_invalid":0,
                            "missing_input":0,"unexpected_rejection":0,"asr_calls":0,
                            "reference_receipt":k.digest(sorted(refs,key=lambda r:r["recording_id"])),"case_manifest_receipt":input_receipt})
    # Lock registration before executing the one candidate. The toy default
    # fixture is not the actual KA01 worker receipt or an acoustic score.
    out=run_node(request);line=[x["line"] for x in out["outputs"]];unit=[x["unit"] for x in out["outputs"]]
    baseline={"variant":"ka01_default","role":"comparator","source_commit":k.BASE_COMMIT,"model_receipt":model_receipt,
              "protocol_receipt":registration["protocol_receipt"],"evidence":"synthetic","input_receipt":input_receipt,
              "uses_reference_timing":False,"asr_calls":0,"old_skill":{},"outputs":bases}
    candidate={**baseline,"role":"candidate","variant":VARIANT,"issue":137,"source_commit":source_commit,"outputs":unit}
    gate=k.compare(refs,registration,baseline,candidate)
    diagnostic=paired_incremental(refs,line,unit)
    counters={key:sum(x["counts"][key] for x in out["outputs"]) for key in out["outputs"][0]["counts"]}
    return {"schema":"ka08-personal-unit-synthetic-v1","scope":"synthetic_only","training_allowed":False,"production_eligible":False,
            "comparison_notice":"toy default metadata and declared fixture runtime; actual KA01 inference and arm-specific old-skill evidence unavailable",
            "source_commit":source_commit,"lock":out["lock"],"lock_receipt":k.digest(out["lock"]),
            "admission":{key:fit[key] for key in ("input_count","personal_count","ka02_excluded_personal","shared_examples","history_draft_ai_excluded","f5_receipt","ka02_receipt")},
            "fit_families":len(fit["fit_families"]),"evaluation_families":len(refs),"family_overlap":0,
            "target_times_sent_to_node":0,"line_summary":out["line_summary"],"unit_summary":out["unit_summary"],
            "storage_bytes":{"none":0,"line_profile":out["line_profile_bytes"],"unit_table":out["unit_profile_bytes"],
                             "incremental_total":out["line_profile_bytes"]+out["unit_profile_bytes"]},
            "host_copy_elapsed_microseconds":out["elapsed_microseconds"],"declared_runtime_only":True,
            "residuals":{"none":residuals(refs,bases),"line":residuals(refs,line),"unit":residuals(refs,unit)},
            "arm_summaries":{"none":k._summary(accumulation(refs,bases)[0]),"line":diagnostic["before"],"unit":diagnostic["after"]},
            "unit_counts":counters,"line_guards":sum(x["line_guards"] for x in out["outputs"]),
            "ka09_registered_toy_default_vs_unit":gate,"paired_106_vs_unit":diagnostic,
            "recommendation":"retain_simpler_106","release":"retain_stable"}


def main():
    source=subprocess.run(["git","rev-parse","HEAD"],cwd=ROOT,capture_output=True,text=True,check=True).stdout.strip()
    print(json.dumps(report(source),ensure_ascii=True,indent=2,sort_keys=True))


if __name__=="__main__":
    main()
