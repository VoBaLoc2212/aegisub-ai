"""Text-preserving Singing V3 refinement and empirical CHECK risk."""
from copy import deepcopy
import math

import numpy as np
import torch

from ..ass import render, timestamp
from ..v2.review import reasons, mark, unit_reasons, UNIT_DURATION, LOW_ONSET
from ..v2.units import latin
from .sequence_train import edit, greedy

HARD = {"REPEATED_ASR_RESCUE", "RECOVERED_LYRICS", "UNSPECIFIED_REVIEW"}
SOFT = {LOW_ONSET, UNIT_DURATION, "LOW_ASR_CONFIDENCE", "UNCERTAIN_READING", "TIMING_DRIFT"}


@torch.inference_mode()
def evidence(net, ctc, vocab, hidden, result):
    device = next(net.parameters()).device
    x = hidden.to(device,dtype=torch.float32)
    z = net(x[None])[0].cpu().numpy()
    z[:,:2] = 1/(1+np.exp(-z[:,:2].clip(-25,25)))
    z[:,2] = 10*np.exp(z[:,2].clip(-1.6,2.5))
    if not np.isfinite(z).all():
        raise ValueError("Non-finite timing evidence")
    support = []
    for line in result["lines"]:
        a = max(0,line["start"]//2-6)
        b = min(len(x),(line["end"]+1)//2+6)
        if not 0 < b-a <= 1400:
            support.append([1.,1.,0.])
            continue
        logits = ctc.ctc(ctc(x[a:b][None]))[0]
        ids = greedy(logits,len(vocab))
        pred = [vocab[i] if i else "?" for i in ids]
        text = [latin(w["text"]) for w in line["words"]]
        dist = edit(text,pred)/max(len(pred),len(text),1)
        old, new = "".join(text), "".join(pred)
        cer = edit(old,new)/max(len(old),len(new),1)
        peak = logits.softmax(-1)[:,:-1].amax(1)
        support.append([dist,cer,float(peak.topk(min(len(text),len(peak))).values.mean())])
    return z,support


def move(line, z, radius):
    words = line["words"]
    if not radius or line.get("recovered"):
        return
    for i,w in enumerate(words):
        a,b = w["start"]//2, w["end"]//2
        if not 0 <= a < b <= len(z):
            raise ValueError("Invalid word bounds")
        left = a if not i else max(0,a-radius,(words[i-1]["start"]+11)//2)
        right = min(a+radius,b-5)
        if right < left:
            continue
        def utility(t):
            delta = abs(t-a)
            duration = abs(math.log((b-t)/z[t,2]))
            return z[t,0] - .10*min(duration,1.5) - .045*delta
        best = max(range(left,right+1),key=utility)
        if best != a and z[best,0] >= .35 and utility(best) > utility(a)+.07:
            if i and words[i-1]["end"] > 2*best:
                words[i-1]["end"] = 2*best
            w["start"] = 2*best
            w["prob"] = round(float(z[best,0]),4)
    for i,w in enumerate(words):
        a,b = w["start"]//2, w["end"]//2
        limit = words[i+1]["start"] if i+1<len(words) else line["end"]
        lo,hi = max(a+5,b-radius), min(limit//2,b+radius,len(z)-1)
        if lo > hi or b>=len(z):
            continue
        def end_score(t):
            return z[t,1] - .25*abs(math.log((t-a)/z[a,2])) - .025*abs(t-b)
        t = max(range(lo,hi+1),key=end_score)
        if end_score(t)>end_score(b)+.03 and z[t,1] >= .3:
            w["end"] = 2*t
    line.update(start=words[0]["start"], end=words[-1]["end"])
    line["label"] = timestamp(line["start"])+" - "+timestamp(line["end"])


def design(result, ev, radius):
    z, support = ev
    lines = deepcopy(result["lines"])
    matrix = []
    for line,acoustic in zip(lines,support,strict=True):
        old = reasons(line)
        line["original_review_reasons"] = sorted(old)
        move(line,z,radius)
        ws = line["words"]
        flags = (old - {LOW_ONSET, UNIT_DURATION}) | unit_reasons(ws)
        mark(line, flags)
        on = np.array([z[w["start"]//2,0] for w in ws])
        off = np.array([z[min(len(z)-1,w["end"]//2),1] for w in ws])
        residual = np.array([abs(math.log((w["end"]-w["start"])/(2*z[w["start"]//2,2]))) for w in ws])
        matrix.append([*acoustic, on.mean(), on.min(), (on<.25).mean(), off.mean(),
                       residual.mean(), residual.max(), math.log1p(len(ws)),
                       *[int(k in flags) for k in sorted(SOFT)]])
    return dict(result, lines=lines), np.asarray(matrix,dtype=float)


def sigmoid(x):
    return 1/(1+np.exp(-np.clip(x,-30,30)))


def fit(x, misses, sizes):
    # Binomial line outcomes. Each trial is a predicted unit.
    center,scale = x.mean(0), x.std(0).clip(.05)
    features = np.c_[np.ones(len(x)), ((x-center)/scale).clip(-5,5)]
    w = np.zeros(features.shape[1])
    ridge = np.diag([1e-6]+[.025]*(len(w)-1))
    for _ in range(30):
        p = sigmoid(features@w)
        grad = features.T@(sizes*p-misses)/sizes.sum()+ridge@w
        h = (features.T*(sizes*p*(1-p)))@features/sizes.sum()+ridge
        step = np.linalg.solve(h,grad)
        w -= step
        if max(abs(step))<1e-7:
            break
    return dict(center=center.tolist(), scale=scale.tolist(), weights=w.tolist())


def risk(model,x):
    w = np.array(model["weights"])
    return sigmoid(((x-model["center"])/model["scale"]).clip(-5,5)@w[1:]+w[0])


def mandatory(line):
    codes = reasons(line)
    return bool(codes-SOFT or codes & HARD or line.get("recovered") or
                any(w["end"]-w["start"] < 8 or w["end"]-w["start"] > 180 for w in line["words"]))


def calibrate(result, risks, threshold, tag="kf"):
    lines = []
    for source,p in zip(result["lines"],risks,strict=True):
        if not 0 <= p <= 1:
            raise ValueError("Invalid risk")
        line = dict(source, unit_error_risk=float(p), timing_warnings=sorted(reasons(source)))
        codes = reasons(source)
        if mandatory(source) or p >= threshold:
            mark(line, codes or {"HIGH_UNIT_ERROR_RISK"})
        else:
            mark(line, set())
        lines.append(line)
    return dict(result, lines=lines, ass=render(lines,tag),
                timing_v2=dict(threshold=threshold, target="unit text or onset error beyond 100 ms"))
