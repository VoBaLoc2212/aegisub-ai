"""Character CTC development benchmark; intentionally no test option."""
from collections import Counter
import argparse
import json
import math
from pathlib import Path

import numpy as np
import torch

from ..backend.manager import ComputeLock
from ..checkpoints import save_json,sha256
from ..v2.duration import Prior
from ..v2.network import labels
from ..v2.recovery import recover_result
from .encoder import CACHE,cache_path
from .recognition_v2 import apply_proposals
from .recognition_v2_eval import RECOVERY,metrics,cer_distance
from .recognition_v2_char import character_proposals,prefix_beam
from .recognition_v2_char_train import (ALPHABET,BLANK,CHAR_DEST,local_path,development_rows,
    load_character,collect,batches)
from .recognition_v2_train import DEST,ROOT,SOURCE
from .sequence_train import load_sequence,greedy

PENALTIES=(0.,.5,1.,1.5)
CONFIGS=(
    {"delta":.12,"prob":.5,"maxedit":.4,"flag_only":True},
    {"delta":.08,"prob":.5,"maxedit":.4,"flag_only":True},
    {"delta":.06,"prob":.45,"maxedit":.35,"flag_only":True},
    {"delta":.2,"prob":.6,"maxedit":.45,"flag_only":True},
)


def edit_breakdown(ref,hyp):
    """Exact edit cost and a deterministic substitution/delete/insert decomposition."""
    # Keep tuples (cost, subs, deletes, inserts). Ties prefer substitutions,
    # then deletions, so the edit taxonomy is reproducible but not unique.
    row=[(j,0,0,j) for j in range(len(hyp)+1)]
    for i,a in enumerate(ref,1):
        new=[(i,0,i,0)]
        for j,b in enumerate(hyp,1):
            if a==b:
                new.append(row[j-1]);continue
            q=row[j-1];s=(q[0]+1,q[1]+1,q[2],q[3])
            q=row[j];d=(q[0]+1,q[1],q[2]+1,q[3])
            q=new[-1];ins=(q[0]+1,q[1],q[2],q[3]+1)
            new.append(min((s,d,ins),key=lambda q:q[0]))
        row=new
    e,s,d,i=row[-1]
    return dict(errors=e,substitutions=s,deletions=d,insertions=i)


def oracle(root,meta,char,parent,pm):
    items,_,omitted=collect(root,meta,"validation",CACHE)
    totals={k:Counter() for k in ("parent","greedy",*PENALTIES)}
    with torch.inference_mode():
        for x,targets in (zip(*batch) for batch in batches(items)):
            for feature,target in zip(x,targets):
                dev=next(char.parameters()).device
                x1=feature.float()[None].to(dev)
                l=char(x1)[0].float().log_softmax(-1).cpu()
                p=parent.ctc(parent(x1))[0].float().log_softmax(-1).cpu()
                ref="".join(ALPHABET[t] for t in target)
                values={"parent":"".join(pm["vocab"][t] if t else "?" for t in greedy(p,len(pm["vocab"]))),
                        "greedy":"".join(ALPHABET[t] for t in greedy(l,BLANK))}
                for penalty in PENALTIES:
                    values[penalty]="".join(ALPHABET[t] for t in prefix_beam(l,penalty))
                for key,h in values.items():
                    totals[key].update(edit_breakdown(ref,h))
                    totals[key].update(chars=len(ref),predicted_chars=len(h))
    values={str(k):dict(v,cer=v["errors"]/v["chars"]) for k,v in totals.items()}
    selected=min(PENALTIES,key=lambda p:(values[str(p)]["errors"],values[str(p)]["insertions"]))
    return dict(scores=values,selected_penalty=selected,omitted=omitted)


