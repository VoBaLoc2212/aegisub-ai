"""KA04 fixed, synthetic-only duration comparison; no actual acoustic measure."""
from collections import Counter, defaultdict
from copy import deepcopy
import argparse
import json
import re

from . import ka04_duration as d
from . import ka09_protocol as k
from .ka02_fixtures import fixture_inputs
from .ka02_unit_dataset import build_unit_manifest, read_task

BASE = "0203f55eb258e1bdc0bb14ce173e274dc478ebdd"
CANDIDATE = "ka04_bounded_context_v1"


def _line(texts, bounds, spans, *, review=False, locks=(), line_lock=False):
    a,b = bounds
    units=[]
    for i,(text,span) in enumerate(zip(texts,spans,strict=True),1):
        s,t=span
        unit={"id":f"l1:u{i}","text":text,"rest":not text.strip(),"start_cs":s,"end_cs":t}
        for idx,side in locks:
            if idx==i:
                unit["locked_"+side+"_cs"]=unit[side+"_cs"]
        units.append(unit)
    row={"id":"l1","text":"".join(texts),"start_cs":a,"end_cs":b,"units":units,"review":review}
    if line_lock:
        row.update(locked_start_cs=a,locked_end_cs=b)
    return row


def _recording(name,line):
    return {"recording_id":"synthetic-ka04-"+name,"family_id":"synthetic-ka04-family-"+name,
            "duration_cs":max(400,line["end_cs"]+10),"lines":[line]}


def challenge_cases():
    """Hand-authored, fixed source/target scenarios. No candidate output used.

    Targets are hypothetical timings for mechanics, not measured acoustic
    truth. They are never passed to allocate_line.
    """
    specs = [
        ("fast", ["ka","i","na","n"], (20,54),
         [(20,28),(28,36),(36,45),(45,54)],[(20,28),(28,37),(37,45),(45,54)],False,(),False),
        ("short_infeasible", ["ka","na"], (100,115),
         [(100,107),(107,115)],[(100,107),(107,115)],True,(),True),
        ("held_final", ["ka","a"], (20,180),
         [(20,70),(70,180)],[(20,55),(55,180)],True,(),False),
        ("repeated", ["ka","ka","ka"], (20,100),
         [(20,45),(45,73),(73,100)],[(20,46),(46,72),(72,100)],False,(),False),
        ("explicit_silence", ["ka","","na","i"], (0,200),
         [(0,25),(25,125),(125,165),(165,200)],[(0,25),(25,125),(125,155),(155,200)],False,(),False),
        ("implicit_silence", ["ka","na","ka","no"], (5,190),
         [(10,45),(45,75),(130,160),(160,185)],[(10,40),(40,75),(130,155),(155,185)],False,(),False),
        ("rounding_tie", ["ka","na","ka"], (0,25),
         [(0,8),(8,17),(17,25)],[(0,9),(9,17),(17,25)],False,(),False),
        ("locked", ["ka","na","a","n"], (10,100),
         [(10,30),(30,55),(55,75),(75,100)],[(10,34),(34,55),(55,73),(73,100)],False,
         ((2,"end"),(3,"start")),True),
        ("bounded_infeasible", ["ka","na"], (0,16),
         [(0,1),(1,16)],[(0,8),(8,16)],True,(),False),
        ("single", ["a"], (30,50), [(30,50)],[(30,50)],False,(),True),
        ("locked_short", ["ka","na"], (0,20),
         [(0,5),(5,20)],[(0,5),(5,20)],True,((1,"start"),(1,"end")),False),
        ("whitespace_rest", ["ka"," ","na","i"], (5,90),
         [(10,30),(30,55),(55,65),(65,85)],[(10,30),(30,55),(55,70),(70,85)],False,(),False),
    ]
    cases=[]
    for name,texts,bounds,current,target,check,locks,line_lock in specs:
        old=_line(texts,bounds,current,review=check,locks=locks,line_lock=line_lock)
        ref=_line(texts,bounds,target,review=check,locks=locks,line_lock=line_lock)
        # Preserve exact source lock values; fixture author must not invent
        # a target that moves a lock. These fixture references are synthetic.
        cases.append({"scenario":name,"cohort":"challenge",
                      "source":_recording(name,old),"reference":_recording(name,ref)})
    return cases


