"""Train singing activity on the 90-song development partition only."""
import argparse
import math
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F

from ..checkpoints import provenance, label_digest, validate_candidate, save_candidate, save_json
from .features import inventory
from .network import labels
from .onset_train import base_cache
from .vad import VERSION, VocalActivity, targets


def fit(root, output, extra=None, epochs=10, seed=73):
    output = validate_candidate(output)
    history = validate_candidate(output.with_suffix(".history.json"))
    if epochs < 1:
        raise ValueError("Positive epochs required")
    torch.set_num_threads(4)
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    rows = inventory(root)
    snapshot = provenance(rows)
    sets = {"train": [], "validation": []}
    for r in rows:
        if r["split"] not in sets:
            continue
        x = np.load(base_cache(r,extra), mmap_mode="r")
        ls = labels(r,label_digest(snapshot,r))
        y = targets(ls,len(x))
        # Annotation spans are the strong supervision. Outside annotated lines,
        # partial references are weak negatives rather than known silence.
        mask = np.full(len(x), .2 if not r.get("pilot") else 1., dtype=np.float32)
        for line in ls:
            mask[max(0,line["start_cs"]//2-20):min(len(x),line["end_cs"]//2+20)] = 1
        if y.mean()>.8:
            mask[:] = 1
        stride = 8 if r["split"]=="train" else 4
        positions = np.arange(int(rng.integers(stride)),len(x),stride)
        sets[r["split"]].append((torch.from_numpy(np.array(x[positions],dtype=np.float32)),
                                 torch.from_numpy(y[positions]),torch.from_numpy(mask[positions])))
    train,valid = [tuple(torch.cat(xs) for xs in zip(*sets[s])) for s in ("train","validation")]
    net=VocalActivity()
    std,mean=torch.std_mean(train[0],0)
    net.mean.copy_(mean);net.scale.copy_(std.clamp_min(.01))
    device="cuda" if torch.cuda.is_available() else "cpu"
    net.to(device)
    opt=torch.optim.AdamW(net.parameters(),lr=.001)
    best=math.inf; records=[]
    for epoch in range(1,epochs+1):
        net.train(); costs=[]
        for idx in torch.randperm(len(train[0])).split(2048):
            x,y,w=(z[idx].to(device) for z in train)
            opt.zero_grad(set_to_none=True)
            loss=(F.binary_cross_entropy_with_logits(net(x),y,reduction="none")*w).sum()/w.sum()
            loss.backward();opt.step();costs.append(float(loss.detach()))
        net.eval()
        with torch.inference_mode():
            losses,total=0.,0.
            for x,y,w in zip(*(z.split(4096) for z in valid)):
                x,y,w=(z.to(device) for z in (x,y,w))
                losses+=float((F.binary_cross_entropy_with_logits(net(x),y,reduction="none")*w).sum())
                total+=float(w.sum())
        score=losses/total
        records.append(dict(epoch=epoch,train=float(np.mean(costs)),validation=score))
        print(epoch,records[-1],flush=True)
        if score<best:
            save_candidate(dict(version=VERSION,state={k:v.cpu() for k,v in net.state_dict().items()},
                                epoch=epoch,validation=score,provenance=snapshot,
                                manifest=snapshot["manifest_sha256"],seed=seed,
                                used=[r["sha256"] for r in rows if r["split"]!="test"],
                                groups=[str(r["group"]) for r in rows if r["split"]!="test"]),
                           output,first=not math.isfinite(best))
            best=score
    save_json(records,history)


if __name__=="__main__":
    from ..backend.manager import ComputeLock
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--extra-cache",type=Path)
    p.add_argument("--epochs",type=int,default=10)
    args=p.parse_args()
    with ComputeLock():
        fit(args.root,args.output,args.extra_cache,args.epochs)
