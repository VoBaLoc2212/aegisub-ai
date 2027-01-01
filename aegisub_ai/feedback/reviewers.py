"""F7 synthetic reviewer contracts. Deterministic proofs are not learned labels."""
import hashlib
import json
import math
import re
from collections import Counter

from ..ass import read_time

TASKS=("ass_validity","timing_consistency","lyric_agreement","segmentation")
VERSION="f7-reviewers-v1"
DECISIONS=("accept","reject","abstain")
MAX_CS=1800000
MAX_UNITS=512
MAX_TEXT=30000
MAX_CASES=200
TASK_FIELDS={
    "ass_validity":{"dialogue","format"},
    "timing_consistency":{"clock","units","line_span","anchors","audio_evidence"},
    "lyric_agreement":{"source","provided","alternate_sources","stable_identity"},
    "segmentation":{"source_units","proposed_units","explicit","stable_identity"},
}
INPUT_FIELDS={"evidence","task","subject_receipt","payload","lineage"}
LINEAGE_FIELDS={"producer","producer_ancestry","reviewer","reviewer_ancestry",
                "reference_exposed","external","teacher_student_cycle"}
ID=re.compile(r"[A-Za-z0-9_:-]{1,120}\Z")
DIGEST=re.compile(r"[0-9a-f]{64}\Z")
# Narrow standard generated single-track Dialogue subset only. Other ASS
# formats, effects, arbitrary override tags and styles are not judged invalid.
KARAOKE=re.compile(r"\{\\(k|K|kf|ko)([0-9]{1,7})\}")


def rules():
    """Preregistered before any fixtures are scored; no update from outcomes."""
    return {"version":VERSION,"task_versions":{t:t+"-det-v1" for t in TASKS},
            "minimum_recording_families":20,"minimum_damaged_families":10,
            "minimum_valid_families":10,"known_gold_coverage_min":.8,
            "precision_wilson_lower_min":.90,
            "false_acceptance_wilson_upper_max":.05,
            "false_rejection_wilson_upper_max":.05,
            "interval":"Wilson two-sided 95%, diagnostic row support",
            "family_unit":"unique family support; report clustered-family worst-case harms",
            "confidence_kind":"rule_certificate_not_probability",
            "external_evaluator":"disabled","training_allowed":False,
            "actual_ai_signal_eligible":False}


def _id(x):
    return isinstance(x,str) and ID.fullmatch(x) is not None


def _keys(x,fields):
    return isinstance(x,dict) and set(x)==fields


def _text(x,nonempty=True):
    return isinstance(x,str) and len(x)<=MAX_TEXT and (not nonempty or bool(x.strip()))


def _int(x,lo=0,hi=MAX_CS):
    return type(x) is int and lo<=x<=hi


def _span(x):
    return isinstance(x,list) and len(x)==2 and all(_int(v) for v in x) and x[0]<x[1]


def _ids(x):
    return isinstance(x,list) and len(x)<=32 and all(_id(i) for i in x) and len(set(x))==len(x)


def _lineage(l):
    if not _keys(l,LINEAGE_FIELDS):
        return "invalid_lineage"
    if not (_id(l["producer"]) and _id(l["reviewer"]) and _ids(l["producer_ancestry"]) and
            _ids(l["reviewer_ancestry"]) and all(type(l[k]) is bool for k in
              ("reference_exposed","external","teacher_student_cycle"))):
        return "invalid_lineage"
    if l["external"]:
        return "external_disabled"
    if l["reference_exposed"]:
        return "reference_leakage"
    if l["teacher_student_cycle"]:
        return "circular_teacher_student"
    producer={l["producer"],*l["producer_ancestry"]}
    reviewer={l["reviewer"],*l["reviewer_ancestry"]}
    if producer & reviewer or l["producer"] in l["producer_ancestry"] or l["reviewer"] in l["reviewer_ancestry"]:
        return "self_endorsement_or_shared_lineage"
    return None


