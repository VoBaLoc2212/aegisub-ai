"""Explicit synthetic acoustic stimuli and independent labels for KA03."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from . import align, ka09_protocol as protocol, with_lyrics_baseline as baseline
from .ka03_alignment import refine
from .units import INITIALS, VOWELS, classes

VARIANT = "bounded_onset_fixed_duration_v1"
PATHS = ("default", "fusion_disabled", "candidate")
# Acoustic proxy cues and reference labels are separate literals. Cues include
# displacement and ambiguous repeated/false peaks, not generated from labels.
CASES = (
    dict(id="chorus", fmt="romaji", source="ka|na\nka|na", track=1,
         rows=[["ka","na"],["ka","na"]], duration_cs=220,
         spans=[[(20,44),(46,70)],[(130,154),(156,180)]]),
    dict(id="break", fmt="romaji", source="mi|ru\nso|ra", track=0,
         rows=[["mi","ru"],["so","ra"]], duration_cs=380,
         spans=[[(10,38),(42,68)],[(286,314),(318,344)]]),
    dict(id="clipped", fmt="romaji",
         source="0:00:00.00 --> 0:00:00.60 ka|na", track=2,
         rows=[["ka","na"]], anchors=[(0,60)], duration_cs=100,
         spans=[[(0,22),(28,58)]]),
    dict(id="weak", fmt="romaji", source="mi|ra", track=0,
         rows=[["mi","ra"]], duration_cs=90, spans=[[(18,40),(42,72)]]),
    dict(id="conflicting", fmt="romaji",
         source="0:00:00.10 --> 0:00:00.60 ka\n0:00:00.40 --> 0:00:00.80 na",
         track=0, error="invalid_input"),
    dict(id="insufficient", fmt="romaji", source="ka|na", track=0,
         rows=[["ka","na"]], duration_cs=10, error="insufficient_audio"),
)
# Each tuple is phonetic cue, activity start/stop and onset peak (cs).
STIMULI = {
    "chorus": (("ka",24,46,26),("na",48,72,52),
               ("ka",82,102,86),("ka",122,152,132),("na",158,182,160)),
    "break": (("mi",12,40,14),("ru",44,70,44),
              ("so",270,312,284),("ra",316,350,320)),
    "clipped": (("ka",0,24,0),("na",24,60,32)),
    "weak": (("mi",10,40,None),("ra",42,78,None)),
    "conflicting": (),
    "insufficient": (),
}


def acoustic_scores(case):
    n = (case.get("duration_cs", 200)+1)//2
    z = np.full((n,len(INITIALS)+len(VOWELS)+3),-5,dtype=np.float32)
    for unit, a,b,peak in STIMULI[case["id"]]:
        vowel, consonant = classes(unit)
        z[a//2:b//2,[vowel,len(VOWELS)+consonant,-3]] = 0,0,4
        if peak is not None:
            z[peak//2,-2] = 5
        z[min(n-1,b//2),-1] = 5
    return z


def _run(case, arm, location):
    z = acoustic_scores(case)
    receipts = []
    original_run = align.run
    def candidate_run(path, lyrics, track=0, tag="k", *args, **kwargs):
        result = original_run(path, lyrics, track, tag, *args, **kwargs)
        rows, windows = align.parse_lyrics(lyrics)
        output, receipt = refine(result,z,rows,result["duration"],track=track,
                                 score_track=case["track"],windows=windows,tag=tag,enabled=True)
        receipts.append(receipt)
        return output
    mode = "default" if arm == "candidate" else arm
    with patch.object(baseline,"_scores",return_value=z):
        if arm == "candidate":
            with patch.object(align,"run",side_effect=candidate_run):
                record = baseline.run_case(case,mode,location)
        else:
            record = baseline.run_case(case,mode,location)
    record["candidate"] = receipts[0] if receipts else None
    return record


def _drift(ref, pred):
    """Per-source-position signed start/end, no matching by timing."""
    if pred is None:
        return []
    actual = {u["id"]:u for line in pred["lines"] for u in line["units"]}
    return [{"id":u["id"], "line_position":i+1, "unit_position":j+1,
             "start_ms":10*(actual[u["id"]]["start_cs"]-u["start_cs"]),
             "end_ms":10*(actual[u["id"]]["end_cs"]-u["end_cs"])}
            for i,line in enumerate(ref["lines"]) for j,u in enumerate(line["units"])
            if u["id"] in actual]


def run_experiment(root):
    """Actual KA01 API/worker/export mock harness. Register before candidate."""
    root=Path(root)
    refs=sorted([baseline._reference(c) for c in CASES if not c.get("error")],
                key=lambda x:x["recording_id"])
    input_receipt=protocol.digest([{"id":c["id"],"source":c["source"],"track":c["track"],
                                      "clock":"20ms","scores":acoustic_scores(c).tolist()}
                                     for c in CASES])
    arms={p:[_run(c,p,root/(p+"-"+c["id"])) for c in CASES] for p in PATHS[:2]}
    default=arms["default"]
    audit={"expected":len(CASES),"scored_reference_cases":len(refs),
           "expected_rejected":sum(c["expected_rejection"] is not None and c["status"]=="rejected" for c in default),
           "unscorable_invalid":0,"missing_input":0,
           "unexpected_rejection":sum(c["status"]!="valid" for c in default if not c["expected_rejection"]),
           "reference_receipt":protocol.digest(refs),"case_manifest_receipt":input_receipt,
           "asr_calls":sum(c["asr_calls"] for c in default)}
    reg=protocol.register(refs,model_receipt=default[0]["model_fixture_sha256"],
                          normalization_id="ka01",input_receipt=input_receipt,
                          family_splits={r["family_id"]:"synthetic_development" for r in refs},
                          effective_fusion_by_recording={c["recording_id"]:c["fusion"]["status"]
                                                         for c in default if c["prediction"]},
                          registered_variants={134:VARIANT},input_audit=audit)
    arms["candidate"]=[_run(c,"candidate",root/("candidate-"+c["id"])) for c in CASES]
    def bundle(records, candidate=False):
        return dict(evidence="synthetic",protocol_receipt=reg["protocol_receipt"],
                    input_receipt=input_receipt,source_commit="0203f55eb258e1bdc0bb14ce173e274dc478ebdd" if candidate else protocol.BASE_COMMIT,
                    model_receipt=default[0]["model_fixture_sha256"],
                    role="candidate" if candidate else "comparator",issue=134 if candidate else None,
                    variant=VARIANT if candidate else "ka01_default",uses_reference_timing=False,
                    asr_calls=sum(c["asr_calls"] for c in records),
                    outputs=[c["prediction"] for c in records if c["prediction"]])
    comparison=protocol.compare(refs,reg,bundle(default),bundle(arms["candidate"],True))
    per_arm={}
    for arm, records in arms.items():
        cases=[]
        for c in records:
            row=dict(recording_id=c["recording_id"],status=c["status"],errors=c["errors"],
                     expected_rejection=c["expected_rejection"],asr_calls=c["asr_calls"],
                     candidate=c["candidate"],wall_ms=c["wall_ms"],fusion=c.get("fusion",{}).get("status"))
            if c["reference"]:
                row["score"]=protocol.score_recording(c["reference"],c["prediction"])
                row["drift"]=_drift(c["reference"],c["prediction"])
            cases.append(row)
        per_arm[arm]=cases
    return dict(schema="ka03-synthetic-v1",evidence="synthetic_only",release="retain_stable",
                registration=reg, comparison=comparison, arms=per_arm)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    args=p.parse_args()
    # Keep all ephemeral IO beside the requested workspace-local receipt.
    with TemporaryDirectory(prefix="ka03-",dir=args.output.parent) as directory:
        result=run_experiment(directory)
    args.output.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n",encoding="utf8")


if __name__=="__main__":
    main()