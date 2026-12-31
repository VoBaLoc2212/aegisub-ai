"""Shared frame-aligned singing representation with character and timing heads."""
import math
from pathlib import Path

import torch
from torch import nn
from torch.nn import functional as F

from ..v2.network import NC, NV
from ..v2.units import latin
from .encoder import Block, DIM, REVISION
from .sequence_train import load_sequence

VERSION = "singing-multitask-v4"
CHARS = "abcdefghijklmnopqrstuvwxyz"
ALPHABET = CHARS
BLANK = len(CHARS)
INDEX = {c: i for i,c in enumerate(CHARS)}


def encode_text(units):
    return [INDEX[c] for u in units for c in latin(u)]


def minimum_frames(ids):
    return len(ids) + sum(a == b for a,b in zip(ids, ids[1:]))


def greedy_text(logits):
    ids = logits.argmax(-1).tolist()
    return "".join(CHARS[i] for k,i in enumerate(ids)
                   if i != BLANK and (k == 0 or i != ids[k-1]))


class SingingV4(nn.Module):
    """Reuse the verified V3 acoustic trunk, freeze the Whisper block.

    The lightweight shared projection/local head and residual adapter can
    learn jointly. Both input views accept the same 768-dimensional Small
    encoder features. Outputs stay on the 20 ms frame grid.
    """
    def __init__(self):
        super().__init__()
        self.block = Block()
        self.norm = nn.LayerNorm(DIM)
        self.reduce = nn.Sequential(nn.Dropout(.12), nn.Linear(DIM,256), nn.GELU())
        self.local = nn.Sequential(nn.Conv1d(256,256,5,padding=2), nn.GELU(),
                                   nn.Dropout(.15), nn.Conv1d(256,256,1))
        self.adapter = nn.Sequential(nn.LayerNorm(256),nn.Linear(256,64),
                                     nn.GELU(),nn.Linear(64,256))
        nn.init.zeros_(self.adapter[-1].weight)
        nn.init.zeros_(self.adapter[-1].bias)
        self.head_norm = nn.LayerNorm(256)
        self.char = nn.Linear(256, BLANK+1)
        self.timing = nn.Linear(256,4)
        nn.init.zeros_(self.timing.weight)
        nn.init.zeros_(self.timing.bias)
        self.block.requires_grad_(False)
        self.norm.requires_grad_(False)

    def initialize(self, parent_path):
        parent, meta = load_sequence(parent_path, "cpu")
        for name in ("block","norm","reduce","local"):
            getattr(self,name).load_state_dict(getattr(parent,name).state_dict())
        self.head_norm.load_state_dict(parent.out[0].state_dict())
        w=parent.out[1].weight.detach()
        b=parent.out[1].bias.detach()
        with torch.no_grad():
            for i,c in enumerate(CHARS):
                ids=[NV+NC+j for j,u in enumerate(meta["vocab"]) if j and c in u]
                if ids:
                    self.char.weight[i].copy_(w[ids].mean(0))
                    self.char.bias[i].copy_(b[ids].mean())
            self.char.weight[BLANK].copy_((parent.blank.weight.detach() @ w)[0])
            self.char.bias[BLANK].copy_((parent.blank.weight.detach() @ b[:,None])[0,0] + parent.blank.bias.detach()[0])
            self.timing.weight[:3].copy_(w[-3:])
            self.timing.bias[:3].copy_(b[-3:])
        return self

    def set_stage(self, stage):
        if stage not in ("A","B","C"):
            raise ValueError("Unknown training stage")
        for attr in ("reduce","local","adapter","head_norm","char"):
            getattr(self,attr).requires_grad_(stage!="B")
        self.timing.requires_grad_(stage!="A")
        self.block.requires_grad_(False)
        self.norm.requires_grad_(False)

    def _forward(self, x):
        # The frozen block must not retain activation graphs.
        with torch.no_grad():
            z=self.norm(self.block(x))
        h=self.reduce(z)
        h=h+self.local(h.transpose(1,2)).transpose(1,2)
        h=self.head_norm(h+self.adapter(h))
        edges=self.timing(h)
        return dict(char_logits=self.char(h),vad_logits=edges[...,0],
                    onset_logits=edges[...,1],offset_logits=edges[...,2],
                    log_duration=edges[...,3])

    def forward(self,x):
        if x.ndim!=3 or x.shape[-1]!=DIM or x.shape[1]<1:
            raise ValueError("Expected [batch, frames, 768]")
        # Full songs use bounded overlapping context; no attention over tens
        # of thousands of frames. Short phrase training uses full context.
        if x.shape[1]<=768:
            return self._forward(x)
        n=x.shape[1]
        parts={}
        for a in range(0,n,384):
            b=min(n,a+384)
            lo,hi=max(0,a-64),min(n,b+64)
            got=self._forward(x[:,lo:hi])
            for k,v in got.items():
                parts.setdefault(k,[]).append(v[:,a-lo:b-lo])
        return {k:torch.cat(v,dim=1) for k,v in parts.items()}


def load_model(path, device="cpu"):
    meta=torch.load(Path(path),map_location="cpu",weights_only=True)
    if (meta.get("version")!=VERSION or meta.get("base")!=REVISION
            or meta.get("alphabet")!=CHARS):
        raise ValueError("Incompatible Singing V4 checkpoint")
    net=SingingV4()
    net.load_state_dict(meta["state"],strict=True)
    return net.eval().to(device),meta


def timing_targets(lines,frames):
    """Create targets using only annotated spans; unknown frames are masked."""
    y=torch.zeros(frames,6)
    for line in lines:
        start,end=int(line["start_cs"])//2,(int(line["end_cs"])+1)//2
        y[max(0,start):min(frames,end),5]=1.
        for u in line["units"]:
            if u["kind"]!="text":
                continue
            a,b=u["start_cs"]/2,u["end_cs"]/2
            lo,hi=max(0,int(a)),min(frames,math.ceil(b))
            y[lo:hi,0]=1.
            for k,center in ((1,a),(2,b)):
                lo,hi=max(0,int(center)-4),min(frames,int(center)+5)
                if hi>lo:
                    bump=torch.exp(-.5*((torch.arange(lo,hi)-center)/1.15)**2)
                    y[lo:hi,k]=torch.maximum(y[lo:hi,k],bump)
            lo,hi=max(0,round(a)-1),min(frames,round(a)+2)
            if hi>lo:
                y[lo:hi,3]=math.log(max(1.,b-a)/10.)
                y[lo:hi,4]=1.
    # edge targets in unknown frames are not used. Durations must correspond
    # to an observed frame. Do not label incomplete songs as silence.
    y[:,4]*=y[:,5]
    return y


def timing_loss(output,y):
    mask=y[...,5].float()
    denom=mask.sum().clamp_min(1.)
    pred=torch.stack([output[k] for k in ("vad_logits","onset_logits","offset_logits")],-1).float()
    # Positive boundary events are sparse; weight them without treating
    # the entire unannotated duration as a negative.
    edge=F.binary_cross_entropy_with_logits(pred,y[...,:3].float(),reduction="none",
                                            pos_weight=pred.new_tensor([1.,3.,3.]))
    costs=(edge*mask[...,None]).sum((0,1))/denom
    dur=F.smooth_l1_loss(output["log_duration"].float(),y[...,3].float(),reduction="none",beta=.35)
    dmask=y[...,4].float()
    d=(dur*dmask).sum()/dmask.sum().clamp_min(1.)
    total=.5*costs[0]+.75*costs[1]+.75*costs[2]+.25*d
    return total, [costs[0],costs[1],costs[2],d]
