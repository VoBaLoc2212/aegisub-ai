"""Held-out calibration, locked evaluation and single-file Singing V3 timing preview."""
import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np
import torch

from ..backend.manager import ComputeLock
from ..checkpoints import evaluation_split, label_digest, save_json, sha256
from ..v2.confidence import matched_predictions
from ..v2.features import inventory
from ..v2.network import labels
from ..v2.onset_eval import read_segments
from ..workspace_guard import PROJECT, inside
from .encoder import cache_path, REVISION, features, frontend
from .foreground import CACHE, RUN, PREVIOUS
from .segment import regroup
from .segment_eval import cases
from .segment_train import DATA, verify
from .singing import combine, prepare
from .singing_live import locked_inputs, recognize, export
from .singing_eval import measure
from .timing_refine import design, evidence, fit, risk, calibrate, mandatory
from .timing_train import OUT, TimingNet


def load():
    inside(PROJECT, OUT)
    torch.set_num_threads(4)
    bundle = locked_inputs("cuda")
    meta = torch.load(OUT/"timing.pt",map_location="cpu",weights_only=True)
    if (meta["version"]!="singing-time-2" or meta["base"]!=REVISION
            or meta["ctc"]!=sha256(RUN/"ctc.pt")):
        raise ValueError("Model binding mismatch")
    net = TimingNet()
    net.load_state_dict(meta["state"])
    return net.cuda().eval(), bundle, meta


def fingerprint():
    return {p.name:sha256(p) for p in [OUT/"timing.pt",RUN/"locked.json",Path(__file__),
                                       Path(__file__).with_name("timing_refine.py")]}


def validation_stream(bundle, rows):
    net,meta,lex,cfg = bundle
    old = json.loads((PREVIOUS/"evaluation/frozen.json").read_text())["config"]
    lookup = {str(r["id"]).zfill(3):r for r in rows}
    for sid,raw,ref,scores,prior,edges,support,_,_ in cases("validation",PREVIOUS):
        r = lookup[sid]
        prev = regroup(raw,edges,support,old,"kf")
        x = torch.from_numpy(np.load(cache_path(r)))
        y = torch.from_numpy(np.load(cache_path(r,CACHE)))
        _,segments = read_segments(RUN/"validation"/(sid+".json"),r)
        ev = prepare(prev,x,y,net,meta["vocab"],segments,scores,prior)
        yield sid,combine(prev,ev,scores,lex,cfg,prior),x,ref


def outcomes(result,ref):
    words = [w for l in result["lines"] for w in l["words"]]
    matched = matched_predictions(ref[0],words)
    sizes = np.array([len(l["words"]) for l in result["lines"]])
    misses = np.split(np.array([i not in matched for i in range(len(words))]),sizes.cumsum()[:-1])
    return np.array([sum(x) for x in misses]),sizes


def assessment(result, ref):
    counts = measure(result,ref)
    misses,sizes = outcomes(result,ref)
    checks = np.array([l["review"] for l in result["lines"]])
    bad = misses > .5*sizes
    counts.update(severe=int(bad.sum()), severe_unchecked=int((bad & ~checks).sum()))
    return counts


def rate(c):
    return c["unchecked_misses"]/max(1,c["unchecked"])


