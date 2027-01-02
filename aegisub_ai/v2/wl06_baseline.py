"""WL06 controlled annotation-clock baseline (explicit local owner run only)."""
from collections import Counter
from contextlib import ExitStack
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import time
from unittest.mock import patch

CONDITIONS = ("default", "fusion_off", "enhancement_unavailable")
EXPECTED = {"eligible": 5, "eligible_families": 5, "lines": 159, "units": 2688,
            "explicit_rests": 137, "implicit_rests": 0}
TIMEOUT_S = 600
MIN_FREE = 15 * 1024**3
MAX_OUTPUT = 64 * 1024**2
EVIDENCE = "historical_train_annotation_only"
SCHEMA = "wl06-baseline-v1"

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def local(root, path):
    p=Path(path)
    p=(root/p if not p.is_absolute() else p).resolve()
    require(p.is_relative_to(root.resolve()), "external_path")
    return p

# -I excludes cwd and inherited PYTHONPATH; only the verified worktree is
# inserted ahead of the installed environment's standard site-packages.
SOURCE_BOOTSTRAP = """import os,re,runpy,subprocess,sys
from pathlib import Path
root=Path.cwd().resolve()
source=Path(sys.argv.pop(1)).resolve()
expected=sys.argv[sys.argv.index("--source-sha")+1]
if not source.is_relative_to(root/"outputs/roadmap177") or not re.fullmatch("[0-9a-f]{40}",expected):
    raise SystemExit("isolated_source_required")
env={k:v for k,v in os.environ.items() if not k.upper().startswith("GIT_")}
env.update(GIT_OPTIONAL_LOCKS="0",GIT_TERMINAL_PROMPT="0")
def git(*args):
    return subprocess.run(["git","-C",str(source),*args],env=env,check=True,capture_output=True,text=True).stdout.strip()
if Path(git("rev-parse","--show-toplevel")).resolve()!=source or git("rev-parse","HEAD")!=expected or git("status","--porcelain","--untracked-files=all"):
    raise SystemExit("source_receipt_invalid")
sys.path.insert(0,str(source))
runpy.run_module("aegisub_ai.v2.wl06_baseline",run_name="__main__")
"""

def source_receipt(root, source, expected_sha, git_run=subprocess.run):
    root=Path(root).resolve()
    source=local(root,source)
    require(source.is_relative_to(root/"outputs/roadmap177") and source!=root,
            "isolated_source_required")
    require(isinstance(expected_sha,str) and re.fullmatch("[0-9a-f]{40}",expected_sha),
            "source_sha_required")
    # Git environment overrides can redirect a worktree lookup; do not inherit
    # them. No mutations or fetches are performed by any of these checks.
    env={k:v for k,v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_OPTIONAL_LOCKS="0",GIT_TERMINAL_PROMPT="0")
    def git(*args):
        result=git_run(["git","-C",str(source),*args],env=env,check=True,
                       capture_output=True,text=True)
        return result.stdout.strip()
    require(Path(git("rev-parse","--show-toplevel")).resolve()==source,
            "source_not_worktree_root")
    require(git("rev-parse","HEAD")==expected_sha,"source_sha_changed")
    require(not git("status","--porcelain","--untracked-files=all"),
            "source_dirty")
    require(local(source,"aegisub_ai/v2/wl06_baseline.py").is_file(),
            "source_runner_missing")
    return {"root":str(source),"sha":expected_sha}

def verify_loaded_source(receipt):
    source=Path(receipt["root"])
    require(Path(__file__).resolve()==source/"aegisub_ai/v2/wl06_baseline.py",
            "wrong_runner_import")
    import aegisub_ai
    require(Path(aegisub_ai.__file__).resolve()==source/"aegisub_ai/__init__.py",
            "wrong_package_import")

def source_command(receipt,args):
    return [sys.executable,"-I","-B","-c",SOURCE_BOOTSTRAP,receipt["root"],
            "--source-root",receipt["root"],"--source-sha",receipt["sha"],*args]

def read(path):
    return json.loads(path.read_text(encoding="utf8"))

def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)+"\n",encoding="utf8")

def lock_plan(ids, selection):
    pilot, rest = selection["pilot_ids"], selection["expansion_ids"]
    require(len(set(ids))==len(ids) and len(pilot)==2 and len(rest)==3 and set(pilot+rest)==set(ids)
            and len(set(pilot+rest))==5, "population_changed")
    return [{"id":i,"phase":phase,"condition":c} for phase,rows in
            (("pilot",pilot),("expansion",rest)) for i in rows for c in CONDITIONS]

