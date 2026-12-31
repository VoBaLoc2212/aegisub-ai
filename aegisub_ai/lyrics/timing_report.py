"""Audit frozen exports and measure timing on the same chronological word pairs."""
from collections import Counter
from pathlib import Path
import csv
import json

from ..checkpoints import save_json, sha256
from ..v2.features import inventory
from ..v2.units import latin
from ..workspace_guard import PROJECT, inside
from .segment_train import DATA
from .singing_report import validate
from .timing_train import OUT


def pairs(refs, old, new):
    # Use symmetric midpoint anchors. Never select a different reference to
    # flatter either decoder. Require one-to-one monotone text matches.
    last = -1
    for a,b in zip(old,new,strict=True):
        if a["text"] != b["text"]:
            raise ValueError("Changed words")
        mid = (a["start"]+b["start"])/2
        choices = []
        for i in range(last+1,len(refs)):
            t = refs[i]["start_cs"]
            if t>mid+10:
                break
            if abs(t-mid)<=10 and latin(refs[i]["label"])==latin(a["text"]):
                choices.append((abs(t-mid),i))
        if choices:
            last = min(choices)[1]
            yield refs[last],a,b


def audit():
    root = inside(PROJECT,OUT/"test")
    doc = json.loads((root/"summary.json").read_text())
    lock = json.loads((OUT/"locked.json").read_text())
    if doc["lock"]!=sha256(OUT/"locked.json"):
        raise ValueError("Selection changed")
    threshold = lock["selection"]["threshold"]
    lookup = {str(r["id"]).zfill(3):r for r in inventory(DATA) if r["split"]=="test"}
    if set(lookup)!=set(doc["songs"]) or len(lookup)!=12:
        raise ValueError("Incomplete test set")
    counts = Counter()
    totals = {"original": Counter(),"refined": Counter()}
    rows = []
    queue = []
    for sid,song in doc["songs"].items():
        results = {}
        row = {"id":sid}
        for k,c in song.items():
            totals[k].update(c)
            counts["events"] += validate(root/k,sid,c)
            counts["files"] += 1
            results[k] = json.loads((root/k/(sid+".json")).read_text(encoding="utf8"))
            row[k+"_check"] = c["check"]
            row[k+"_lines"] = c["lines"]
            row[k+"_check_pct"] = round(100*c["check"]/c["lines"],3)
            row[k+"_cer_pct"] = round(100*c["errors"]/c["chars"],3)
            row[k+"_joint100"] = c["hit100"]
            row[k+"_unchecked_misses"] = c["unchecked_misses"]
            row[k+"_unchecked"] = c["unchecked"]
        rows.append(row)
        for i,(a,b) in enumerate(zip(results["original"]["lines"],results["refined"]["lines"],strict=True),1):
            if a["text"] != b["text"]:
                raise ValueError("Lyrics changed")
            if b["review"]:
                queue.append(dict(song=sid,line=i,start_cs=b["start"],end_cs=b["end"],
                                  estimated_miss_pct=round(100*b["unit_error_risk"],2),
                                  flags=" | ".join(b["review_reasons"])))
            counts["cleared"] += int(a["review"] and not b["review"])
            counts["new_flags"] += int(b["review"] and not a["review"])
            counts["timing_only_check"] += bool(b["timing_warnings"])
            counts["protected_high_risk"] += b["unit_error_risk"]>=threshold
        refs = [u for s in Path(lookup[sid]["path"]).with_suffix(".labels.jsonl").read_text(encoding="utf-8-sig").splitlines()
                if s.strip() for u in json.loads(s)["units"] if u["kind"]=="text"]
        words = [[w for l in results[k]["lines"] for w in l["words"]] for k in totals]
        for r,a,b in pairs(refs,*words):
            counts["paired"] += 1
            for name,w in [("original",a),("refined",b)]:
                counts[name+"_onset_ms"] += 10*abs(w["start"]-r["start_cs"])
                counts[name+"_offset_ms"] += 10*abs(w["end"]-r["end_cs"])
                counts[name+"_duration_ms"] += 10*abs(w["end"]-w["start"]-r["end_cs"]+r["start_cs"])
    if totals != doc["totals"]:
        raise ValueError("Totals changed")
    for key in list(counts):
        if key.endswith("_ms"):
            counts[key] = round(counts[key]/counts["paired"],3)
    with (root/"comparison.csv").open("x",encoding="utf-8-sig",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with (root/"review.csv").open("x",encoding="utf-8-sig",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=["song","line","start_cs","end_cs","estimated_miss_pct","flags"])
        writer.writeheader()
        writer.writerows(sorted(queue,key=lambda r:-r["estimated_miss_pct"]))
    save_json(dict(counts),root/"audit.json")
    print(dict(counts))


if __name__=="__main__":
    audit()
