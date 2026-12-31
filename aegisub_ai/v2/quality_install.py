"""Publish quality models only after fixed validation, test and runtime gates."""
import argparse
import json
import os
import shutil
import tempfile
from pathlib import Path

from ..checkpoints import sha256,save_json
from ..lyrics.encoder import WEIGHTS
from .features import MODEL
from .duration import DEPLOYED as DURATION
from .vad import DEPLOYED as VAD,load_vad
from .confidence import DEPLOYED as CONF
from .quality import PROFILE,recovery_config


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def exclusive_copy(source,dest):
    with tempfile.NamedTemporaryFile(dir=dest.parent,delete=False,suffix=".part") as f:
        temp=Path(f.name)
    try:
        shutil.copyfile(source,temp)
        os.link(temp,dest)
    finally:
        temp.unlink(missing_ok=True)


def install(root,onset_root):
    paths=[VAD,PROFILE,CONF]
    if any(p.exists() for p in paths):
        raise FileExistsError("Archive existing quality weights before explicit promotion")
    chosen=read(root/"selected.json")
    config=chosen["config"]
    recovery_config({"config":config})
    if not chosen["validation_gate"]:
        raise ValueError("No validation recovery winner")
    vad_hash=sha256(root/"vad.pt")
    _,meta=load_vad(root/"vad.pt")
    onset_path=DURATION.with_name("romaji-onset.pt")
    import torch
    from .onset import load_detector

    _,onset=load_detector(onset_root/"onset.pt")
    _,installed_onset=load_detector(onset_path)
    if (meta.get("provenance")!=onset.get("provenance") or
        any(not torch.equal(v,installed_onset["state"][k]) for k,v in onset["state"].items())):
        raise ValueError("Onset/VAD lineage mismatch")
    binding=dict(vad=vad_hash,timing=sha256(MODEL),lyrics=sha256(WEIGHTS),
                 duration=sha256(DURATION),onset=sha256(onset_path))
    if installed_onset["duration_sha256"]!=binding["duration"]:
        raise ValueError("Deployed timing pipeline changed")
    reports={}
    for stage in ("validation","test","legacy-test"):
        a=root/("audit-"+stage+".json")
        r=root/(stage+"-recovery.json")
        audit=read(a);evaluation=read(r)
        if audit["models"]!={"vad":vad_hash,"onset":sha256(onset_root/"onset.pt")}:
            raise ValueError("VAD/onset changed after evaluation")
        runs=[x for x in evaluation["runs"] if x["config"]==config]
        if len(runs)!=1 or (stage!="validation" and len(evaluation["runs"])!=1):
            raise ValueError("Test must use the frozen validation configuration")
        before=evaluation["base"];after=runs[0]["total"]
        # The preceding onset benchmark records the exact component hashes.
        prior=read(onset_root/(stage+".json"))
        expected={"timing":sha256(MODEL if stage.startswith("legacy") else onset_root/"control.pt"),
                  "lyrics":sha256(WEIGHTS if stage.startswith("legacy") else onset_root/"ctc.pt"),
                  "duration":read(DURATION)["duration"] if stage.startswith("legacy") else sha256(onset_root/"duration.json"),
                  "onset":sha256(onset_root/"onset.pt")}
        if prior["hashes"]!=expected:
            raise ValueError("Previously benchmarked timing pipeline changed")
        old=[r["total"] for r in prior["runs"] if r["config"]==installed_onset["config"]]
        if len(old)!=1 or any(before[k]!=old[0][k] for k in old[0]):
            raise ValueError("Recovery baseline does not match selected onset benchmark")
        if (after["errors"]>before["errors"] or after["hit100"]<before["hit100"]
            or after["lines"]!=before["lines"]+after["recovered_lines"]
            or after["check"]!=before["check"]+after["recovered_lines"]):
            raise ValueError("Recovery regression")
        if stage!="legacy-test":
            if not (after["errors"]<before["errors"] and after["hit100"]>before["hit100"]
                    and after["recovered_hit300"]/max(1,after["recovered_units"])>=.5):
                raise ValueError("No recovery improvement")
            matched=[c for c in audit["configurations"] if
                     c["threshold"]==config["threshold"] and c["minimum"]==config["minimum"]]
            if len(matched)!=1 or matched[0]["precision"]<.75:
                raise ValueError("VAD gap precision gate failed")
        reports[a.name]=sha256(a);reports[r.name]=sha256(r)
    confidence=read(root/"confidence.json")
    if confidence["config_sha256"]!=sha256(root/"selected.json"):
        raise ValueError("Calibration settings changed")
    for stage in ("test","legacy-test"):
        p=root/("confidence-"+stage+".json")
        for report in read(p).values():
            if not (report["calibrated"]["brier"]<report["raw_mean_onset"]["brier"]
                    and report["calibrated"]["brier"]<report["constant_validation_rate"]["brier"]
                    and report["calibrated"]["ece"]<report["raw_mean_onset"]["ece"]):
                raise ValueError("Confidence quality gate failed")
        reports[p.name]=sha256(p)
    reports["selected.json"]=sha256(root/"selected.json")
    reports["confidence-validation.json"]=sha256(root/"confidence-validation.json")
    created=[]
    try:
        exclusive_copy(root/"vad.pt",VAD);created.append(VAD)
        save_json(dict(version="romaji-recovery-1",binding=binding,config=config,
                       enabled_by_default=True,reports=reports),PROFILE)
        created.append(PROFILE)
        save_json(dict(confidence,binding=binding,reports=reports),CONF);created.append(CONF)
    except BaseException:
        for p in created:p.unlink(missing_ok=True)
        raise
    print("Installed VAD, recovery profile, confidence calibrator",flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path("outputs/recovery-v1"))
    p.add_argument("--onset-root",type=Path,default=Path("outputs/onset-v1"))
    a=p.parse_args()
    install(a.root,a.onset_root)