def ka02_cases():
    """Use only freshly rechecked actual KA02 synthetic duration task view."""
    fixture=fixture_inputs()
    inputs=tuple(fixture[key] for key in ("submissions","authority","mappings","source_layouts"))
    receipt=build_unit_manifest(*inputs)
    view=read_task(receipt,"duration",*inputs)
    if (view["evidence"]!="synthetic_only" or view["training_allowed"] is not False or
            view["manifest_receipt"]!=receipt["manifest_receipt"]):
        raise ValueError("ka02_duration_view_unavailable")
    grouped={}
    for example in view["examples"]:
        if (example["task"]!="duration" or example["evidence"]!="synthetic" or
                example["training_authorized"] is not False or
                example["evidence_status"]!="synthetic_verified"):
            raise ValueError("ka02_duration_evidence_invalid")
        source_record=fixture["references"][example["family"]]
        if (source_record["recording_id"]!=example["recording_id"] or
                source_record["duration_cs"]!=example["source_clock"]["duration_cs"]):
            raise ValueError("ka02_recording_binding")
        original=next(row for row in source_record["lines"] if row["id"]==example["line_id"])
        source_line=deepcopy(original)
        # Source text is separately supplied synthetic input from KA01/KA02's
        # fixture, not a text field recovered from the timing-only correction.
        source_line["review"]=False
        before=example["before_timing"]; after=example["after_timing"]
        if ([source_line["start_cs"],source_line["end_cs"]] != [before["start_cs"],before["end_cs"]] or
                [{key:u[key] for key in ("start_cs","end_cs","rest")} for u in source_line["units"]]!=before["units"] or
                [u["id"] for u in source_line["units"]]!=example["source_unit_ids"] or
                [before["start_cs"],before["end_cs"]]!=[after["start_cs"],after["end_cs"]] or
                len(before["units"])!=len(after["units"])):
            raise ValueError("ka02_fixed_duration_binding")
        reference_line=deepcopy(source_line)
        for old,new,target in zip(source_line["units"],reference_line["units"],after["units"],strict=True):
            if old["rest"]!=target["rest"] or (old["rest"] and
                 [old["start_cs"],old["end_cs"]]!=[target["start_cs"],target["end_cs"]]):
                raise ValueError("ka02_rest_binding")
            new["start_cs"],new["end_cs"]=target["start_cs"],target["end_cs"]
        d._validate_line(source_line); d._validate_line(reference_line)
        if d.gap_spans(source_line)!=d.gap_spans(reference_line):
            raise ValueError("ka02_gap_not_fixed")
        key=source_record["recording_id"]
        if key not in grouped:
            info={k:source_record[k] for k in ("recording_id","family_id","duration_cs")}
            grouped[key]={"scenario":"ka02_verified","cohort":"ka02",
                          "source":{**info,"lines":[]},"reference":{**info,"lines":[]}}
        grouped[key]["source"]["lines"].append(source_line)
        grouped[key]["reference"]["lines"].append(reference_line)
    cases=[]
    for key,case in sorted(grouped.items()):
        for side in ("source","reference"):
            case[side]["lines"].sort(key=lambda l:l["start_cs"])
        cases.append(case)
    audit={"manifest_receipt":receipt["manifest_receipt"], "examples":len(view["examples"]),
           "recordings":len(cases),"available_scope":"synthetic_only",
           "other_inputs_not_scored":len(fixture["submissions"])-len(view["examples"])}
    return cases,audit


def _empty_errors():
    return {"duration":[], "onset":[], "end":[], "joint50":0, "joint100":0}


def _extend(errors,unit,reference):
    onset=abs(unit["start_cs"]-reference["start_cs"])*10
    end=abs(unit["end_cs"]-reference["end_cs"])*10
    duration=abs(d._duration(unit)-d._duration(reference))*10
    errors["duration"].append(duration); errors["onset"].append(onset); errors["end"].append(end)
    errors["joint50"]+=max(onset,end)<=50
    errors["joint100"]+=max(onset,end)<=100


def _error_report(errors):
    return {"support":len(errors["duration"]),"joint50":errors["joint50"],"joint100":errors["joint100"],
            **{name:{"median_ms":k._display(k._quantile(errors[name],50)),
                     "p90_ms":k._display(k._quantile(errors[name],90))}
               for name in ("duration","onset","end")}}


