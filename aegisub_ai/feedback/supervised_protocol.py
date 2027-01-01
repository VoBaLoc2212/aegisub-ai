"""F6 synthetic-only supervisory protocol, no trainer or optimizer."""
import re

from .admission import AdmissionError, recheck_before_use
from .contract import canonical_digest
from ..lyrics.v43_scoring import validate_totals, paired_ratio_uncertainty, interval_union
from ..lyrics.v4_validation_decision import quality_decision

SCHEMA = "f6-supervised-protocol-v1"
TASK_MINIMA = {"timing_only": (12, 4, 4), "text_only": (12, 4, 4),
               "acoustic_timing": (24, 8, 8), "acoustic_text": (24, 8, 8)}
SPLITS = ("fit", "development", "evaluation")
SEEDS = (931, 1733, 2909)
BUDGET = {"updates": 120, "batch": 8, "historical_replay_examples": 480,
          "task_slot_examples": 480}
ARMS = ("stable", "no_feedback", "candidate")
SHA = re.compile(r"[0-9a-f]{64}\Z")


def _sha(v):
    return isinstance(v, str) and SHA.fullmatch(v) is not None


def _count(v):
    return type(v) is int and v >= 0


def protocol():
    """Preregistered thresholds, not evidence or a training authorization."""
    return {"schema": SCHEMA, "evidence": "synthetic_only",
            "tasks": {k: dict(zip(SPLITS, v)) for k,v in TASK_MINIMA.items()},
            "seeds": list(SEEDS), "budget_per_seed": dict(BUDGET),
            "arms": {"stable": "unchanged_serving_reference",
                     "no_feedback": "same_parent_historical_replay_and_matched_nonfeedback_slots",
                     "candidate": "same_parent_historical_replay_and_approved_task_slots"},
            "gates": "#60/#63/#73 plus absolute review, duration, changed-line harm, runtime",
            "fit_authorized": False, "frozen_test_authorized": False,
            "preference_optimization_authorized": False}


def aggregate_start_decision(aggregate):
    """Read the public CL09 aggregate without opening any private manifest."""
    aggregate = aggregate if isinstance(aggregate,dict) else {}
    report = aggregate.get("report")
    report = report if isinstance(report,dict) else {}
    tasks = report.get("tasks")
    tasks = tasks if isinstance(tasks,dict) else {}
    # Unknown/malformed upstream evidence is not a measured zero.
    verified_fixture = (aggregate.get("actual_real_examples")==0 and
                        aggregate.get("actual_training_allowed") is False and
                        report.get("training_allowed") is False and
                        report.get("reconciles") is True and
                        _sha(aggregate.get("manifest_receipt")))
    result = {}
    for task, minima in TASK_MINIMA.items():
        row = tasks.get(task, {})
        row = row if isinstance(row,dict) else {}
        count = row.get("eligible_recording_groups")
        reasons = ["no_actual_authority"]
        if not verified_fixture:
            reasons.append("upstream_fixture_receipt_unverified")
        if not _count(count):
            reasons.append("missing_group_evidence")
        elif count < sum(minima):
            reasons.append("insufficient_independent_groups")
        if row.get("evidence") != "synthetic_only":
            reasons.append("no_synthetic_eligible_evidence")
        result[task] = {"eligible_fixture_groups": count if _count(count) else None,
                        "required_groups": sum(minima), "reasons": reasons,
                        "decision": "blocked"}
    return {"protocol_receipt": canonical_digest(protocol()),
            "manifest_receipt": aggregate.get("manifest_receipt"),
            "tasks": result, "real_eligible_examples": 0 if verified_fixture else None,
            "decision": "blocked", "fit_authorized": False, "optimizer_calls": 0}


