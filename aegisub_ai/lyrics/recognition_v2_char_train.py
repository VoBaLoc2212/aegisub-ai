"""Validation-only character CTC continuation for local acoustic features.

No new source media or weights are downloaded. This is an experimental
alternative to the unit recognizer; the existing installed CTC is untouched.
"""
import argparse
from collections import Counter
import json
import math
import random
from pathlib import Path
import string
import time

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from ..backend.manager import ComputeLock
from ..checkpoints import PROJECT, history_target, save_candidate, save_json, sha256, validate_candidate
from ..v2.network import NC,NV,labels
from ..v2.units import latin
from .encoder import CACHE,DIM,REVISION,cache_path
from .recognition_v2_eval import cer_distance
from .recognition_v2_train import DEST,ROOT,SOURCE,spans
from .sequence_train import load_sequence,greedy

ALPHABET=string.ascii_lowercase
INDEX={ch:i for i,ch in enumerate(ALPHABET)}
BLANK=len(ALPHABET)
VERSION="romaji-character-ctc-exp-v1"
CHAR_DEST=DEST/"char-ctc.pt"


def local_path(path):
    path=Path(path).resolve()
    if not path.is_relative_to(PROJECT.resolve()):
        raise ValueError("Character experiment path escapes local workspace")
    return path


def development_rows(root,meta,split):
    # Parse manifest identity only; do not access any test WAV/labels/cache.
    if split not in ("train","validation"):
        raise ValueError("Character experiment is development-only")
    root=local_path(root)
    path=local_path(root/"manifest.json")
    digest=sha256(path)
    snap=meta["provenance"]
    if digest!=meta["manifest"] or digest!=snap["manifest_sha256"]:
        raise ValueError("Source manifest differs")
    records=json.loads(path.read_text(encoding="utf-8-sig"))
    known={str(r["id"]):r for r in snap["splits"][split]}
    chosen=[r for r in records if r["split"]==split]
    if set(known)!={str(r["id"]) for r in chosen}:
        raise ValueError("Development partition differs")
    for r in chosen:
        old=known[str(r["id"])]
        wav=local_path(root/r["wav"].replace(chr(92),"/"))
        label=local_path(wav.with_suffix(".labels.jsonl"))
        if (not wav.is_relative_to(root) or r["sha256"]!=old["audio"] or
            str(r["group"])!=old["group"] or sha256(wav)!=old["audio"] or
            sha256(label)!=old["labels"]):
            raise ValueError("Changed development references")
        yield {**r,"path":wav,"manifest_sha256":digest},old["labels"]


class CharacterRecognizer(nn.Module):
    def __init__(self,parent):
        super().__init__()
        self.block=parent.block
        self.norm=parent.norm
        self.reduce=parent.reduce
        self.local=parent.local
        self.head=nn.Sequential(parent.out[0],nn.Linear(256,BLANK+1))
        # Initialize character emissions from relevant unit classifier rows;
        # retain the parent blank evidence as the starting blank logit.
        w=parent.out[1].weight.detach()
        b=parent.out[1].bias.detach()
        with torch.no_grad():
            for i,c in enumerate(ALPHABET):
                ids=[NV+NC+j for j,u in enumerate(parent._character_vocab) if j and c in u]
                if ids:
                    self.head[1].weight[i].copy_(w[ids].mean(0))
                    self.head[1].bias[i].copy_(b[ids].mean())
            self.head[1].weight[BLANK].copy_((parent.blank.weight.detach() @ w)[0])
            self.head[1].bias[BLANK].copy_((parent.blank.weight.detach() @ b[:,None])[0,0]+parent.blank.bias.detach()[0])

    def forward(self,x):
        h=self.reduce(self.norm(self.block(x)))
        return self.head(h+self.local(h.transpose(1,2)).transpose(1,2))


def init_model(parent_path,device):
    parent,meta=load_sequence(local_path(parent_path),"cpu")
    parent._character_vocab=meta["vocab"]
    return CharacterRecognizer(parent).to(device),meta


def load_character(path,parent_path,device="cpu"):
    p=local_path(path); parent_path=local_path(parent_path)
    meta=torch.load(p,map_location="cpu",weights_only=True)
    if (meta["version"]!=VERSION or meta["base"]!=REVISION or meta["alphabet"]!=ALPHABET or
        meta["parent_sha256"]!=sha256(parent_path)):
        raise ValueError("Incompatible experimental character checkpoint")
    net,parent=init_model(parent_path,"cpu")
    if meta["provenance"]!=parent["provenance"]:
        raise ValueError("Parent split mismatch")
    net.load_state_dict(meta["state"])
    return net.eval().to(device),meta


def minimum_frames(target):
    return len(target)+sum(x==y for x,y in zip(target,target[1:]))


def crop(item,rng=None):
    x,ids,a,b,low,high=item
    if rng is None:
        start,stop=max(0,a-6),min(len(x),b+6)
    else:
        start,stop=max(low,a-rng.randint(0,18)),min(high,b+rng.randint(0,18))
    if stop-start<minimum_frames(ids):
        start,stop=max(0,a-6),min(len(x),b+6)
    if stop-start<minimum_frames(ids):
        return None
    return x[start:stop],ids


