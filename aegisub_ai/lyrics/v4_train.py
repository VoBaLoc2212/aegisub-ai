"""Candidate-only staged training of Singing V4 (character CTC + timing heads)."""
import argparse
from dataclasses import dataclass
import hashlib
import json
import math
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn

from ..backend.manager import ComputeLock
from ..checkpoints import label_digest, save_candidate, save_json, sha256
from ..v2.network import labels
from ..workspace_guard import PROJECT, inside
from .encoder import CACHE, DIM, REVISION, cache_path
from .foreground import CACHE as FOREGROUND, RUN
from .recognition_v2_train import spans
from .v4_model import (SingingV4, VERSION, CHARS, BLANK, encode_text,
                       greedy_text, minimum_frames, timing_targets, timing_loss,
                       load_model)
from .v4_data import load_corpus, augment_clip, timing_weight

PARENT=RUN/"ctc.pt"


@dataclass
class Clip:
    x: torch.Tensor
    y: torch.Tensor | None
    ids: list
    a: int
    b: int
    lo: int
    hi: int
    row: str


def cache_view(r, cache_dir):
    path=inside(PROJECT,cache_path(r,cache_dir))
    if not path.is_file():
        raise FileNotFoundError(f"Missing staged features: {path}")
    mem=np.load(path,mmap_mode="c")
    if mem.ndim!=2 or mem.shape[1]!=DIM or not np.isfinite(mem).all():
        raise ValueError(f"Incorrect feature cache for {r['id']}")
    return torch.from_numpy(mem),sha256(path)


