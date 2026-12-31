"""Paired replay with validation-only selection and one frozen test pass."""
import argparse
from collections import Counter
from pathlib import Path
import json

import numpy as np
import torch

from ..backend.manager import ComputeLock
from ..checkpoints import evaluation_split, label_digest, save_json, sha256
from ..v2.duration import Prior
from ..v2.features import inventory
from ..v2.network import labels
from ..v2.recovery import recover_result
from .encoder import REVISION, cache_path
from .recognition_v2 import CONFIGS, apply_proposals
from .recognition_v2_eval import RECOVERY, ROOT, metrics
from .segment_train import DATA, DEST, PARENT, boundary_net, verify
from .segment import acoustic_evidence, regroup
from .sequence_train import load_sequence


def count_matches(actual, expected, tolerance=25):
    # Maximum one-to-one chronological matches within 250 ms.
    i = n = 0
    for t in sorted(actual):
        while i < len(expected) and expected[i] < t-tolerance:
            i += 1
        if i < len(expected) and expected[i] <= t+tolerance:
            n += 1
            i += 1
    return n


def score(result, refs, starts, ends):
    lines = result["lines"]
    excluded = result.get("excluded_fragments", [])
    return dict(metrics(result, refs), reference_lines=len(starts),
                starts=count_matches([l["start"] for l in lines], starts),
                ends=count_matches([l["end"] for l in lines], ends),
                review_units=sum(len(l["words"]) for l in lines if l["review"]),
                output_units=sum(len(l["words"]) for l in lines), excluded=len(excluded),
                excluded_overlap=sum(any(x["line"]["start"] <= u["start_cs"] < x["line"]["end"]
                                         for u in refs) for x in excluded))


def boundary_f1(total):
    return (total["starts"] + total["ends"]) / (total["reference_lines"] + total["lines"])


def passed(base, got):
    return (got["errors"] < base["errors"] and got["check"] < base["check"]
            and got["review_units"] < base["review_units"]
            and got["hit100"] >= base["hit100"] and boundary_f1(got) > boundary_f1(base)
            and got["check"] * base["lines"] < base["check"] * got["lines"])


def cases(split, dest):
    torch.set_num_threads(3)
    net, meta = load_sequence(dest/"ctc.pt", "cuda")
    bm = torch.load(dest/"boundary.pt", map_location="cpu", weights_only=True)
    if bm["base"] != REVISION or bm["version"] != "line-boundary-1" or meta["parent_sha256"] != sha256(PARENT):
        raise ValueError("Model version mismatch")
    boundary = boundary_net()
    boundary.load_state_dict(bm["state"])
    boundary.eval().cuda()
    all_rows = inventory(DATA)
    verify(all_rows, meta)
    rows, snap = evaluation_split(all_rows, split, meta, bm)
    old = torch.load(ROOT/"ctc.pt", map_location="cpu", weights_only=True)
    _, previous = evaluation_split(inventory(ROOT), split, old)
    if previous["splits"][split] != snap["splits"][split]:
        raise ValueError("Held-out data changed")
    prior = Prior(json.loads((ROOT/"duration.json").read_text()), 6.)
    cfg = json.loads((RECOVERY/"selected.json").read_text())["config"]
    recorded = json.loads((RECOVERY/(split+"-recovery.json")).read_text())
    base = next(x for x in recorded["runs"] if x["config"] == cfg)
    for row in rows:
        sid = str(row["id"]).zfill(3)
        path = RECOVERY/split/(sid+".json")
        data = json.loads(path.read_text())
        raw = json.loads((RECOVERY/(split+"-retry")/(sid+".json")).read_text())
        groups = [[u for u in l["units"] if u["kind"] == "text"] for l in labels(row, label_digest(snap, row))]
        refs = [u for g in groups for u in g]
        if data["sha256"] != row["sha256"] or raw["sha256"] != row["sha256"] or data["refs"] != refs:
            raise ValueError("Replay mismatch")
        reference = (refs, sorted(g[0]["start_cs"] for g in groups if g),
                     sorted(g[-1]["end_cs"] for g in groups if g))
        with np.load(path.with_suffix(".npz")) as f:
            scores, vad = f["scores"], f["prob"]
        result = recover_result(data["result"], scores, vad, raw["decoded"], cfg, prior=prior, onset_scale=1.9)
        baseline = score(result, *reference)
        if any(baseline[k] != base["songs"][sid][k] for k in ("errors","hit100","check","lines","chars")):
            raise ValueError("Baseline drift")
        hidden = torch.from_numpy(np.load(cache_path(row)))
        edges, support, items = acoustic_evidence(result, hidden, net, meta["vocab"], boundary, vad)
        yield sid, result, reference, scores, prior, edges, support, items, baseline