def validate_plan(plan, eligible):
    """Pure synthetic planning checks; eligible is freshly rebuilt F5 rows.

    Contributor bindings here are fixture-only authority inputs, not inferred
    from jobs or generated hashes. One family or contributor cannot cross
    partitions. All task-eligible targets must be accounted for exactly once.
    """
    reasons = set()
    if not isinstance(plan, dict):
        return ["missing_plan"], {}
    task = plan.get("task")
    if task not in TASK_MINIMA:
        return ["unsupported_supervised_task"], {}
    for key in ("parent", "preprocessing", "historical_mix", "frozen_exclusion",
                "contributor_authority", "split_receipt"):
        if not _sha(plan.get(key)):
            reasons.add("missing_" + key + "_receipt")
    if plan.get("seeds") != list(SEEDS):
        reasons.add("seed_mismatch")
    arms = plan.get("arms")
    if not isinstance(arms, dict) or set(arms) != set(ARMS):
        reasons.add("missing_control")
    else:
        for arm in ARMS:
            a = arms[arm]
            if not isinstance(a, dict) or a.get("parent") != plan.get("parent") or a.get("preprocessing") != plan.get("preprocessing") or a.get("historical_mix") != plan.get("historical_mix"):
                reasons.add("control_receipt_mismatch")
                continue
            budget = a.get("budget")
            expected = {k:0 for k in BUDGET} if arm=="stable" else BUDGET
            if budget != expected:
                reasons.add("unequal_budget")
            expected_slot = {"stable":"none", "no_feedback":"matched_nonfeedback",
                             "candidate":"approved_task"}[arm]
            if a.get("task_slot") != expected_slot:
                reasons.add("wrong_control_target")
    assignments = plan.get("assignments")
    contributors = plan.get("contributors")
    if not isinstance(assignments, dict) or not isinstance(contributors, dict):
        return sorted(reasons|{"missing_split_or_contributor_evidence"}), {}
    if not isinstance(eligible,list) or any(not isinstance(r,dict) or not _sha(r.get("target")) or not _sha(r.get("family")) for r in eligible):
        return sorted(reasons | {"invalid_eligible_target"}), {}
    if canonical_digest(contributors)!=plan.get("contributor_authority"):
        reasons.add("contributor_receipt_mismatch")
    if canonical_digest(assignments)!=plan.get("split_receipt"):
        reasons.add("split_receipt_mismatch")
    identities = {r["target"]:r for r in eligible}
    if len(identities)!=len(eligible) or set(assignments)!=set(identities) or set(contributors)!=set(identities):
        reasons.add("target_coverage_mismatch")
    families = {}
    people = {}
    counts = {s:set() for s in SPLITS}
    for target,row in identities.items():
        split=assignments.get(target)
        person=contributors.get(target)
        if split not in SPLITS or not _sha(person):
            reasons.add("invalid_split_or_contributor")
            continue
        family=row["family"]
        if family in families and families[family]!=split:
            reasons.add("recording_family_leakage")
        if person in people and people[person]!=split:
            reasons.add("contributor_leakage")
        families[family]=split
        people[person]=split
        counts[split].add(family)
    groups={s:len(v) for s,v in counts.items()}
    if any(groups[s]<n for s,n in zip(SPLITS,TASK_MINIMA[task])):
        reasons.add("insufficient_independent_groups")
    return sorted(reasons), groups


def preflight(previous, submissions, current_authority, plan):
    """Actual F5 synthetic rebuild before any exercise. Always no execution."""
    reasons = {"synthetic_only_no_measured_authorization"}
    groups={}
    try:
        check=recheck_before_use(previous,submissions,current_authority)
        if check["manifest_stale"]:
            reasons.add("stale_or_revoked_manifest")
        if not isinstance(plan,dict) or plan.get("manifest_receipt")!=check["current_manifest_receipt"]:
            reasons.add("manifest_pin_mismatch")
        task=plan.get("task") if isinstance(plan,dict) else None
        # A stale manifest's rows are NEVER used, even for plan diagnostics.
        eligible=[]
        if not check["manifest_stale"]:
            eligible=[{"target":r["tasks"][task]["target_receipt"],"family":r["family"]}
                      for r in previous["manifest"]["entries"] if task in r["eligible_tasks"]]
            task_reasons=check["current_report"]["tasks"].get(task,{}).get("reasons",{})
            if any(k in task_reasons for k in ("recording_or_clock_mismatch",
                "heldout_family_overlap","acoustic_evidence_missing")):
                reasons.add("incompatible_or_missing_source_evidence")
        errors,groups=validate_plan(plan,eligible)
        reasons.update(errors)
    except (AdmissionError, KeyError, TypeError, ValueError, AttributeError):
        reasons.add("admission_evidence_unavailable")
    return {"decision":"blocked","reasons":sorted(reasons),"groups":groups,
            "protocol_receipt":canonical_digest(protocol()),"fit_authorized":False,
            "optimizer_calls":0,"actual_score_performed":False}


