"""Validation-selected, frozen-test benchmark for multipass lyric correction."""
import argparse
from collections import Counter
import itertools
import json
from pathlib import Path

import numpy as np
import torch

from ..backend.manager import ComputeLock
from ..checkpoints import evaluation_split, label_digest, save_json, sha256
from ..v2.duration import Prior, DEPLOYED as DURATION
from ..v2.features import EXPANDED, MODEL, inventory
from ..v2.network import labels
from ..v2.onset_eval import measure
from ..v2.recovery import recover_result
from ..v2.units import latin
from .encoder import WEIGHTS, cache_path
from .multipass import DEFAULT, VERSION, apply_proposals, proposals
from .sequence_train import load_sequence

ONSET = Path("outputs/onset-v1")
RECOVERY = Path("outputs/recovery-v1")
OUTPUT = Path("outputs/priority-v1/correction")


def levenshtein(a,b):
    """Exact bit-vector Levenshtein; avoids thousands of quadratic sweeps."""
    if not a:
        return len(b)
    mask = {}
    for i, ch in enumerate(a):
        mask[ch] = mask.get(ch, 0) | (1<<i)
    pv,mv,score,last = ~0,0,len(a),1<<(len(a)-1)
    for ch in b:
        eq=mask.get(ch,0); xv=eq|mv; xh=(((eq&pv)+pv)^pv)|eq
        ph=mv|~(xh|pv); mh=pv&xh
        if ph&last: score+=1
        if mh&last: score-=1
        ph=(ph<<1)|1; mh<<=1
        pv=mh|~(xv|ph);mv=ph&xv
    return score


def score(result, refs):
    m=measure(result,refs)
    ref="".join(latin(u["label"]) for u in refs)
    text="".join(latin(w["text"]) for l in result["lines"] for w in l["words"])
    m.update(chars=len(ref),errors=levenshtein(ref,text))
    stages=[l["multipass"]["operation"] for l in result["lines"] if l.get("multipass",{}).get("status")=="corrected"]
    m.update(corrections=len(stages),substitutions=stages.count("substitute"),deletions=stages.count("delete"))
    return m


def cases(stage, root, onset, recovery):
    legacy=stage.startswith("legacy-")
    split=stage.split("-")[-1]
    weights=WEIGHTS if legacy else onset/"ctc.pt"
    timing=MODEL if legacy else onset/"control.pt"
    net,meta=load_sequence(weights, "cpu")
    rows,snapshot=evaluation_split(inventory(EXPANDED if legacy else onset),split,meta)
    selected=sorted(rows,key=lambda r:str(r["id"]).zfill(3))
    local=root/(stage+"-proposals.json")
    cfg=json.loads((recovery/"selected.json").read_text())["config"]
    duration=DURATION if legacy else onset/"duration.json"
    prior=Prior(json.loads(duration.read_text()),6)
    binding=dict(ctc=sha256(weights),timing=sha256(timing),duration=sha256(duration),
                 onset=sha256(duration.with_name("romaji-onset.pt") if legacy else onset/"onset.pt"),
                 recovery=sha256(Path("models/romaji-recovery.json")) if legacy else sha256(recovery/"selected.json"),
                 replay=sha256(recovery/(stage+"-recovery.json")),
                 manifest=snapshot["manifest_sha256"], implementation=sha256(Path(__file__).with_name("multipass.py")))
    baseline=[]; refs=[]
    if local.exists():
        saved=json.loads(local.read_text())
        if saved["binding"]!=binding:
            raise ValueError("Proposal cache mismatch")
        proposal_list=saved["proposals"]
    else:
        proposal_list={}
    lookup={latin(u):i for i,u in enumerate(meta["vocab"]) if i}
    for row in selected:
        sid=str(row["id"]).zfill(3)
        data=json.loads((recovery/stage/(sid+".json")).read_text())
        ref=[u for l in labels(row,label_digest(snapshot,row)) for u in l["units"] if u["kind"]=="text"]
        retry=json.loads((recovery/(stage+"-retry")/(sid+".json")).read_text())
        if data["sha256"]!=row["sha256"] or retry["sha256"]!=row["sha256"] or data["refs"]!=ref:
            raise ValueError("Replay identity mismatch")
        with np.load(recovery/stage/(sid+".npz")) as n:
            scores=n["scores"]; p=n["prob"]
        result=recover_result(data["result"],scores,p,retry["decoded"],cfg,prior=prior,onset_scale=1.9)
        baseline.append((sid,result))
        refs.append(ref)
        if sid not in proposal_list:
            hidden=torch.from_numpy(np.load(cache_path(row)))
            alternatives=[proposals(l,scores,hidden,net,meta["vocab"],lookup) for l in result["lines"]]
            proposal_list[sid]=alternatives
            print(stage,sid,len(result["lines"]),sum(bool(x) for x in alternatives),
                  sum(len(x) for x in alternatives),flush=True)
    if not local.exists():
        save_json(dict(binding=binding,proposals=proposal_list),local)
    records=[(sid,result,ref,proposal_list[sid]) for (sid,result),ref in zip(baseline,refs,strict=True)]
    # Exact baseline gate against installed recovery benchmark.
    total=Counter()
    for _,r,ref,_ in records: total.update(score(r,ref))
    old=json.loads((recovery/(stage+"-recovery.json")).read_text())
    runs=[x for x in old["runs"] if x["config"]==cfg]
    if len(runs)!=1 or any(total[k]!=runs[0]["total"][k] for k in ("chars","errors","hit50","hit100","check","lines")):
        raise ValueError("Baseline differs from frozen quality benchmark")
    return records,binding


