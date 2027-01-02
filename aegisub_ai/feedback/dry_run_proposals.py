"""CL11 bounded local *proposal-only* controller for synthetic fixtures.

No scheduler, optimizer, queue integration, real data, model or provider.
The intentional #107 no-fit result is never changed.
"""
from contextlib import contextmanager
import json
from pathlib import Path
import re
import sqlite3
from copy import deepcopy

from .contract import canonical_bytes, canonical_digest
from .admission import recheck_before_use, AdmissionError
from .supervised_protocol import (TASK_MINIMA, SPLITS, BUDGET, SEEDS, ARMS,
                                  protocol, preflight, aggregate_start_decision)
from .ingestion import _plain

SCHEMA="cl11-dry-run-v1"
F6_RECEIPT="b7833b203dbc72d8ccff064f50a68e4ddd3b6f6eaf2cec3e12b46f3bcc77a956"
GIB=1024**3
COOLDOWN=86400
RESERVE=15*GIB
MAX_BYTES=2*GIB
MAX_GPU_SECONDS=3600
MAX_CPU_SECONDS=1800
MIN_VRAM=4*GIB
MAX_ROWS=1024
LEDGER_BYTES=8*1024**2
ROW_BYTES=512*1024
METADATA_BYTES=4096
SHA=re.compile(r"[0-9a-f]{64}\Z")
STATES=("waiting","proposed","blocked","canceled","reviewed")
ROLLBACK_REQUIREMENTS=(
    "immutable_signed_package_and_parent_compatibility",
    "isolated_staging_checksums_and_disk_preflight",
    "retain_verified_last_known_good",
    "no_activation_during_active_jobs",
    "exact_count_NONREGRESSION_and_meaningful_gain_against_both_controls",
    "absolute_CHECK_review_units_flagged_duration_and_changed_line_harm",
    "older_skill_regression_and_missing_denominator_block",
    "explicit_owner_review_before_atomic_switch",
    "health_failure_offline_rollback_pinned_jobs_and_edits_intact",
)
EVALUATION_REQUIREMENTS=(
    "paired_whole_song_per_seed_per_recording_family",
    "stable_and_equal_budget_no_feedback_controls",
    "CER_CHECK_joint100_severe_unchecked_unchecked_miss_exact_denominators",
    "absolute_CHECK_review_units_union_flagged_cs_changed_line_harm_invalid_lines_runtime",
    "KA09_lyric_identity_locked_units_and_legacy_safety",
    "paired_group_uncertainty_and_old_skill_replay",
    "no_frozen_test_no_eval_tuning_no_promotion",
)


class ProposalError(ValueError):
    """Only fixed field/reason messages."""


def _sha(v):
    return type(v) is str and SHA.fullmatch(v) is not None


def _integer(v,lo=0,hi=2**60):
    return type(v) is int and lo<=v<=hi


def _exact(v,keys):
    return type(v) is dict and set(v)==set(keys)


def policy():
    return {"schema":SCHEMA,"mode":"synthetic","f6_protocol_receipt":F6_RECEIPT,
            "tasks":{task:{"groups":dict(zip(SPLITS,minimum)),
                           "new_targets":8 if task.startswith("acoustic_") else 4,
                           "new_groups":8 if task.startswith("acoustic_") else 4}
                     for task,minimum in TASK_MINIMA.items()},
            "cooldown_seconds":COOLDOWN,"resource_caps":{
                "free_reserve_bytes":RESERVE,"max_requested_bytes":MAX_BYTES,
                "max_gpu_seconds":MAX_GPU_SECONDS,"max_cpu_seconds":MAX_CPU_SECONDS,
                "min_free_vram_bytes":MIN_VRAM},
            "ledger_caps":{"rows":MAX_ROWS,"bytes":LEDGER_BYTES,"row_bytes":ROW_BYTES},
            "seeds":list(SEEDS),"budget_per_seed":dict(BUDGET),
            "evaluation_requirements":list(EVALUATION_REQUIREMENTS),
            "rollback_requirements":list(ROLLBACK_REQUIREMENTS),
            "production_enabled":False,"actual_fit_allowed":False,
            "promotion_allowed":False,"frozen_test_allowed":False}


