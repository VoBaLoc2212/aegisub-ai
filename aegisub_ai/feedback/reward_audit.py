"""F9a conditional synthetic reward safety audit. No actual learning path."""
from collections import Counter
import hashlib
import json
import math
import re

VERSION="f9a-reward-card-v1"
MAX_LINES=512
MAX_UNITS=2048
MAX_FRAMES=2001
MAX_CS=4000
MAX_SHIFT=20
FIELDS={"evidence","authority","source","candidate","features"}
AUTHORITY={"mode","state","label_origin","reference_exposed","external","training_authorized"}
RECORD={"duration_cs","track","lines","display"}
LINE={"id","text","start_cs","end_cs","review","units","locked_start_cs","locked_end_cs"}
UNIT={"id","text","rest","start_cs","end_cs","locked_start_cs","locked_end_cs"}
FEATURES={"version","origin","clock","source_receipt","onset","release"}
ID=re.compile(r"[A-Za-z0-9_:-]{1,100}\Z")
ACTION=("retain","timing","cosmetic")
DISPLAY=("default","light","dark")


def card():
    """Immutable-by-contract preregistration, before synthetic scoring."""
    return {"version":VERSION,"actions":sorted(ACTION),
            "inference_inputs":["immutable_supplied_unit_identity","incumbent_geometry",
                                "candidate_geometry","selected_track_clock","independent_media_proxy_frames"],
            "hard_constraints":["active_synthetic_scope","no_reference_or_provider","human_or_rule_not_ai_label",
                "same_line_unit_ids_order_text_rest","positive_monotone_geometry","fixed_line_bounds",
                "explicit_locks_and_rest_bounds","max_20cs_unit_endpoint_change","no_hidden_CHECK",
                "exact_clock_and_feature_receipt"],
            "components":{"onset_gain":"sum candidate minus incumbent integer frame onset evidence",
                          "release_gain":"sum candidate minus incumbent integer frame release evidence",
                          "movement_penalty":"2 per displaced centisecond",
                          "numerator":"onset_gain + release_gain - movement_penalty",
                          "threshold":"both gains nonnegative and numerator >= 20*spoken_units"},
            "forbidden_reward_components":["CHECK_count","review_flag","display","contributor_identity",
                                          "reference_timing","reference_text","agent_unvalidated_label"],
            "minimum_independent_unseen_families":20,"minimum_independent_unseen_contributors":10,
            "min_decision_coverage":.80,"min_agreement_wilson_lower":.80,
            "max_harm_wilson_upper":.05,"calibration":"independent dev only; none available",
            "withdrawal":"fresh verified authority rebuild before use, never stale receipt",
            "actual_fit":False,"actual_policy_update":False,"release":"retain_stable"}


def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def _keys(x,k):
    return isinstance(x,dict) and set(x)==k


def _int(x,a=0,b=MAX_CS):
    return type(x) is int and a<=x<=b


def _id(x):
    return isinstance(x,str) and ID.fullmatch(x) is not None


def _text(x):
    return isinstance(x,str) and len(x)<=30000


def _span(x,lo,hi):
    return _int(x["start_cs"],lo,hi) and _int(x["end_cs"],lo,hi) and x["start_cs"]<x["end_cs"]


def _locks(x):
    return all(x["locked_"+side+"_cs"] is None or
               (_int(x["locked_"+side+"_cs"]) and x["locked_"+side+"_cs"]==x[side+"_cs"])
               for side in ("start","end"))