def _result(task,kind,decision,reason,available=(),subject_receipt=None):
    return {"schema":VERSION,"task":task,"reviewer_kind":kind,
            "reviewer_version":str(task)+"-"+("det-v1" if kind=="deterministic" else "learned-unavailable-v1"),
            "decision":decision,"reason":reason,"available_inputs":sorted(available),
            "subject_receipt":subject_receipt,
            "confidence":None if decision=="abstain" else 1.0,
            "confidence_kind":None if decision=="abstain" else "rule_certificate_not_probability",
            "human_gold_eligible":False,"consent_granted":False,"rlaif_eligible":False}


def _ass(p):
    if p["format"]!="generated-single-track-v4+":
        return "abstain","unsupported_ass_scope"
    raw=p["dialogue"]
    if raw is None:
        return "abstain","dialogue_unavailable"
    if not _text(raw):
        return "abstain","invalid_payload"
    if not raw.startswith("Dialogue:") or "\n" in raw or "\r" in raw:
        return "reject","invalid_dialogue_record"
    fields=raw.split(":",1)[1].split(",",9)
    if len(fields)!=10:
        return "reject","invalid_dialogue_field_count"
    try:
        start,end=map(read_time,fields[1:3])
    except ValueError:
        return "reject","invalid_ass_timestamp"
    if end<=start:
        return "reject","invalid_ass_span"
    if (not re.fullmatch(r"[0-9]{1,7}",fields[0].strip()) or
            not fields[3].strip() or any(not re.fullmatch(r"[0-9]{1,7}",v.strip()) for v in fields[5:8])):
        return "reject","invalid_generated_dialogue_fields"
    text=fields[9]
    if not text.strip():
        return "reject","empty_dialogue_text"
    # All unsupported overrides abstain rather than label full ASS dialects.
    leftovers=KARAOKE.sub("",text)
    if "{" in leftovers or "}" in leftovers:
        if re.search(r"\{\\(?:k|K|kf|ko)[^}]*\}",leftovers):
            return "reject","invalid_karaoke_tag"
        return "abstain","unsupported_ass_override"
    if any(int(m.group(2))<=0 for m in KARAOKE.finditer(text)):
        return "reject","nonpositive_karaoke_duration"
    return "accept","generated_dialogue_syntax_valid"


def _timing(p):
    if p["clock"] is None or p["units"] is None or p["line_span"] is None or p["anchors"] is None:
        return "abstain","timing_geometry_unavailable"
    clock=p["clock"]; line=p["line_span"]; units=p["units"]; locks=p["anchors"]
    if not _keys(clock,{"time_base","duration_cs","track","verified"}) or clock["time_base"]!="cs" or (
            type(clock["verified"]) is not bool or not _int(clock["duration_cs"],1) or not _int(clock["track"],0,255)):
        return "abstain","clock_unverified"
    if not clock["verified"]:
        return "abstain","clock_unverified"
    if not _span(line) or line[1]>clock["duration_cs"]:
        return "reject","line_outside_clock"
    if not isinstance(units,list) or not 0<len(units)<=MAX_UNITS or not isinstance(locks,list) or len(locks)>MAX_UNITS+1:
        return "abstain","invalid_geometry_payload"
    cursor=line[0]; by_id={"line":line}
    for unit in units:
        if not _keys(unit,{"id","span","rest"}) or not _id(unit["id"]) or type(unit["rest"]) is not bool:
            return "abstain","invalid_geometry_payload"
        if unit["id"] in by_id:
            return "reject","duplicate_unit_identity"
        span=unit["span"]
        if not _span(span) or span[0]<cursor or span[1]>line[1]:
            return "reject","nonmonotone_or_outside_line"
        # Intentional initial/trailing gaps and explicit rests are allowed.
        by_id[unit["id"]]=span; cursor=span[1]
    for lock in locks:
        if not _keys(lock,{"id","span"}) or not _id(lock["id"]) or not _span(lock["span"]):
            return "abstain","invalid_anchor_payload"
        if by_id.get(lock["id"])!=lock["span"]:
            return "reject","explicit_anchor_mismatch"
    # Geometry alone cannot establish acoustic correctness or whether a
    # lead-in was sung. Require calibrated evidence (not implemented).
    return "abstain","acoustic_timing_unvalidated" if p["audio_evidence"] else "audio_missing"