def read_scope(root):
    from .wl01_inventory import load_historical
    from .wl02_historical import cohort_receipt, predictor_text
    from .wl03_exposure import select_attempts, digest
    p=local(root,"outputs/roadmap177/wl02/annotation-v1")
    receipt=read(local(root,p/"private-cohort-receipt.json"))
    for n in ("private-inputs.json","private-references.json","private-ledger.json","aggregate.json"):
        local(root,p/n)
    require(receipt==cohort_receipt(p),"cohort_receipt_changed")
    agg=read(p/"aggregate.json")
    require(agg["evidence"]==EVIDENCE and all(agg[k]==v for k,v in EXPECTED.items()),"cohort_changed")
    inputs=read(p/"private-inputs.json")
    ids=[i["id"] for i in inputs]
    require(len(ids)==5 and len(set(ids))==5,"cohort_changed")
    split=read(local(root,"outputs/roadmap177/wl03/lock-v1/private-lock.json"))
    require(split["lock_sha256"]==digest({k:v for k,v in split.items() if k!="lock_sha256"}),"split_lock_changed")
    plan=lock_plan(ids,select_attempts(split,ids))
    rows,_=load_historical(root,record_owner_scope=True)
    rows={r["id"]:r for r in rows if r["id"] in ids}
    require(set(rows)==set(ids) and len({r["family"] for r in rows.values()})==5,"cohort_identity")
    payload={}
    for i in ids:
        r=rows[i]
        require(r["scope"]=="timing_and_recognition" and r["identity_verified"]
                and r["permissions"].get("baseline_measurement")=="allowed","scope_missing")
        wav=local(root,r["paths"][0])
        require(wav.suffix.lower()==".wav" and wav.is_file() and sha(wav)==r["receipts"][0],"wav_receipt_changed")
        payload[i]={"text":predictor_text(inputs,i),"wav":str(wav),"wav_sha256":r["receipts"][0]}
    return p,receipt,split["lock_sha256"],plan,payload

def pin_assets(root):
    from .manual_fusion import BINDINGS, DEPLOYED_CONFIG
    from ..lyrics.encoder import REVISION
    from huggingface_hub import snapshot_download
    require(os.environ.get("HF_HUB_OFFLINE")=="1" and os.environ.get("TRANSFORMERS_OFFLINE")=="1","offline_required")
    cache=local(root,os.environ["HF_HUB_CACHE"])
    paths={"timing":root/"models/romaji-v2.pt","duration":root/"models/romaji-duration.json",
           "onset":root/"models/romaji-onset.pt"}
    receipts={}
    for key,p in paths.items():
        path=local(root,p)
        receipts[key]=sha(path)
        require(receipts[key]==BINDINGS[key],"installed_asset_binding")
    for repo,revision,files in (("Systran/faster-whisper-base",None,
             ("config.json","model.bin","tokenizer.json","vocabulary.txt")),
            ("openai/whisper-small",REVISION,("model.safetensors",))):
        snap=local(root,snapshot_download(repo_id=repo,revision=revision,local_files_only=True,cache_dir=str(cache)))
        for name in files:
            p=local(root,snap/name)
            require(p.is_file(),"cache_asset_missing")
            receipts[repo+"/"+name]=sha(p)
        receipts[repo+"/snapshot"]=snap.name
        if repo.startswith("Systran"):
            base_path=str(snap)
        else:
            small_path=str(snap/"model.safetensors")
    ff=shutil.which("ffmpeg")
    if not ff or not Path(ff).resolve().is_relative_to(root.resolve()):
        import imageio_ffmpeg
        ff=imageio_ffmpeg.get_ffmpeg_exe()
    ff=local(root,ff)
    receipts["ffmpeg"]=sha(ff)
    return {"receipts":receipts,"base_path":base_path,"small_path":small_path,
            "ffmpeg":str(ff),"fusion_config":list(DEPLOYED_CONFIG)}

def inference(payload, condition, run, normalize, unavailable):
    """Target-blind stable seam; no reference is an input."""
    require(set(payload)=={"text","wav","wav_sha256"} and condition in CONDITIONS,"invalid_inference_packet")
    text,uncertain=normalize(payload["text"],"auto",return_review=True)
    # Availability injection only; real aligner computes the ordinary fallback.
    with unavailable(condition=="enhancement_unavailable"):
        result=run(payload["wav"],text,track=0,tag="off",checkpoint=Path("models/romaji-v2.pt"),
                   device="cpu",use_manual_fusion=condition!="fusion_off")
    from .review import UNCERTAIN_READING, mark, reasons
    for line,flag in zip(result["lines"],uncertain,strict=True):
        if flag:mark(line,reasons(line)|{UNCERTAIN_READING})
    expected={"default":"applied","fusion_off":"off","enhancement_unavailable":"unavailable"}[condition]
    return result, result["manual_fusion"].get("status")==expected

