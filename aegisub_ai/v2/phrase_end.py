"""Conservative endpoint-only refinement for the final unit of each lyric row.

Extend only through sustained vocal activity to an observed VAD release and
nearby fused offset peak. Never shift onsets, touch text, cross the next
line, or infer absent lyrics. This stage deliberately runs AFTER recovery.
"""
from copy import deepcopy
from pathlib import Path
import json
import numpy as np
from ..ass import render, timestamp
from ..checkpoints import sha256
from .review import UNIT_DURATION, TIMING_DRIFT, drift_reasons, mark, reasons, unit_reasons

VERSION = "romaji-phrase-end-v1"
DEPLOYED = Path("models/romaji-phrase-end.json")
DEFAULT = {
    "threshold": .65, "quiet_frames": 3, "max_extend_frames": 100,
    "smooth_frames": 5, "snap_frames": 4, "offset_distance_cost": .12,
}

def check_config(config):
    if set(config) != set(DEFAULT):
        raise ValueError("Invalid phrase-end parameters")
    t,q,e,s,w,c = (config[k] for k in DEFAULT)
    if not (.3 <= t <= .9 and type(q) is int and 3 <= q <= 8
            and type(e) is int and 20 <= e <= 150
            and type(s) is int and s == 5 and type(w) is int and 0 <= w <= 5
            and .05 <= c <= .5):
        raise ValueError("Unsafe phrase-end parameters")
    return config

def smoothed(probability, frames=5):
    return np.convolve(probability,np.ones(frames)/frames,"same")

def endpoint(a, b, limit, prob, offset, config):
    """Inputs/return are 20 ms frame indices. Baseline release is b."""
    th = config["threshold"]
    quiet = config["quiet_frames"]
    maximum = config["max_extend_frames"]
    if limit-b < 4 or b+quiet >= len(prob):
        return b
    # Both the final occupied frame and immediate tail must look voiced.
    if np.mean(prob[max(a,b-4):b+3]) < th:
        return b
    hi = min(limit,b+maximum,len(prob)-quiet)
    release = None
    for t in range(b+3,hi+1):
        if (prob[t:t+quiet] < th).mean() >= .8:
            release = t
            break
    if release is None:
        # In particular, reaching the next onset without a voice release
        # is not convincing evidence of a sustained final unit.
        return b
    snap = config["snap_frames"]
    candidates = np.arange(max(b+3,release-snap),min(hi,release+snap)+1)
    merit=offset[candidates]-config["offset_distance_cost"]*abs(candidates-release)
    return int(candidates[int(np.argmax(merit))])

def refine_phrase_ends(result, scores, probability, config=None, tag="off"):
    """Return a new timeline, changing only final ends with acoustic support."""
    config=check_config(dict(DEFAULT if config is None else config))
    scores=np.asarray(scores,dtype=float)
    probability=np.asarray(probability,dtype=float)
    if (scores.ndim!=2 or scores.shape[1]<3 or probability.ndim!=1
            or len(scores)!=len(probability) or len(probability)<5
            or not np.isfinite(scores).all() or not np.isfinite(probability).all()
            or not np.all((probability>=0)&(probability<=1))):
        raise ValueError("Incompatible phrase-end evidence")
    p=smoothed(probability,config["smooth_frames"])
    offsets=scores[:,-1]
    lines=deepcopy(result["lines"])
    changed=0
    extension=0
    for i,line in enumerate(lines):
        if not line.get("words"):
            continue
        word=line["words"][-1]
        source=result["transcript"][line["source_index"]]
        if word["end"] != line["end"] or word["end"] <= word["start"]:
            # A manually anchored or structurally different row is untouched.
            continue
        a,b=word["start"]//2,word["end"]//2
        limit=min(len(p)-1,result["duration"]//2,
                  lines[i+1]["start"]//2 if i+1<len(lines) else result["duration"]//2)
        if not (0 <= a < len(p) and a <= b <= limit):
            continue
        candidate=endpoint(a,b,limit,p,offsets,config)
        if candidate==b:
            continue
        end=candidate*2
        if end <= word["end"] or end > result["duration"] or (i+1<len(lines) and end>lines[i+1]["start"]):
            continue
        extension += end-word["end"]
        changed += 1
        word["end"] = end
        line["end"] = end
        line["label"] = f'{timestamp(line["start"])}  –  {timestamp(end)}'
        # The previous timing-dependent warnings are recomputed, while ASR,
        # reading, onset, recovered and any unknown reason remain intact.
        retained = reasons(line)-{UNIT_DURATION,TIMING_DRIFT}
        mark(line,retained|unit_reasons(line["words"])|
             drift_reasons(line,source["start"],source["end"]))
    updated={**result,"lines":lines,"ass":render(lines,tag),
             "phrase_end":{"status":"applied","version":VERSION,"changed_lines":changed,
                           "extension_cs":extension,"config":config}}
    if changed and ("confidence_model" in updated or any("confidence" in l for l in lines)):
        # A calibrated confidence prediction is meaningful only on its own
        # validated timing distribution. Do not carry stale scores forward.
        for l in lines:
            l.pop("confidence",None)
        updated["confidence_model"]={"status":"stale_phrase_end"}
    return updated

def apply_installed(result, scores, probability, binding, tag="off", path=DEPLOYED):
    """Optional hash-bound stage; caller supplies actual component binding."""
    path=Path(path)
    if not path.is_file():
        return result
    try:
        model=json.loads(path.read_text(encoding="utf-8"))
        if (model["version"]!=VERSION or model.get("validated") is not True
                or model["binding"]!=binding):
            return {**result,"phrase_end":{"status":"incompatible"}}
        updated=refine_phrase_ends(result,scores,probability,model["config"],tag)
        updated["phrase_end"]["sha256"]=sha256(path)
        return updated
    except (OSError,ValueError,RuntimeError,KeyError,TypeError,AttributeError,IndexError) as exc:
        return {**result,"phrase_end":{"status":"fallback","reason":type(exc).__name__}}
