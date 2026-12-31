"""Retry only cached VAD windows on provided local recordings; select guard on validation."""
import argparse,json,wave
from collections import Counter
from pathlib import Path
import numpy as np
import torch

from aegisub_ai.backend.manager import ComputeLock
from aegisub_ai.checkpoints import sha256,save_json
from aegisub_ai.lyrics.evaluate import metrics
from aegisub_ai.v2.automatic import transcriber
from aegisub_ai.v2.duration import Prior,DEPLOYED
from aegisub_ai.v2.features import inventory,EXPANDED
from aegisub_ai.v2.onset_eval import measure,matches
from aegisub_ai.v2.recovery import DEFAULT,decode_windows,recover_result
from aegisub_ai.v2.vad import uncovered_regions

ROOT=Path("outputs/onset-v1");DEST=Path("outputs/recovery-v1")

def run(split,legacy=False):
    stage=("legacy-" if legacy else "")+split
    src=DEST/stage
    raw=DEST/(stage+"-retry")
    raw.mkdir(exist_ok=True)
    rows=[r for r in inventory(EXPANDED if legacy else ROOT) if r["split"]==split]
    prior=Prior(json.loads((DEPLOYED if legacy else ROOT/"duration.json").read_text()),6)
    cfg={**DEFAULT,"threshold":.85,"minimum":25}
    # Validation-only thresholds; neither test partition participates.
    if split=="validation" and not legacy:
        settings=[{**cfg,"min_logprob":log,"min_word_prob":prob,"max_no_speech":sil}
                  for log in (-1.0,-.75,-.5) for prob in (.40,.55,.65) for sil in (.4,.6)]
    else:
        settings=[json.loads((DEST/"selected.json").read_text())["config"]]
        cfg=settings[0]
    windows={k:cfg[k] for k in ("threshold","minimum","margin","max_frames","limit")}
    cases=[]
    whisper=None
    for row in rows:
        sid=str(row["id"]).zfill(3)
        data=json.loads((src/(sid+".json")).read_text())
        n=np.load(src/(sid+".npz"));scores=n["scores"];p=n["prob"]
        result=data["result"]
        r=raw/(sid+".json")
        regions=uncovered_regions(result,p,**windows)
        if r.exists():
            retry=json.loads(r.read_text())
            if retry["sha256"]!=row["sha256"] or retry["regions"]!=[list(a) for a in regions]:
                raise ValueError("Stale decode")
            decoded=retry["decoded"]
        else:
            if regions and whisper is None:whisper=transcriber("small","cuda" if torch.cuda.is_available() else "cpu")
            with wave.open(str(row["path"]),"rb") as f:audio=np.frombuffer(f.readframes(f.getnframes()),"<i2").astype("f")/32768
            decoded=decode_windows(audio,regions,whisper)
            save_json(dict(sha256=row["sha256"],regions=regions,decoded=decoded),r)
        cases.append((sid,data,scores,p,decoded))
        print("retried",sid,len(regions),sum(len(x["segments"]) for x in decoded),flush=True)
    runs=[]
    for config in settings:
        total=Counter();songs={}
        for sid,data,scores,p,decoded in cases:
            baseline=data["result"];refs=data["refs"]
            out=recover_result(baseline,scores,p,decoded,config,prior=prior,onset_scale=1.9)
            m=measure(out,refs); measured=metrics(out,refs); m.update(errors=measured["errors"],chars=measured["chars"])
            words=[w for l in out["lines"] if l.get("recovered") for w in l["words"]]
            m.update({k:out["recovery"][k] for k in ("windows","attempted","accepted_windows","recovered_lines","recovered_units")})
            m["recovered_hit100"]=matches(refs,words,10)
            m["recovered_hit300"]=matches(refs,words,30)
            m["recovered_hit1000"]=matches(refs,words,100)
            total.update(m);songs[sid]=m
        runs.append(dict(config=config,total=dict(total),songs=songs))
    base=Counter()
    for _,data,_,_,_ in cases:
        base.update({**data["baseline"],"errors":data["cer"]["errors"],"chars":data["cer"]["chars"]})
    report=dict(split=split,legacy=legacy,base=dict(base),runs=runs)
    if split=="validation" and not legacy:
        eligible=[r for r in runs if r["total"]["errors"]<base["errors"] and r["total"]["hit100"]>=base["hit100"]
                  and r["total"]["recovered_units"]>0
                  and r["total"]["recovered_hit300"]/r["total"]["recovered_units"]>=.5]
        if eligible:
            best=max(eligible,key=lambda r:(base["errors"]-r["total"]["errors"],r["total"]["hit100"],-r["total"]["recovered_units"]))
        else:
            # Keep best candidate for opt-in evaluation, not default promotion.
            best=min(runs,key=lambda r:(r["total"]["errors"],-r["total"]["hit100"]))
        save_json(dict(config=best["config"],validation_gate=bool(eligible),total=best["total"]),DEST/"selected.json")
        print("SELECTED",best["config"],best["total"],"eligible",len(eligible),flush=True)
    save_json(report,DEST/(stage+"-recovery.json"))
    print("BASE",dict(base),flush=True)
    for r in runs:print(r["config"]["min_logprob"],r["config"]["min_word_prob"],r["config"]["max_no_speech"],r["total"],flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("split",choices=("validation","test"));p.add_argument("--legacy",action="store_true")
    p.add_argument("--onset-root",type=Path,default=ROOT)
    p.add_argument("--root",type=Path,default=DEST)
    a=p.parse_args()
    ROOT,DEST=a.onset_root,a.root
    with ComputeLock():run(a.split,a.legacy)
