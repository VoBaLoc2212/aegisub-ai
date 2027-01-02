"""Local, candidate-only Training V4 run coordinator and immutable registry."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

from ..checkpoints import sha256
from ..workspace_guard import PROJECT, inside

ROOT = PROJECT / "outputs" / "training-v4"
TARGETS = {"cer": .15, "check_rate": .25, "severe_unchecked": 18, "joint100": .80}


def run_path(value):
    path = inside(PROJECT, value)
    if path.parent != ROOT.resolve() or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", path.name) or path.name == "registry":
        raise ValueError("Use an exclusive named run directly under outputs/training-v4")
    return path


def registry_path(run):
    return ROOT / "registry" / (run.name + ".json")


def now():
    return datetime.now(timezone.utc).isoformat()


def read(path, default=None):
    return json.loads(path.read_text(encoding="utf8")) if path.is_file() else default


def atomic_json(path, value, *, exclusive=False):
    """Exclusive first publication, atomic updates only to this run's registry."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".part", delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8")
        if exclusive:
            os.link(tmp, path)
        else:
            tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def advance(path, state, stage, **extra):
    state.update(extra, stage=stage, updated_utc=now())
    state.setdefault("events", []).append({"stage": stage, "utc": state["updated_utc"]})
    atomic_json(path, state)


def call(module, args):
    # The enclosing workspace.bat process supplies local cache/temp paths,
    # offline model settings and the staged CUDA runtime. No shell expansion.
    print("V4 stage:", module, *map(str,args), flush=True)
    subprocess.run([sys.executable, "-m", module, *map(str,args)], cwd=PROJECT, check=True)


def artifacts(run):
    # Read reports, not lyrics or media. Hash the exact candidate artifacts.
    paths = ("model.pt", "latest.pt", "stage_a.pt", "stage_b.pt", "stage_c.pt", "selected.json", "manifest.json",
             "history.json", "validation.json", "locked.json", "test.json",
             "validation-summary.json", "test-summary.json")
    return {n: {"sha256":sha256(run/n), "bytes":(run/n).stat().st_size}
            for n in paths if (run/n).is_file()}


def lock_eligible(lock):
    if not isinstance(lock, dict):
        return False
    for k in ("eligible", "validation_gate", "passes_validation"):
        if k in lock:
            return lock[k] is True
    chosen=lock.get("selection")
    if isinstance(chosen,dict):
        return chosen.get("eligible") is True
    return False


def inspect(run):
    info = {"run":run.name, "output":str(run.relative_to(PROJECT)),
            "exists":run.is_dir(), "registry":read(registry_path(run)),
            "artifacts":artifacts(run) if run.is_dir() else {},
            "targets":TARGETS, "production_changed":False}
    for filename in ("validation.json","locked.json","test.json",
                     "validation-summary.json","test-summary.json"):
        if (run/filename).is_file():
            # Summaries use aggregate metrics and configurations only; never
            # make per-song predictions or private texts registry content.
            doc=read(run/filename)
            keys=("split","base","baseline","totals","total","selected","selection","config",
                  "eligible","validation_gate","passes_validation","passes_test",
                  "gate","gate_failures","decision","target_met","qualified","diagnostic",
                  "target_results","promotable","candidate","metrics","relative_gate","release_eligible",
                  "aspirations","gates","benchmark","diagnostic_only","validation_eligible")
            info[filename]={k:doc[k] for k in keys if k in doc} if isinstance(doc,dict) else {}
    return info


