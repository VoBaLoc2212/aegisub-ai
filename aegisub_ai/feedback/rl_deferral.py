"""F9b: evidence-based RLHF/RLAIF deferral; synthetic stop mechanics only.

No optimizer, estimator, reward evaluation, model, provider or file I/O.
"""
from fractions import Fraction
import re
from math import sqrt

from .contract import canonical_digest
from .supervised_protocol import BUDGET, SEEDS, compare_synthetic

SCHEMA = "f9b-deferral-v1"
ACTIONS = ("retain", "bounded_timing", "review_abstain")
ARMS = ("stable", "no_feedback", "supervised", "preference_ranker",
        "dpo_human", "offline_rlhf", "offline_rlaif")
CONTROLS = ("stable", "no_feedback", "supervised", "preference_ranker")
SHA = re.compile(r"[0-9a-f]{64}\Z")
REWARD = "d2c2cbf7eeba42110196a8b08916d1445297d91cd6ed44a7a2d9150164420737"


def _sha(value):
    return isinstance(value,str) and SHA.fullmatch(value) is not None


def _count(value):
    return type(value) is int and value >= 0


def protocol():
    """Prospective registration, never a run authorization."""
    return {"schema":SCHEMA,"evidence":"synthetic_only","actions":list(ACTIONS),
            "arms":{arm:dict(budget={k:0 for k in BUDGET} if arm=="stable" else dict(BUDGET),
                             feedback="validated_ai_only" if arm=="offline_rlaif" else
                             ("human_only" if arm in ("supervised","preference_ranker","dpo_human","offline_rlhf") else "none"))
                    for arm in ARMS},
            "seeds":list(SEEDS),"reward_card":REWARD,"probability_denominator":10000,
            "max_importance_ratio":4,"min_ess_fraction":"1/2",
            "confidence_basis_points_min":8000,
            "evaluation_min_recording_groups":20,"evaluation_min_contributors":10,
            "human_coverage_min_percent":80,"agreement_wilson_lower_min_percent":80,
            "harm_wilson_upper_max_percent":5,
            "fit_authorized":False,"online_exploration":False,
            "frozen_test_authorized":False,"release_authorized":False}


def disposition():
    """The actual evidence boundary, not a score or private data read."""
    common=["no_actual_admitted_examples","no_measured_supervised_control",
            "human_reward_gate_failed","no_separate_owner_authorization",
            "no_authenticated_logged_policy_support","no_actual_independent_evaluation"]
    records={}
    for arm in ARMS:
        reasons=list(common)
        if arm=="preference_ranker":
            reasons.append("preference_ranker_harmed_incumbent")
        if arm in ("dpo_human","offline_rlhf"):
            reasons.append("no_human_preference_support")
        if arm in ("offline_rlhf","offline_rlaif"):
            reasons.append("no_verified_behavior_or_sequence_probabilities")
        if arm=="offline_rlaif":
            reasons.extend(("ai_reviewers_unvalidated","no_independent_ai_label_support"))
        records[arm]={"status":"unrun","updates":0,"actual_reward":None,
                      "actual_quality":None,"checkpoint":None,"reasons":reasons}
    return {"protocol_receipt":canonical_digest(protocol()),
            "decision":"deferred_retain_stable","real_examples":0,"candidate_count":0,
            "optimizer_calls":0,"actual_reward_calls":0,"new_score_performed":False,
            "actual_fit_authorized":False,"release_authorized":False,"arms":records}


def _distribution(value):
    return (type(value) is dict and set(value)==set(ACTIONS) and
            all(_count(x) for x in value.values()) and sum(value.values())==10000)


def support_diagnostic(rows, *, arm):
    """Test *invented* propensities; does not perform off-policy estimation.

    Each row is a complete categorical action set and selected logged action.
    The fixture models support checking only, not authenticated log production.
    """
    reasons=set()
    ratios=[]
    groups=set()
    contributors=set()
    if arm not in ("offline_rlhf","offline_rlaif"):
        return {"status":"abort","reasons":["unsupported_estimator_arm"],"ess":None,
                "actual_fit_authorized":False}
    if not isinstance(rows,list) or not rows:
        return {"status":"abort","reasons":["missing_logged_support"],"ess":None,
                "actual_fit_authorized":False}
    row_ids=set()
    receipt_keys=("context","policy","target_policy","parent","reward","authority","current_authority","family","contributor","action_set_receipt")
    for r in rows:
        if not isinstance(r,dict):
            reasons.add("incomplete_log");continue
        if r.get("evidence")!="synthetic" or r.get("active_authority") is not True:
            reasons.add("unverified_or_revoked_authority")
        if r.get("split")!="fit" or r.get("holdout_overlap") is not False:
            reasons.add("holdout_or_unverified_split")
        if not all(_sha(r.get(k)) for k in receipt_keys) or r.get("reward")!=REWARD:
            reasons.add("receipt_mismatch")
        if not _sha(r.get("log_id")) or r["log_id"] in row_ids:
            reasons.add("duplicate_or_invalid_log")
        else:
            row_ids.add(r["log_id"])
        if _sha(r.get("family")) and _sha(r.get("contributor")):
            groups.add(r["family"]);contributors.add(r["contributor"])
        if r.get("authority")!=r.get("current_authority"):
            reasons.add("stale_authority")
        actions=r.get("action_set")
        if (not isinstance(actions,dict) or set(actions)!=set(ACTIONS) or
            not all(_sha(v) for v in actions.values()) or len(set(actions.values()))!=len(ACTIONS) or
            canonical_digest({"context":r.get("context"),"actions":actions})!=r.get("action_set_receipt")):
            reasons.add("unverified_action_set")
        expected_source="human" if arm=="offline_rlhf" else "independent_validated_ai"
        if r.get("reward_source")!=expected_source or r.get("independent_gold") is not True:
            reasons.add("reward_source_or_independence")
        if not _count(r.get("confidence_bp")) or not 8000<=r["confidence_bp"]<=10000:
            reasons.add("missing_reward_confidence")
        b,t=r.get("behavior_bp"),r.get("target_bp")
        action=r.get("action")
        if not _distribution(b) or not _distribution(t) or action not in ACTIONS:
            reasons.add("invalid_or_missing_propensity");continue
        if b[action]==0 or any(t[k]>0 and b[k]==0 for k in ACTIONS):
            reasons.add("unsupported_action");continue
        if any(t[k]>4*b[k] for k in ACTIONS):
            reasons.add("importance_ratio_exceeds_cap")
        ratios.append(Fraction(t[action],b[action]))
    if any(len({r[k] for r in rows if isinstance(r,dict) and _sha(r.get(k))})!=1
           for k in ("policy","target_policy","parent")):
        reasons.add("mixed_parent_or_behavior_policy")
    ess=None
    if len(ratios)==len(rows) and sum(x*x for x in ratios)>0:
        ess=sum(ratios)**2/sum(x*x for x in ratios)
        if ess*2<len(rows):
            reasons.add("insufficient_effective_support")
    else:
        reasons.add("undefined_effective_support")
    return {"status":"abort" if reasons else "fixture_mechanics_only",
            "reasons":sorted(reasons),"ess":None if ess is None else str(ess),
            "rows":len(rows),"recording_groups":len(groups),"contributors":len(contributors),
            "actual_fit_authorized":False,"estimator_executed":False}