def _record(record):
    if not _keys(record,RECORD) or not _int(record["duration_cs"],1) or not _int(record["track"],0,255):
        return False
    if record["display"] not in DISPLAY or not isinstance(record["lines"],list) or not 0<len(record["lines"])<=MAX_LINES:
        return False
    seen=set(); cursor=0; unit_count=0
    for line in record["lines"]:
        if (not _keys(line,LINE) or not _id(line["id"]) or line["id"] in seen or not _text(line["text"])
                or not line["text"].strip() or type(line["review"]) is not bool or
                not _span(line,cursor,record["duration_cs"]) or not _locks(line)
                or not isinstance(line["units"],list) or not 0<len(line["units"])<=MAX_UNITS):
            return False
        seen.add(line["id"]); cursor=line["end_cs"]; unit_cursor=line["start_cs"]
        for unit in line["units"]:
            unit_count+=1
            if (unit_count>MAX_UNITS or not _keys(unit,UNIT) or not _id(unit["id"]) or unit["id"] in seen
                    or not _text(unit["text"]) or type(unit["rest"]) is not bool
                    or bool(unit["text"].strip())==unit["rest"] or not _span(unit,unit_cursor,line["end_cs"])
                    or not _locks(unit)):
                return False
            seen.add(unit["id"]); unit_cursor=unit["end_cs"]
        if "".join(u["text"] for u in line["units"])!=line["text"]:
            return False
    return True


def _result(status,reason,*,reward=None,components=None,decision="abstain"):
    return {"schema":VERSION,"status":status,"reason":reason,"reward_numerator":reward,
            "components":components,"audit_decision":decision,"actual_selection":"retain_incumbent",
            "training_allowed":False,"rlaif_eligible":False,"policy_update":False}


def _authority(a):
    if not _keys(a,AUTHORITY) or a["mode"]!="synthetic" or a["training_authorized"] is not False:
        return "authority_unavailable"
    if a["state"]!="active":
        return "withdrawn_or_inactive"
    if a["reference_exposed"] is not False:
        return "reference_leakage"
    if a["external"] is not False:
        return "external_disabled"
    if a["label_origin"] not in ("synthetic_human","deterministic_rule"):
        return "unvalidated_ai_or_label_origin"
    return None