def policy_receipt():
    return canonical_digest(policy())


def inspect_public(aggregate):
    """Actual CL09 public aggregate is not a private qualifying snapshot."""
    f6=aggregate_start_decision(aggregate)
    return {"state":"blocked","policy_receipt":policy_receipt(),
            "f6":f6,"proposals":0,"work_scheduled":0,"optimizer_calls":0,
            "actual_fit_allowed":False,"promotion_allowed":False}


CONTEXT_KEYS=("schema","mode","current_parent","parent_package_receipt",
              "recipe_receipt","matched_control_receipt","replay_receipt",
              "older_skill_receipt","older_skill_exposure_receipt",
              "evaluation_receipt","holdout","rollback","resources")
HOLDOUT_KEYS=("validation_families","frozen_families","receipt")
ROLLBACK_KEYS=("known_good_parent","known_good_package","compatibility_receipt",
               "verification_receipt","health_recovery_receipt","staging_bytes",
               "rollback_bytes","explicit_confirmation_only","no_activation")
RESOURCE_KEYS=("free_bytes","work_bytes","gpu_seconds","cpu_seconds","free_vram_bytes")
PLAN_KEYS=("task","manifest_receipt","parent","preprocessing","historical_mix","frozen_exclusion",
           "contributor_authority","split_receipt","seeds","assignments","contributors","arms")
ARM_KEYS=("parent","preprocessing","historical_mix","budget","task_slot")


def _check_context(ctx,plan,eligible):
    reasons=set()
    if not _exact(ctx,CONTEXT_KEYS) or ctx["schema"]!=SCHEMA or ctx["mode"]!="synthetic":
        return {"synthetic_context_unavailable"},None
    if not _sha(ctx["current_parent"]) or ctx["current_parent"]!=plan.get("parent"):
        reasons.add("stale_parent")
    for key in ("parent_package_receipt","recipe_receipt","matched_control_receipt",
                "replay_receipt","older_skill_receipt","older_skill_exposure_receipt",
                "evaluation_receipt"):
        if not _sha(ctx[key]):
            reasons.add("missing_"+key)
    if ctx["replay_receipt"]!=plan.get("historical_mix"):
        reasons.add("replay_pin_mismatch")
    h=ctx["holdout"]
    if (not _exact(h,HOLDOUT_KEYS) or not _sha(h.get("receipt")) or
            any(type(h.get(k)) is not list or len(h[k])!=12 or
                not all(_sha(x) for x in h[k]) or len(set(h[k]))!=12
                for k in ("validation_families","frozen_families"))):
        reasons.add("holdout_exclusion_unavailable")
    else:
        members=set(h["validation_families"])|set(h["frozen_families"])
        canonical={"validation_families":sorted(h["validation_families"]),
                   "frozen_families":sorted(h["frozen_families"])}
        if (len(members)!=24 or h["receipt"]!=canonical_digest(canonical)
                or h["receipt"]!=plan.get("frozen_exclusion")):
            reasons.add("holdout_exclusion_mismatch")
        if any(x["family"] in members for x in eligible):
            reasons.add("holdout_family_leakage")
    r=ctx["rollback"]
    rollback_ok=(_exact(r,ROLLBACK_KEYS)
        and r["known_good_parent"]==plan.get("parent")
        and r["known_good_package"]==ctx["parent_package_receipt"]
        and all(_sha(r[k]) for k in ("known_good_parent","known_good_package",
              "compatibility_receipt","verification_receipt","health_recovery_receipt"))
        and _integer(r["staging_bytes"],1) and _integer(r["rollback_bytes"],1)
        and r["explicit_confirmation_only"] is True and r["no_activation"] is True)
    if not rollback_ok:
        reasons.add("rollback_requirements_unavailable")
    res=ctx["resources"]
    if not _exact(res,RESOURCE_KEYS) or not all(_integer(res[k]) for k in RESOURCE_KEYS):
        reasons.add("resource_receipt_unavailable")
    elif rollback_ok:
        need=res["work_bytes"]+r["staging_bytes"]+r["rollback_bytes"]
        if not res["work_bytes"] or need>MAX_BYTES or res["free_bytes"]<RESERVE+need:
            reasons.add("insufficient_storage")
        if (not 0<res["gpu_seconds"]<=MAX_GPU_SECONDS or not 0<res["cpu_seconds"]<=MAX_CPU_SECONDS
                or res["free_vram_bytes"]<MIN_VRAM):
            reasons.add("compute_cap_exceeded")
    # Resource availability may change but immutable evidence may not.
    pins={key:ctx[key] for key in CONTEXT_KEYS if key!="resources"}
    try:
        return reasons,canonical_digest(pins)
    except ValueError:
        return reasons|{"invalid_context_receipt"},None