def _lyrics(p):
    if not p["stable_identity"]:
        return "abstain","source_identity_ambiguous"
    if p["source"] is None or p["provided"] is None:
        return "abstain","supplied_text_unavailable"
    if not (_text(p["source"]) and _text(p["provided"]) and isinstance(p["alternate_sources"],list)
            and len(p["alternate_sources"])<=16 and all(_text(t) for t in p["alternate_sources"])):
        return "abstain","invalid_text_payload"
    # Only explicitly supplied accepted spellings, not reviewer-invented
    # transliteration or similarity. Exact supplied text is the constraint.
    if p["provided"]==p["source"] or p["provided"] in p["alternate_sources"]:
        return "accept","exact_or_explicit_alternate"
    return "reject","supplied_text_changed"


def _segmentation(p):
    if not p["stable_identity"]:
        return "abstain","source_identity_ambiguous"
    if p["source_units"] is None or p["proposed_units"] is None or p["explicit"] is None:
        return "abstain","unit_constraint_unavailable"
    if type(p["explicit"]) is not bool:
        return "abstain","invalid_unit_payload"
    def valid(units):
        return (isinstance(units,list) and 0<len(units)<=MAX_UNITS and
                all(_keys(u,{"text","rest"}) and _text(u["text"],False) and
                    type(u["rest"]) is bool and bool(u["text"].strip())!=u["rest"] for u in units))
    if not valid(p["source_units"]) or not valid(p["proposed_units"]):
        return "abstain","invalid_unit_payload"
    if not p["explicit"]:
        return "abstain","intended_split_unverified"
    if p["source_units"]!=p["proposed_units"]:
        return "reject","explicit_unit_or_rest_changed"
    return "accept","explicit_units_preserved"


VALIDATORS={"ass_validity":_ass,"timing_consistency":_timing,
            "lyric_agreement":_lyrics,"segmentation":_segmentation}


def review(subject,*,kind="deterministic"):
    """Review only an exact synthetic evidence projection, never human gold."""
    task=subject.get("task") if isinstance(subject,dict) else None
    if task not in TASKS or kind not in ("deterministic","learned"):
        return _result("unknown",kind,"abstain","unsupported_reviewer")
    if (not _keys(subject,INPUT_FIELDS) or subject["evidence"]!="synthetic" or
            not isinstance(subject["subject_receipt"],str) or not DIGEST.fullmatch(subject["subject_receipt"])):
        return _result(task,kind,"abstain","input_scope_or_reference_leakage")
    p=subject["payload"]
    if not _keys(p,TASK_FIELDS[task]):
        return _result(task,kind,"abstain","payload_scope_or_reference_leakage")
    try:
        encoded=json.dumps(p,sort_keys=True,allow_nan=False).encode()
    except (ValueError,TypeError,OverflowError,RecursionError):
        return _result(task,kind,"abstain","invalid_payload")
    if len(encoded)>1000000 or hashlib.sha256(encoded).hexdigest()!=subject["subject_receipt"]:
        return _result(task,kind,"abstain","subject_receipt_mismatch")
    available=[key for key,value in p.items() if value is not None and value is not False]
    lineage=_lineage(subject["lineage"])
    if lineage:
        return _result(task,kind,"abstain",lineage,available,subject["subject_receipt"])
    if kind=="learned":
        return _result(task,kind,"abstain","calibrated_model_unavailable",available,subject["subject_receipt"])
    if task in ("lyric_agreement","segmentation") and type(p["stable_identity"]) is not bool:
        return _result(task,kind,"abstain","invalid_identity_state",available,subject["subject_receipt"])
    if task=="timing_consistency" and p["audio_evidence"] is not None and type(p["audio_evidence"]) is not bool:
        return _result(task,kind,"abstain","invalid_audio_evidence_state",available,subject["subject_receipt"])
    decision,reason=VALIDATORS[task](p)
    return _result(task,kind,decision,reason,available,subject["subject_receipt"])


