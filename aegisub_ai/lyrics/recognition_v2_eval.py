"""Validate robust CTC continuation over cached, fixed recovery timelines.

Fresh test measurements are forbidden until a strictly improving validation
gate has frozen candidate hash and settings. Replays use local cached audio
features and references, not new audio or recognition requests.
"""
import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np
import torch

from ..backend.manager import ComputeLock
from ..checkpoints import evaluation_split, label_digest, save_json, sha256
from ..v2.duration import Prior
from ..v2.features import inventory
from ..v2.network import labels
from ..v2.onset_eval import measure
from ..v2.recovery import recover_result
from ..v2.units import latin
from .encoder import cache_path
from .recognition_v2 import CONFIGS, apply_proposals, proposals
from .recognition_v2_train import ROOT, DEST, SOURCE
from .sequence_train import load_sequence

RECOVERY=Path("outputs/recovery-v1")


def cer_distance(a,b):
    """Exact Levenshtein edit distance using an integer bit-vector."""
    if not a:return len(b)
    matches={}
    for i,ch in enumerate(a):matches[ch]=matches.get(ch,0)|(1<<i)
    mask=(1<<len(a))-1; high=1<<(len(a)-1)
    pv=mask; mv=0; score=len(a)
    for ch in b:
        eq=matches.get(ch,0)
        xv=eq|mv
        xh=(((eq&pv)+pv)^pv)|eq
        ph=mv|~(xh|pv)
        mh=pv&xh
        score+=int(bool(ph&high))-int(bool(mh&high))
        ph=(ph<<1)|1;mh<<=1
        pv=(mh|~(xv|ph))&mask
        mv=(ph&xv)&mask
    return score


def metrics(result,refs):
    out=measure(result,refs)
    a="".join(latin(u["label"]) for u in refs)
    b="".join(latin(w["text"]) for l in result["lines"] for w in l["words"])
    return dict(out,chars=len(a),errors=cer_distance(a,b),
                corrected=result.get("recognition_v2",{}).get("corrected_lines",0))


def benchmark(split,root=ROOT,recovery=RECOVERY,source=SOURCE,candidate=DEST/"robust-ctc.pt",output=DEST):
    selection=output/"selected.json"
    if split not in ("validation","test"):raise ValueError("Unknown partition")
    if (output/(split+".json")).exists():raise FileExistsError(output/(split+".json"))
    hashes=dict(source=sha256(source),candidate=sha256(candidate),
                recovery=sha256(recovery/"selected.json"),duration=sha256(root/"duration.json"))
    if split=="test":
        frozen=json.loads(selection.read_text())
        if not frozen["validation_gate"] or frozen["hashes"]!=hashes:
            raise ValueError("No valid frozen validation winner")
        configs=[frozen["config"]]
    else:configs=list(CONFIGS)
    device="cuda" if torch.cuda.is_available() else "cpu"
    model,meta=load_sequence(candidate,device)
    parent,pm=load_sequence(source,device)
    rows,snap=evaluation_split(inventory(root),split,meta,pm)
    prior=Prior(json.loads((root/"duration.json").read_text()),6.)
    rec_config=json.loads((recovery/"selected.json").read_text())["config"]
    recorded=json.loads((recovery/(split+"-recovery.json")).read_text())
    baseline=next(x for x in recorded["runs"] if x["config"]==rec_config)
    if {p.stem for p in (recovery/split).glob("*.json")}!={str(r["id"]).zfill(3) for r in rows}:
        raise ValueError("Incomplete recovery replay")
    cases=[]
    for r in rows:
        sid=str(r["id"]).zfill(3)
        p=recovery/split/(sid+".json")
        data=json.loads(p.read_text())
        raw=json.loads((recovery/(split+"-retry")/(sid+".json")).read_text())
        refs=[u for l in labels(r,label_digest(snap,r)) for u in l["units"] if u["kind"]=="text"]
        if data["sha256"]!=r["sha256"] or raw["sha256"]!=r["sha256"] or data["refs"]!=refs:
            raise ValueError("Replay source/reference identity mismatch")
        with np.load(p.with_suffix(".npz")) as n:
            scores=n["scores"];vad=n["prob"]
        result=recover_result(data["result"],scores,vad,raw["decoded"],rec_config,prior=prior,onset_scale=1.9)
        old=metrics(result,refs)
        if any(old[k]!=baseline["songs"][sid][k] for k in ("chars","errors","hit50","hit100","check","lines","skipped")):
            raise ValueError("Fixed recovery baseline drift")
        hidden=torch.from_numpy(np.load(cache_path(r)))
        p_new=proposals(result,hidden,model,meta["vocab"])
        p_old=proposals(result,hidden,parent,pm["vocab"]) if split=="validation" else None
        cases.append((sid,refs,result,scores,old,p_new,p_old))
        print("replayed",sid,"proposals",sum(x is not None for x in p_new),flush=True)
    total=Counter()
    for sid,refs,result,scores,old,p_new,p_old in cases:total.update(old)
    runs=[]
    for cfg in configs:
        counts=Counter();songs={}; old_counts=Counter()
        for sid,refs,result,scores,old,p_new,p_old in cases:
            got=apply_proposals(result,scores,p_new,cfg,prior=prior)
            m=metrics(got,refs);counts.update(m);songs[sid]=m
            if p_old is not None:
                ctrl=apply_proposals(result,scores,p_old,cfg,prior=prior)
                old_counts.update(metrics(ctrl,refs))
        run=dict(config=cfg,total=dict(counts),songs=songs)
        if split=="validation":run["parent_same_gate"]=dict(old_counts)
        runs.append(run)
        print(run["config"],run["total"],"parent",dict(old_counts),flush=True)
    report=dict(split=split,hashes=hashes,manifest=snap["manifest_sha256"],base=dict(total),runs=runs)
    save_json(report,output/(split+".json"))
    if split=="validation":
        allowed=[r for r in runs if r["total"]["errors"]<total["errors"] and
                 r["total"]["hit100"]>=total["hit100"] and r["total"]["hit50"]>=total["hit50"] and
                 r["total"]["check"]==total["check"] and
                 r["total"]["errors"]<r["parent_same_gate"]["errors"]]
        chosen=min(allowed,key=lambda x:(x["total"]["errors"],-x["total"]["hit100"])) if allowed else None
        save_json(dict(validation_gate=bool(chosen),hashes=hashes,
                       config=chosen["config"] if chosen else None,
                       total=chosen["total"] if chosen else None),selection)
        print("VALIDATION_GATE",bool(chosen),flush=True)
    print("BASE",dict(total),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("split",choices=("validation","test"))
    a=p.parse_args()
    with ComputeLock():
        benchmark(a.split)