def assess(previous,submissions,authority,plan,ctx):
    """Fresh F5 / F6 checks; never consume stale manifest rows."""
    reasons=set()
    eligible=[]
    f6={}
    task=plan.get("task") if type(plan) is dict else None
    manifest=previous.get("manifest_receipt") if type(previous) is dict else None
    if canonical_digest(protocol())!=F6_RECEIPT:
        reasons.add("f6_protocol_changed")
    if type(task) is not str or task not in TASK_MINIMA or not _sha(manifest):
        reasons.add("unsupported_task_or_manifest")
        task=None
    if (not _exact(plan,PLAN_KEYS) or not _exact(plan.get("arms"),ARMS) or
            any(not _exact(v,ARM_KEYS) for v in plan["arms"].values())):
        reasons.add("plan_schema_invalid")
    try:
        check=recheck_before_use(previous,submissions,authority)
        if check["manifest_stale"]:
            reasons.add("stale_or_revoked_manifest")
        else:
            eligible=[{"target":r["tasks"][task]["target_receipt"],"family":r["family"],
                       "label":r["tasks"][task]["label_receipt"]}
                      for r in previous["manifest"]["entries"] if task in r["eligible_tasks"]]
        # An attempted frozen/validation collision or unavailable family
        # cannot quietly fill the synthetic start condition.
        if check["current_report"]["reasons"].get("heldout_family_overlap",0):
            reasons.add("heldout_collision")
        f6=preflight(previous,submissions,authority,plan)
        if (f6.get("protocol_receipt")!=F6_RECEIPT or f6.get("fit_authorized") is not False
                or f6.get("optimizer_calls")!=0):
            reasons.add("f6_protocol_unavailable")
        # Retain the complete F6 report including its explicit no-fit reason.
        # Only a *mock proposal* ignores this particular reason.
        reasons.update(set(f6["reasons"])-{"synthetic_only_no_measured_authorization"})
    except (AdmissionError,KeyError,TypeError,ValueError,AttributeError):
        reasons.add("admission_evidence_unavailable")
    pins=None
    if type(plan) is dict:
        context_reasons,pins=_check_context(ctx,plan,eligible)
        reasons.update(context_reasons)
        try:
            plan_receipt=canonical_digest(plan)
        except ValueError:
            reasons.add("invalid_plan_receipt");plan_receipt=None
    else:
        plan_receipt=None
    state="waiting" if reasons and reasons<={"insufficient_independent_groups"} else ("blocked" if reasons else "proposed")
    return {"state":state,"reasons":sorted(reasons),"task":task,"manifest_receipt":manifest,
            "policy_receipt":policy_receipt(),"f6":f6,"eligible":sorted(eligible,key=lambda x:x["target"]),
            "plan_receipt":plan_receipt,"context_receipt":pins}


