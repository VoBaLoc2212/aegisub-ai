"""Acoustic onset / offset and conditional log-duration training, 20 ms frames."""
import json
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from ..backend.manager import ComputeLock
from ..checkpoints import label_digest, save_candidate, save_json, sha256
from ..v2.features import inventory
from ..v2.network import labels
from ..workspace_guard import PROJECT, inside
from .encoder import DIM, REVISION, cache_path
from .foreground import RUN
from .segment_train import CORPUS, DATA, verify, extra_batches

OUT = Path("outputs/singing-timing-v2")


class TimingNet(nn.Module):
    def __init__(self):
        super().__init__()
        self.front = nn.Sequential(nn.LayerNorm(DIM), nn.Linear(DIM, 96), nn.GELU())
        self.blocks = nn.ModuleList(
            nn.Sequential(nn.Conv1d(96, 96, 5, padding=2*d, dilation=d),
                          nn.GroupNorm(8, 96), nn.GELU(), nn.Dropout(.15))
            for d in [1, 2, 4, 8])
        self.boundaries = nn.Conv1d(96, 2, 1)
        self.duration = nn.Conv1d(96, 1, 1)

    def forward(self, x):
        h = self.front(x).transpose(1, 2)
        for block in self.blocks:
            h = h + block(h)
        return torch.cat([self.boundaries(h), self.duration(h)], 1).transpose(1, 2)


def target(lines, frames):
    y = torch.zeros(frames, 4)
    for line in lines:
        for u in line["units"]:
            if u["kind"] != "text":
                continue
            a,b = u["start_cs"]/2, u["end_cs"]/2
            if b <= a:
                continue
            for k,center in enumerate((a,b)):
                lo,hi = max(0,int(center)-4),min(frames,int(center)+5)
                if hi > lo:
                    bump = torch.exp(-.5*((torch.arange(lo,hi)-center)/1.15)**2)
                    y[lo:hi,k] = torch.maximum(y[lo:hi,k],bump)
            lo,hi = max(0,round(a)-1), min(frames,round(a)+2)
            if hi > lo:
                y[lo:hi,2] = np.log(max(b-a,1.)/10.)
                y[lo:hi,3] = 1.
    return y


def train():
    inside(PROJECT, OUT)
    torch.manual_seed(931)
    torch.set_num_threads(4)
    model = TimingNet().cuda()
    opt = torch.optim.AdamW(model.parameters(), lr=.001)
    parent = torch.load(RUN/"ctc.pt", map_location="cpu", weights_only=True)
    rows = inventory(DATA)
    snap = verify(rows, parent)
    extra_batches(parent, parent["vocab"])
    extra = json.loads((CORPUS/"recognition-only/manifest.json").read_text())
    clips = [json.loads(s) for s in inside(PROJECT, extra["transcripts"]).read_text().splitlines()]
    weak = torch.from_numpy(np.load(cache_path(extra))).float().cuda()
    # Weak example uses clip counts only, never its shifted unit times.
    windows = [(max(0,l["clip_start_cs"]//2), min(len(weak),(l["clip_end_cs"]+1)//2),
                len(l["units"])) for l in clips]
    samples = {"train":[], "validation":[]}
    for r in rows:
        if r["split"] not in samples:
            continue
        x = torch.from_numpy(np.load(cache_path(r), mmap_mode="c"))
        if abs(len(x)-r["audio_seconds"]*50)>2:
            raise ValueError("Incorrect feature length")
        y = target(labels(r, label_digest(snap,r)),len(x))
        samples[r["split"]].append((x,y))
    print("Pairs",len(samples["train"]),"+ 1 count-only",len(windows),"clips",flush=True)
    best = float("inf")
    history = []
    decay = torch.optim.lr_scheduler.CosineAnnealingLR(opt,12,.00005)
    for epoch in range(1,13):
        report = dict(epoch=epoch)
        for split,items in samples.items():
            training = split == "train"
            model.train(training)
            metrics = []
            with torch.set_grad_enabled(training):
                order = torch.randperm(len(items)).tolist()
                if training:
                    order.insert(len(items)//2,-1)
                for i in order:
                    if i == -1:
                        p = model(weak[None])[0,:,0].sigmoid()
                        cumulative = F.pad(p.cumsum(0),(1,0))
                        loss = .15*torch.stack([((cumulative[b]-cumulative[a])/(2.883*n)-1).square()
                                                for a,b,n in windows if b>a and n]).mean()
                    else:
                        x,y = items[i]
                        y = y.cuda()
                        z = model(x[None].to("cuda", dtype=torch.float32))[0]
                        edge = F.binary_cross_entropy_with_logits(z[:,:2],y[:,:2])
                        err = F.smooth_l1_loss(z[:,2],y[:,2],reduction="none",beta=.25)
                        duration = (err*y[:,3]).sum()/y[:,3].sum().clamp_min(1)
                        loss = edge + .24*duration
                        metrics.append(torch.stack([loss,edge,duration]).detach())
                    if not torch.isfinite(loss):
                        raise ValueError("Invalid training loss")
                    if training:
                        opt.zero_grad(set_to_none=True)
                        loss.backward()
                        nn.utils.clip_grad_norm_(model.parameters(),1.)
                        opt.step()
            report[split] = torch.stack(metrics).mean(0).tolist()
        decay.step()
        history.append(report)
        print(report,flush=True)
        if report["validation"][0] < best:
            save_candidate(dict(version="singing-time-2", base=REVISION, epoch=epoch,
                                state={k:v.cpu() for k,v in model.state_dict().items()},
                                provenance=snap, recognition_only=parent["recognition_only"],
                                used=parent["used"], groups=parent["groups"],
                                ctc=sha256(RUN/"ctc.pt")),OUT/"timing.pt",first=epoch==1)
            best = report["validation"][0]
        save_json(history,OUT/"history.json",first=epoch==1)


if __name__ == "__main__":
    with ComputeLock():
        train()