def child(root,payload_path,out,condition,assets):
    from . import align, features, manual_fusion
    from ..backend.worker import normalize_lyrics
    from .. import recognize
    from ..lyrics import encoder
    from faster_whisper import WhisperModel
    import huggingface_hub
    import socket
    from contextlib import nullcontext
    payload=read(payload_path)
    require(sha(local(root,payload["wav"]))==payload["wav_sha256"],"wav_receipt_changed")
    original=manual_fusion.apply_installed
    def unavailable(enabled):
        if not enabled:return nullcontext()
        return patch.object(manual_fusion,"apply_installed",lambda *a,**kw:
            original(*a,**kw,duration_path=out.parent/"intentionally-missing-duration.json"))
    def pinned_base():
        return WhisperModel(assets["base_path"],device="cpu",compute_type="int8",cpu_threads=4,local_files_only=True)
    def pinned_small(**kw):
        require(kw.get("repo_id")=="openai/whisper-small" and kw.get("revision")==encoder.REVISION,"unexpected_model")
        return assets["small_path"]
    def no_network(*a,**kw):
        raise RuntimeError("network_disabled")
    with ExitStack() as stack:
        stack.enter_context(patch.object(socket.socket,"connect",no_network))
        stack.enter_context(patch.object(socket.socket,"connect_ex",no_network))
        stack.enter_context(patch.object(features,"encoder",pinned_base))
        stack.enter_context(patch.object(huggingface_hub,"hf_hub_download",pinned_small))
        stack.enter_context(patch.object(recognize.shutil,"which",lambda name:assets["ffmpeg"] if name=="ffmpeg" else None))
        stack.enter_context(patch.object(recognize,"recognize",no_network))
        result,parity=inference(payload,condition,align.run,normalize_lyrics,unavailable)
    write(out,{"result":result,"branch_match":parity})