def _bind_wl18(report, wl18, submissions, authority, plan, now):
    """Optional *synthetic* WL18 pin; exact current membership or closed.

    No private bodies in the proposal pin and no real execution rights.
    Existing unbound legacy proposals retain their prior behavior.
    """
    report["wl18_receipt"] = None
    if wl18 is None:
        return report
    try:
        from .wl18_admission import recheck_before_use as recheck_wl18
        if not _exact(wl18, {"previous", "observations", "confirmations"}):
            raise ValueError("invalid binding")
        prior = wl18["previous"]
        check = recheck_wl18(prior, wl18["observations"], wl18["confirmations"],
                             submissions, authority, now)
        receipt = prior["receipt"]
        if (check["stale"] is not False or check["training_allowed"] is not False
                or check["current_receipt"] != receipt or receipt["training_allowed"] is not False
                or receipt["evidence"] != "synthetic_only"
                or prior["private_manifest"]["legacy_authority_digest"] != report["manifest_receipt"]
                or report["task"] not in receipt["permitted_tasks"]):
            raise ValueError("stale binding")
        rows = [r for r in prior["private_manifest"]["members"] if r["task"] == report["task"]]
        actual = {(r["target"], r["family"], r["label"], r["split"], r["contributor"]) for r in rows}
        expected = {(r["target"], r["family"], r["label"],
                     plan["assignments"][r["target"]], plan["contributors"][r["target"]])
                    for r in report["eligible"]}
        if not actual or actual != expected or len(rows) != len(expected):
            raise ValueError("membership mismatch")
        report["wl18_receipt"] = receipt["receipt_digest"]
        if not _sha(report["wl18_receipt"]):
            raise ValueError("malformed pin")
    except (AdmissionError, ImportError, KeyError, TypeError, ValueError, AttributeError, RecursionError):
        report["wl18_receipt"] = None
        report["state"] = "blocked"
        report["reasons"] = sorted(set(report["reasons"]) | {"wl18_stale_or_mismatched_membership"})
    return report


def _base(task,manifest):
    return canonical_digest({"task":task,"manifest_receipt":manifest,"policy_receipt":policy_receipt()})


def _public(state,reasons,**extra):
    return {"state":state,"reasons":sorted(set(reasons)),"policy_receipt":policy_receipt(),
            "work_scheduled":0,"optimizer_calls":0,"actual_fit_allowed":False,
            "promotion_allowed":False,**extra}


class MockExecutor:
    """Pure deterministic receipt only. No external work or candidate score."""
    def review(self,proposal,boundary):
        payload={"schema":"cl11-mock-review-v1","proposal_receipt":canonical_digest(proposal),
                 "manifest_receipt":proposal["manifest_receipt"],"parent":proposal["parent"],
                 "policy_receipt":proposal["policy_receipt"],"f6_protocol_receipt":F6_RECEIPT,
                 "boundary_receipt":canonical_digest(boundary),"boundary":deepcopy(boundary),
                 "fit_authorized":False,"optimizer_calls":0,"work_scheduled":0,
                 "score_performed":False,"candidate_package":None,"promotion_allowed":False}
        return {**payload,"receipt":canonical_digest(payload)}