def route(reviews,*,verified_human_correction=False):
    """Advisory only; never mutate corrections, grant consent, or emit labels."""
    if verified_human_correction is True:
        reason="preserve_verified_human_correction"
    elif (not isinstance(reviews,list) or not reviews or
          any(not isinstance(r,dict) or r.get("schema")!=VERSION or r.get("decision") not in DECISIONS or
              r.get("decision")=="abstain" for r in reviews)):
        reason="missing_or_insufficient_evidence"
    elif len({(r.get("task"),r.get("subject_receipt")) for r in reviews})!=1 or not reviews[0].get("subject_receipt"):
        reason="review_subject_mismatch"
    elif len({r.get("decision") for r in reviews})>1:
        reason="conflicting_reviewers"
    elif any(r.get("confidence")!=1.0 or r.get("confidence_kind")!="rule_certificate_not_probability" for r in reviews):
        reason="low_or_unvalidated_confidence"
    else:
        reason="advisory_deterministic_check_only"
    return {"route":"human_review" if reason!="advisory_deterministic_check_only" else "advisory_only",
            "reason":reason,"human_correction_changed":False,"consent_granted":False,
            "human_gold_eligible":False,"training_allowed":False,"rlaif_eligible":False}


def wilson(num,den):
    if not den:
        return None
    z=1.959963984540054
    p=num/den
    center=(p+z*z/(2*den))/(1+z*z/den)
    half=z*math.sqrt(p*(1-p)/den+z*z/(4*den*den))/(1+z*z/den)
    return [round(max(0,center-half),8),round(min(1,center+half),8)]


def _rate(n,d):
    return {"numerator":n,"denominator":d,"rate":None if not d else round(n/d,8),
            "wilson95":wilson(n,d)}


