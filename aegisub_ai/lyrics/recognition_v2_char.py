"""Local character CTC prefix decoding and conservative timeline proposals.

The train-only lexicon aids unit boundaries, not lyric reconstruction. No
external language model, song corpus, or user-reference text enters decoding.
"""
from collections import defaultdict
import math

import numpy as np
import torch

from ..v2.units import latin,tokenize
from .recognition_v2 import apply_proposals
from .recognition_v2_char_train import ALPHABET,BLANK,INDEX,minimum_frames
from .recognition_v2_eval import cer_distance
from .refine import ctc_score


def _add(a,b):
    if a==-math.inf:return b
    if b==-math.inf:return a
    return max(a,b)+math.log1p(math.exp(-abs(a-b)))


def _prefix_beams(log_probs, insertion_penalty, width, top):
    """Shared final prefix states; preserve the historical traversal/tie order."""
    beams={(): (0.,-math.inf)}
    for row in np.asarray(log_probs):
        options=list(np.argsort(row)[:-top-1:-1])
        if BLANK not in options:options.append(BLANK)
        nxt=defaultdict(lambda:(-math.inf,-math.inf))
        def add(key,idx,value):
            pair=list(nxt[key]);pair[idx]=_add(pair[idx],value);nxt[key]=tuple(pair)
        for prefix,(pb,pn) in beams.items():
            allp=_add(pb,pn)
            add(prefix,0,allp+float(row[BLANK]))
            choices=set(options)
            if prefix:choices.add(prefix[-1])
            for c in choices:
                if c==BLANK:continue
                c=int(c);lp=float(row[c])
                if prefix and c==prefix[-1]:
                    add(prefix,1,pn+lp)
                    add(prefix+(c,),1,pb+lp-insertion_penalty)
                else:
                    add(prefix+(c,),1,allp+lp-insertion_penalty)
        beams=dict(sorted(nxt.items(),key=lambda kv:_add(*kv[1]),reverse=True)[:width])
    return beams


def prefix_beam(log_probs, insertion_penalty=0., width=8, top=6):
    """CTC prefix forward probabilities with one cost per appended character."""
    beams=_prefix_beams(log_probs,insertion_penalty,width,top)
    best=max(beams,key=lambda k:_add(*beams[k]))
    return list(best)


def segment_units(text,lexicon,old_words=None):
    """Select local unit boundaries without requiring membership in the old vocabulary."""
    if not text:return []
    # Preferred phonetic boundaries, supplemented with original boundaries when
    # a correction has the same number of characters.
    try:base=tokenize(text)[0]
    except ValueError:base=list(text)
    preferred=set(np.cumsum([len(latin(u)) for u in base]).tolist())
    if old_words:
        old=[latin(w["text"]) for w in old_words]
        if len("".join(old))==len(text):
            preferred.update(np.cumsum([len(u) for u in old]).tolist())
    preferred.add(len(text))
    allowed=set(base)
    n=len(text); best=[math.inf]*(n+1);prev=[None]*(n+1);best[0]=0.
    for i in range(n):
        if not math.isfinite(best[i]):continue
        for j in range(i+1,min(n,i+8)+1):
            unit=text[i:j]
            known=unit in lexicon
            if not known and unit not in allowed and len(unit)!=1:continue
            skipped=sum(i<k<j for k in preferred)
            cost=.5+.9*skipped+(.45 if j not in preferred else 0.)
            if not known:cost+=.35 if unit in allowed else 1.2
            else:cost-=min(.25,.03*math.log1p(lexicon[unit]))
            if best[i]+cost<best[j]:
                best[j]=best[i]+cost;prev[j]=i
    if prev[n] is None:return base
    result=[];j=n
    while j:
        i=prev[j]
        result.append(text[i:j]);j=i
    return result[::-1]


def viterbi_probability(lp,ids):
    """Mean peak character posterior along the highest-scoring CTC alignment."""
    z=np.asarray(lp)
    if not ids or len(z)<minimum_frames(ids):return 0.
    states=np.full(2*len(ids)+1,BLANK,dtype=int)
    states[1::2]=ids
    n=len(states);t=len(z)
    last=np.full(n,-np.inf)
    last[0]=z[0,BLANK];last[1]=z[0,ids[0]]
    back=np.zeros((t,n),dtype=np.uint8)
    jump=np.zeros(n,dtype=bool)
    jump[2:]=(states[2:]!=BLANK)&(states[2:]!=states[:-2])
    for i in range(1,t):
        prev1=np.r_[-np.inf,last[:-1]]
        prev2=np.r_[-np.inf,-np.inf,last[:-2]]
        prev2[~jump]=-np.inf
        opts=np.stack([last,prev1,prev2])
        back[i]=opts.argmax(0)
        last=opts.max(0)+z[i,states]
    pos=n-1 if last[-1]>=last[-2] else n-2
    if not np.isfinite(last[pos]):return 0.
    peaks=np.zeros(len(ids))
    for i in range(t-1,-1,-1):
        if pos%2:peaks[pos//2]=max(peaks[pos//2],np.exp(z[i,states[pos]]))
        if i:pos-=int(back[i,pos])
    return float(peaks.mean())


def proposal_from_logits(lp,line,lexicon,penalty,*,width=8):
    old="".join(latin(w["text"]) for w in line["words"])
    if not old:return None
    ids=prefix_beam(lp,penalty,width)
    new="".join(ALPHABET[i] for i in ids)
    if not new or old==new:return None
    ratio=len(new)/len(old)
    # Bias toward removing over-insertions rather than adding speculative text.
    if ratio<.70 or ratio>1.12:return None
    delta=(ctc_score(lp,ids,BLANK)-ctc_score(lp,[INDEX[c] for c in old],BLANK)
           -penalty*(len(new)-len(old))/len(lp))
    if not math.isfinite(delta):return None
    units=segment_units(new,lexicon,line["words"])
    if "".join(units)!=new:raise ValueError("Character segmentation changed text")
    return dict(units=units,delta=delta,prob=viterbi_probability(lp.numpy(),ids),
                edit=cer_distance(old,new)/len(old),ratio=ratio,flag=line["review"])


def character_proposals(result,hidden,model,lexicon,penalty):
    device=next(model.parameters()).device
    out=[]
    for line in result["lines"]:
        if not line["review"] or line.get("recovered"):
            out.append(None);continue
        a=max(0,line["start"]//2-6)
        b=min(len(hidden),(line["end"]+1)//2+6)
        if b<=a or b-a>650:
            out.append(None);continue
        with torch.inference_mode():
            lp=model(hidden[a:b].float()[None].to(device))[0].float().log_softmax(-1).cpu()
        out.append(proposal_from_logits(lp,line,lexicon,penalty))
    return out


def refine_character_candidate(result,scores,hidden,net,lexicon,penalty,cfg,*,prior=None,tag="off",onset_scale=1.9):
    items=character_proposals(result,hidden,net,lexicon,penalty)
    return apply_proposals(result,scores,items,cfg,prior=prior,tag=tag,onset_scale=onset_scale)