def collect(parent):
    rows,snapshot,extra=load_corpus(parent=parent)
    parts={"train":[],"validation":[]}
    identities=[]
    omitted={k:{"clips":0,"characters":0} for k in parts}
    for r in rows:
        if r["split"] not in parts:
            continue
        x,h=cache_view(r,CACHE)
        fg,hfg=cache_view(r,FOREGROUND)
        if len(x)!=len(fg) or abs(len(x)-float(r["audio_seconds"])*50)>2:
            raise ValueError(f"Clock mismatch for {r['id']}")
        identities.append(dict(id=str(r["id"]),split=r["split"],mixed=h,foreground=hfg))
        ls=labels(r,label_digest(snapshot,r))
        y=timing_targets(ls,len(x))
        if r["split"]=="train":
            weight=timing_weight(r)
            y[:,4:6]*=weight
        groups=spans(ls)
        for k,g in enumerate(groups):
            a=max(0,g[0]["start_cs"]//2)
            b=min(len(x),(g[-1]["end_cs"]+1)//2)
            lo=max(0,(groups[k-1][-1]["end_cs"]+1)//2 if k else 0)
            hi=min(len(x),groups[k+1][0]["start_cs"]//2 if k+1<len(groups) else len(x))
            lo,hi=min(a,lo),max(b,hi)
            ids=encode_text([u["label"] for u in g])
            if not ids or min(hi,b+6)-max(lo,a-6)<minimum_frames(ids):
                omitted[r["split"]]["clips"]+=2
                omitted[r["split"]]["characters"]+=2*len(ids)
                # Stage B can still use trustworthy timing from a CTC-impossible
                # clip; omit its transcript from recognition.
                ids=[]
            if b<=a:
                continue
            for view in (x,fg):
                parts[r["split"]].append(Clip(view,y,ids,a,b,lo,hi,str(r["id"])))
    # Transcript-only recording: no per-frame timings, counts, or pseudo labels.
    wav=inside(PROJECT,extra["wav"])
    transcripts=inside(PROJECT,extra["transcripts"])
    x,h=cache_view(extra,CACHE)
    fg,hfg=cache_view(extra,FOREGROUND)
    if len(x)!=len(fg) or abs(len(x)-float(extra["audio_seconds"])*50)>2:
        raise ValueError("Transcript-only clock mismatch")
    identities.append(dict(id=str(extra["id"]),split="train",mixed=h,foreground=hfg))
    n_extra=0
    for s in transcripts.read_text(encoding="utf8").splitlines():
        row=json.loads(s)
        a=max(0,row["clip_start_cs"]//2)
        b=min(len(x),(row["clip_end_cs"]+1)//2)
        ids=encode_text(row["units"])
        if not ids or b-a<minimum_frames(ids):
            omitted["train"]["clips"]+=2
            omitted["train"]["characters"]+=2*len(ids)
            continue
        for view in (x,fg):
            parts["train"].append(Clip(view,None,ids,a,b,a,b,str(extra["id"])))
            n_extra+=1
    if not n_extra or not all(parts.values()):
        raise ValueError("Missing training data")
    extra_identity=dict(audio=sha256(wav),group=str(extra["group"]),transcript=sha256(transcripts))
    return parts, rows, snapshot, extra_identity, identities, omitted, n_extra


def crop(item,rng=None):
    if rng is None:
        a,b=max(item.lo,item.a-6),min(item.hi,item.b+6)
    else:
        a,b=max(item.lo,item.a-int(rng.integers(0,13))),min(item.hi,item.b+int(rng.integers(0,13)))
    if b-a<minimum_frames(item.ids):
        a,b=max(item.lo,item.a-6),min(item.hi,item.b+6)
    x=item.x[a:b]
    y=item.y[a:b] if item.y is not None else None
    if rng is not None:
        speed=float(rng.choice([.9,.95,1.,1.,1.,1.05,1.1]))
        if len(x)/speed<minimum_frames(item.ids)+1:
            speed=1.
        noise=float(rng.choice([0.,0.,.012,.02]))
        gain=float(rng.choice([.96,1.,1.,1.04]))
        x,y=augment_clip(x,y,rng,split="train",speed=speed,noise_std=noise,gain=gain)
    return x,y,item.ids


def batches(items,rng=None,batch_size=24):
    chosen=sorted(items,key=lambda q:q.b-q.a)
    bs=[chosen[i:i+batch_size] for i in range(0,len(chosen),batch_size)]
    if rng is not None:
        rng.shuffle(bs)
    return bs


def cer_distance(a,b):
    # Bit-vector Levenshtein. Characters only, no unknown-token placeholders.
    if not a:return len(b)
    matches={}
    for i,ch in enumerate(a):matches[ch]=matches.get(ch,0)|(1<<i)
    mask=(1<<len(a))-1; high=1<<(len(a)-1)
    pv=mask; mv=0; score=len(a)
    for ch in b:
        eq=matches.get(ch,0); xv=eq|mv
        xh=(((eq&pv)+pv)^pv)|eq
        ph=mv|~(xh|pv); mh=pv&xh
        score+=int(bool(ph&high))-int(bool(mh&high))
        ph=(ph<<1)|1; mh<<=1
        pv=(mh|~(xv|ph))&mask; mv=(ph&xv)&mask
    return score


def train(output,epochs_a=4,epochs_b=3,epochs_c=3,seed=931,device="cuda",
          batch_size=24,resume=None):
    out=inside(PROJECT,output)
    if not out.is_relative_to(PROJECT/"outputs") or out.exists():
        raise ValueError("Select an unused experiment directory under outputs/")
    if device not in ("cpu","cuda") or (device=="cuda" and not torch.cuda.is_available()):
        raise ValueError("Requested device unavailable")
    if min(epochs_a,epochs_b,epochs_c)<1 or not 1<=batch_size<=64:
        raise ValueError("Positive epochs and valid batch size required")
    torch.manual_seed(seed)
    torch.set_num_threads(4)
    if device=="cuda":
        torch.backends.cudnn.allow_tf32=True
        torch.set_float32_matmul_precision("high")
    rng=np.random.default_rng(seed)
    parent_path=inside(PROJECT,PARENT)
    pm=torch.load(parent_path,map_location="cpu",weights_only=True)
    parts,rows,snapshot,extra,feature_id,omitted,n_extra=collect(pm)
    metadata=dict(version=VERSION,base=REVISION,alphabet=CHARS,seed=seed,
                  parent_sha256=sha256(parent_path),provenance=snapshot,
                  manifest=snapshot["manifest_sha256"],recognition_only=extra,
                  feature_sha256=feature_id,
                  used=[r["sha256"] for r in rows if r["split"]!="test"]+[extra["audio"]],
                  groups=[str(r["group"]) for r in rows if r["split"]!="test"]+[extra["group"]])
    # Always start a fresh optimizer. Starting a new run from a compatible
    # candidate is explicit continuation, not exact optimizer crash recovery.
    stages=[("A",epochs_a,.0005),("B",epochs_b,.002),("C",epochs_c,.00012)]
    if resume:
        source=inside(PROJECT,resume)
        net,old=load_model(source,device)
        for k in ("parent_sha256","provenance","recognition_only","feature_sha256","alphabet","base"):
            if old.get(k)!=metadata[k]:
                raise ValueError(f"Resume provenance mismatch: {k}")
        metadata["resume_sha256"]=sha256(source)
        metadata["resume_from_stage"]=old.get("stage")
        stages=[("C",epochs_c,.00012)]
    else:
        net=SingingV4().initialize(parent_path).to(device)
    out.mkdir(parents=True,exist_ok=False)
    summary=dict({k:v for k,v in metadata.items() if k not in ("used","groups")},
                 source_clips={k:len(v) for k,v in parts.items()},
                 transcript_only_clips=n_extra,ctc_omitted=omitted,
                 stages=[dict(stage=s,epochs=e,learning_rate=lr) for s,e,lr in stages],
                 optimizer_reset_on_resume=True,
                 augmentations={"feature_speed":[.9,1.1],"feature_noise_std":[0,.02],
                                "feature_gain":[.96,1.04],"validation_augmented":False})
    save_json(summary,out/"manifest.json")
    print("Device",device,"clips",summary["source_clips"],"CTC omitted",omitted,
          "transcript-only",n_extra,flush=True)
    crit=nn.CTCLoss(blank=BLANK,reduction="mean",zero_infinity=True)
    history=[]
    start=time.monotonic()

    def step(batch,stage,training):
        items=[crop(q,rng if training else None) for q in batch]
        xx,yy,tt=zip(*items)
        lengths=torch.tensor([len(x) for x in xx],dtype=torch.long)
        x=nn.utils.rnn.pad_sequence(xx,batch_first=True).to(device,dtype=torch.float32)
        y=nn.utils.rnn.pad_sequence([v if v is not None else torch.zeros(len(z),6) for v,z in zip(yy,xx)],batch_first=True).to(device)
        with torch.autocast(device_type=device,dtype=torch.bfloat16,enabled=device=="cuda"):
            got=net(x)
        logits=got["char_logits"].float()
        indices=[i for i,t in enumerate(tt) if t and len(xx[i])>=minimum_frames(t)]
        if indices:
            targets=torch.tensor([i for ix in indices for i in tt[ix]],dtype=torch.long,device=device)
            lt=torch.tensor([len(tt[ix]) for ix in indices],dtype=torch.long)
            ctc=crit(logits[indices].log_softmax(-1).transpose(0,1),targets,lengths[indices],lt)
        else:
            ctc=logits.sum()*0.
        tloss,components=timing_loss(got,y)
        value=ctc if stage=="A" else tloss if stage=="B" else ctc+.45*tloss
        if not torch.isfinite(value):
            raise ValueError("Nonfinite training loss")
        if training:
            return value
        predictions=logits.detach().cpu()
        errs=sum(cer_distance("".join(CHARS[c] for c in tt[i]),greedy_text(predictions[i,:int(lengths[i])])) for i in indices)
        nchars=sum(len(tt[i]) for i in indices)
        return dict(ctc=float(ctc),timing=float(tloss),vad=float(components[0]),
                    onset=float(components[1]),offset=float(components[2]),
                    duration=float(components[3]),errors=errs,characters=nchars)

    selected={}
    for stage,epochs,lr in stages:
        net.set_stage(stage)
        opt=torch.optim.AdamW([p for p in net.parameters() if p.requires_grad],lr=lr,weight_decay=.01)
        schedule=torch.optim.lr_scheduler.CosineAnnealingLR(opt,epochs,eta_min=lr*.15)
        tr=[p for p in parts["train"] if (p.y is not None if stage=="B" else bool(p.ids) if stage=="A" else bool(p.ids) or p.y is not None)]
        best=math.inf
        path=out/("stage_"+stage.lower()+".pt")
        for epoch in range(1,epochs+1):
            net.train()
            if stage=="B":
                # Freeze recognition representation including dropout when the
                # timing head is trained independently.
                for name in ("reduce","local","adapter","head_norm","char"):
                    getattr(net,name).eval()
            costs=[]
            for batch in batches(tr,rng,batch_size):
                opt.zero_grad(set_to_none=True)
                loss=step(batch,stage,True)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(net.parameters(),1.)
                opt.step();costs.append(float(loss.detach()))
            schedule.step()
            net.eval()
            with torch.inference_mode():
                vals=[step(batch,stage,False) for batch in batches(parts["validation"],None,batch_size)]
            agg={k:float(np.mean([v[k] for v in vals])) for k in ("ctc","timing","vad","onset","offset","duration")}
            agg.update(errors=sum(v["errors"] for v in vals),characters=sum(v["characters"] for v in vals))
            if not agg["characters"]:
                raise ValueError("No validation characters")
            agg["cer"]=agg["errors"]/agg["characters"]
            score=agg["cer"] if stage=="A" else agg["timing"] if stage=="B" else agg["cer"]+.10*agg["timing"]
            item=dict(stage=stage,epoch=epoch,train=float(np.mean(costs)),
                      validation=agg,score=score,elapsed=round(time.monotonic()-start,2))
            history.append(item);print(item,flush=True)
            if score<best:
                payload={**metadata,"stage":stage,"epoch":epoch,"validation":agg,"score":score,
                         "state":{k:v.detach().cpu() for k,v in net.state_dict().items()}}
                save_candidate(payload,path,first=not math.isfinite(best))
                best=score
                selected[stage]=item
            save_candidate({**metadata,"stage":stage,"epoch":epoch,"validation":agg,"score":score,
                            "state":{k:v.detach().cpu() for k,v in net.state_dict().items()}},
                           out/"latest.pt",first=len(history)==1)
            save_json(history,out/"history.json",first=len(history)==1)
        net,checkpoint=load_model(path,device)
        print("Selected",stage,checkpoint["epoch"],checkpoint["validation"],flush=True)

    # Every stage checkpoint and final file is candidate-only. The final
    # model is the best joint-stage candidate selected on validation.
    final=torch.load(out/"stage_c.pt",map_location="cpu",weights_only=True)
    final["stage_selections"]=selected
    save_candidate(final,out/"model.pt",first=True)
    save_json(dict(selected=selected,checkpoint_sha256=sha256(out/"model.pt"),
                   model_bytes=(out/"model.pt").stat().st_size),out/"selected.json")
    print("MODEL",out/"model.pt",sha256(out/"model.pt"),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--epochs-a",type=int,default=4)
    p.add_argument("--epochs-b",type=int,default=3)
    p.add_argument("--epochs-c",type=int,default=3)
    p.add_argument("--seed",type=int,default=931)
    p.add_argument("--device",choices=("cuda","cpu"),default="cuda")
    p.add_argument("--batch-size",type=int,default=24)
    p.add_argument("--resume",type=Path)
    a=p.parse_args()
    with ComputeLock():
        train(a.output,a.epochs_a,a.epochs_b,a.epochs_c,a.seed,a.device,a.batch_size,a.resume)