def run_pipeline(run, args):
    if run.exists() or registry_path(run).exists():
        raise FileExistsError("Choose a new run name, or use evaluate for an existing trained candidate")
    state={"version":1,"run":run.name,"created_utc":now(),"stage":"queued","events":[],
           "device":args.device,"resume":{"path":str(args.resume),"sha256":sha256(args.resume)} if args.resume else None,
           "epochs":{"a":args.epochs_a,"b":args.epochs_b,"c":args.epochs_c},
           "production_changed":False}
    path=registry_path(run)
    atomic_json(path,state,exclusive=True)
    try:
        advance(path,state,"data_audit")
        audit=ROOT/"audits"/(run.name+".json")
        call("aegisub_ai.lyrics.v4_data",["audit","--parent",PROJECT/"outputs/singing-v3/ctc.pt","--output",audit])
        if not audit.is_file():raise ValueError("Data audit did not publish report")
        advance(path,state,"foreground_cache",data_audit_sha256=sha256(audit))
        # Existing foreground CLI stages only these partitions; never run
        # its test command during training. It reuses already validated files.
        call("aegisub_ai.lyrics.foreground",["train"])
        call("aegisub_ai.lyrics.foreground",["validation"])
        advance(path,state,"training")
        cmd=["--output",run,"--device",args.device,"--epochs-a",args.epochs_a,
             "--epochs-b",args.epochs_b,"--epochs-c",args.epochs_c]
        if args.resume:cmd.extend(["--resume",args.resume])
        call("aegisub_ai.lyrics.v4_train",cmd)
        if not (run/"model.pt").is_file():raise ValueError("Trainer did not publish model.pt")
        advance(path,state,"trained",candidate_sha256=sha256(run/"model.pt"))
        evaluate(run,args,state)
    except BaseException as exc:
        advance(path,state,"failed",error=type(exc).__name__)
        raise


def _reject_json_constant(value):
    raise ValueError("Non-finite evaluation evidence")


def _finite_json_float(value):
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError("Non-finite evaluation evidence")
    return parsed


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate evaluation evidence key")
        result[key] = value
    return result


def evidence_document(path):
    """Parse and hash the same bytes; never coerce malformed evidence."""
    raw = path.read_bytes()
    doc = json.loads(raw, object_pairs_hook=_unique_json_object,
                     parse_constant=_reject_json_constant, parse_float=_finite_json_float)
    if not isinstance(doc, dict):
        raise ValueError("Invalid evaluation evidence object")
    return doc, {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}


def current_source_hashes(run):
    # Reuse the exact evaluator identity contract without loading checkpoints,
    # datasets, feature caches or running validation/test.
    from .v4_eval import source_hashes
    return source_hashes(run)


def verify_recorded_artifact(state, name, identity):
    recorded = state.get("artifacts", {})
    if not isinstance(recorded, dict):
        raise ValueError("Malformed evaluation artifact registry")
    if name in recorded and recorded[name] != identity:
        raise ValueError("Recorded evaluation artifact changed")


def verified_validation(run, state, candidate):
    lock, identity = evidence_document(run/"locked.json")
    if "dataset_context" in lock:
        raise ValueError("Explicit dataset candidates require direct v4_eval commands; pipeline auto-test disabled")
    if (type(lock.get("schema")) is not int or lock["schema"] != 1
            or lock.get("selected_on") != "validation"
            or type(lock.get("eligible")) is not bool
            or type(lock.get("diagnostic")) is not bool
            or (lock["eligible"] and lock["diagnostic"])
            or not isinstance(lock.get("selection"), dict)
            or not isinstance(lock.get("model"), dict)):
        raise ValueError("Malformed validation lock")
    validation, validation_identity = evidence_document(run/"validation.json")
    if ("dataset_context" in validation or validation.get("split") != "validation"
            or lock.get("validation") != validation_identity["sha256"]
            or lock.get("selection") != validation.get("selection")
            or lock.get("model") != validation.get("calibrator")
            or lock["eligible"] is not validation.get("eligible")
            or lock["diagnostic"] is not validation.get("diagnostic")
            or lock["eligible"] is not lock["selection"].get("eligible")):
        raise ValueError("Validation lock and report differ")
    hashes = current_source_hashes(run)
    if (hashes.get("model") != candidate or lock.get("hashes") != hashes
            or validation.get("hashes") != hashes
            or validation.get("manifest") != hashes.get("manifest")):
        raise ValueError("Validation candidate or source identities changed")
    if ("validation_lock_sha256" in state
            and state["validation_lock_sha256"] != identity["sha256"]):
        raise ValueError("Recorded validation lock changed")
    verify_recorded_artifact(state, "locked.json", identity)
    verify_recorded_artifact(state, "validation.json", validation_identity)
    return lock, identity


