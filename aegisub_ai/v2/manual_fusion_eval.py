"""Frozen validation sweep for supplied-Romaji karaoke; no reference times in decoding."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import time

import numpy as np
import torch

from ..backend.manager import ComputeLock
from ..checkpoints import evaluation_split, label_digest, save_json, sha256
from ..lyrics.encoder import cache_path, WEIGHTS
from ..lyrics.sequence_train import load_sequence
from .features import EXPANDED, MODEL, inventory
from .manual_fusion import align_supplied, acoustic_evidence
from .network import labels, load_model, predict
from .onset import evidence, load_detector
from .onset_train import base_cache

ROOT = Path("outputs/onset-v1")
EXTRA = Path("outputs/expanded-v2/features")
OUT = Path("outputs/manual-fusion-v1")
CONTROL = (0., 1., 0., 0.)
# (independent boundary mix, onset scale, learned duration weight, lexical emission weight)
CONFIGS = [
    CONTROL,
    (0., 1., 2., 0.),
    (0., 1., 4., 0.),
    (.5, 1.3, 3., 0.),
    (.75, 1.6, 4., 0.),
    (.5, 1.3, 3., .04),
    (.5, 1.3, 3., .08),
    (.5, 1.3, 3., .16),
    (.75, 1.6, 4., .08),
    (0., 1., 0., .08),
    (.5, 1.3, 0., .08),
]


def errors(result, references):
    onset, offset, starts, ends = [], [], [], []
    checks = 0; short = 0; matched = 0
    for line, ref in zip(result["lines"], references, strict=True):
        units = [u for u in ref["units"] if u["kind"] == "text"]
        checks += bool(line["review"])
        starts.append(line["start"]-ref["start_cs"])
        ends.append(line["end"]-ref["end_cs"])
        matched += int(max(abs(starts[-1]), abs(ends[-1])) <= 25)
        for w, u in zip(line["words"], units, strict=True):
            if w["text"] != u["label"]:
                raise ValueError("Supplied lyrics changed")
            onset.append(w["start"]-u["start_cs"])
            offset.append(w["end"]-u["end_cs"])
            short += w["end"]-w["start"] <= 8
    return dict(onset=onset, offset=offset, starts=starts, ends=ends,
                checks=checks, short=short, matched=matched)


def aggregate(seq):
    data = {k: np.abs(np.asarray([x for r in seq for x in r[k]],dtype=float))*10
            for k in ("onset","offset","starts","ends")}
    total = {"units":len(data["onset"]), "lines":len(data["starts"]),
             "check":sum(r["checks"] for r in seq), "short":sum(r["short"] for r in seq),
             "lines_both250":sum(r["matched"] for r in seq)}
    for k, a in data.items():
        total.update({k+"_50":int((a<=50).sum()),k+"_100":int((a<=100).sum()),
                      k+"_median":round(float(np.median(a)),1),
                      k+"_p90":round(float(np.percentile(a,90)),1)})
    return total


def gate(candidate, baseline, *, validation=False):
    a,b=candidate["total"],baseline["total"]
    min_gain=max(1,round(a["units"]*.002)) if validation else 1
    flags=[]
    if a["onset_100"]<b["onset_100"]+min_gain: flags.append("onset100")
    if a["offset_100"]<b["offset_100"]-round(a["units"]*.005): flags.append("offset100")
    if a["check"]>b["check"]: flags.append("CHECK")
    if a["ends_p90"]>b["ends_p90"]+100: flags.append("line_end_p90")
    for song, current in candidate["songs"].items():
        old=baseline["songs"][song]
        if current["onset_100"]<old["onset_100"]-max(3,round(old["units"]*.03)):
            flags.append("song:"+song)
    return flags


def rank(run):
    t=run["total"]
    return t["onset_100"]+.5*t["onset_50"]+.5*t["offset_100"]+.25*t["lines_both250"]-.25*t["check"]


def run(split, legacy=False, destination=OUT):
    destination.mkdir(parents=True,exist_ok=True)
    output=destination/((("legacy-" if legacy else "")+split)+".json")
    if output.exists():raise FileExistsError(output)
    device="cuda" if torch.cuda.is_available() else "cpu"
    torch.set_num_threads(4)
    dataset=EXPANDED if legacy else ROOT
    files={"timing":MODEL if legacy else ROOT/"control.pt",
           "lyrics":WEIGHTS if legacy else ROOT/"ctc.pt",
           "onset":Path("models/romaji-onset.pt") if legacy else ROOT/"onset.pt",
           "duration":Path("outputs/duration-v1/model.json") if legacy else ROOT/"duration.json"}
    hashes={k:sha256(p) for k,p in files.items()}
    model, tm=load_model(files["timing"])
    net, cm=load_sequence(files["lyrics"],device)
    detector, dm=load_detector(files["onset"])
    selected,snapshot=evaluation_split(inventory(dataset),split,tm,cm)
    if legacy:
        allowed={r["audio"] for r in dm["provenance"]["splits"][split]}
        if not all(r["sha256"] in allowed for r in selected):
            raise ValueError("Onset detector held-out membership mismatch")
        # The deployed detector may have a different saved checksum due to binding.
    else:
        evaluation_split(inventory(dataset),split,dm)
    duration=json.loads(files["duration"].read_text(encoding="utf8"))
    if duration["provenance"]!=snapshot:raise ValueError("Duration prior dataset differs")
    if split=="validation" and not legacy:
        configs=CONFIGS
    else:
        frozen=json.loads((destination/"validation.json").read_text())
        if not frozen["winner"]:raise ValueError("No validation winner frozen")
        if not legacy and frozen["hashes"]!=hashes:raise ValueError("Models changed since validation")
        configs=[CONTROL,tuple(frozen["winner"])]
    runs=[{"config":list(c),"songs":{},"raw":[]} for c in configs]
    start=time.monotonic()
    with ComputeLock():
        for row in selected:
            song=str(row["id"]).zfill(3)
            base=np.load(base_cache(row,EXTRA))
            hidden=torch.from_numpy(np.load(cache_path(row)))
            scores=predict(model,base)
            edges=evidence(detector,base,hidden)
            ac=acoustic_evidence(net,hidden,cm["vocab"])
            truth=labels(row,label_digest(snapshot,row))
            rows=[[u["label"] for u in l["units"] if u["kind"]=="text"] for l in truth]
            for spec,config in zip(runs,configs,strict=True):
                res=align_supplied(scores,rows,len(scores)*2,"off",config,duration,edges,ac)
                record=errors(res,truth)
                spec["songs"][song]=aggregate([record]);spec["raw"].append(record)
            print(split,"legacy" if legacy else "clean",song,"baseline",runs[0]["songs"][song]["onset_100"],
                  "best",max(r["songs"][song]["onset_100"] for r in runs),"seconds",round(time.monotonic()-start,1),flush=True)
    for spec in runs:
        spec["total"]=aggregate(spec.pop("raw"))
    for spec in runs[1:]:
        spec["gate_failures"]=gate(spec,runs[0],validation=split=="validation" and not legacy)
    winners=[r for r in runs[1:] if not r["gate_failures"]]
    winner=max(winners,key=rank)["config"] if winners else None
    report={"split":split,"legacy":legacy,"hashes":hashes,"manifest":snapshot["manifest_sha256"],
            "runs":runs,"winner":winner,"seconds":round(time.monotonic()-start,1),"device":device}
    save_json(report,output)
    for spec in runs:
        print(spec["config"],spec["total"],spec.get("gate_failures"),flush=True)
    print("WINNER",winner,flush=True)
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split",choices=("validation","test"),default="validation")
    parser.add_argument("--legacy",action="store_true")
    parser.add_argument("--dest",type=Path,default=OUT)
    args=parser.parse_args()
    run(args.split,args.legacy,args.dest)
