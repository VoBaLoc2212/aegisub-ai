"""WL19 prospective synthetic gate only; no trainer, executor, or data readers."""
from .contract import canonical_digest
from .supervised_protocol import TASK_MINIMA, SPLITS, SEEDS, BUDGET, _sha

SCHEMA = "wl19-synthetic-gate-v1"
POLICY = "wl18-admission-v1"
RECEIPT_FIELDS = {"schema", "evidence", "policy", "membership_digest",
                  "family_split_digest", "revocation_digest", "expires_at",
                  "permitted_tasks", "training_allowed", "receipt_digest"}
MEMBER_FIELDS = {"task", "target", "label", "family", "contributor", "recording",
                 "split", "confirmation_digest", "candidate_digest",
                 "legacy_evidence_digest", "expires_at"}
MANIFEST_FIELDS = {"schema", "evidence", "members", "exclusions", "legacy_authority_digest"}
MAX_MEMBERS = 1000

def _exact(obj, keys):
    return type(obj) is dict and set(obj) == keys

def _integer(x):
    return type(x) is int and x >= 0

def _checked_snapshot(snapshot, now):
    """Validate independently supplied *fixture* envelope, never operational rights."""
    if not _exact(snapshot, {"private_manifest", "receipt", "aggregate"}):
        return None, "not_wl18_snapshot"
    manifest, receipt = snapshot["private_manifest"], snapshot["receipt"]
    if not _exact(manifest, MANIFEST_FIELDS) or not _exact(receipt, RECEIPT_FIELDS):
        return None, "malformed_wl18_snapshot"
    if (manifest["schema"] != "wl18-private-membership-v1" or
        receipt["schema"] != "wl18-eligibility-v1" or receipt["policy"] != POLICY or
        manifest["evidence"] != "synthetic_only" or receipt["evidence"] != "synthetic_only" or
        receipt["training_allowed"] is not False):
        return None, "non_fixture_or_policy_mismatch"
    if (not all(_sha(receipt[k]) for k in ("membership_digest", "family_split_digest",
           "revocation_digest", "receipt_digest")) or not _sha(manifest["legacy_authority_digest"])):
        return None, "malformed_digest"
    rows = manifest["members"]
    if type(rows) is not list or not rows or len(rows)>MAX_MEMBERS:
        return None, "empty_or_unbounded_membership"
    if type(manifest["exclusions"]) is not list or len(manifest["exclusions"])>MAX_MEMBERS:
        return None, "malformed_exclusion_ledger"
    for member in rows:
        if (not _exact(member, MEMBER_FIELDS) or member["task"] not in TASK_MINIMA or
            member["split"] not in SPLITS or not _integer(member["expires_at"]) or
            not all(_sha(member[k]) for k in MEMBER_FIELDS-{"task","split","expires_at"})):
            return None, "malformed_member"
    if (not _integer(receipt["expires_at"]) or receipt["expires_at"] <= now or
        receipt["expires_at"] != min(m["expires_at"] for m in rows)):
        return None, "expired_membership"
    if (receipt["permitted_tasks"] != sorted({m["task"] for m in rows}) or
        receipt["family_split_digest"] != canonical_digest([list(p) for p in sorted({(m["family"],m["split"]) for m in rows})]) or
        receipt["membership_digest"] != canonical_digest(manifest) or
        receipt["receipt_digest"] != canonical_digest({k:v for k,v in receipt.items() if k!="receipt_digest"})):
        return None, "membership_digest_mismatch"
    return rows, None

def _dependency(dep, schema, **pins):
    return (_exact(dep, {"schema", "evidence", "passed", "receipt", *pins}) and
            dep["schema"] == schema and dep["evidence"] == "synthetic_only" and
            dep["passed"] is True and _sha(dep["receipt"]) and
            all(dep[k] == v for k,v in pins.items()))

def _plan_ok(plan, parent):
    """Both adaptive arms are identical except eligible feedback task slots."""
    shared = {"parent", "preprocessing", "optimizer", "replay_mix", "evaluation",
              "seeds", "arms"}
    if not _exact(plan, shared) or not _sha(parent) or plan["parent"] != parent:
        return False
    if not all(_sha(plan[k]) for k in ("preprocessing","optimizer","replay_mix","evaluation")):
        return False
    if plan["seeds"] != list(SEEDS) or not _exact(plan["arms"], {"stable","no_feedback","candidate"}):
        return False
    for name, arm in plan["arms"].items():
        if not _exact(arm, {"parent","preprocessing","optimizer","replay_mix","evaluation","budget","task_slot"}):
            return False
        if any(arm[k] != plan[k] for k in ("parent","preprocessing","optimizer","replay_mix","evaluation")):
            return False
        if arm["budget"] != ({k:0 for k in BUDGET} if name=="stable" else BUDGET):
            return False
        if arm["task_slot"] != {"stable":"none","no_feedback":"eligible_historical_control","candidate":"verified_feedback"}[name]:
            return False
    return True