def verify_test_report(summary, lock, lock_identity):
    if (summary.get("split") != "test"
            or summary.get("lock") != lock_identity["sha256"]
            or summary.get("validation_eligible") is not lock["eligible"]
            or summary.get("diagnostic_only") is not (not lock["eligible"])
            or type(summary.get("release_eligible")) is not bool
            or type(summary.get("relative_gate")) is not bool):
        raise ValueError("Test report is missing verified linkage or flags")
    # Recalculate the claimed gates from the cached aggregate counts only.
    # No source test rows, labels, predictions or acoustic features are opened.
    from .v4_eval import eligibility, aspirations, metrics
    totals = summary.get("totals")
    if not isinstance(totals, dict) or set(totals) != {"baseline", "v4"}:
        raise ValueError("Test report is missing aggregate evidence")
    required = {"errors", "chars", "check", "lines", "hit100", "units",
                "unchecked_misses", "unchecked", "severe_unchecked"}
    for counts in totals.values():
        if (not isinstance(counts, dict) or not required <= counts.keys()
                or any(type(counts[key]) is not int or counts[key] < 0 for key in required)
                or any(counts[key] == 0 for key in ("chars", "lines", "units"))
                or counts["check"] > counts["lines"]
                or counts["hit100"] > counts["units"]
                or counts["severe_unchecked"] > counts["lines"] - counts["check"]
                or counts["unchecked_misses"] > counts["unchecked"]):
            raise ValueError("Invalid aggregate test counts")
    gates, relative = eligibility(totals["baseline"], totals["v4"])
    goals = aspirations(totals["v4"])
    expected_metrics = {key: metrics(value) for key, value in totals.items()}
    for key, expected in (("gates", gates), ("aspirations", goals)):
        actual = summary.get(key)
        if (not isinstance(actual, dict) or set(actual) != set(expected)
                or any(actual[name] is not value for name, value in expected.items())):
            raise ValueError("Inconsistent test report gates")
    if (summary["relative_gate"] is not relative
            or summary.get("metrics") != expected_metrics
            or summary["release_eligible"] is not bool(lock["eligible"] and relative and all(goals.values()))):
        raise ValueError("Inconsistent test report release decision")


def cached_test(run, state, lock, lock_identity):
    reports = {}
    for name in ("test.json", "test-summary.json"):
        path = run/name
        if path.exists():
            doc, identity = evidence_document(path)
            verify_recorded_artifact(state, name, identity)
            verify_test_report(doc, lock, lock_identity)
            reports[name] = doc
        elif name in state.get("artifacts", {}):
            raise ValueError("Recorded test report is missing")
    if not reports:
        raise ValueError("Verified test evidence is missing; automatic test retry disabled")
    if len(reports) == 2 and reports["test.json"] != reports["test-summary.json"]:
        raise ValueError("Conflicting cached test reports")
    return next(iter(reports.values()))


