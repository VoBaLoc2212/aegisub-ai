"""Local, candidate-only Training V4 run coordinator and immutable registry."""
from __future__ import annotations

import argparse
import json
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


def evaluate(run,args,state=None):
    path=registry_path(run)
    if not (run/"model.pt").is_file():
        raise ValueError("No completed V4 candidate to evaluate")
    candidate=sha256(run/"model.pt")
    state=state or read(path)
    if state is None:
        state={"version":1,"run":run.name,"created_utc":now(),"stage":"adopted",
               "events":[],"candidate_sha256":candidate,"production_changed":False}
        atomic_json(path,state,exclusive=True)
    if state.get("candidate_sha256",candidate)!=candidate:
        raise ValueError("Candidate changed after training")
    try:
        if not (run/"locked.json").is_file():
            advance(path,state,"validation")
            cmd=["validation","--run",run]
            if args.diagnostic_failed_validation:
                cmd.append("--diagnostic-failed-validation")
            call("aegisub_ai.lyrics.v4_eval",cmd)
        lock=read(run/"locked.json")
        if not isinstance(lock,dict):raise ValueError("Validation has not published a frozen lock")
        if "dataset_context" in lock:
            raise ValueError("Explicit dataset candidates require direct v4_eval commands; pipeline auto-test disabled")
        eligible=lock_eligible(lock)
        diagnostic=bool(lock.get("diagnostic") or lock.get("diagnostic_failed_validation"))
        # Do not open the frozen test solely to search alternative settings.
        if not eligible and not (args.diagnostic_failed_validation and diagnostic):
            advance(path,state,"validation_rejected",candidate_sha256=candidate,
                    validation_lock_sha256=sha256(run/"locked.json"))
            return
        if not (run/"test.json").is_file() and not (run/"test-summary.json").is_file():
            advance(path,state,"test",validation_lock_sha256=sha256(run/"locked.json"))
            cmd=["test","--run",run]
            if args.diagnostic_failed_validation:cmd.append("--diagnostic-failed-validation")
            call("aegisub_ai.lyrics.v4_eval",cmd)
        if sha256(run/"model.pt")!=candidate:
            raise ValueError("Candidate changed during evaluation")
        if not (run/"test.json").is_file() and not (run/"test-summary.json").is_file():
            raise ValueError("Test did not publish summary")
        summary=read(run/"test.json") or read(run/"test-summary.json")
        advance(path,state,"evaluated",candidate_sha256=candidate,
                validation_lock_sha256=sha256(run/"locked.json"),artifacts=artifacts(run),
                release_eligible=bool(summary.get("release_eligible",False)),
                diagnostic_only=bool(summary.get("diagnostic_only",False)))
    except BaseException as exc:
        advance(path,state,"failed",error=type(exc).__name__)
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
