"""Candidate-only robust CTC correction over an existing local timeline.

Works on the caller's existing fused timing scores and cached acoustic hidden
states. No re-transcription, external data, or changes to retained lyrics.
"""
import math

from ..ass import render
from ..v2.align import project
from ..v2.review import drift_reasons, mark, reasons
from .refine import choose, evidence

CONFIGS = (
    {"delta": .20, "prob": .45, "maxedit": .60, "flag_only": True},
    {"delta": .10, "prob": .40, "maxedit": .50, "flag_only": True},
    {"delta": .30, "prob": .50, "maxedit": .45, "flag_only": True},
    {"delta": .05, "prob": .40, "maxedit": .35, "flag_only": True},
    {"delta": .12, "prob": .35, "maxedit": .40, "flag_only": True},
    {"delta": .35, "prob": .60, "maxedit": .60, "flag_only": True},
)


def proposals(result, hidden, net, vocab):
    lookup = {u:i for i,u in enumerate(vocab)}
    return [evidence(net,hidden,l,vocab,lookup) if l["review"] and not l.get("recovered") else None
            for l in result["lines"]]


def display_units(new, old):
    # Preserve word separators and surrounding punctuation when segmentation
    # stays unchanged. Otherwise use the candidate units explicitly.
    if len(new)!=len(old):
        return list(new)
    result=[]
    for token,word in zip(new,old):
        text=word["text"]
        indices=[i for i,ch in enumerate(text) if ch.isalpha()]
        if indices:
            result.append(text[:indices[0]]+token+text[indices[-1]+1:])
        else:
            result.append(token)
    return result


def apply_proposals(result, scores, items, cfg, *, tag="off", prior=None, onset_scale=1.9):
    if len(items)!=len(result["lines"]):
        raise ValueError("Recognition proposal count does not match timeline")
    changed=[]
    for i,(line,e) in enumerate(zip(result["lines"],items)):
        if line.get("recovered") or not choose(e,cfg):
            continue
        if not all(math.isfinite(e[k]) for k in ("delta","prob","edit","ratio")):
            continue
        units=display_units(e["units"],line["words"])
        a=(line["start"]+1)//2
        b=min(len(scores),line["end"]//2)
        if b-a < 4*len(units):
            continue
        try:
            proposed=project(scores[a:b],[units],result["duration"],tag,2*a,prior=prior,
                             onset_scale=onset_scale)["lines"][0]
        except ValueError:
            continue
        if proposed["start"] < line["start"] or proposed["end"] > line["end"]:
            continue
        source=result["transcript"][line["source_index"]]
        proposed["source_index"]=line["source_index"]
        for w in proposed["words"]:w["segment"]=i
        # A correction remains reviewable. Never clear an independent warning
        # or promise an acoustic likelihood is calibrated confidence.
        mark(proposed,reasons(line)|reasons(proposed)|drift_reasons(proposed,source["start"],source["end"]))
        changed.append((i,proposed))
    if not changed:
        return {**result,"recognition_v2":{"status":"candidate","corrected_lines":0}}
    lines=list(result["lines"])
    for i,line in changed:lines[i]=line
    # Existing line confidence model is hash-bound to old recognizer.
    lines=[{k:v for k,v in l.items() if k!="confidence"} for l in lines]
    return {**result,"lines":lines,"ass":render(lines,tag),
            "recognition_v2":{"status":"candidate","corrected_lines":len(changed)},
            "confidence_model":{"status":"incompatible","reason":"recognition_candidate_changed_timeline"}}


def refine_candidate(result, scores, hidden, net, vocab, cfg, *, tag="off", prior=None, onset_scale=1.9):
    return apply_proposals(result,scores,proposals(result,hidden,net,vocab),cfg,
                           tag=tag,prior=prior,onset_scale=onset_scale)