def evaluate(run,args,state=None):
    path=registry_path(run)
    if state is None:
        state=read(path)
    if state is None:
        # A mistyped/nonexistent run must not reserve its name. Existing
        # registries still have their positive flag revoked below.
        if not (run/"model.pt").is_file():
            raise ValueError("No completed V4 candidate to evaluate")
        state={"version":1,"run":run.name,"created_utc":now(),"stage":"adopted",
               "events":[],"production_changed":False,"release_eligible":False}
        atomic_json(path,state,exclusive=True)
    # Revoke the previous positive registry flag before any verification or
    # subprocess can fail. Preserve previously recorded artifact identities.
    previously_eligible = state.get("release_eligible") is True
    state["release_eligible"]=False
    atomic_json(path,state)
    try:
        if not (run/"model.pt").is_file():
            raise ValueError("No completed V4 candidate to evaluate")
        candidate=sha256(run/"model.pt")
        if state.get("candidate_sha256",candidate)!=candidate:
            raise ValueError("Candidate changed after training")
        state["candidate_sha256"]=candidate
        previously_tested = (
            previously_eligible or "validation_lock_sha256" in state
            or state.get("stage") in {"test","evaluated"}
            or any(isinstance(event,dict) and event.get("stage") in {"test","evaluated"}
                   for event in state.get("events", []))
            or any(name in state.get("artifacts", {}) for name in
                   ("locked.json","test.json","test-summary.json"))
            or any((run/name).exists() for name in
                   ("test.json","test-summary.json","test-exports","comparison.csv"))
        )
        fresh_validation=not (run/"locked.json").exists()
        if fresh_validation:
            if previously_tested or (run/"validation.json").exists():
                raise ValueError("Prior validation/test evidence is missing; automatic recovery disabled")
            advance(path,state,"validation")
            cmd=["validation","--run",run]
            if args.diagnostic_failed_validation:
                cmd.append("--diagnostic-failed-validation")
            call("aegisub_ai.lyrics.v4_eval",cmd)
        lock, lock_identity = verified_validation(run,state,candidate)
        if not lock["eligible"] and not (args.diagnostic_failed_validation and lock["diagnostic"]):
            advance(path,state,"validation_rejected",candidate_sha256=candidate,
                    validation_lock_sha256=lock_identity["sha256"],release_eligible=False)
            return
        if fresh_validation and not previously_tested:
            # Only a new validation in this invocation can lead to a first
            # test. Never infer that an absent report from an existing lock
            # means the frozen test has not already been attempted.
            if any((run/name).exists() for name in ("test.json","test-summary.json","test-exports","comparison.csv")):
                raise ValueError("Unexpected test artifacts after fresh validation")
            advance(path,state,"test",validation_lock_sha256=lock_identity["sha256"])
            cmd=["test","--run",run]
            if args.diagnostic_failed_validation:cmd.append("--diagnostic-failed-validation")
            call("aegisub_ai.lyrics.v4_eval",cmd)
        # Recheck sources and exact bytes after a possible first evaluation.
        current_lock,current_identity=verified_validation(run,state,candidate)
        if current_identity!=lock_identity or current_lock!=lock:
            raise ValueError("Validation lock changed during evaluation")
        summary=cached_test(run,state,lock,lock_identity)
        recorded=artifacts(run)
        if (recorded.get("model.pt", {}).get("sha256") != candidate
                or recorded.get("locked.json") != lock_identity
                or recorded.get("validation.json", {}).get("sha256") != lock["validation"]):
            raise ValueError("Candidate or validation lock changed during evaluation")
        # Do not publish a positive decision if the test report changed
        # between parsing and artifact recording.
        for name in ("model.pt", "locked.json", "validation.json", "test.json", "test-summary.json"):
            verify_recorded_artifact(state, name, recorded.get(name))
        verification_state={**state,"artifacts":recorded}
        if cached_test(run,verification_state,lock,lock_identity)!=summary:
            raise ValueError("Test report changed during evaluation")
        state.pop("error", None)
        advance(path,state,"evaluated",candidate_sha256=candidate,
                validation_lock_sha256=lock_identity["sha256"],artifacts=recorded,
                release_eligible=summary["release_eligible"],
                diagnostic_only=summary["diagnostic_only"])
    except BaseException as exc:
        advance(path,state,"failed",error=type(exc).__name__,release_eligible=False)
        raise


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    train=sub.add_parser("run",help="New exclusive train + validation + eligible test")
    train.add_argument("--run",type=Path,required=True)
    train.add_argument("--device",choices=("cuda",),default="cuda",help="V3 baseline replay and foreground staging require local CUDA")
    for s,n in (("a",4),("b",3),("c",3)):
        train.add_argument("--epochs-"+s,type=int,default=n)
    train.add_argument("--resume",type=Path,help="A verified previous V4 checkpoint; train a new run with reset optimizer")
    ev=sub.add_parser("evaluate",help="Evaluate or resume missing evaluation stages of a completed candidate")
    ev.add_argument("--run",type=Path,required=True)
    for a in (train,ev):
        a.add_argument("--diagnostic-failed-validation",action="store_true",
                      help="Only evaluate a separately labeled validation-frozen failed-gate diagnostic")
    for name in ("status","report"):
        a=sub.add_parser(name)
        a.add_argument("--run",type=Path,required=True)
    args=p.parse_args(argv)
    run=run_path(args.run)
    if args.action=="run":
        if min(args.epochs_a,args.epochs_b,args.epochs_c)<1:raise ValueError("Positive stage epochs required")
        if args.resume:
            args.resume=inside(PROJECT,args.resume)
            if not args.resume.is_relative_to(ROOT.resolve()) or not args.resume.is_file():
                raise ValueError("Resume only from an existing private V4 checkpoint")
        run_pipeline(run,args)
    elif args.action=="evaluate":
        evaluate(run,args)
    elif args.action=="report":
        if not run.is_dir():raise ValueError("Unknown run")
        report=inspect(run)
        atomic_json(run/"pipeline-report.json",report,exclusive=True)
    print(json.dumps(inspect(run),ensure_ascii=False,indent=2),flush=True)


if __name__=="__main__":
    main()