def validate():
    net,bundle,meta = load()
    rows,_ = evaluation_split(inventory(DATA),"validation",meta,bundle[1])
    original = Counter()
    records = []
    for sid,base,x,ref in validation_stream(bundle,rows):
        original.update(assessment(base,ref))
        records.append((sid,base,evidence(net,bundle[0],bundle[1]["vocab"],x,base),ref))
    print("Control",dict(original),flush=True)
    if len(records)!=12 or original["errors"]!=1978 or original["check"]!=244:
        raise ValueError("Unexpected validation replay")
    candidates = []
    models = {}
    for radius in (1,2,3,4):
        inputs = []
        total = Counter()
        for sid,base,ev,ref in records:
            result,x = design(base,ev,radius)
            misses,sizes = outcomes(result,ref)
            inputs.append((x,misses,sizes,np.array([mandatory(l) for l in result["lines"]])))
            total.update(assessment(result,ref))
        x,m,n,protected = [np.concatenate(v) for v in zip(*inputs)]
        fold = np.repeat(np.arange(len(inputs)),[len(item[0]) for item in inputs])
        pred = np.empty(len(x))
        for group in np.unique(fold):
            train = fold!=group
            pred[~train] = risk(fit(x[train],m[train],n[train]),x[~train])
        models[radius] = fit(x,m,n)
        for value in range(20,61):
            threshold = value/100
            check = (pred>=threshold)|protected
            c = dict(total,check=int(check.sum()),review_units=int(n[check].sum()),
                     unchecked=int(n[~check].sum()),unchecked_misses=int(m[~check].sum()),
                     severe_unchecked=int(((m>.5*n)&~check).sum()))
            eligible = (c["hit100"]>=original["hit100"] and c["hit50"]>=original["hit50"]-10
                        and c["review_units"]<original["review_units"] and c["check"]<original["check"]
                        and rate(c)<=rate(original) and c["severe_unchecked"]<=original["severe_unchecked"])
            candidates.append(dict(radius=radius,threshold=threshold,counts=c,eligible=eligible,
                                   raw_check=total["check"]))
    save_json(dict(base=original,candidates=candidates), OUT/"validation.json")
    ok = [r for r in candidates if r["eligible"]]
    if not ok:
        raise ValueError("No safe validation configuration")
    # Prefer the highest unchecked precision with headroom below the review target.
    def key(r):
        c = r["counts"]
        return (max(0,c["check"]/c["lines"]-.31),rate(c)-c["hit100"]/c["units"],c["severe_unchecked"])
    chosen = min(ok,key=key)
    print("Selected",chosen,flush=True)
    save_json(dict(selection=chosen,model=models[chosen["radius"]],hashes=fingerprint(),
                   validation=sha256(OUT/"validation.json")),OUT/"locked.json")


def apply(base,x,net,bundle,lock):
    cfg = lock["selection"]
    ev = evidence(net,bundle[0],bundle[1]["vocab"],x,base)
    got, matrix = design(base,ev,cfg["radius"])
    revised = calibrate(got,risk(lock["model"],matrix),cfg["threshold"])
    if [[w["text"] for w in l["words"]] for l in revised["lines"]] != [
            [w["text"] for w in l["words"]] for l in base["lines"]]:
        raise ValueError("Text drift")
    return revised


def evaluate(media,output):
    lock = json.loads((OUT/"locked.json").read_text())
    if lock["hashes"] != fingerprint() or lock["validation"] != sha256(OUT/"validation.json"):
        raise ValueError("Locked settings changed")
    net,bundle,meta = load()
    if media:
        path = inside(PROJECT,media)
        out = inside(PROJECT,output)
        if not out.is_relative_to(PROJECT/"outputs") or out.exists():
            raise ValueError("Use a new folder under outputs")
        from ..recognize import decode
        base = recognize(path,0,bundle)["singing"]
        x = features(decode(path),frontend("cuda"))
        export({"original":base,"refined":apply(base,x,net,bundle,lock)},out,"preview")
        return
    rows = inventory(DATA)
    verify(rows,bundle[1])
    selected,snap = evaluation_split(rows,"test",meta,bundle[1])
    out = OUT/"test"
    out.mkdir(exist_ok=False)
    totals = dict(original=Counter(),refined=Counter())
    songs = {}
    for r in selected:
        sid = str(r["id"]).zfill(3)
        base = recognize(inside(PROJECT,r["path"]),0,bundle)["singing"]
        x = torch.from_numpy(np.load(cache_path(r)))
        results = dict(original=base,refined=apply(base,x,net,bundle,lock))
        export(results,out,sid)
        groups = [[u for u in l["units"] if u["kind"]=="text"]
                  for l in labels(r,label_digest(snap,r))]
        ref = ([u for g in groups for u in g],sorted(g[0]["start_cs"] for g in groups if g),
               sorted(g[-1]["end_cs"] for g in groups if g))
        songs[sid] = {k:assessment(v,ref) for k,v in results.items()}
        for k,c in songs[sid].items():
            totals[k].update(c)
        print(sid,totals["refined"]["check"],totals["refined"]["lines"],flush=True)
    save_json(dict(totals=totals,songs=songs,lock=sha256(OUT/"locked.json")),out/"summary.json")
    print(totals,flush=True)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["validation","test","preview"])
    p.add_argument("--media",type=Path)
    p.add_argument("--output",type=Path)
    args = p.parse_args()
    with ComputeLock():
        if args.action=="validation":
            validate()
        elif args.action=="test":
            evaluate(None,None)
        elif args.media and args.output:
            evaluate(args.media,args.output)
        else:
            p.error("Provide --media and --output")