def _check_export(line):
    total=line["end_cs"]-line["start_cs"]
    for tag in ("k","kf"):
        ass=d.render_line(line,tag)
        dialogue=next(row for row in ass.splitlines() if row.startswith("Dialogue:"))
        content=dialogue.split(",",9)[-1]
        tags=re.findall(r"\{\\(k|kf)(\d+)\}",content)
        if not tags or sum(int(n) for _,n in tags)!=total or any(int(n)<=0 for _,n in tags):
            raise ValueError("ass_duration_not_conserved")
        if tag=="k" and any(t!="k" for t,n in tags):
            raise ValueError("ass_k_tag_mismatch")
        if tag=="kf" and sum(t=="kf" for t,n in tags)!=len(line["units"]):
            raise ValueError("ass_kf_unit_count_mismatch")
    return 2


def _run_arm(cases,mode):
    acc=k._new_acc()
    status,reasons=Counter(),Counter()
    scenario_status=defaultdict(Counter)
    by_class,by_scenario,by_position,by_cohort=(defaultdict(_empty_errors) for _ in range(4))
    for name in (*d.CLASSES,"rest"):
        by_class[name]  # zero support is explicit, not assumed zero error
    overall=_empty_errors(); sung=_empty_errors()
    outputs=[]
    feasible, exported, moved, max_shift=0,0,0,0
    for case in cases:
        source=case["source"]
        # Candidate receives only source rows. References used below for score,
        # never by allocator, class weight, bounds, or tempo.
        result=deepcopy(source)
        result["lines"]=[]
        for line in source["lines"]:
            allocation=d.allocate_line(line,mode=mode)
            out=allocation["line"]
            if allocation["status"]=="abstained" and out!=line:
                raise ValueError("abstention_mutated_source")
            if allocation["status"] in ("applied","unchanged"):
                d._verify_output(line,out,mode=mode); feasible+=1
            status[allocation["status"]]+=1; reasons[allocation["reason"]]+=1
            scenario_status[case["scenario"]][allocation["status"]]+=1
            moved+=allocation["moved_units"]; max_shift=max(max_shift,allocation["max_endpoint_shift_cs"])
            result["lines"].append(out)
            exported+=_check_export(out)
        # Fixed fixture path only: no fusion or full inference was run.
        result.update(effective_path="default",effective_fusion="off",fallback=False)
        outputs.append(result)
        ref=case["reference"]
        k._merge(acc,k._record(ref,result,expected_path="default"))
        for actual,target in zip(result["lines"],ref["lines"],strict=True):
            last=max(i for i,u in enumerate(target["units"]) if not u["rest"])
            for index,(unit,truth) in enumerate(zip(actual["units"],target["units"],strict=True)):
                if unit["id"]!=truth["id"] or unit["text"]!=truth["text"] or unit["rest"]!=truth["rest"]:
                    raise ValueError("unit_identity_changed")
                klass="rest" if truth["rest"] else d.unit_class(truth["text"])
                position="rest" if truth["rest"] else ("final" if index==last else "internal")
                _extend(overall,unit,truth)
                if not truth["rest"]:
                    _extend(sung,unit,truth)
                for bucket,key in ((by_class,klass),(by_scenario,case["scenario"]),
                                   (by_position,position),(by_cohort,case["cohort"])):
                    _extend(bucket[key],unit,truth)
    return outputs,{"counts":k._summary(acc),"status":dict(sorted(status.items())),
                    "abstention_reasons":{reason:count for reason,count in sorted(reasons.items())
                                          if reason not in ("source_allocation","allocated","already_fixed")},
                    "scenario_status":{key:dict(value) for key,value in sorted(scenario_status.items())},
                    "feasible_lines":feasible,"export_checks":exported,
                    "moved_units":moved,"max_endpoint_shift_cs":max_shift,
                    "overall":_error_report(overall),"spoken_only":_error_report(sung),
                    "by_class":{key:_error_report(value) for key,value in sorted(by_class.items())},
                    "by_position":{key:_error_report(value) for key,value in sorted(by_position.items())},
                    "by_scenario":{key:_error_report(value) for key,value in sorted(by_scenario.items())},
                    "by_cohort":{key:_error_report(value) for key,value in sorted(by_cohort.items())}}