def _index(rows):
    result={}
    for row in rows:
        if not _sha(row["song_id"]) or not _sha(row["group_id"]) or row["song_id"] in result:
            raise ValueError("invalid_or_duplicate_song")
        count=validate_totals(row["counts"],expected=None)
        if any(count.get(k) is None for k in ("review_units","output_units")):
            raise ValueError("missing_workload")
        if not all(_count(row.get(k)) for k in ("duration_cs","runtime_ms","changed_line_harm","invalid_lines")) or not row["duration_cs"] or not row["runtime_ms"]:
            raise ValueError("missing_safety_or_runtime")
        intervals=row["flagged_intervals"]
        if len(intervals)!=count["check"]:
            raise ValueError("flagged_count_mismatch")
        flagged=interval_union(intervals,row["duration_cs"])
        result[row["song_id"]]=(row,flagged)
    if not result:
        raise ValueError("empty_evaluation")
    return result


def compare_synthetic(arms):
    """Synthetic whole-song count arithmetic, no fresh predictions or score claim."""
    try:
        if set(arms)!=set(ARMS):
            raise ValueError("missing_control")
        index={k:_index(v) for k,v in arms.items()}
        if any(set(v)!=set(index["stable"]) for v in index.values()):
            raise ValueError("unpaired_recordings")
        totals={}
        for arm,m in index.items():
            c={}
            for k in next(iter(m.values()))[0]["counts"]:
                c[k]=sum(v[0]["counts"][k] for v in m.values())
            c.update(flagged_cs=sum(v[1] for v in m.values()),
                     runtime_ms=sum(v[0]["runtime_ms"] for v in m.values()),
                     changed_line_harm=sum(v[0]["changed_line_harm"] for v in m.values()),
                     invalid_lines=sum(v[0]["invalid_lines"] for v in m.values()))
            totals[arm]=c
        comparisons={}
        for control in ("stable","no_feedback"):
            base,new=totals[control],totals["candidate"]
            refs={k:base[k] for k in ("chars","units","reference_lines")}
            validate_totals(new,refs)
            per_group={}
            paired_old=[];paired_new=[]
            for song,(old,_) in index[control].items():
                revised,_=index["candidate"][song]
                if revised["group_id"]!=old["group_id"] or revised["duration_cs"]!=old["duration_cs"]:
                    raise ValueError("paired_recording_mismatch")
                o,n=old["counts"],revised["counts"]
                validate_totals(n,{k:o[k] for k in refs})
                key=old["group_id"]
                g=per_group.setdefault(key,{"before":{},"after":{}})
                for label,source in (("before",old),("after",revised)):
                    counts=source["counts"]
                    for name,value in counts.items():
                        g[label][name]=g[label].get(name,0)+value
                    for name in ("runtime_ms","changed_line_harm","invalid_lines"):
                        g[label][name]=g[label].get(name,0)+source[name]
                paired_old.append(dict(song_id=song,group_id=key,counts=o))
                paired_new.append(dict(song_id=song,group_id=key,counts=n))
            q=quality_decision(base,new,expected=refs)
            safety={k:new[k]<=base[k] for k in ("check","review_units","flagged_cs","changed_line_harm","invalid_lines")}
            safety["runtime"]=new["runtime_ms"]*100<=base["runtime_ms"]*110
            safety["family_joint"]=all(g["after"]["hit100"]>=g["before"]["hit100"] for g in per_group.values())
            safety["family_changed_line_harm"]=all(g["after"]["changed_line_harm"]<=g["before"]["changed_line_harm"] for g in per_group.values())
            uncertainty={}
            for name,num,den,lower,fixed in (
                ("joint100","hit100","units",False,True),
                ("cer","errors","chars",True,True),
                ("check","check","lines",True,False),
                ("unchecked","unchecked_misses","unchecked",True,False),
            ):
                def projection(rows):
                    return [dict(song_id=x["song_id"],group_id=x["group_id"],
                                 numerator=x["counts"][num],denominator=x["counts"][den]) for x in rows]
                uncertainty[name]=paired_ratio_uncertainty(projection(paired_old),projection(paired_new),
                                                            lower_is_better=lower,fixed_denominator=fixed)
            comparisons[control]={"quality":q,"safety":safety,"paired_groups":per_group,
                "uncertainty":uncertainty,
                "fixture_gate_pass":q["quality_eligible"] and all(safety.values())}
        return {"decision":"blocked_synthetic_only","raw_totals":totals,
                "comparisons":comparisons,"fit_authorized":False,"real_score_performed":False}
    except (KeyError,ValueError,TypeError,AttributeError,ZeroDivisionError) as exc:
        return {"decision":"blocked_invalid_evidence","reason":type(exc).__name__,
                "fit_authorized":False,"real_score_performed":False}