class DryRunLedger:
    """Explicit synthetic-only SQLite state machine; no automatic calls."""
    def __init__(self,root,*,synthetic=False):
        if synthetic is not True:
            raise ProposalError("Explicit synthetic ledger required")
        self.root=Path(root).absolute()
        self.db=self.root/"cl11_proposals.sqlite3"
        self.root.mkdir(parents=True,exist_ok=True)
        with self._tx() as con:
            con.execute("""CREATE TABLE IF NOT EXISTS proposals (
                key TEXT PRIMARY KEY, task TEXT NOT NULL, manifest TEXT NOT NULL,
                policy TEXT NOT NULL, state TEXT NOT NULL, reason TEXT NOT NULL,
                created INTEGER NOT NULL, updated INTEGER NOT NULL,
                proposed INTEGER, parent TEXT, payload TEXT, mock_receipt TEXT,
                target_set TEXT, group_set TEXT)""")
            con.execute("CREATE TABLE IF NOT EXISTS clock(id INTEGER PRIMARY KEY CHECK(id=1),now INTEGER NOT NULL)")
            con.execute("INSERT OR IGNORE INTO clock VALUES(1,0)")
            con.execute("CREATE INDEX IF NOT EXISTS last_proposal ON proposals(task,policy,proposed)")

    @contextmanager
    def _tx(self):
        if not _plain(self.root,directory=True) or self.root.resolve()!=self.root:
            raise ProposalError("Synthetic ledger unavailable")
        for suffix in ("","-wal","-shm","-journal"):
            path=Path(str(self.db)+suffix)
            if (path.exists() or path.is_symlink()) and not _plain(path):
                raise ProposalError("Synthetic ledger unavailable")
        con=sqlite3.connect(self.db,timeout=10)
        con.row_factory=sqlite3.Row
        try:
            con.execute("PRAGMA secure_delete=ON")
            con.execute("BEGIN IMMEDIATE")
            yield con
            con.commit()
        finally:
            con.close()

    def _clock(self,con,now):
        if not _integer(now) or now<con.execute("SELECT now FROM clock WHERE id=1").fetchone()[0]:
            raise ProposalError("Synthetic clock regressed")
        con.execute("UPDATE clock SET now=? WHERE id=1",(now,))

    def _read(self,row):
        return _public(row["state"],json.loads(row["reason"]),key=row["key"],task=row["task"],
                       manifest_receipt=row["manifest"],proposal=json.loads(row["payload"]) if row["payload"] else None,
                       mock_receipt=json.loads(row["mock_receipt"]) if row["mock_receipt"] else None,
                       proposal_count=int(row["proposed"] is not None),mock_review_count=int(row["mock_receipt"] is not None))

    def _room(self,con,key,payload,target_set,group_set,mock_receipt=""):
        charge=sum(len(s.encode()) for s in (payload,target_set,group_set,mock_receipt))+METADATA_BYTES
        current,count=con.execute("""SELECT COALESCE(SUM(COALESCE(LENGTH(payload),0)+
            COALESCE(LENGTH(target_set),0)+COALESCE(LENGTH(group_set),0)+
            COALESCE(LENGTH(mock_receipt),0)+?),0),COUNT(*) FROM proposals WHERE key<>?""",(METADATA_BYTES,key)).fetchone()
        return charge<=ROW_BYTES and current+charge<=LEDGER_BYTES and count<MAX_ROWS

    def _cancel(self,con,row,now,reasons):
        con.execute("UPDATE proposals SET state='canceled',reason=?,updated=? WHERE key=?",
                    (json.dumps(sorted(set(reasons))),now,row["key"]))

    def consider(self,previous,submissions,authority,plan,ctx,now,*,wl18=None):
        report=_bind_wl18(assess(previous,submissions,authority,plan,ctx),wl18,submissions,authority,plan,now)
        task,manifest=report["task"],report["manifest_receipt"]
        if task not in TASK_MINIMA or not _sha(manifest):
            return _public("blocked",report["reasons"],proposal_count=0,mock_review_count=0)
        key=_base(task,manifest)
        parent=plan.get("parent")
        with self._tx() as con:
            self._clock(con,now)
            # Recheck under the ledger transaction rather than committing a
            # report computed before a competing synthetic worker.
            report=_bind_wl18(assess(previous,submissions,authority,plan,ctx),wl18,submissions,authority,plan,now)
            if report["task"]!=task or report["manifest_receipt"]!=manifest:
                return _public("blocked",["proposal_input_changed"],proposal_count=0,mock_review_count=0)
            # A new authoritative snapshot or parent invalidates prior
            # pending proposals, including if this new check is blocked.
            for old in con.execute("SELECT * FROM proposals WHERE task=? AND state IN ('proposed','reviewed')",(task,)).fetchall():
                if old["policy"]!=policy_receipt() or old["manifest"]!=manifest or old["parent"]!=(ctx.get("current_parent") if type(ctx) is dict else None):
                    self._cancel(con,old,now,["stale_snapshot_policy_or_parent"])
            old=con.execute("SELECT * FROM proposals WHERE key=?",(key,)).fetchone()
            if old and old["state"]=="canceled":
                return self._read(old)
            if old and old["state"] in ("proposed","reviewed"):
                p=json.loads(old["payload"])
                if (report["state"]!="proposed" or p.get("wl18_receipt")!=report["wl18_receipt"] or p["plan_receipt"]!=report["plan_receipt"]
                        or p["context_receipt"]!=report["context_receipt"]):
                    self._cancel(con,old,now,report["reasons"]+["proposal_pin_changed"])
                    return self._read(con.execute("SELECT * FROM proposals WHERE key=?",(key,)).fetchone())
                return self._read(old)
            reasons=list(report["reasons"]); state=report["state"]
            # Previous proposal is the baseline even if canceled; this
            # prevents repeated replays or unchanged targets inflating count.
            last=con.execute("""SELECT * FROM proposals WHERE task=? AND policy=? AND proposed IS NOT NULL
                ORDER BY proposed DESC,key DESC LIMIT 1""",(task,policy_receipt())).fetchone()
            targets={x["target"] for x in report["eligible"]}
            groups={x["family"] for x in report["eligible"]}
            old_targets=set();old_groups=set()
            for baseline in con.execute("SELECT target_set,group_set FROM proposals WHERE task=? AND policy=? AND proposed IS NOT NULL",(task,policy_receipt())).fetchall():
                old_targets.update(json.loads(baseline["target_set"]))
                old_groups.update(json.loads(baseline["group_set"]))
            new_targets=len(targets-old_targets);new_groups=len(groups-old_groups)
            threshold=policy()["tasks"][task]
            if state=="proposed":
                if new_targets<threshold["new_targets"] or new_groups<threshold["new_groups"]:
                    state="waiting";reasons.append("insufficient_new_approved_targets_or_groups")
                if last and now-last["proposed"]<COOLDOWN:
                    state="waiting";reasons.append("cooldown")
            payload=None
            target_text=group_text=""
            if state=="proposed":
                payload={"schema":"cl11-proposal-v1","task":task,"manifest_receipt":manifest,
                         "policy_receipt":policy_receipt(),"f6_protocol_receipt":F6_RECEIPT,
                         "plan_receipt":report["plan_receipt"],"context_receipt":report["context_receipt"],
                         "parent":parent,"independent_groups":report["f6"]["groups"],
                         "approved_targets":len(targets),"new_approved_targets":new_targets,
                         "new_independent_groups":new_groups,"f6_preflight":report["f6"],
                         "plan":deepcopy(plan),"evidence":deepcopy(ctx),
                         "resource_caps":policy()["resource_caps"],
                         "evaluation_requirements":list(EVALUATION_REQUIREMENTS),
                         "rollback_requirements":list(ROLLBACK_REQUIREMENTS),
                         "actual_fit_allowed":False,"promotion_allowed":False,"work_scheduled":0}
                if report["wl18_receipt"] is not None:
                    payload["wl18_receipt"]=report["wl18_receipt"]
                target_text=json.dumps(sorted(targets));group_text=json.dumps(sorted(groups))
            body=canonical_bytes(payload).decode() if payload else ""
            if not self._room(con,key,body,target_text,group_text):
                return _public("blocked",["proposal_ledger_capacity"],key=key,proposal_count=0,mock_review_count=0)
            if old:
                con.execute("""UPDATE proposals SET state=?,reason=?,updated=?,proposed=?,parent=?,
                    payload=?,target_set=?,group_set=? WHERE key=?""",
                    (state,json.dumps(sorted(set(reasons))),now,now if payload else None,parent,
                     body or None,target_text or None,group_text or None,key))
            else:
                con.execute("""INSERT INTO proposals(key,task,manifest,policy,state,reason,created,updated,
                    proposed,parent,payload,target_set,group_set) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (key,task,manifest,policy_receipt(),state,json.dumps(sorted(set(reasons))),now,now,
                     now if payload else None,parent,body or None,target_text or None,group_text or None))
            return self._read(con.execute("SELECT * FROM proposals WHERE key=?",(key,)).fetchone())

    def review(self,key,previous,submissions,authority,plan,ctx,now,*,executor,wl18=None):
        if type(executor) is not MockExecutor:
            raise ProposalError("Only synthetic mock executor allowed")
        with self._tx() as con:
            self._clock(con,now)
            report=_bind_wl18(assess(previous,submissions,authority,plan,ctx),wl18,submissions,authority,plan,now)
            row=con.execute("SELECT * FROM proposals WHERE key=?",(key,)).fetchone()
            if not row:
                return _public("blocked",["proposal_unavailable"],proposal_count=0,mock_review_count=0)
            if row["state"] not in ("proposed","reviewed"):
                return self._read(row)
            p=json.loads(row["payload"])
            if (report["state"]!="proposed" or p.get("wl18_receipt")!=report["wl18_receipt"] or p["task"]!=report["task"]
                    or p["manifest_receipt"]!=report["manifest_receipt"]
                    or p["plan_receipt"]!=report["plan_receipt"]
                    or p["context_receipt"]!=report["context_receipt"]
                    or row["policy"]!=policy_receipt()):
                self._cancel(con,row,now,report["reasons"]+["pre_review_receipt_changed"])
            elif row["state"]=="proposed":
                # Pure receipt only; no actual "execution" side effects.
                boundary={"manifest_receipt":report["manifest_receipt"],"plan_receipt":report["plan_receipt"],
                          "context_receipt":report["context_receipt"],"f6":report["f6"],
                          "resources":deepcopy(ctx["resources"])}
                if p.get("wl18_receipt") is not None:
                    boundary["wl18_receipt"]=p["wl18_receipt"]
                mock=executor.review(p,boundary)
                # A simulated withdrawal can arrive even while review is
                # producing its receipt. Never commit a stale outcome.
                after=_bind_wl18(assess(previous,submissions,authority,plan,ctx),wl18,submissions,authority,plan,now)
                if (after["state"]!="proposed" or after["wl18_receipt"]!=report["wl18_receipt"] or after["manifest_receipt"]!=report["manifest_receipt"]
                        or after["plan_receipt"]!=report["plan_receipt"]
                        or after["context_receipt"]!=report["context_receipt"]
                        or ctx["resources"]!=boundary["resources"]):
                    self._cancel(con,row,now,after["reasons"]+["pre_commit_receipt_changed"])
                else:
                    mock_text=canonical_bytes(mock).decode()
                    if not self._room(con,key,row["payload"],row["target_set"],row["group_set"],mock_text):
                        self._cancel(con,row,now,["proposal_ledger_capacity"])
                    else:
                        con.execute("UPDATE proposals SET state='reviewed',mock_receipt=?,reason='[]',updated=? WHERE key=?",
                                    (mock_text,now,key))
            return self._read(con.execute("SELECT * FROM proposals WHERE key=?",(key,)).fetchone())

    def history(self):
        with self._tx() as con:
            return [self._read(row) for row in con.execute("SELECT * FROM proposals ORDER BY created,key").fetchall()]