def run_experiment(*, candidate_commit):
    """No path args; use fixed synthetic cases only. Aggregate output only."""
    if not k._hex(candidate_commit,k.HEX40):
        raise ValueError("candidate_source_receipt_required")
    verified,audit=ka02_cases()
    challenge=challenge_cases()
    cases=sorted(verified+challenge,key=lambda c:c["source"]["recording_id"])
    references=[case["reference"] for case in cases]
    record_ids=[r["recording_id"] for r in references]
    if len(record_ids)!=len(set(record_ids)):
        raise ValueError("duplicate_fixture")
    for case in cases:
        k._validate_record(case["source"],reference=True)
        k._validate_record(case["reference"],reference=True)
        for source,ref in zip(case["source"]["lines"],case["reference"]["lines"],strict=True):
            if (d.gap_spans(source)!=d.gap_spans(ref) or
                    d._rest_spans(source)!=d._rest_spans(ref)):
                raise ValueError("fixture_not_fixed_boundary")
    # Freeze one toy context candidate against the unchanged source fixture.
    # This is NOT the actual KA01 worker comparator: no model/real timing
    # evidence or legacy skill suite is available in this isolated experiment.
    model_receipt=k.digest({"kind":"synthetic_fixture_source_allocation","weights_loaded":False})
    input_receipt=k.digest([{"recording_id":c["source"]["recording_id"],
                            "source":c["source"],"scenario":c["scenario"]} for c in cases])
    registration=k.register(
        references,model_receipt=model_receipt,normalization_id="ka04-fixed-source-v1",
        input_receipt=input_receipt,family_splits={r["family_id"]:"synthetic_development" for r in references},
        effective_fusion_by_recording={r["recording_id"]:"off" for r in references},
        registered_variants={133:CANDIDATE},
        input_audit={"expected":len(references),"scored_reference_cases":len(references),
                     "expected_rejected":0,"unscorable_invalid":0,"missing_input":0,
                     "unexpected_rejection":0,"asr_calls":0,
                     "reference_receipt":k.digest(references),"case_manifest_receipt":input_receipt})
    outputs,report={},{}
    for mode in ("current","uniform","context"):
        outputs[mode],report[mode]=_run_arm(cases,mode)
    baseline={"evidence":"synthetic","variant":"ka01_default","role":"comparator",
              "protocol_receipt":registration["protocol_receipt"],"input_receipt":input_receipt,
              "source_commit":k.BASE_COMMIT,"model_receipt":model_receipt,
              "uses_reference_timing":False,"asr_calls":0,"old_skill":{},
              "outputs":outputs["current"]}
    candidate={**baseline,"variant":CANDIDATE,"role":"candidate","issue":133,
               "source_commit":candidate_commit,"outputs":outputs["context"]}
    gates=k.compare(references,registration,baseline,candidate)
    return {
        "schema":"ka04-synthetic-experiment-v1","evidence":"synthetic_only","prereg_base":BASE,
        "candidate_source_commit":candidate_commit,
        "rules_receipt":k.digest(d.rules()),"protocol_rules_receipt":k.digest(k.rules()),
        "ka02":audit,"challenge_recordings":len(challenge),
        "recordings":len(cases),"families":len({r["family_id"] for r in references}),
        "lines":sum(len(r["lines"]) for r in references),
        "units":sum(len(l["units"]) for r in references for l in r["lines"]),
        "arms":report,"ka09_toy_comparison":gates,
        "comparison_limitations":{"actual_ka01_comparator":"blocked", "runtime":"full_pipeline_unavailable",
                                  "old_skill":"unavailable", "acoustic_quality":"not_measured",
                                  "current":"unchanged_synthetic_input_not_weight_inference",
                                  "fusion":"off_in_fixture_only","ka03":"off","ka05":"off","ka06":"off"},
        "training_allowed":False,"production_change":False,"release":"retain_stable",
    }


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-commit",required=True,help="exact implementation commit; metadata only")
    args=parser.parse_args()
    print(json.dumps(run_experiment(candidate_commit=args.candidate_commit),ensure_ascii=True,sort_keys=True,indent=2))


if __name__=="__main__":
    main()