def _wilson(success,total):
    p=success/total; z=1.959963984540054; z2=z*z
    center=(p+z2/(2*total))/(1+z2/total)
    radius=z*sqrt(p*(1-p)/total+z2/(4*total*total))/(1+z2/total)
    return max(0,center-radius),min(1,center+radius)


def _preference_gate(receipt):
    if not isinstance(receipt,dict) or set(receipt)!={"evidence","independent_gold","groups","contributors","known","decided","agreement","harm","control_agreement"}:
        return {"pass":False,"reason":"missing_independent_preference_evidence"}
    if receipt["evidence"]!="synthetic" or receipt["independent_gold"] is not True or not all(_count(receipt[k])
        for k in ("groups","contributors","known","decided","agreement","harm")):
        return {"pass":False,"reason":"invalid_preference_evidence"}
    known,decided,agree,harm=(receipt[k] for k in ("known","decided","agreement","harm"))
    ctrl=receipt["control_agreement"]
    if (not known or not decided or not (agree<=decided<=known and harm<=known) or
        receipt["groups"]>known or receipt["contributors"]>known or
        not isinstance(ctrl,dict) or set(ctrl)!=set(CONTROLS) or
        any(not _count(x) or x>known for x in ctrl.values())):
        return {"pass":False,"reason":"incomparable_preference_counts"}
    lower=_wilson(agree,decided)[0];upper=_wilson(harm,known)[1]
    gates={"groups":receipt["groups"]>=20,"contributors":receipt["contributors"]>=10,
           "coverage":decided*100>=known*80,"agreement_lower":lower>=.8,
           "harm_upper":upper<=.05,"all_known_agreement":all(agree>=x for x in ctrl.values())}
    return {"pass":all(gates.values()),"gates":gates,"agreement_lower":lower,"harm_upper":upper,
            "raw":receipt}


def synthetic_stop(controls, candidate, *, reward_improvement, integrity, preference=None):
    """Invented counts only: even positive proxy cannot override safety."""
    reasons=set()
    if integrity != {"source_identity":True,"locks":True,"positive_monotone":True,
                     "coverage":True,"explicit_rests":True,"current_authority":True,
                     "no_reference_leakage":True,"independent_human_evaluation":True}:
        reasons.add("hard_integrity_or_evaluation_failure")
    if type(reward_improvement) is not int:
        reasons.add("missing_toy_reward_delta")
    p=_preference_gate(preference)
    if not p["pass"]:
        reasons.add("independent_preference_gate_failed")
    reports={}
    if not isinstance(controls,dict) or set(controls)!=set(CONTROLS):
        reasons.add("missing_comparable_control")
    else:
        for name,rows in controls.items():
            result=compare_synthetic({"stable":rows,"no_feedback":rows,"candidate":candidate})
            if result["decision"]!="blocked_synthetic_only":
                reasons.add("invalid_quality_evidence")
                continue
            comp=result["comparisons"]["stable"]
            reports[name]={"raw_totals":result["raw_totals"],"quality":comp["quality"],
                           "safety":comp["safety"],"fixture_gate_pass":comp["fixture_gate_pass"]}
            if not comp["fixture_gate_pass"]:
                reasons.add("quality_or_workload_gate_failed")
    if reasons and type(reward_improvement) is int and reward_improvement>0:
        reasons.add("simulated_reward_exploitation")
    return {"decision":"abort" if reasons else "fixture_mechanics_only",
            "reasons":sorted(reasons),"comparisons":reports,"preference":p,
            "actual_fit_authorized":False,"actual_release_authorized":False,
            "retain_original":True,"optimizer_calls":0}
