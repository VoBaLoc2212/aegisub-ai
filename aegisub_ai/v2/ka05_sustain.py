"""Isolated sustain-only synthetic experiment; no serving or training."""
from copy import deepcopy

import numpy as np

from . import ka04_duration as control

STEP_CS = 2
MAX_FRAMES = 65534
MAX_SHIFT_CS = 20
MAX_SCAN_CS = 400
MIN_CONTINUITY_CS = 36
QUIET_FRAMES = 3


def rules():
    return {"version":"ka05-sustain-release-v1","default":"off",
            "clock_cs":STEP_CS,"max_shift_cs":MAX_SHIFT_CS,"max_scan_cs":MAX_SCAN_CS,
            "minimum_continuity_cs":MIN_CONTINUITY_CS,"quiet_frames":QUIET_FRAMES,
            "channels":["vocal","continuity","attack","breath"],
            "strong_vocal":.65,"strong_continuity":.65,
            "quiet_vocal":.25,"quiet_continuity":.45,
            "secondary_attack":.70,"breath_conflict":.60,
            "control":"ka04 unchanged current", "reference_timing_input":False,
            "training_allowed":False,"release":"retain_stable"}


def _receipt(line,status,reason,units=()):
    return {"line":deepcopy(line),"status":status,"reason":reason,"units":list(units)}


def _classify(scores, start, end, limit):
    """Return independent acoustic-only held decision and proposed absolute release."""
    if start % STEP_CS or end % STEP_CS or end-start > MAX_SCAN_CS:
        return "uncertain", "unsupported_frame_geometry", None
    scan_start=start+8
    stop=min(limit,end+MAX_SHIFT_CS+QUIET_FRAMES*STEP_CS,start+MAX_SCAN_CS)
    if stop-scan_start < MIN_CONTINUITY_CS+QUIET_FRAMES*STEP_CS:
        return "uncertain","insufficient_scan_budget",None
    frames=scores[scan_start//STEP_CS:stop//STEP_CS]
    # Any later attack/breath evidence inside the local scan makes a
    # continuous note ambiguous. Do not use specific lyric or target label.
    if np.any(frames[:,2]>=.70):
        return "uncertain","secondary_attack",None
    if np.any(frames[:,3]>=.60):
        return "uncertain","breath_conflict",None
    strong=(frames[:,0]>=.65)&(frames[:,1]>=.65)
    quiet=(frames[:,0]<=.25)&(frames[:,1]<=.45)
    n=0
    while n<len(strong) and strong[n]:
        n+=1
    if n==len(strong) or n+QUIET_FRAMES>len(strong) or not np.all(quiet[n:n+QUIET_FRAMES]):
        return "uncertain","release_not_resolved",None
    # A separate isolated strong fragment after quiet is not evidence to
    # join two notes on this unit. Conservatively abstain rather than merge.
    if np.any(strong[n+QUIET_FRAMES:]):
        return "uncertain","renewed_continuity",None
    if n*STEP_CS<MIN_CONTINUITY_CS:
        return "not_held","short_continuity",None
    return "held","clear_release",scan_start+n*STEP_CS


def refine_line(line, scores, *, duration_cs, track, score_track, enabled=False):
    """Only release may move within original line, unchanged starts/explicit rests.

    Scores: finite float/number array on exact 0-origin 2cs selected-track
    clock, columns vocal, continuity, attack, breath. No target/reference
    arguments. The unchanged-source KA04 control is fetched before analysis.
    """
    if not enabled:
        return _receipt(line,"disabled","off_by_default")
    base=control.allocate_line(line,mode="current")
    if base["status"]!="control":
        return _receipt(line,"abstained","invalid_control")
    if (type(track) is not int or track < 0 or type(score_track) is not int
            or track != score_track):
        return _receipt(line,"abstained","track_mismatch")
    if (type(duration_cs) is not int or duration_cs<line["end_cs"] or duration_cs<=0
            or not isinstance(scores,np.ndarray) or scores.ndim!=2 or scores.shape[1]!=4
            or len(scores)!=(duration_cs+1)//STEP_CS or len(scores)>MAX_FRAMES
            or scores.dtype.kind not in "fiu" or not np.isfinite(scores).all()
            or np.any(scores<0) or np.any(scores>1)):
        return _receipt(line,"abstained","invalid_clock_or_scores")
    out=deepcopy(base["line"])
    receipts=[]
    for i,unit in enumerate(line["units"]):
        ident=unit["id"]
        if unit["rest"]:
            receipts.append({"id":ident,"classification":"rest","reason":"explicit_rest","delta_cs":0})
            continue
        start,end=unit["start_cs"],unit["end_cs"]
        cap=line["units"][i+1]["start_cs"] if i+1<len(line["units"]) else line["end_cs"]
        classification,reason,release=_classify(scores,start,end,cap)
        move=0
        if classification=="held":
            if unit.get("locked_end_cs") is not None:
                reason="locked_release"
            elif not (start+control.MIN_SUNG_CS<=release<=cap) or abs(release-end)>MAX_SHIFT_CS:
                reason="release_outside_budget"
            else:
                move=release-end
                out["units"][i]["end_cs"]=release
                reason="shifted_release" if move else "release_unchanged"
        receipts.append({"id":ident,"classification":classification,"reason":reason,"delta_cs":move})
    # No change to identity, source onsets, line anchors, explicit rests,
    # adjacent line bounds or user locks; only the unnamed slack may change.
    try:
        control._validate_line(out)
        if control._rest_spans(out)!=control._rest_spans(line):
            raise ValueError("rest_changed")
        if {k:v for k,v in line.items() if k!="units"} != {k:v for k,v in out.items() if k!="units"}:
            raise ValueError("line_changed")
        for a,b in zip(line["units"],out["units"],strict=True):
            if {k:v for k,v in a.items() if k!="end_cs"} != {k:v for k,v in b.items() if k!="end_cs"}:
                raise ValueError("unit_changed")
            if a.get("locked_end_cs") is not None and a["end_cs"]!=b["end_cs"]:
                raise ValueError("lock_changed")
    except ValueError:
        return _receipt(line,"abstained","invariant_failed")
    moved=any(r["delta_cs"] for r in receipts)
    return _receipt(out,"applied" if moved else "unchanged",
                    "bounded_release" if moved else "no_safe_shift",receipts)