def run(root=ROOT,recovery=RECOVERY,parent_path=SOURCE,character_path=CHAR_DEST,output=DEST):
    root,recovery,parent_path,character_path,output=map(local_path,(root,recovery,parent_path,character_path,output))
    if (output/"char-validation.json").exists():raise FileExistsError("Character report exists")
    torch.set_num_threads(4)
    device="cuda" if torch.cuda.is_available() else "cpu"
    char,meta=load_character(character_path,parent_path,device)
    parent,pm=load_sequence(parent_path,device)
    o=oracle(root,meta,char,parent,pm)
    print("ORACLE",json.dumps(o),flush=True)
    penalty=o["selected_penalty"]
    rec_cfg=json.loads(local_path(recovery/"selected.json").read_text())["config"]
    baseline_record=json.loads(local_path(recovery/"validation-recovery.json").read_text())
    baseline=next(r for r in baseline_record["runs"] if r["config"]==rec_cfg)
    prior=Prior(json.loads(local_path(root/"duration.json").read_text()),6.)
    cases=[]
    for r,digest in development_rows(root,meta,"validation"):
        sid=str(r["id"]).zfill(3);path=local_path(recovery/"validation"/(sid+".json"))
        data=json.loads(path.read_text())
        raw=json.loads(local_path(recovery/"validation-retry"/path.name).read_text())
        refs=[u for l in labels(r,digest) for u in l["units"] if u["kind"]=="text"]
        if data["sha256"]!=r["sha256"] or raw["sha256"]!=r["sha256"] or data["refs"]!=refs:
            raise ValueError("Development replay changed")
        with np.load(local_path(path.with_suffix(".npz"))) as n:
            scores=n["scores"];vad=n["prob"]
        result=recover_result(data["result"],scores,vad,raw["decoded"],rec_cfg,prior=prior,onset_scale=1.9)
        old=metrics(result,refs)
        if any(old[k]!=baseline["songs"][sid][k] for k in ("chars","errors","hit50","hit100","check","lines","skipped")):
            raise ValueError("Fixed baseline differs")
        hidden=torch.from_numpy(np.load(local_path(cache_path(r))))
        proposals=character_proposals(result,hidden,char,meta["lexicon"],penalty)
        cases.append((sid,refs,result,scores,proposals,old))
        print("replayed",sid,"proposals",sum(e is not None for e in proposals),flush=True)
    total=Counter()
    for _,_,_,_,_,old in cases:total.update(old)
    runs=[]
    for cfg in CONFIGS:
        counts=Counter();songs={}
        for sid,refs,result,scores,proposals,_ in cases:
            got=apply_proposals(result,scores,proposals,cfg,prior=prior)
            m=metrics(got,refs);counts.update(m);songs[sid]=m
        runs.append(dict(config=cfg,total=dict(counts),songs=songs))
        print("TIMELINE",cfg,dict(counts),flush=True)
    allowed=[r for r in runs if r["total"]["errors"]<total["errors"] and
             r["total"]["hit100"]>=total["hit100"] and
             r["total"]["hit50"]>=total["hit50"] and r["total"]["check"]==total["check"]]
    selected=min(allowed,key=lambda x:(x["total"]["errors"],-x["total"]["hit100"])) if allowed else None
    # Full-sentence edit taxonomy for the fixed baseline and one selected or
    # closest validation candidate. Never read test data for this experiment.
    chosen=selected or min(runs,key=lambda x:x["total"]["errors"])
    audit={"baseline":Counter(),"candidate":Counter()}
    for _,refs,result,scores,proposals,_ in cases:
        ref="".join(u["label"] for u in refs) # normalize each independently below
        from ..v2.units import latin
        ref="".join(latin(u["label"]) for u in refs)
        got=apply_proposals(result,scores,proposals,chosen["config"],prior=prior)
        for key,val in (("baseline",result),("candidate",got)):
            hyp="".join(latin(w["text"]) for l in val["lines"] for w in l["words"])
            audit[key].update(edit_breakdown(ref,hyp));audit[key].update(chars=len(ref),predicted_chars=len(hyp))
    report=dict(split="validation",development_only=True,oracle=o,manifest=meta["manifest"],
                hashes=dict(parent=sha256(parent_path),character=sha256(character_path),
                            recovery=sha256(recovery/"selected.json"),duration=sha256(root/"duration.json")),
                base=dict(total),runs=runs,validation_gate=bool(selected),
                selected=selected,diagnostic_chosen=chosen["config"],
                edit_audit={k:dict(v) for k,v in audit.items()})
    save_json(report,output/"char-validation.json")
    print("BASE",dict(total),"GATE",bool(selected),"EDIT_AUDIT",report["edit_audit"],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--character",type=Path,default=CHAR_DEST)
    a=p.parse_args()
    with ComputeLock():run(character_path=a.character)
