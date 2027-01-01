"""Development-only boundary proxy model and conservative window intervention (#43)."""
from collections import Counter
from copy import deepcopy
import json

import numpy as np
import torch
from torch import nn

from ..ass import render, timestamp
from ..v2.review import mark, reasons, unit_reasons

SEED = 931
DIM = 768
INPUT_DIM = 3 * DIM
HIDDEN = 24
EPOCHS = 8
BATCH = 256
NEG_PER_POS = 3
CONTEXT_FRAMES = 4
POLICY = dict(radius_cs=30, min_prob=.60, min_gain=.15, min_word_cs=8,
              min_line_cs=20, merge_max_gap_cs=45, merge_max_units=26,
              merge_max_line_cs=700, merge_max_prob=.25,
              split_min_gap_cs=8, split_min_units_each=3,
              split_min_duration_cs=60, split_min_prob=.60)


class JsonStream:
    """Incremental canonical JSON reader; at most one pair's data in memory.

    Decode values individually instead of materializing the full 611 MB audit.
    The caller verifies the content hash before and after traversal.
    """
    def __init__(self, fp, limit=128 * 1024 * 1024):
        self.fp = fp
        self.buf = ""
        self.i = 0
        self.eof = False
        self.limit = limit
        self.decoder = json.JSONDecoder()

    def _read(self, n=65536):
        if self.i:
            self.buf = self.buf[self.i:]
            self.i = 0
        data = self.fp.read(n)
        if not data:
            self.eof = True
        self.buf += data
        if len(self.buf) > self.limit:
            raise ValueError("Audit value exceeds streaming limit")

    def peek(self):
        while True:
            while self.i < len(self.buf) and self.buf[self.i].isspace():
                self.i += 1
            if self.i < len(self.buf):
                return self.buf[self.i]
            if self.eof:
                return ""
            self._read()

    def take(self, expected):
        if self.peek() != expected:
            raise ValueError("Malformed audit stream")
        self.i += 1

    def value(self):
        if not self.peek():
            raise ValueError("Unexpected audit EOF")
        while True:
            try:
                value, end = self.decoder.raw_decode(self.buf, self.i)
            except json.JSONDecodeError:
                if self.eof:
                    raise ValueError("Malformed audit JSON") from None
                self._read(max(65536, len(self.buf)-self.i))
                continue
            # Numbers might finish exactly at a chunk boundary; ensure the
            # next character was available to the decoder.
            if end == len(self.buf) and not self.eof:
                self._read(65536)
                continue
            self.i = end
            return value


def audited_pairs(fp, *, retain_only=False):
    stream = JsonStream(fp)
    stream.take("{")
    meta = {}
    keys = set()
    while True:
        key = stream.value()
        if not isinstance(key, str) or key in keys:
            raise ValueError("Duplicate/malformed audit key")
        keys.add(key)
        stream.take(":")
        if key == "pairs":
            stream.take("[")
            if stream.peek() != "]":
                while True:
                    if retain_only:
                        pair = _project_pair(stream)
                    else:
                        pair = stream.value()
                        if not isinstance(pair, dict):
                            raise ValueError("Invalid audit pair")
                    yield pair
                    del pair
                    if stream.peek() == "]":
                        break
                    stream.take(",")
            stream.take("]")
        else:
            meta[key] = stream.value()
        if stream.peek() == "}":
            break
        stream.take(",")
    stream.take("}")
    if stream.peek() or "pairs" not in keys or meta.get("schema_version") != 1 or meta.get("split") != "train":
        raise ValueError("Expected complete training audit")


def _project_pair(stream):
    """Stream each event separately; keep retained geometry, not source text."""
    stream.take("{")
    pair = {}
    total = 0
    keys = set()
    while True:
        key = stream.value()
        if not isinstance(key, str) or key in keys:
            raise ValueError("Malformed audit pair key")
        keys.add(key)
        stream.take(":")
        if key == "events":
            pair[key] = []
            stream.take("[")
            if stream.peek() != "]":
                while True:
                    event = stream.value()
                    if not isinstance(event,dict):
                        raise ValueError("Malformed audit event")
                    total += 1
                    if event["disposition"] == "retained":
                        pair[key].append({k:event[k] for k in (
                            "disposition","event_key","source_line","first_text_cs",
                            "last_text_cs","start_eligible","end_eligible","gap_eligible",
                            "previous_event_key")})
                    if stream.peek() == "]":
                        break
                    stream.take(",")
            stream.take("]")
        else:
            pair[key] = stream.value()
        if stream.peek() == "}":
            break
        stream.take(",")
    stream.take("}")
    if "events" not in keys or "_event_count" in keys:
        raise ValueError("Missing audit events")
    pair["_event_count"] = total
    return pair

