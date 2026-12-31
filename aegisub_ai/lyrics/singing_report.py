"""Validate exported previews and summarize paired, per-song changes without lyrics."""
import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

from ..ass import read_time
from ..checkpoints import save_json
from ..workspace_guard import PROJECT, inside
from .foreground import RUN


def validate(folder, sid, counts):
    result = json.loads((folder/(sid+".json")).read_text(encoding="utf8"))
    ass = (folder/(sid+".ass")).read_text(encoding="utf-8-sig")
    if ass != result["ass"]:
        raise ValueError("Export differs from preview")
    rows = [s.split(",", 9) for s in ass.splitlines() if s.startswith("Dialogue:")]
    if len(rows) != counts["lines"] or sum(r[4]=="CHECK" for r in rows) != counts["check"]:
        raise ValueError("Mismatched line or review count")
    for i,(row,line) in enumerate(zip(rows,result["lines"],strict=True)):
        start,end = read_time(row[1]),read_time(row[2])
        duration = sum(int(d) for d in re.findall(r"\\kf?(\d+)",row[-1]))
        if not (0 <= start < end <= result["duration"]) or duration != end-start:
            raise ValueError("Invalid karaoke duration")
        if (start,end,row[4]=="CHECK") != (line["start"],line["end"],line["review"]):
            raise ValueError("ASS event metadata drift")
        cursor = start
        for w in line["words"]:
            if not cursor <= w["start"] < w["end"] <= end or w["segment"] != i:
                raise ValueError("Invalid word span")
            cursor = w["end"]
        if any(i not in result["transcript"][s]["rows"] for s in line.get("source_indices",[line["source_index"]])):
            raise ValueError("Invalid source mapping")
    return len(rows)


def report(path):
    doc = json.loads((path/"summary.json").read_text())
    if len(doc["songs"]) != 12:
        raise ValueError("Incomplete holdout")
    rows = []
    quality = Counter()
    for sid, modes in doc["songs"].items():
        before = modes["previous"]
        current = modes["singing"]
        for name,c in modes.items():
            quality["events"] += validate(path/name,sid,c)
            quality["files"] += 1
        row = dict(song=sid, characters=current["chars"])
        for name,c in modes.items():
            row[name+"_cer_pct"] = round(100*c["errors"]/c["chars"],3)
            row[name+"_check_pct"] = round(100*c["check"]/c["lines"],3)
            for metric in ("errors","check","lines","hit100","review_units"):
                row[name+"_"+metric] = c[metric]
        for metric in ("errors","check","hit100","review_units"):
            row[metric+"_delta"] = current[metric]-before[metric]
        for metric in ("repeats","confirmed","rescued","changes"):
            row[metric] = current.get(metric,0)
        rows.append(row)
    for name,values in doc["totals"].items():
        recomputed = Counter()
        for modes in doc["songs"].values():
            recomputed.update(modes[name])
        if recomputed != Counter(values):
            raise ValueError("Totals do not match per-song counts")
    with (path/"comparison.csv").open("x",encoding="utf-8-sig",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    save_json(dict(quality),path/"export-checks.json")
    print(dict(quality))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=RUN/"live-test")
    report(inside(PROJECT,parser.parse_args().root))
