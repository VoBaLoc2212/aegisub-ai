"""Robust continuation of the local Romaji CTC checkpoint.

Only cached acoustic features and pinned train labels update weights. Validation
references select the checkpoint, never enter the optimizer. No audio or model
downloads occur. Output is always a new candidate.
"""
import argparse
import math
import random
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from ..backend.manager import ComputeLock
from ..checkpoints import (check_source, history_target, label_digest, provenance,
                           save_candidate, save_json, sha256, validate_candidate)
from ..v2.features import inventory
from ..v2.network import NC, NV, labels
from ..v2.units import latin
from .encoder import CACHE, cache_path
from .sequence_train import VERSION, edit, greedy, load_sequence
from .train import objective, supervision

ROOT = Path("outputs/onset-v1")
DEST = Path("outputs/priority-v1/recognition")
SOURCE = ROOT / "ctc.pt"


def spans(lines):
    """Split long phrases on unit boundaries without consuming neighboring units."""
    groups = []
    for line in lines:
        group = []
        for unit in (u for u in line["units"] if u["kind"] == "text"):
            if group and unit["end_cs"] - group[0]["start_cs"] > 1250:
                groups.append(group)
                group = []
            group.append(unit)
        if group:
            groups.append(group)
    return groups


def collect(root, source_meta, cache_dir):
    rows = inventory(root)
    snap = provenance(rows)
    check_source(source_meta, rows, snap)
    lookup = {u: i for i, u in enumerate(source_meta["vocab"])}
    seen = {"train": [], "validation": []}
    for row in rows:
        if row["split"] not in seen:
            continue
        x = torch.from_numpy(np.load(cache_path(row, cache_dir), mmap_mode="c"))
        ls = labels(row, label_digest(snap, row))
        y = supervision(ls, len(x), lookup)
        groups = spans(ls)
        for k, g in enumerate(groups):
            a, b = g[0]["start_cs"]//2, (g[-1]["end_cs"]+1)//2
            # A brief context may reach up to the preceding/next unit boundary,
            # but not introduce a different lyric into the CTC target.
            low = max(0, (groups[k-1][-1]["end_cs"]+1)//2 if k else 0)
            high = min(len(x), groups[k+1][0]["start_cs"]//2 if k+1 < len(groups) else len(x))
            # Some original line records overlap. Keep the true supervised
            # segment intact; restrict only added context in that case.
            low, high = min(a, low), max(b, high)
            t = [lookup.get(latin(u["label"]), 0) for u in g]
            if b-a+12 < 2*len(t) or not t:
                continue
            seen[row["split"]].append((x, y, t, a, b, low, high))
    return seen, snap


def crop(item, rng=None):
    x, y, t, a, b, low, high = item
    if rng is not None:
        # Train on variable phrase boundary context; retaining target unit
        # chronology prevents training with a known contradictory transcript.
        left = rng.randint(0, 18)
        right = rng.randint(0, 18)
        start, stop = max(low, a-left), min(high, b+right)
    else:
        # Frozen validation matches the historical 120 ms context.
        start, stop = max(0, a-6), min(len(x), b+6)
    if stop-start < 2*len(t):
        start, stop = max(0, a-6), min(len(x), b+6)
    if stop-start < 2*len(t):
        return None
    return x[start:stop], y[start:stop], t


def character_cost(vocab):
    """Cost of an erroneous unit in character edit distance (bounded)."""
    return torch.tensor([[min(1., edit(a,b)/max(1,len(a))) if i and j
                          else float(i!=j) for j,b in enumerate(vocab)]
                         for i,a in enumerate(vocab)], dtype=torch.float32)


def character_aux(logits, y, costs):
    weights = y[...,6].float() * (y[...,5]>0)
    probs = logits.float().softmax(-1)
    expected = (probs * costs[y[...,5].long()]).sum(-1)
    return (weights*expected).sum()/weights.sum().clamp_min(1)


def text_ids(ids, vocab):
    return "".join(vocab[i] if i else "?" for i in ids)


def batches(items, rng=None):
    crops = [crop(i,rng) for i in items]
    crops = sorted((x for x in crops if x is not None), key=lambda q:len(q[0]))
    bs = [crops[i:i+12] for i in range(0,len(crops),12)]
    if rng is not None:
        rng.shuffle(bs)
    return bs


def train(root=ROOT, source=SOURCE, dest=DEST/"robust-ctc.pt", epochs=12, seed=97,
          cache_dir=CACHE, device=None, transcript_batches=None, paired_cache=None):
    out = validate_candidate(dest)
    history = history_target(out)
    if epochs<1:
        raise ValueError("Positive epochs required")
    torch.manual_seed(seed)
    rng=random.Random(seed)
    torch.set_num_threads(3)
    device=device or ("cuda" if torch.cuda.is_available() else "cpu")
    net, meta=load_sequence(source,device)
    vocab=meta["vocab"]; blank=len(vocab)
    sets,snapshot=collect(root,meta,cache_dir)
    if paired_cache is not None:
        paired, other = collect(root,meta,paired_cache)
        if other != snapshot:
            raise ValueError("Different paired dataset")
        for name in sets:
            if len(sets[name]) != len(paired[name]):
                raise ValueError("Incomplete paired features")
            sets[name].extend(paired[name])
    if not all(sets.values()):
        raise ValueError("Missing train or validation")
    extra = transcript_batches(meta, vocab) if transcript_batches else []
    if meta.get("recognition_only") and not extra:
        raise ValueError("The transcript-only training source must be verified")
    costs=character_cost(vocab).to(device)
    opt=torch.optim.AdamW([
        {"params":list(net.block.parameters())+list(net.norm.parameters()),"lr":8e-6},
        {"params":list(net.reduce.parameters())+list(net.local.parameters())+list(net.out.parameters()),"lr":1e-4},
        {"params":net.blank.parameters(),"lr":2e-4}],weight_decay=.01)
    if paired_cache is not None:
        for group in opt.param_groups:
            group["lr"] *= .35
    criterion=nn.CTCLoss(blank=blank,reduction="mean",zero_infinity=True)
    scheduler=torch.optim.lr_scheduler.CosineAnnealingLR(opt,epochs,eta_min=2e-6)
    out.parent.mkdir(parents=True,exist_ok=True)
    print("TRAIN",device,len(sets["train"]),"VALIDATION",len(sets["validation"]),flush=True)
    def step(batch,training):
        xx,yy,tt=zip(*batch)
        lengths=torch.tensor([len(x) for x in xx],dtype=torch.long)
        tl=torch.tensor([len(t) for t in tt],dtype=torch.long)
        x=nn.utils.rnn.pad_sequence(xx,batch_first=True).to(device,dtype=torch.float32)
        y=nn.utils.rnn.pad_sequence(yy,batch_first=True).to(device) if yy[0] is not None else None
        labels_flat=torch.tensor([u for t in tt for u in t],dtype=torch.long,device=device)
        # Jitter rather than perturbing the underlying local feature cache.
        if training:
            x=x+torch.randn_like(x)*.015
        with torch.autocast(device_type=device,dtype=torch.bfloat16,enabled=device=="cuda"):
            z=net(x)
        logits=net.ctc(z).float().log_softmax(-1)
        loss=criterion(logits.transpose(0,1),labels_flat,lengths,tl)
        if training and y is not None:
            unit_logits=z[...,NV+NC:-4]
            loss=loss+.3*objective(z[...,:-1],y)+.15*character_aux(unit_logits,y,costs)
        if not torch.isfinite(loss):
            raise ValueError("Non-finite loss")
        if training:return loss
        tokens=[greedy(v[:int(n)],blank) for v,n in zip(logits.detach().cpu(),lengths)]
        ref=[text_ids(t,vocab) for t in tt]; pred=[text_ids(t,vocab) for t in tokens]
        return sum(edit(r,p) for r,p in zip(ref,pred)),sum(map(len,ref)),sum(edit(t,p) for t,p in zip(tt,tokens)),sum(tl).item()
    def evaluate():
        net.eval(); total=[0,0,0,0]
        with torch.inference_mode():
            for batch in batches(sets["validation"]):
                for i,v in enumerate(step(batch,False)):total[i]+=v
        return {"char_error":total[0]/total[1],"chars":total[1],"unit_error":total[2]/total[3],"units":total[3]}
    baseline=evaluate()
    print("VALIDATION_BASELINE",baseline,flush=True)
    hist=[dict(epoch=0,**baseline)]
    best=math.inf;start=time.monotonic()
    for epoch in range(1,epochs+1):
        net.train(); cost=[]
        schedule = batches(sets["train"],rng)
        if extra:
            schedule.extend(extra)
            rng.shuffle(schedule)
        for batch in schedule:
            opt.zero_grad(set_to_none=True)
            loss=step(batch,True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(),1.)
            opt.step()
            cost.append(loss.detach())
        scheduler.step()
        report=dict(epoch=epoch,train=float(torch.stack(cost).mean()),**evaluate(),seconds=round(time.monotonic()-start,1))
        hist.append(report);print(report,flush=True)
        if report["char_error"]<best:
            first=not math.isfinite(best);best=report["char_error"]
            save_candidate(dict(meta,version=VERSION,state={k:v.detach().cpu() for k,v in net.state_dict().items()},
                 epoch=epoch,parent_epoch=meta["epoch"],parent_sha256=sha256(source),
                 seed=seed,validation_unit_error=report["unit_error"],validation_character_error=best,
                 manifest=snapshot["manifest_sha256"],provenance=snapshot,
                 training_method="context-jitter+character-risk" + ("+transcript-ctc" if extra else "") + ("+paired-foreground" if paired_cache is not None else "")),out,first=first)
        save_json(hist,history,first=epoch==1)
    return out


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=ROOT)
    parser.add_argument("--source",type=Path,default=SOURCE)
    parser.add_argument("--dest",type=Path,default=DEST/"robust-ctc.pt")
    parser.add_argument("--epochs",type=int,default=12)
    args=parser.parse_args()
    with ComputeLock():
        train(args.root,args.source,args.dest,args.epochs)