def audit_run(root,out,source):
    from . import wl07_scoring as score
    p,cohort,split,plan,payload=read_scope(root)
    require(shutil.disk_usage(root).free>=MIN_FREE,"disk_budget")
    assets=pin_assets(root)
    # Pin scoring protocol and reference bytes before inference without exposing
    # reference data to child; register after all attempts have terminated.
    from . import wl08_attribution, wl09_workload, wl09_inbox_effort, wl10_resources
    protocols={m.__name__:sha(Path(m.__file__)) for m in
               (score,wl08_attribution,wl09_workload,wl09_inbox_effort,wl10_resources)}
    require(not out.exists(),"exclusive_run")
    out.mkdir(parents=True)
    write(out/"private-plan.json",{"schema":SCHEMA,"cohort":cohort,"split":split,
          "plan":plan,"assets":assets,"protocols":protocols,"device":"cpu","timeout_s":TIMEOUT_S,"source":source})
    # Evaluator registers exact references before results exist. Delete its in-memory
    # rows before child invocation; each child only receives the target-blind packet.
    refs=read(p/"private-references.json")
    exposures={r["id"]:"unknown" for r in refs}
    registration=score.register(refs,exposures=exposures,conditions=list(CONDITIONS))
    write(out/"private-score-registration.json",registration)
    del refs
    write(out/"private-assets.json",assets)
    outcomes=[]
    pilot_ok=True
    for n,row in enumerate(plan):
        entry={**row,"status":"missing","wall_ns":None,"effective_fusion":None}
        if row["phase"]=="expansion" and not pilot_ok:
            entry["status"]="cancelled";entry["reason"]="pilot_gate"
        elif shutil.disk_usage(root).free<MIN_FREE or sum(f.stat().st_size for f in out.iterdir() if f.is_file())>MAX_OUTPUT:
            entry["status"]="cancelled";entry["reason"]="resource_gate";pilot_ok=False
        else:
            request=out/f"input-{n}.json"; result=out/f"result-{n}.json"
            write(request,payload[row["id"]]); t=time.perf_counter_ns()
            try:
                require(source_receipt(root,source["root"],source["sha"])==source,"source_changed")
                command=source_command(source,["--child",str(request),str(result),row["condition"],
                         str(out/"private-assets.json"),"--owner-approved"])
                proc=subprocess.run(command,cwd=root,timeout=TIMEOUT_S,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                entry["status"]="failed"
                if proc.returncode==0 and result.is_file():
                    data=read(result);entry["effective_fusion"]=data["result"]["manual_fusion"].get("status")
                    entry["status"]="ok" if data["branch_match"] else "invalid"
                    entry["result"]=result.name
            except subprocess.TimeoutExpired:
                entry["status"]="timeout"
            finally:
                entry["wall_ns"]=time.perf_counter_ns()-t
                request.unlink(missing_ok=True)
            if row["phase"]=="pilot" and entry["status"]!="ok":
                pilot_ok=False
        outcomes.append(entry);write(out/"private-attempts.json",outcomes)
    require(source_receipt(root,source["root"],source["sha"])==source,"source_changed")
    require(pin_assets(root)==assets,"assets_changed_during_run")
    require(cohort==__import__("aegisub_ai.v2.wl02_historical",fromlist=["cohort_receipt"]).cohort_receipt(p),"cohort_changed_during_run")
    refs=read(p/"private-references.json")
    exposures={r["id"]:"unknown" for r in refs}
    require(registration==score.register(refs,exposures=exposures,conditions=list(CONDITIONS)),"score_lock_changed")
    durations={r["id"]:r["duration_cs"] for r in refs}
    aggregate={}
    for condition in CONDITIONS:
        selected=[e for e in outcomes if e["condition"]==condition]
        pred={}
        for e in selected:
            if e["status"]=="ok":
                result=read(out/e["result"])["result"]
                try:pred[e["id"]]=score.prediction_from_result(e["id"],result)
                except (ValueError,KeyError,TypeError):pred[e["id"]]={"id":e["id"],"duration_cs":durations[e["id"]],"status":"invalid","lines":[]}
            else:pred[e["id"]]={"id":e["id"],"duration_cs":durations[e["id"]],"status":e["status"],"lines":[]}
        aggregate[condition]={"scores":score.score_registered(registration,refs,pred,exposures=exposures,condition=condition),
            "statuses":dict(Counter(e["status"] for e in selected)),
            "effective_branches":dict(Counter(e["effective_fusion"] or "unavailable" for e in selected))}
    from statistics import median
    walls={}
    for c in CONDITIONS:
        ticks=sorted(e["wall_ns"] for e in outcomes if e["condition"]==c and e["wall_ns"] is not None)
        walls[c]={"support":len(ticks),"median_ns":median(ticks) if ticks else None,
                  "p90_ns":ticks[(9*len(ticks)+9)//10-1] if ticks else None}
    result={"schema":SCHEMA,"evidence":EVIDENCE,"exposure":"unknown","recordings":5,"families":5,
            "planned":15,"attempted":sum(e["wall_ns"] is not None for e in outcomes),
            "conditions":aggregate,"fit_count":0,"frozen_payload_reads":0,"media_copies":0,
            "resource_measurement":"process-cold direct stable seam only; full E2E and warm gate unavailable",
            "wall_ns_aggregate":walls}
    write(out/"aggregate.json",result)
    print(json.dumps(result,sort_keys=True))

def main():
    import argparse
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("--owner-approved",action="store_true")
    a.add_argument("--out",type=Path)
    a.add_argument("--preflight-only",action="store_true")
    a.add_argument("--child",nargs=4)
    a.add_argument("--source-root",type=Path,required=True)
    a.add_argument("--source-sha",required=True)
    args=a.parse_args()
    root=Path.cwd().resolve()
    require(os.environ.get("HF_HUB_OFFLINE")=="1" and os.environ.get("TRANSFORMERS_OFFLINE")=="1","offline_required")
    source=source_receipt(root,args.source_root,args.source_sha)
    verify_loaded_source(source)
    if args.child:
        require(args.owner_approved,"explicit_scope_required")
        req,out,condition,plan=args.child
        out=local(root,out)
        require(out.is_relative_to(root/"outputs/roadmap177/wl06"),"exclusive_local_output")
        require(not out.exists(),"exclusive_result")
        child(root,local(root,req),out,condition,read(local(root,plan)))
        return
    require(args.owner_approved,"explicit_scope_required")
    if args.preflight_only:
        from . import wl07_scoring as score, wl08_attribution, wl09_workload, wl09_inbox_effort, wl10_resources
        p,_,_,plan,_=read_scope(root)
        require(shutil.disk_usage(root).free>=MIN_FREE,"disk_budget")
        pin_assets(root)
        refs=read(p/"private-references.json")
        score.register(refs,exposures={r["id"]:"unknown" for r in refs},conditions=list(CONDITIONS))
        print(json.dumps({"status":"ready","planned":len(plan),"inference_attempts":0}))
        return
    require(args.out is not None,"explicit_output_required")
    out=local(root,args.out)
    require(out.is_relative_to(root/"outputs/roadmap177/wl06"),"exclusive_local_output")
    audit_run(root,out,source)

if __name__=="__main__":
    main()