def nearest_frame(cs, n):
    return min(n-1, max(0, (int(cs)+1)//2))


def training_indices(pair, n, rng):
    """Positive annotation points; negatives only in eligible labeled regions."""
    if pair.get("split") != "train":
        raise ValueError("Only train annotation supervision")
    if not n:
        raise ValueError("Empty feature clock")
    events = [e for e in pair["events"] if e["disposition"] == "retained"]
    if pair.get("scope") != "timing_and_recognition":
        if events:
            raise ValueError("Weak pair cannot supply boundary labels")
        return None
    events.sort(key=lambda e: (e["first_text_cs"], e["source_line"]))
    positive = [set(), set()]
    interior = np.zeros(n, dtype=bool)
    gaps = np.zeros(n, dtype=bool)
    by_key = {e["event_key"]: e for e in events}
    for e in events:
        a,b = e["first_text_cs"],e["last_text_cs"]
        if type(a) is not int or type(b) is not int or not 0 <= a < b <= pair["audio_duration_cs"]:
            raise ValueError("Invalid eligible timing label")
        for ch,key,cs in ((0,"start_eligible",a),(1,"end_eligible",b)):
            if e[key]:
                positive[ch].add(nearest_frame(cs,n))
        # No unlabeled audio is used as a negative. The margin prevents
        # competing with the quantized positive annotation at either end.
        if e["start_eligible"] and e["end_eligible"]:
            lo,hi=(a+1)//2+6,b//2-5
            interior[max(0,lo):max(0,min(n,hi))] = True
        if e["gap_eligible"]:
            prev=by_key.get(e["previous_event_key"])
            if prev is None:
                raise ValueError("Missing eligible predecessor")
            lo,hi=(prev["last_text_cs"]+1)//2+6,a//2-5
            gaps[max(0,lo):max(0,min(n,hi))] = True
    samples=[]
    for ch,points in enumerate(positive):
        if not points:
            continue
        p=np.array(sorted(points),dtype=np.int64)
        allowed=interior|gaps
        # Ignore all annotated endpoints, including those of the opposite
        # head, within five frames; negatives are nonboundary proxies, not silence.
        for t in positive[0]|positive[1]:
            allowed[max(0,t-5):t+6]=False
        negative=np.flatnonzero(allowed)
        if len(negative) < len(p):
            raise ValueError("Insufficient eligible negative supervision")
        nneg=min(len(negative),NEG_PER_POS*len(p))
        g=np.flatnonzero(allowed&gaps)
        a=np.flatnonzero(allowed&~gaps)
        ng=min(len(g),nneg//2)
        na=min(len(a),nneg-ng)
        ng=min(len(g),nneg-na)
        ngot=np.concatenate((rng.choice(g, ng, replace=False),
                             rng.choice(a, na, replace=False))).astype(np.int64)
        if len(ngot)!=nneg:
            raise ValueError("Negative sample accounting mismatch")
        samples.append((ch,p,ngot))
    return samples


def features_at(raw, fg, ix):
    if raw.shape != fg.shape or raw.ndim!=2 or raw.shape[1]!=DIM or not len(raw):
        raise ValueError("Feature shape mismatch")
    ix=np.asarray(ix,dtype=np.int64)
    if np.any(ix<0) or np.any(ix>=len(raw)):
        raise ValueError("Feature index outside grid")
    y=np.asarray(fg[ix],dtype=np.float32)
    contrast=np.asarray(fg[np.minimum(ix+CONTEXT_FRAMES,len(fg)-1)],dtype=np.float32)
    contrast-=np.asarray(fg[np.maximum(ix-CONTEXT_FRAMES,0)],dtype=np.float32)
    result=np.concatenate((np.asarray(raw[ix],dtype=np.float32),y,contrast),axis=1)
    if not np.isfinite(result).all():
        raise ValueError("Nonfinite acoustic evidence")
    return result


class BoundaryNet(nn.Module):
    def __init__(self):
        super().__init__()
        self.net=nn.Sequential(nn.Linear(INPUT_DIM,HIDDEN),nn.Tanh(),nn.Linear(HIDDEN,2))

    def forward(self,x):
        return self.net(x)


def fit_boundary(x, heads, targets):
    """CPU-only, fixed budget; no validation-based fitting or early stopping."""
    torch.manual_seed(SEED)
    torch.set_num_threads(4)
    torch.use_deterministic_algorithms(True)
    if (len(x)!=len(heads) or len(x)!=len(targets) or x.ndim!=2 or
            x.shape[1]!=INPUT_DIM or not np.isfinite(x).all()):
        raise ValueError("Malformed boundary training examples")
    counts={str(ch):dict(positive=int(((heads==ch)&(targets==1)).sum()),
                          negative=int(((heads==ch)&(targets==0)).sum())) for ch in (0,1)}
    if not all(c["positive"] and c["negative"] for c in counts.values()):
        raise ValueError("Missing endpoint supervision classes")
    center=x.mean(axis=0,dtype=np.float64).astype(np.float32)
    scale=x.std(axis=0,dtype=np.float64).clip(.05).astype(np.float32)
    x=(x-center)/scale
    np.clip(x,-5,5,out=x)
    xt=torch.from_numpy(x)
    ht=torch.as_tensor(heads,dtype=torch.long)
    yt=torch.as_tensor(targets,dtype=torch.float32)
    weights=torch.ones_like(yt)
    for ch in (0,1):
        c=counts[str(ch)]
        weights[(ht==ch)&(yt==1)] = c["negative"]/c["positive"]
    model=BoundaryNet()
    optim=torch.optim.AdamW(model.parameters(),lr=.002,weight_decay=.01)
    generator=torch.Generator().manual_seed(SEED)
    losses=[]
    for _ in range(EPOCHS):
        total=0.
        for batch in torch.randperm(len(xt),generator=generator).split(BATCH):
            logits=model(xt[batch]).gather(1,ht[batch,None]).squeeze(1)
            loss=nn.functional.binary_cross_entropy_with_logits(
                logits,yt[batch],weight=weights[batch])
            if not torch.isfinite(loss):
                raise ValueError("Nonfinite boundary training loss")
            optim.zero_grad()
            loss.backward()
            optim.step()
            total+=float(loss.detach())*len(batch)
        losses.append(total/len(xt))
    return model.eval(),center,scale,dict(samples=counts,epoch_losses=losses,
                                          epochs=EPOCHS,updates=EPOCHS*((len(xt)+BATCH-1)//BATCH),
                                          parameters=sum(p.numel() for p in model.parameters()))


@torch.inference_mode()
def predict_boundary(model,center,scale,raw,fg):
    parts=[]
    for first in range(0,len(raw),512):
        ix=np.arange(first,min(len(raw),first+512))
        x=np.clip((features_at(raw,fg,ix)-center)/scale,-5,5)
        parts.append(model(torch.from_numpy(x)).sigmoid().numpy())
    p=np.concatenate(parts,axis=0)
    if not np.isfinite(p).all() or p.shape!=(len(raw),2):
        raise ValueError("Invalid boundary probability output")
    return p


def valid_result(result):
    """Strict bounded, ordered nonoverlapping lines/units and positive durations."""
    duration=result.get("duration")
    if type(duration) is not int or duration<=0 or not result.get("lines"):
        return False
    last=0
    for line in result["lines"]:
        a,b=line["start"],line["end"]
        if type(a) is not int or type(b) is not int or not last<=a<b<=duration:
            return False
        words=line.get("words")
        if not words:
            return False
        cursor=a
        for w in words:
            start,end=w["start"],w["end"]
            if type(start) is not int or type(end) is not int or not cursor<=start<end<=b:
                return False
            cursor=end
        last=b
    return True


def _tokens(lines):
    return [w["text"] for l in lines for w in l["words"]]


def _score(p, channel, cs):
    return float(p[nearest_frame(cs,len(p)),channel])


def _near_score(p, channel, cs):
    t=nearest_frame(cs,len(p))
    return float(p[max(0,t-2):t+3,channel].max())


def _pick(p,channel,cs,lo,hi):
    if lo>hi:
        return cs
    cfg=POLICY
    current=_score(p,channel,cs)
    lo=max(lo,cs-cfg["radius_cs"],0)
    hi=min(hi,cs+cfg["radius_cs"],2*(len(p)-1))
    if lo>hi:
        return cs
    candidate=list(range((lo+1)//2,hi//2+1))
    if not candidate:
        return cs
    best=max(candidate,key=lambda t:(float(p[t,channel]),-abs(2*t-cs),-t))
    score=float(p[best,channel])
    return 2*best if score>=cfg["min_prob"] and score-current>=cfg["min_gain"] else cs


def _finalize(line):
    w=line["words"]
    a,b=w[0]["start"],w[-1]["end"]
    line.update(start=a,end=b,text="".join(x["text"] for x in w),
                label=f"{timestamp(a)} - {timestamp(b)}")
    line.pop("confidence",None)
    mark(line,reasons(line)|unit_reasons(w))
    return line


def _sources(line):
    ids=line.get("source_indices")
    return list(ids) if ids is not None else [line["source_index"]]


def _rebuild(result,lines):
    sources=[dict(s,rows=[]) for s in result["transcript"]]
    for i,line in enumerate(lines):
        ids=_sources(line)
        if not ids or any(type(k) is not int or not 0<=k<len(sources) for k in ids):
            raise ValueError("Invalid source linkage")
        line["source_indices"]=ids
        line["source_index"]=ids[0]
        for idx in ids:
            sources[idx]["rows"].append(i)
        for word in line["words"]:
            word["segment"]=i
    return dict(result,lines=lines,transcript=sources,ass=render(lines,"kf"))


def intervene(result,p,mode):
    """No references or annotations accepted here; invalid proposals fall back."""
    if mode not in ("endpoint","split_merge"):
        raise ValueError("Invalid development policy")
    counts=Counter(start_moved=0,end_moved=0,merged=0,split=0,invalid_fallback=0,
                   no_change_lines=0,recovered_skipped=0,unchanged_songs=0)
    if p.ndim!=2 or p.shape[1]!=2 or not len(p) or not np.isfinite(p).all() or np.any((p<0)|(p>1)):
        raise ValueError("Invalid inference probabilities")
    if not valid_result(result):
        counts["invalid_fallback"]+=1
        counts["unchanged_songs"]+=1
        counts["no_change_lines"]+=len(result["lines"])
        return result,counts
    lines=deepcopy(result["lines"])
    for i,line in enumerate(lines):
        if line.get("recovered"):
            counts["recovered_skipped"]+=1
            counts["no_change_lines"]+=1
            continue
        olda,oldb=line["start"],line["end"]
        w=line["words"]
        prev=lines[i-1]["end"] if i else 0
        nxt=lines[i+1]["start"] if i+1<len(lines) else result["duration"]
        a=_pick(p,0,olda,prev,w[0]["end"]-POLICY["min_word_cs"])
        b=_pick(p,1,oldb,w[-1]["start"]+POLICY["min_word_cs"],nxt)
        if a==olda and b==oldb:
            counts["no_change_lines"]+=1
            continue
        trial=deepcopy(line)
        trial["words"][0]["start"]=a
        trial["words"][-1]["end"]=b
        _finalize(trial)
        trial_result=dict(result,lines=[*lines[:i],trial,*lines[i+1:]])
        if trial["end"]-trial["start"]<POLICY["min_line_cs"] or not valid_result(trial_result):
            counts["invalid_fallback"]+=1
            counts["no_change_lines"]+=1
            continue
        lines[i]=trial
        counts["start_moved"]+=int(a!=olda)
        counts["end_moved"]+=int(b!=oldb)
    if mode=="split_merge":
        joined=[]
        i=0
        while i<len(lines):
            one=lines[i]
            if i+1<len(lines):
                two=lines[i+1]
                gap=two["start"]-one["end"]
                if (not one.get("recovered") and not two.get("recovered")
                        and one["review"]==two["review"] and 0<=gap<=POLICY["merge_max_gap_cs"]
                        and len(one["words"])+len(two["words"])<=POLICY["merge_max_units"]
                        and two["end"]-one["start"]<=POLICY["merge_max_line_cs"]
                        and max(_near_score(p,1,one["end"]),_near_score(p,0,two["start"]))
                            <POLICY["merge_max_prob"]):
                    trial=deepcopy(one)
                    trial["words"]+=deepcopy(two["words"])
                    trial["source_indices"]=list(dict.fromkeys(_sources(one)+_sources(two)))
                    mark(trial,reasons(one)|reasons(two))
                    _finalize(trial)
                    joined.append((trial,True))
                    counts["merged"]+=1
                    i+=2
                    continue
            joined.append((one,False))
            i+=1
        lines=[]
        for line,merged in joined:
            w=line["words"]
            eligible=[]
            kmin=POLICY["split_min_units_each"]
            if not merged and not line.get("recovered"):
                for k in range(kmin,len(w)-kmin+1):
                    gap=w[k]["start"]-w[k-1]["end"]
                    if (gap<POLICY["split_min_gap_cs"] or
                            w[k-1]["end"]-w[0]["start"]<POLICY["split_min_duration_cs"] or
                            w[-1]["end"]-w[k]["start"]<POLICY["split_min_duration_cs"]):
                        continue
                    confidence=min(_near_score(p,1,w[k-1]["end"]),_near_score(p,0,w[k]["start"]))
                    if confidence>=POLICY["split_min_prob"]:
                        eligible.append((confidence,-k,k))
            if eligible:
                k=max(eligible)[2]
                for chunk in (w[:k],w[k:]):
                    part=deepcopy(line)
                    part["words"]=deepcopy(chunk)
                    lines.append(_finalize(part))
                counts["split"]+=1
            else:
                lines.append(line)
    if not any(counts[k] for k in ("start_moved","end_moved","merged","split")):
        counts["unchanged_songs"]+=1
        return result,counts
    try:
        out=_rebuild(result,lines)
    except (KeyError, ValueError):
        out=None
    if out is None or not valid_result(out) or _tokens(out["lines"])!=_tokens(result["lines"]):
        counts["invalid_fallback"]+=1
        counts["unchanged_songs"]+=1
        for k in ("start_moved","end_moved","merged","split"):
            counts[k]=0
        counts["no_change_lines"]=len(result["lines"])
        return result,counts
    return out,counts
