"""Continue the epoch-4 acoustic checkpoint with sequence-level CTC supervision."""
import argparse, math, random, time
from pathlib import Path
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from .encoder import ROOT,RUN,CACHE,REVISION,cache_path
from .model import Recognizer,load,sequence
from .train import supervision,objective
from ..checkpoints import candidate_path, check_source, label_digest, legacy_lineage, provenance, save_candidate, validate_candidate, history_target, save_json
from ..v2.features import inventory
from ..v2.network import NV,NC,labels
from ..v2.units import latin

VERSION="romaji-ctc-1"
class SequenceRecognizer(Recognizer):
    def __init__(self,count):
        super().__init__(count)
        self.blank=nn.Linear(count+NV+NC+3,1)
        nn.init.zeros_(self.blank.weight)
        nn.init.zeros_(self.blank.bias)
    def forward(self,x):
        z=super().forward(x)
        return torch.cat([z,self.blank(z)],-1)
    def ctc(self,z):
        return torch.cat([z[...,NV+NC:-4],z[...,-1:]],-1)

def load_sequence(path,device="cpu"):
    d=torch.load(path,map_location="cpu",weights_only=True)
    if d["version"]!=VERSION or d["base"]!=REVISION:raise ValueError("Invalid sequence checkpoint")
    net=SequenceRecognizer(len(d["vocab"]))
    net.load_state_dict(d["state"])
    return net.eval().to(device),d

def edit(a,b):
    p=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        q=[i]
        for j,y in enumerate(b,1):q.append(min(q[-1]+1,p[j]+1,p[j-1]+(x!=y)))
        p=q
    return p[-1]

def greedy(z,blank):
    ids=z.argmax(-1).tolist()
    return [v for i,v in enumerate(ids) if v!=blank and (i==0 or v!=ids[i-1])]