def evaluate(config, records, base):
    total=Counter(); per_song={}
    for sid,result,ref,alternatives in records:
        out=apply_proposals(result,alternatives,config)
        m=score(out,ref);total.update(m);per_song[sid]=m
    harm={sid: per_song[sid]["errors"]-old["errors"] for sid,old in base.items()}
    benefit={sid: per_song[sid]["hit100"]-old["hit100"] for sid,old in base.items()}
    return dict(config=config,total=dict(total),songs=per_song,
                harm_total=sum(max(0,v) for v in harm.values()),
                harmed_songs=sum(v>0 for v in harm.values()),
                worsened_hit_songs=sum(v<0 for v in benefit.values()),
                max_song_harm=max(0,max(harm.values())))


def eligible(r,total):
    m=r["total"]
    gain=total["errors"]-m["errors"]
    return (gain>0 and m["hit100"]>=total["hit100"] and m["hit50"]>=total["hit50"]
            and m["check"]==total["check"] and m["corrections"]>=2
            and r["max_song_harm"]<=3 and r["harm_total"]<=max(1,gain//2))


def settings(records):
    # Many threshold combinations make the exact same choices; deduplicate
    # before expensive metric evaluation. Validation data only.
    from .multipass import choose
    base={**DEFAULT}
    candidates=[]
    for d,p,ph,peak,e in itertools.product((1.,2.,4.,6.,8.),(0.,.5,1.),(-.25,0.,.5),
                                             (.08,.15),(1,2)):
        candidates.append({**base,"delta":d,"peak_delta":p,"phone":ph,"peak":peak,
                           "max_char_edits":e,"delete":False})
    for d,b,p,a,dup in itertools.product((3.,6.,10.),(.5,.65,.8),(.1,.2),(.25,.5,.75),(False,True)):
        candidates.append({**base,"substitute":False,"delete":True,"delete_delta":d,
                           "delete_blank":b,"delete_peak":p,"delete_active":a,"duplicate_only":dup})
    seen=set()
    for config in candidates:
        signature=tuple((p["index"],p["text"],p["kind"]) if p else None
                        for _,_,_,opts in records for o in opts for p in (choose(o,config),))
        if signature not in seen:
            seen.add(signature)
            yield config


def main(stage,root=OUTPUT,onset=ONSET,recovery=RECOVERY):
    root.mkdir(exist_ok=True,parents=True)
    torch.set_num_threads(2)
    frozen=root/"selected.json"
    if stage!="validation" and not frozen.is_file():
        raise ValueError("Select on validation first")
    with ComputeLock():
        records,binding=cases(stage,root,onset,recovery)
    base={sid:score(r,ref) for sid,r,ref,_ in records}
    total=Counter()
    for r in base.values():total.update(r)
    if stage=="validation":
        if frozen.exists():
            raise FileExistsError(frozen)
        trials=[]
        for c in settings(records):
            trials.append(evaluate(c,records,base))
        # Combine a few independently good substitution and deletion
        # policies only on validation, retain fixed one-edit safety.
        def rank(m): return (m["total"]["errors"],-m["total"]["hit100"],m["harm_total"],m["total"]["corrections"])
        subs=sorted((r for r in trials if r["config"]["substitute"]),key=rank)[:6]
        dels=sorted((r for r in trials if r["config"]["delete"]),key=rank)[:6]
        for s,d in itertools.product(subs,dels):
            c={**s["config"],**{k:v for k,v in d["config"].items()
                                if k.startswith("delete") or k=="duplicate_only"}}
            trials.append(evaluate(c,records,base))
        allowed=[r for r in trials if eligible(r,total)]
        best=min(allowed,key=rank) if allowed else None
        report=dict(stage=stage,binding=binding,base=dict(total),baseline_songs=base,
                    winner=best,eligible=len(allowed),trials=len(trials),
                    top=sorted(trials,key=rank)[:20])
        save_json(report,root/"validation.json")
        if best is not None:
            save_json(dict(version=VERSION,config=best["config"],validation=sha256(root/"validation.json"),
                           development_binding=binding),frozen)
        print("BASE",dict(total),"WINNER",best["total"] if best else None,
              "config",best["config"] if best else None,"eligible",len(allowed),"trials",len(trials),flush=True)
    else:
        selected=json.loads(frozen.read_text())
        if selected["validation"]!=sha256(root/"validation.json") or selected["version"]!=VERSION:
            raise ValueError("Frozen configuration changed")
        trial=evaluate(selected["config"],records,base)
        gate=eligible(trial,total) if stage=="test" else (
            trial["total"]["errors"]<=total["errors"] and trial["total"]["hit100"]>=total["hit100"]
            and trial["total"]["hit50"]>=total["hit50"] and trial["total"]["check"]==total["check"]
            and trial["max_song_harm"]<=1)
        save_json(dict(stage=stage,binding=binding,base=dict(total),baseline_songs=base,
                       selected=sha256(frozen),result=trial,gate=gate),root/(stage+".json"))
        print("BASE",dict(total),"NEW",trial["total"],"gate",gate,
              "harm",trial["harm_total"],"max",trial["max_song_harm"],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage",choices=("validation","test","legacy-test"))
    p.add_argument("--root",type=Path,default=OUTPUT)
    p.add_argument("--onset-root",type=Path,default=ONSET)
    p.add_argument("--recovery-root",type=Path,default=RECOVERY)
    a=p.parse_args()
    main(a.stage,a.root,a.onset_root,a.recovery_root)
