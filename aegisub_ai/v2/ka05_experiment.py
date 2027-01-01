"""Synthetic sustain-only release comparison. No audio/model/data paths."""
import argparse
from collections import Counter
import json
from copy import deepcopy

import numpy as np

from . import ka04_duration as d, ka04_experiment as ka04, ka09_protocol as k
from . import ka05_sustain as s
from .ka02_fixtures import fixture_inputs
from .ka02_unit_dataset import build_unit_manifest, read_task

VARIANT="sustain_continuity_release_v1"
CONTROL_COMMIT="2f79d1b05af41d317f51dd3ae9a5a810ca835155"

# Independent hypothetical annotations: focus label and target releases are
# explicit and not derived from proxy acoustic cues or prediction.
SPECS=(
    ("steady","held",["ka","na"],(20,170),[(20,84),(120,150)],[(20,100),(120,150)],(),True),
    ("decay","held",["mi","a"],(20,140),[(20,70),(112,132)],[(20,90),(112,132)],(),False),
    ("repeated","repeated",["a","a"],(10,160),[(10,90),(108,142)],[(10,90),(108,142)],(),True),
    ("accompaniment","silence",["so","ra"],(20,150),[(20,84),(110,140)],[(20,70),(110,140)],(),False),
    ("breath","silence",["ma","i"],(20,160),[(20,96),(120,150)],[(20,90),(120,150)],(),False),
    ("uncertain","uncertain",["ka","na"],(20,160),[(20,88),(120,150)],[(20,88),(120,150)],(),False),
    ("overlong","held",["ka","o"],(20,170),[(20,112),(130,150)],[(20,94),(130,150)],(),False),
    ("locked","held",["ka","na"],(20,160),[(20,84),(120,140)],[(20,84),(120,140)],((1,"end"),(2,"start")),True),
    ("rest_guard","held",["ma","","ru"],(20,190),[(20,80),(100,118),(120,158)],
     [(20,92),(100,118),(120,158)],((3,"start"),),True),
    ("mimic_tail","silence",["ka","na"],(20,170),[(20,80),(130,150)],[(20,70),(130,150)],(),False),
    ("clipped_budget","held",["a","na"],(20,150),[(20,84),(90,140)],[(20,88),(90,140)],((2,"start"),),True),
    ("final","held",["a"],(20,136),[(20,80)],[(20,96)],(),True),
)
# Independently authored proxy feature envelopes: start/end cs and four
# intensities (vocal, continuity, attack, breath). They are deliberately
# imperfect: one accompaniment mimics singing, one emergence is unclear.
# These are synthetic frame scores, not measured audio or extracted signals.
CUES={
    "steady":((20,98,.94,.96,.0,.0),(20,24,.94,.96,.9,0),(120,150,.85,.8,0,0)),
    "decay":((20,58,.95,.9,0,0),(58,76,.80,.86,0,0),(76,88,.66,.68,0,0),(112,132,.8,.8,0,0)),
    "repeated":((10,56,.91,.92,0,0),(56,60,.15,.2,0,0),(60,90,.92,.93,0,0),
                (60,64,.92,.93,.95,0),(108,142,.8,.8,0,0)),
    "accompaniment":((20,48,.85,.9,0,0),(48,96,.15,.95,0,0),(110,140,.85,.8,0,0)),
    "breath":((20,88,.90,.9,0,0),(88,100,.16,.2,0,.92),(120,150,.8,.8,0,0)),
    "uncertain":((20,70,.85,.84,0,0),(70,110,.50,.6,0,0),(120,150,.8,.8,0,0)),
    "overlong":((20,96,.92,.92,0,0),(130,150,.9,.9,0,0)),
    "locked":((20,96,.91,.91,0,0),(120,140,.9,.9,0,0)),
    "rest_guard":((20,92,.88,.85,0,0),(100,118,.12,.35,0,0),(120,158,.8,.8,0,0)),
    "mimic_tail":((20,100,.92,.92,0,0),(130,150,.8,.8,0,0)),
    "clipped_budget":((20,90,.9,.9,0,0),(90,140,.8,.8,.9,0)),
    "final":((20,94,.95,.95,0,0),),
}