def train(epochs=8, *, root=ROOT, source=None, dest=None, cache_dir=CACHE, device=None, seed=73, progress=None, history_path=None, allow_legacy_source=False):
    out=validate_candidate(dest or candidate_path("lyrics-ctc"))
    history_path = history_target(out, history_path)
    if epochs < 1:
        raise ValueError("Epochs must be positive")
    torch.manual_seed(seed); random.seed(seed); torch.set_num_threads(4)
    device=device or ("cuda" if torch.cuda.is_available() else "cpu")
    if device not in ("cpu", "cuda") or (device == "cuda" and not torch.cuda.is_available()):
        raise ValueError("Requested training device is unavailable")
    source=source or RUN/"candidate.pt"
    source_meta=torch.load(source,map_location="cpu",weights_only=True)
    if source_meta["version"]==VERSION:
        net,meta=load_sequence(source)
        vocab=meta["vocab"]
    else:
        base,meta=load(source)
        vocab=meta["vocab"]
        net=SequenceRecognizer(len(vocab))
        missing,unexpected=net.load_state_dict(base.state_dict(),strict=False)
        assert set(missing)=={"blank.weight","blank.bias"} and not unexpected
    lookup={u:i for i,u in enumerate(vocab)}
    blank=len(vocab)
    net.to(device)
    samples={"train":[],"validation":[]}
    all_rows=inventory(root)
    snapshot=provenance(all_rows)
    check_source(meta, all_rows, snapshot, allow_legacy=allow_legacy_source)
    rows=[r for r in all_rows if r["split"] in samples]
    for r in rows:
        x=torch.from_numpy(np.load(cache_path(r, cache_dir)))
        ls=labels(r, label_digest(snapshot, r)); y=supervision(ls,len(x),lookup)
        # Split only at an observed unit boundary and include up to 120ms context.
        for line in ls:
            units=[u for u in line["units"] if u["kind"]=="text"]
            groups=[]
            for u in units:
                if not groups or u["end_cs"]-groups[-1][0]["start_cs"]>1250:groups.append([])
                groups[-1].append(u)
            for group in groups:
                a=max(0,group[0]["start_cs"]//2-6); b=min(len(x),(group[-1]["end_cs"]+1)//2+6)
                t=[lookup.get(latin(u["label"]),0) for u in group]
                if b-a<2*len(t) or not t:continue
                samples[r["split"]].append((x[a:b],y[a:b],t))
    if not samples["train"] or not samples["validation"]:
        raise ValueError("Training and validation samples are required")
    print(device,len(samples["train"]),len(samples["validation"]),"segments",blank,"labels",flush=True)
    opt=torch.optim.AdamW([
        {"params":list(net.block.parameters())+list(net.norm.parameters()),"lr":8e-6},
        {"params":list(net.reduce.parameters())+list(net.local.parameters())+list(net.out.parameters()),"lr":1e-4},
        {"params":net.blank.parameters(),"lr":5e-4}],weight_decay=0.01)
    ctc=nn.CTCLoss(blank=blank,reduction="mean",zero_infinity=False)
    best=math.inf; hist=[]; start=time.monotonic()
    out.parent.mkdir(parents=True,exist_ok=True)
    def batches(items,shuffle):
        # Batch by length to minimize padding, shuffle the batch order.
        sorted_items=sorted(items,key=lambda q:len(q[0]))
        bs=[sorted_items[i:i+12] for i in range(0,len(sorted_items),12)]
        if shuffle:random.shuffle(bs)
        return bs
    def step(batch,training):
        xx,yy,tt=zip(*batch)
        lengths=torch.tensor([len(x) for x in xx],dtype=torch.long)
        tl=torch.tensor([len(t) for t in tt],dtype=torch.long)
        x=nn.utils.rnn.pad_sequence(xx,batch_first=True).to(device,dtype=torch.float32)
        y=nn.utils.rnn.pad_sequence(yy,batch_first=True).to(device)
        targets=torch.tensor([u for t in tt for u in t],dtype=torch.long,device=device)
        with torch.autocast(device_type=device,dtype=torch.bfloat16,enabled=device=="cuda"):
            z=net(x)
        logits=net.ctc(z).float().log_softmax(-1)
        loss=ctc(logits.transpose(0,1),targets,lengths,tl)
        if training:loss=loss+.3*objective(z[...,:-1],y)
        if not torch.isfinite(loss):raise ValueError("CTC diverged")
        if training:return loss
        pred=[greedy(v[:int(n)],blank) for v,n in zip(logits.detach().cpu(),lengths)]
        return loss.item(),sum(edit(t,p) for t,p in zip(tt,pred)),sum(tl).item()
    for epoch in range(1,epochs+1):
        net.train(); costs=[]
        for batch in batches(samples["train"],True):
            opt.zero_grad(set_to_none=True)
            loss=step(batch,True);loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(),1.)
            opt.step();costs.append(loss.detach())
        net.eval(); totals=[0.,0,0]
        with torch.no_grad():
            for batch in batches(samples["validation"],False):
                a,b,c=step(batch,False);totals[0]+=a;totals[1]+=b;totals[2]+=c
        error=totals[1]/totals[2]
        item={"epoch":epoch,"train":float(torch.stack(costs).mean()),"validation_unit_error":error,"validation_units":totals[2],"seconds":round(time.monotonic()-start,1)}
        hist.append(item);print(item,flush=True)
        if error<best:
            first=not math.isfinite(best)
            best=error
            save_candidate({
                **meta, "version": VERSION, "parent_epoch": meta["epoch"],
                "seed": seed, "epoch": epoch, "validation_unit_error": error,
                "manifest": snapshot["manifest_sha256"], "provenance": snapshot,
                "legacy_label_provenance_unverified": legacy_lineage(meta),
                "used": [r["sha256"] for r in rows],
                "groups": [str(r["group"]) for r in rows],
                "state": {k: v.detach().cpu() for k, v in net.state_dict().items()},
            }, out, first=first)
        save_json(hist, history_path, first=epoch == 1)
        if progress:
            progress("training", epoch, epochs)
    print("Saved",out,flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--epochs",type=int,default=8)
    p.add_argument("--allow-legacy-source", action="store_true")
    p.add_argument("--source", type=Path)
    p.add_argument("--dest", type=Path)
    p.add_argument("--root", type=Path, default=ROOT)
    args=p.parse_args()
    train(args.epochs, root=args.root, source=args.source, dest=args.dest, allow_legacy_source=args.allow_legacy_source)