def fixture_gate(snapshot, *, task, now, current_recheck, dependencies, plan,
                 active_parent, authorization, resource_ok):
    """Always blocks *real* fitting. Positive fixture only permits a mock checkpoint.

    current_recheck resembles WL18's fresh recheck_before_use return contract.
    Dependency/authorization shapes are prospective fixture contracts pending
    actual #196/#212 integration; caller assertions are not operational proof.
    Re-run at launch and every safe checkpoint, never cache a prior result.
    """
    reasons = []
    groups = {s:0 for s in SPLITS}
    target_count = 0
    try:
        if not _integer(now):
            raise ValueError("clock")
        if task not in TASK_MINIMA:
            return _result(["unknown_task"],groups,target_count)
        rows, invalid = _checked_snapshot(snapshot, now)
        if invalid:
            return _result([invalid],groups,target_count)
        rec = snapshot["receipt"]
        if (not _exact(current_recheck, {"stale","current_receipt","training_allowed"}) or
            current_recheck["stale"] is not False or current_recheck["current_receipt"] != rec or
            current_recheck["training_allowed"] is not False):
            return _result(["stale_or_revoked_snapshot"],groups,target_count)
        if task not in rec["permitted_tasks"]:
            reasons.append("task_not_permitted")
        selected = [m for m in rows if m["task"]==task]
        target_count = len({m["target"] for m in selected})
        if target_count != len(selected):
            reasons.append("duplicate_target")
        families = {s:set() for s in SPLITS}
        people = {s:set() for s in SPLITS}
        for m in selected:
            families[m["split"]].add(m["family"])
            people[m["split"]].add(m["contributor"])
        groups = {s:len(v) for s,v in families.items()}
        if any(families[a]&families[b] or people[a]&people[b] for i,a in enumerate(SPLITS) for b in SPLITS[i+1:]):
            reasons.append("family_or_contributor_overlap")
        if any(groups[s]<minimum for s,minimum in zip(SPLITS,TASK_MINIMA[task])):
            reasons.append("insufficient_independent_groups")
        if not _exact(dependencies, {"wl16","wl20","downstream"}):
            dependencies = {}
        if not _dependency(dependencies.get("wl16"),"wl16-valid-control-v1",parent=active_parent,task=task):
            reasons.append("missing_or_mismatched_wl16_control")
        if not _dependency(dependencies.get("wl20"),"wl20-regression-lock-v1",parent=active_parent,task=task):
            reasons.append("missing_or_mismatched_wl20_lock")
        if not _dependency(dependencies.get("downstream"),"wl24-downstream-v1",membership_receipt=rec["receipt_digest"]):
            reasons.append("missing_or_mismatched_wl24_downstream")
        if (not _exact(authorization, {"evidence","separate_fit_choice","task","membership_receipt","parent","expires_at"}) or
            authorization["evidence"]!="synthetic_only" or authorization["separate_fit_choice"] is not True or
            authorization["task"]!=task or authorization["membership_receipt"]!=rec["receipt_digest"] or
            authorization["parent"]!=active_parent or not _integer(authorization["expires_at"]) or
            authorization["expires_at"]<=now):
            reasons.append("missing_or_stale_separate_fit_scope")
        if not _plan_ok(plan,active_parent):
            reasons.append("control_or_budget_mismatch")
        if resource_ok is not True:
            reasons.append("resource_gate")
    except (KeyError, ValueError, TypeError, RecursionError, OverflowError):
        return _result(["malformed_fixture"],groups,0)
    return _result(reasons,groups,target_count)

def _result(reasons, groups, target_count):
    # No branch calls a trainer, writes weights or creates an executable proposal.
    return {"schema":SCHEMA,"evidence":"synthetic_only","decision":"blocked",
            "reasons": sorted(set(reasons)|{"no_actual_fit_authorization"}),
            "fixture_mock_eligible":not reasons,"fixture_unique_targets":target_count,
            "fixture_groups":groups,"actual_examples_consumed":0,
            "actual_runs":0,"actual_optimizer_steps":0,"scores":None,
            "training_allowed":False,"quarantine_candidate":bool(reasons)}

def mock_checkpoint(gate):
    """Invented single checkpoint counter, not an optimizer or execution queue."""
    return {"mock_checkpoints":int(type(gate) is dict and
                gate.get("schema")==SCHEMA and gate.get("fixture_mock_eligible") is True and
                gate.get("training_allowed") is False and gate.get("evidence")=="synthetic_only"),
            "actual_optimizer_steps":0,"actual_runs":0,"scores":None}