def cases():
    out=[]
    for i,(name,label,words,bounds,base,ref,locks,line_lock) in enumerate(SPECS):
        source=ka04._recording("ka05-"+name,ka04._line(words,bounds,base,review=(label=="uncertain"),
                                                       locks=locks,line_lock=line_lock))
        target=ka04._recording("ka05-"+name,ka04._line(words,bounds,ref,review=(label=="uncertain"),
                                                       locks=locks,line_lock=line_lock))
        out.append({"name":name,"label":label,"source":source,"reference":target,"track":i%3,
                    "focus":"l1:u1"})
    return sorted(out,key=lambda r:r["source"]["recording_id"])


def scores(case):
    arr=np.zeros(((case["source"]["duration_cs"]+1)//s.STEP_CS,4),dtype=np.float32)
    for start,end,*values in CUES[case["name"]]:
        arr[start//s.STEP_CS:end//s.STEP_CS]=values
    return arr


def ka02_audit():
    inputs=fixture_inputs()
    args=tuple(inputs[key] for key in ("submissions","authority","mappings","source_layouts"))
    manifest=build_unit_manifest(*args)
    view=read_task(manifest,"sustain",*args)
    if view["evidence"]!="synthetic_only" or view["training_allowed"] is not False:
        raise ValueError("ka02_sustain_authority")
    labels=Counter(e["sustain"]["kind"] for e in view["examples"])
    return {"admitted_annotations":len(view["examples"]),"labels":dict(sorted(labels.items())),
            "manifest_receipt":manifest["manifest_receipt"],
            "scored":0,"reason":"labels_only_no_independently_matched_sustain_frame_evidence"}


def _arm(items,enabled):
    out=[]; acc=k._new_acc()
    rows=[]; exports=0; fallback=0; moved=0
    for c in items:
        source=c["source"]; ref=c["reference"]
        line=source["lines"][0]
        control=d.allocate_line(line,mode="current")
        if control["status"]!="control":
            raise ValueError("control_unavailable")
        if enabled:
            result=s.refine_line(control["line"],scores(c),duration_cs=source["duration_cs"],
                                 track=c["track"],score_track=c["track"],enabled=True)
        else:
            result=s.refine_line(control["line"],scores(c),duration_cs=source["duration_cs"],
                                 track=c["track"],score_track=c["track"])
            if result["line"]!=line:
                raise ValueError("off_switch_changed_control")
        new=result["line"]
        exports+=ka04._check_export(new)
        if [u["start_cs"] for u in line["units"]] != [u["start_cs"] for u in new["units"]]:
            raise ValueError("onset_changed")
        if d._rest_spans(line)!=d._rest_spans(new):
            raise ValueError("rest_changed")
        pred={**deepcopy(source),"lines":[new],"effective_path":"default",
              "effective_fusion":"off","fallback":False}
        out.append(pred)
        k._merge(acc,k._record(ref,pred,expected_path="default"))
        actual=new["units"][0]; target=ref["lines"][0]["units"][0]
        unit=next((v for v in result["units"] if v["id"]==c["focus"]),None)
        before=line["units"][0]
        classifications={v["id"]:v["classification"] for v in result["units"]}
        error=(actual["end_cs"]-target["end_cs"])*10
        row={"scenario":c["name"],"label":c["label"],"focus_classification":unit["classification"] if unit else "off",
             "reason":unit["reason"] if unit else result["reason"],"signed_release_error_ms":error,
             "delta_cs":actual["end_cs"]-before["end_cs"],
             "next_onset_drift_ms":0 if len(line["units"])>1 else None,
             "early_cut":error < -50,"excessive_extension":error > 100,
             "false_sustain":c["label"] in ("repeated","silence") and unit is not None and unit["classification"]=="held",
             "unscorable_label":c["label"]=="uncertain","status":result["status"]}
        fallback+=row["focus_classification"]=="uncertain" or result["status"]=="abstained"
        moved+=sum(a["end_cs"]!=b["end_cs"] for a,b in zip(line["units"],new["units"],strict=True))
        rows.append(row)
    def group(label_list):
        matched=[v for v in rows if v["label"] in label_list]
        errors=[v["signed_release_error_ms"] for v in matched]
        return {"support":len(matched),"signed_release_mean_ms":k._display(k._ratio(sum(errors),len(errors))),
                "absolute_median_ms":k._display(k._quantile([abs(e) for e in errors],50)),
                "absolute_p90_ms":k._display(k._quantile([abs(e) for e in errors],90)),
                "early_cuts":sum(v["early_cut"] for v in matched),"excessive_extensions":sum(v["excessive_extension"] for v in matched),
                "held_calls":sum(v["focus_classification"]=="held" for v in matched),
                "false_sustain_calls":sum(v["false_sustain"] for v in matched),
                "uncertain_calls":sum(v["focus_classification"]=="uncertain" for v in matched)}
    return out,{"scorer":k._summary(acc),"focus_cases":rows,"export_checks":exports,
                "moved_units":moved,"focus_abstentions":fallback,
                "held":group(["held"]),"nonheld":group(["repeated","silence"]),
                "uncertain":group(["uncertain"]),"all":group(["held","repeated","silence","uncertain"]),
                "next_onset_max_abs_drift_ms":0}


def run_experiment(candidate_commit):
    if not k._hex(candidate_commit,k.HEX40):
        raise ValueError("candidate_source_receipt_required")
    items=cases()
    refs=[c["reference"] for c in items]
    for c in items:
        k._validate_record(c["source"],reference=True)
        k._validate_record(c["reference"],reference=True)
    input_receipt=k.digest([{"source":c["source"],"track":c["track"],"scores":scores(c).tolist()} for c in items])
    model_receipt=k.digest({"kind":"ka04_current_source_control","commit":CONTROL_COMMIT,"weights_loaded":False})
    registry=k.register(refs,model_receipt=model_receipt,normalization_id="ka05-source-v1",
                        input_receipt=input_receipt,family_splits={r["family_id"]:"synthetic_development" for r in refs},
                        effective_fusion_by_recording={r["recording_id"]:"off" for r in refs},
                        registered_variants={138:VARIANT},
                        input_audit={"expected":len(refs),"scored_reference_cases":len(refs),"expected_rejected":0,
                                     "unscorable_invalid":0,"missing_input":0,"unexpected_rejection":0,"asr_calls":0,
                                     "reference_receipt":k.digest(refs),"case_manifest_receipt":input_receipt})
    before,before_report=_arm(items,False)
    after,after_report=_arm(items,True)
    common=dict(evidence="synthetic",protocol_receipt=registry["protocol_receipt"],
                input_receipt=input_receipt,model_receipt=model_receipt,
                uses_reference_timing=False,asr_calls=0,old_skill={})
    baseline=dict(common,role="comparator",variant="ka01_default",source_commit=k.BASE_COMMIT,outputs=before)
    candidate=dict(common,role="candidate",issue=138,variant=VARIANT,source_commit=candidate_commit,outputs=after)
    return {"schema":"ka05-synthetic-v1","evidence":"synthetic_only","control_commit":CONTROL_COMMIT,
            "candidate_commit":candidate_commit,"rules_receipt":k.digest(s.rules()),"registration":registry,
            "ka02":ka02_audit(),"arms":{"current":before_report,"sustain":after_report},
            "ka09_toy_comparison":k.compare(refs,registry,baseline,candidate),
            "runtime":"full_pipeline_unavailable","actual_ka01_comparator":"unavailable",
            "training_allowed":False,"production_change":False,"release":"retain_stable"}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-commit",required=True)
    args=parser.parse_args()
    print(json.dumps(run_experiment(args.candidate_commit),sort_keys=True,indent=2))


if __name__=="__main__":
    main()