def score(rows):
    """Independent synthetic gold is kept outside review inputs.

    Each row has a recording-family id, gold assessor decisions and review
    results. Disputed / unknown synthetic gold conserved, never auto-resolved.
    Aggregate only; no raw rows or source identities leave this scorecard.
    """
    if not isinstance(rows,list) or not 0<len(rows)<=MAX_CASES:
        raise ValueError("score_budget")
    if any(not isinstance(r,dict) or r.get("task") not in TASKS for r in rows):
        raise ValueError("invalid_task")
    result={}
    for task in TASKS:
        selected=[r for r in rows if r.get("task")==task]
        for r in selected:
            if (not _keys(r,{"task","case_id","family","gold_a","gold_b","deterministic","learned"}) or
                    not _id(r["family"]) or not _id(r["case_id"]) or r["gold_a"] not in ("valid","damaged","unknown") or
                    r["gold_b"] not in ("valid","damaged","unknown")):
                raise ValueError("invalid_independent_gold")
            for kind in ("deterministic","learned"):
                v=r[kind]
                if (not isinstance(v,dict) or v.get("schema")!=VERSION or v.get("task")!=task or v.get("reviewer_kind")!=kind or v.get("decision") not in DECISIONS or
                        v.get("human_gold_eligible") is not False or v.get("consent_granted") is not False or
                        v.get("rlaif_eligible") is not False):
                    raise ValueError("invalid_reviewer_receipt")
        if any(r["deterministic"].get("subject_receipt")!=r["learned"].get("subject_receipt") for r in selected):
            raise ValueError("review_subject_mismatch")
        if len({r["case_id"] for r in selected})!=len(selected):
            raise ValueError("duplicate_case")
        known=[r for r in selected if r["gold_a"]==r["gold_b"] and r["gold_a"]!="unknown"]
        disputed=sum(r["gold_a"]!=r["gold_b"] for r in selected)
        unknown=len(selected)-len(known)-disputed
        matched_gold=[r for r in selected if "unknown" not in (r["gold_a"],r["gold_b"])]
        task_report={"cases":len(selected),"gold_known":len(known),"gold_disputed":disputed,
                     "gold_unknown":unknown,
                     "human_disagreement":_rate(sum(r["gold_a"]!=r["gold_b"] for r in matched_gold),len(matched_gold))}
        compare=[r for r in selected if all(r[k]["decision"]!="abstain" for k in ("deterministic","learned"))]
        task_report["reviewer_disagreement"]=_rate(sum(r["deterministic"]["decision"]!=r["learned"]["decision"] for r in compare),len(compare))
        task_report["paired_decision_coverage"]=_rate(len(compare),len(selected))
        for kind in ("deterministic","learned"):
            c=Counter()
            for r in known:
                c[(r["gold_a"],r[kind]["decision"])]+=1
            tp,fp,tn,fn=(c[("damaged","reject")],c[("valid","reject")],
                         c[("valid","accept")],c[("damaged","accept")])
            ad,av=c[("damaged","abstain")],c[("valid","abstain")]
            decided=tp+fp+tn+fn
            df={r["family"] for r in known if r["gold_a"]=="damaged"}
            vf={r["family"] for r in known if r["gold_a"]=="valid"}
            bf={r["family"] for r in known if r["gold_a"]=="damaged" and r[kind]["decision"]=="accept"}
            rf={r["family"] for r in known if r["gold_a"]=="valid" and r[kind]["decision"]=="reject"}
            support=len(df|vf)>=20 and len(df)>=10 and len(vf)>=10
            precision=_rate(tp,tp+fp)
            harms={"false_acceptance":_rate(fn,tp+fn+ad),"false_rejection":_rate(fp,tn+fp+av)}
            coverage=_rate(decided,len(known))
            gates={"family_support":support,"coverage":coverage["rate"] is not None and coverage["rate"]>=.8,
                   "precision":precision["wilson95"] is not None and precision["wilson95"][0]>=.9,
                   "false_acceptance":harms["false_acceptance"]["wilson95"] is not None and harms["false_acceptance"]["wilson95"][1]<=.05,
                   "false_rejection":harms["false_rejection"]["wilson95"] is not None and harms["false_rejection"]["wilson95"][1]<=.05,
                   "actual_independent_human_gold":False,"actual_calibrated_reviewer":False}
            task_report[kind]={"confusion":{"true_reject":tp,"false_reject":fp,"true_accept":tn,
                                            "false_accept":fn,"abstain_damaged":ad,"abstain_valid":av},
                               "known_gold_coverage":coverage,"all_input_coverage":_rate(sum(r[kind]["decision"]!="abstain" for r in selected),len(selected)),
                               "known_gold_abstention":_rate(ad+av,len(known)),"precision_damage":precision,
                               "agreement_on_decided":_rate(tp+tn,decided),**harms,
                               "family_support":{"total":len(df|vf),"damaged":len(df),"valid":len(vf),
                                                 "any_false_accept":_rate(len(bf),len(df)),
                                                 "any_false_reject":_rate(len(rf),len(vf))},
                               "confidence_agreement":{"kind":"rule_certificate_not_probability" if kind=="deterministic" else "unavailable",
                                   "certificate_bin_1":_rate(tp+tn,decided),"probability_calibration":None,
                                   "reason":"no_calibrated_probabilities"},
                               "gates":gates,"status":"unvalidated","rlaif_eligible":False}
        result[task]=task_report
    return {"schema":"f7-scorecard-v1","evidence":"synthetic_only","rules":rules(),"tasks":result,
            "actual_real_gold":0,"training_allowed":False,"external_transfer_allowed":False,
            "rlaif_eligible":False,"release":"retain_stable"}