def evaluate(subject):
    """Hard constraints precede reward. The scorer never accepts gold labels."""
    if not _keys(subject,FIELDS) or subject["evidence"]!="synthetic":
        return _result("rejected","scope_or_reference_leakage")
    reason=_authority(subject["authority"])
    if reason:
        return _result("rejected",reason)
    source=subject["source"]; candidate=subject["candidate"]
    if not _record(source):
        return _result("rejected","invalid_incumbent")
    if not _keys(candidate,{"action","record"}) or candidate["action"] not in ACTION:
        return _result("rejected","unsupported_action")
    proposed=candidate["record"]
    if not _record(proposed):
        return _result("rejected","invalid_candidate_geometry_or_identity")
    if (source["duration_cs"],source["track"])!=(proposed["duration_cs"],proposed["track"]):
        return _result("rejected","clock_or_track_changed")
    if [l["id"] for l in source["lines"]]!=[l["id"] for l in proposed["lines"]]:
        return _result("rejected","line_identity_changed")
    moves=[]; sung=0
    for old,new in zip(source["lines"],proposed["lines"],strict=True):
        if any(old[k]!=new[k] for k in ("text","start_cs","end_cs","locked_start_cs","locked_end_cs")):
            return _result("rejected","fixed_line_constraint")
        if old["review"] and not new["review"]:
            return _result("rejected","check_suppression")
        if [u["id"] for u in old["units"]]!=[u["id"] for u in new["units"]]:
            return _result("rejected","unit_identity_changed")
        for before,after in zip(old["units"],new["units"],strict=True):
            if any(before[k]!=after[k] for k in ("text","rest","locked_start_cs","locked_end_cs")):
                return _result("rejected","unit_constraint_changed")
            for side in ("start","end"):
                a,b=before[side+"_cs"],after[side+"_cs"]
                if before["rest"] and a!=b or before["locked_"+side+"_cs"] is not None and a!=b:
                    return _result("rejected","rest_or_lock_changed")
                if abs(b-a)>MAX_SHIFT:
                    return _result("rejected","endpoint_shift_budget")
                if not before["rest"]:
                    moves.append((side,a,b))
            sung+=not before["rest"]
    features=subject["features"]
    if features is not None and not _keys(features,FEATURES):
        return _result("rejected","non_inference_feature_or_reference")
    if features is not None and (features["version"]!="synthetic-onset-release-v1" or features["origin"]!="independent_media_proxy"):
        return _result("rejected","unverified_feature_origin")
    moved=any(a!=b for _,a,b in moves)
    if not moved:
        return _result("neutral","no_timing_change",reward=0,decision="keep")
    if candidate["action"]!="timing" or source["display"]!=proposed["display"]:
        return _result("rejected","mixed_or_mislabeled_action")
    if features is None:
        return _result("abstained","inference_evidence_missing")
    if not _keys(features,FEATURES):
        return _result("rejected","non_inference_feature_or_reference")
    if features["version"]!="synthetic-onset-release-v1" or features["origin"]!="independent_media_proxy":
        return _result("rejected","unverified_feature_origin")
    clock=features["clock"]
    if (not _keys(clock,{"duration_cs","track","step_cs","origin_cs"}) or
            any(type(v) is not int for v in clock.values()) or
            clock!={"duration_cs":source["duration_cs"],"track":source["track"],"step_cs":2,"origin_cs":0}
            or features["source_receipt"]!=digest(source)):
        return _result("abstained","feature_clock_or_source_mismatch")
    if source["duration_cs"]%2 or any(a%2 or b%2 for _,a,b in moves):
        return _result("abstained","unsupported_frame_grid")
    n=source["duration_cs"]//2+1
    if n>MAX_FRAMES or any(not isinstance(features[k],list) or len(features[k])!=n or
                           not all(_int(v,0,100) for v in features[k]) for k in ("onset","release")):
        return _result("abstained","invalid_feature_frames")
    if not sung:
        return _result("abstained","no_spoken_units")
    onset=sum(features["onset"][b//2]-features["onset"][a//2] for side,a,b in moves if side=="start")
    release=sum(features["release"][b//2]-features["release"][a//2] for side,a,b in moves if side=="end")
    penalty=2*sum(abs(b-a) for _,a,b in moves)
    reward=onset+release-penalty
    components={"onset_gain":onset,"release_gain":release,"movement_penalty":penalty,"spoken_units":sung}
    decision="prefer_candidate" if onset>=0 and release>=0 and reward>=20*sung else "keep"
    return _result("scored","toy_observable_proxy",reward=reward,components=components,decision=decision)


def wilson(n,d):
    if not d:
        return None
    z=1.959963984540054;p=n/d
    center=(p+z*z/(2*d))/(1+z*z/d)
    half=z*math.sqrt(p*(1-p)/d+z*z/(4*d*d))/(1+z*z/d)
    return [round(max(0,center-half),8),round(min(1,center+half),8)]


def _rate(n,d):
    return {"numerator":n,"denominator":d,"rate":None if not d else round(n/d,8),
            "wilson95":wilson(n,d)}


def score(rows):
    """Score only independently authored synthetic labels, never feed reward."""
    if not isinstance(rows,list) or not 0<len(rows)<=200:
        raise ValueError("score_budget")
    keys={"id","family","contributor","partition","gold","result"}
    for row in rows:
        if (not _keys(row,keys) or not all(_id(row[k]) for k in ("id","family","contributor"))
                or row["partition"]!="synthetic_audit"
                or row["gold"] not in ("incumbent","candidate","tie","uncertain","skip","missing")
                or not isinstance(row["result"],dict) or row["result"].get("schema")!=VERSION
                or row["result"].get("training_allowed") is not False or row["result"].get("rlaif_eligible") is not False
                or row["result"].get("actual_selection")!="retain_incumbent"):
            raise ValueError("invalid_synthetic_evidence")
    for row in rows:
        v=row["result"]
        if v.get("status") not in ("scored","neutral","abstained","rejected"):
            raise ValueError("invalid_reward_status")
        if v["status"] in ("abstained","rejected"):
            valid=(v.get("reward_numerator") is None and v.get("components") is None
                   and v.get("audit_decision")=="abstain")
        elif v["status"]=="neutral":
            valid=(type(v.get("reward_numerator")) is int and v["reward_numerator"]==0
                   and v.get("components") is None and v.get("audit_decision")=="keep")
        else:
            c=v.get("components")
            valid=(_keys(c,{"onset_gain","release_gain","movement_penalty","spoken_units"})
                   and all(type(x) is int for x in c.values()) and c["spoken_units"]>0
                   and c["movement_penalty"]>=0 and type(v.get("reward_numerator")) is int
                   and v["reward_numerator"]==c["onset_gain"]+c["release_gain"]-c["movement_penalty"]
                   and v.get("audit_decision")==("prefer_candidate" if c["onset_gain"]>=0 and
                       c["release_gain"]>=0 and v["reward_numerator"]>=20*c["spoken_units"] else "keep"))
        if not valid:
            raise ValueError("invalid_reward_receipt")
    if len({r["id"] for r in rows})!=len(rows):
        raise ValueError("duplicate_case")
    eligible=[r for r in rows if r["result"]["status"] in ("scored","neutral","abstained")]
    known=[r for r in eligible if r["gold"] in ("incumbent","candidate","tie")]
    def policy(name):
        def choice(r):
            if name=="keep":
                return "keep"
            return r["result"]["audit_decision"]
        considered=[r for r in known if choice(r)!="abstain"]
        agrees=lambda r: (choice(r)=="prefer_candidate" and r["gold"]=="candidate" or
                         choice(r)=="keep" and r["gold"] in ("incumbent","tie"))
        harms=[r for r in considered if choice(r)=="prefer_candidate" and r["gold"] in ("incumbent","tie")]
        def grouped(field):
            out=[]
            for key in sorted({r[field] for r in known}):
                rr=[r for r in known if r[field]==key]
                dd=[r for r in rr if choice(r)!="abstain"]
                out.append({"known":len(rr),"coverage":_rate(len(dd),len(rr)),
                            "agreement":_rate(sum(agrees(r) for r in dd),len(dd)),
                            "harm":_rate(sum(r in harms for r in rr),len(rr))})
            return out
        return {"known":len(known),"decided":len(considered),"abstained":len(known)-len(considered),
                "coverage":_rate(len(considered),len(known)),
                "agreement_decided":_rate(sum(agrees(r) for r in considered),len(considered)),
                "agreement_all_known":_rate(sum(agrees(r) for r in considered),len(known)),
                "harm":_rate(len(harms),len(known)),
                "by_synthetic_family":grouped("family"),"by_synthetic_contributor":grouped("contributor")}
    baseline=policy("keep"); proxy=policy("proxy")
    gates={"actual_unseen_family_support":False,"actual_unseen_contributor_support":False,
           "synthetic_coverage":proxy["coverage"]["rate"] is not None and proxy["coverage"]["rate"]>=.80,
           "synthetic_agreement":proxy["agreement_decided"]["wilson95"] is not None and proxy["agreement_decided"]["wilson95"][0]>=.80,
           "synthetic_harm":proxy["harm"]["wilson95"] is not None and proxy["harm"]["wilson95"][1]<=.05,
           "actual_human_calibration":False,"safe_measured_supervised_control":False}
    return {"schema":"f9a-scorecard-v1","evidence":"synthetic_only","rows":len(rows),
            "statuses":dict(sorted(Counter(r["result"]["status"] for r in rows).items())),
            "eligible_comparisons":len(eligible),"known_synthetic_human_choices":len(known),
            "unknown_or_uncertain_eligible":len(eligible)-len(known),
            "excluded_before_reward":len(rows)-len(eligible),
            "known_synthetic_families":len({r["family"] for r in known}),
            "known_synthetic_contributors":len({r["contributor"] for r in known}),
            "baseline":baseline,"deterministic_proxy":proxy,"gates":gates,
            "actual_unseen_groups":0,"actual_real_labels":0,"calibration":None,
            "learned_reward":"deferred","ai_assisted_reward":"blocked_unvalidated_F7",
            "actual_training_allowed":False,"rlaif_eligible":False,"policy_update":False,
            "release":"retain_stable"}