def evaluate(split, dest, out):
    fingerprints = {p.name: sha256(p) for p in
                    [dest/"ctc.pt", dest/"boundary.pt", ROOT/"duration.json", RECOVERY/"selected.json",
                     DATA/"manifest.json", Path(__file__), Path(__file__).with_name("segment.py")]}
    selection = out/"frozen.json"
    if (out/(split+".json")).exists():
        raise FileExistsError(split)
    if split == "test":
        frozen = json.loads(selection.read_text())
        if not frozen["passed"] or frozen["hashes"] != fingerprints:
            raise ValueError("No valid validation selection")
        configs = [frozen["config"]]
    else:
        if selection.exists():
            raise FileExistsError(selection)
        configs = [dict(ctc=ctc, vad=v, peak=p, join=j, split=s)
                   for ctc in [None, CONFIGS[0], CONFIGS[2], CONFIGS[4]]
                   for v,p in [(.10,.50), (.18,.60), (.26,.65)]
                   for j,s in [(.25,.7), (.45,.6), (.6,.55)]]
    runs = [dict(config=c, songs={}, total=Counter()) for c in configs]
    base, original = Counter(), {}
    for sid, result, reference, scores, prior, edges, support, items, baseline in cases(split, dest):
        original[sid] = baseline
        base.update(baseline)
        revised = {}
        # Line grouping preserves all units and timestamps. Cache expensive edit distances.
        text_metrics = {}
        for run in runs:
            cfg = run["config"]
            key = str(cfg["ctc"])
            if key not in revised:
                revised[key] = apply_proposals(result, scores, items, cfg["ctc"], prior=prior) if cfg["ctc"] else result
            got = regroup(revised[key], edges, support, cfg)
            cache_key = (key, cfg["vad"], cfg["peak"])
            if cache_key not in text_metrics:
                text_metrics[cache_key] = score(got, *reference)
            m = dict(text_metrics[cache_key])
            ls = got["lines"]
            m.update(lines=len(ls), check=sum(l["review"] for l in ls),
                     starts=count_matches([l["start"] for l in ls], reference[1]),
                     ends=count_matches([l["end"] for l in ls], reference[2]),
                     weak=sum("LOW_ONSET_STRENGTH" in l["review_reasons"] for l in ls),
                     drift=sum("TIMING_DRIFT" in l["review_reasons"] for l in ls))
            run["songs"][sid] = m
            run["total"].update(m)
        print(split, sid, flush=True)
    for run in runs:
        run["passed"] = passed(base, run["total"])
    eligible = [r for r in runs if r["passed"]]
    best = min(eligible, key=lambda r: (r["total"]["errors"] + 10*r["total"]["excluded_overlap"],
                                       -boundary_f1(r["total"]), r["total"]["check"])) if eligible else None
    save_json(dict(hashes=fingerprints, base=base, original=original, runs=runs), out/(split+".json"))
    if split == "validation":
        save_json(dict(hashes=fingerprints, passed=bool(best), config=best["config"] if best else None), selection)
    print("Baseline", dict(base), "Passed", len(eligible), flush=True)
    r = best or runs[0]
    print("Evaluated", r["config"], dict(r["total"]), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=["validation", "test"])
    parser.add_argument("--dest", type=Path, default=DEST)
    parser.add_argument("--out", type=Path, default=DEST/"evaluation")
    args = parser.parse_args()
    with ComputeLock():
        evaluate(args.split, args.dest, args.out)