def collect(root,meta,split,cache_dir):
    items=[]; lexicon=Counter(); omitted=Counter()
    for r,digest in development_rows(root,meta,split):
        x=torch.from_numpy(np.load(local_path(cache_path(r,local_path(cache_dir)))))
        ls=labels(r,digest)
        groups=spans(ls)
        for k,g in enumerate(groups):
            units=[latin(u["label"]) for u in g]
            text="".join(units)
            ids=[INDEX[c] for c in text]
            a,b=g[0]["start_cs"]//2,(g[-1]["end_cs"]+1)//2
            low=max(0,(groups[k-1][-1]["end_cs"]+1)//2 if k else 0)
            high=min(len(x),groups[k+1][0]["start_cs"]//2 if k+1<len(groups) else len(x))
            item=(x,ids,a,b,min(a,low),max(b,high))
            if not ids or crop(item) is None:
                omitted.update(segments=1,chars=len(ids))
                continue
            items.append(item)
            if split=="train":lexicon.update(u for u in units if u)
    return items,lexicon,dict(omitted)


def batches(items,rng=None):
    xs=[crop(i,rng) for i in items]
    xs=sorted((x for x in xs if x is not None),key=lambda q:len(q[0]))
    bs=[xs[i:i+12] for i in range(0,len(xs),12)]
    if rng is not None:rng.shuffle(bs)
    return bs


def train(root=ROOT,parent_path=SOURCE,dest=CHAR_DEST,epochs=15,seed=103,
          cache_dir=CACHE,device=None):
    out=validate_candidate(local_path(dest));histpath=history_target(out)
    if epochs<1:raise ValueError("Positive epoch count required")
    torch.manual_seed(seed);rng=random.Random(seed);torch.set_num_threads(4)
    device=device or ("cuda" if torch.cuda.is_available() else "cpu")
    net,meta=init_model(parent_path,device)
    trainset,lexicon,omitted=collect(root,meta,"train",cache_dir)
    valid,_,val_omitted=collect(root,meta,"validation",cache_dir)
    print("TRAIN",device,len(trainset),"validation",len(valid),"omitted",omitted,val_omitted,flush=True)
    opt=torch.optim.AdamW([
        {"params":list(net.block.parameters())+list(net.norm.parameters()),"lr":1.5e-5},
        {"params":list(net.reduce.parameters())+list(net.local.parameters()),"lr":3e-4},
        {"params":list(net.head.parameters()),"lr":8e-4}],weight_decay=.01)
    scheduler=torch.optim.lr_scheduler.CosineAnnealingLR(opt,epochs,eta_min=5e-6)
    criterion=nn.CTCLoss(blank=BLANK,reduction="mean",zero_infinity=True)
    def step(batch,training):
        xx,tt=zip(*batch)
        lengths=torch.tensor([len(x) for x in xx],dtype=torch.long)
        tl=torch.tensor([len(t) for t in tt],dtype=torch.long)
        x=nn.utils.rnn.pad_sequence(xx,batch_first=True).to(device,dtype=torch.float32)
        target=torch.tensor([c for t in tt for c in t],dtype=torch.long,device=device)
        if training:x=x+torch.randn_like(x)*.01
        with torch.autocast(device_type=device,dtype=torch.bfloat16,enabled=device=="cuda"):
            logits=net(x).float().log_softmax(-1)
        loss=criterion(logits.transpose(0,1),target,lengths,tl)
        if not torch.isfinite(loss):raise ValueError("Character CTC diverged")
        if training:return loss
        pred=[greedy(v[:int(n)],BLANK) for v,n in zip(logits.detach().cpu(),lengths)]
        ref=["".join(ALPHABET[i] for i in t) for t in tt]
        hyp=["".join(ALPHABET[i] for i in t) for t in pred]
        return sum(cer_distance(r,h) for r,h in zip(ref,hyp)),sum(map(len,ref)),sum(map(len,hyp))
    def evaluate():
        net.eval();total=np.zeros(3,dtype=int)
        with torch.inference_mode():
            for b in batches(valid):total+=step(b,False)
        return dict(errors=int(total[0]),chars=int(total[1]),predicted_chars=int(total[2]),cer=float(total[0]/total[1]))
    history=[dict(epoch=0,**evaluate())];print(history[0],flush=True)
    best=math.inf;start=time.monotonic()
    for epoch in range(1,epochs+1):
        net.train();cost=[]
        for batch in batches(trainset,rng):
            opt.zero_grad(set_to_none=True);loss=step(batch,True)
            loss.backward();torch.nn.utils.clip_grad_norm_(net.parameters(),1.)
            opt.step();cost.append(loss.detach())
        scheduler.step()
        record=dict(epoch=epoch,train=float(torch.stack(cost).mean()),**evaluate(),
                    seconds=round(time.monotonic()-start,1))
        history.append(record);print(record,flush=True)
        if record["cer"]<best:
            first=not math.isfinite(best);best=record["cer"]
            save_candidate(dict(version=VERSION,base=REVISION,alphabet=ALPHABET,epoch=epoch,
                 parent_sha256=sha256(local_path(parent_path)),manifest=meta["manifest"],
                 provenance=meta["provenance"],used=meta["used"],groups=meta["groups"],
                 development_only=True,lexicon=dict(lexicon),seed=seed,
                 oracle_validation=record,omitted_train=omitted,omitted_validation=val_omitted,
                 state={k:v.detach().cpu() for k,v in net.state_dict().items()}),out,first=first)
        save_json(history,histpath,first=epoch==1)
    return out


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--epochs",type=int,default=15)
    p.add_argument("--dest",type=Path,default=CHAR_DEST)
    a=p.parse_args()
    with ComputeLock():train(dest=a.dest,epochs=a.epochs)
