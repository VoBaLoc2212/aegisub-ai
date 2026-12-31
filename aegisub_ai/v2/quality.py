"""Optional, hash-bound quality stages for the automatic Romaji pipeline."""
import json
import pickle
from pathlib import Path

from ..checkpoints import sha256

PROFILE=Path("models/romaji-recovery.json")
PHRASE_CONF=Path("models/romaji-confidence-phrase-end.json")


def bindings(result,timing,lyrics,vad_path):
    """Only use settings validated with all the timing/recognition components."""
    if any(result.get(k,{}).get("status")!="applied" for k in
           ("refinement","onset_model","duration_model")):
        return None
    return dict(timing=sha256(timing),lyrics=sha256(lyrics),vad=sha256(vad_path),
                duration=result["duration_model"]["sha256"],onset=result["onset_model"]["sha256"])


def recovery_config(profile):
    from .recovery import DEFAULT
    c=profile["config"]
    if set(c)!=set(DEFAULT) or not (.5<=c["threshold"]<=1 and 15<=c["minimum"]<=100
            and 0<=c["margin"]<=50 and c["minimum"]<=c["max_frames"]<=500
            and 1<=c["limit"]<=24 and -2<=c["min_logprob"]<=0
            and .25<=c["min_word_prob"]<=1 and 0<=c["max_no_speech"]<=.8):
        raise ValueError("Invalid recovery profile")
    if any(type(c[k]) is not int for k in ("minimum","margin","max_frames","limit")):
        raise ValueError("Invalid recovery window sizes")
    return c


def apply_quality(result,base,scores,hidden,audio,whisper,timing,lyrics,tag,
                  recover=None,calibrate=True, use_phrase_end=True, *, vad_path=None, profile_path=PROFILE,
                  confidence_path=None, phrase_path=None, phrase_confidence_path=PHRASE_CONF):
    from .vad import DEPLOYED as VAD, load_vad, probabilities, activity_regions, uncovered_regions
    from .confidence import DEPLOYED as CONF
    from .phrase_end import DEPLOYED as PHRASE
    vad_path=Path(vad_path or VAD)
    confidence_path=Path(confidence_path or CONF)
    phrase_path=Path(phrase_path or PHRASE)
    combined=None
    if not vad_path.is_file():
        return ({**result,"recovery":{"status":"not_available"}} if recover is True else result)
    fail=(OSError,ValueError,RuntimeError,TypeError,KeyError,IndexError,AttributeError,
          EOFError,pickle.UnpicklingError)
    try:
        net,_=load_vad(vad_path)
        p=probabilities(net,base)
        windows=uncovered_regions(result,p)
        updated={**result,"vad":{"status":"applied","sha256":sha256(vad_path),
                                "vocal_regions":len(activity_regions(p)),
                                "uncovered_regions":len(windows)}}
    except fail as exc:
        return {**result,"vad":{"status":"fallback","reason":type(exc).__name__}}
    try:
        binding=bindings(updated,timing,lyrics,vad_path)
    except fail:
        binding=None
    if recover is True and not Path(profile_path).is_file():
        updated["recovery"]={"status":"not_available"}
    if recover is not False and Path(profile_path).is_file():
        try:
            profile=json.loads(Path(profile_path).read_text(encoding="utf-8"))
            if profile["version"]!="romaji-recovery-1" or type(profile["enabled_by_default"]) is not bool or binding is None or profile["binding"]!=binding:
                updated["recovery"]={"status":"incompatible"}
            elif recover is True or profile["enabled_by_default"]:
                from .duration import DEPLOYED as DURATION, Prior
                from .onset import load_detector,evidence,fuse
                from .recovery import decode_windows,recover_result
                config=recovery_config(profile)
                windows=uncovered_regions(updated,p,**{k:config[k] for k in
                    ("threshold","minimum","margin","max_frames","limit")})
                updated["vad"]["uncovered_regions"]=len(windows)
                if windows:
                    detector,_=load_detector(DURATION.with_name("romaji-onset.pt"))
                    combined=fuse(scores,evidence(detector,base,hidden),updated["onset_model"]["mix"])
                    duration=json.loads(DURATION.read_text(encoding="utf-8"))
                    prior=Prior(duration,updated["onset_model"]["duration_weight"])
                    retry=decode_windows(audio,windows,whisper)
                    updated=recover_result(updated,combined,p,retry,config,tag,prior,
                                           updated["onset_model"]["scale"])
                else:
                    updated["recovery"]={"status":"applied","windows":0,"attempted":0,
                                         "accepted_windows":0,"recovered_lines":0,"recovered_units":0,
                                         "rejected":{}}
                updated["recovery"].update(sha256=sha256(profile_path),
                                           experimental=not profile["enabled_by_default"])
            else:
                updated["recovery"]={"status":"off","reason":"not_promoted"}
        except fail as exc:
            updated["recovery"]={"status":"fallback","reason":type(exc).__name__}
    # Phrase-end is a separate hash-bound acoustic-tail stage. Its validation
    # used exactly the post-recovery timeline and the fused onset scores.
    phrase_binding=None
    if use_phrase_end and phrase_path.is_file():
        try:
            recovery=updated.get("recovery",{})
            if binding is None or recovery.get("status")!="applied" or not recovery.get("sha256"):
                updated["phrase_end"]={"status":"incompatible"}
            else:
                from .phrase_end import apply_installed
                phrase_binding={**binding,"recovery":recovery["sha256"]}
                if combined is None:
                    from .duration import DEPLOYED as DURATION
                    from .onset import load_detector,evidence,fuse
                    detector,_=load_detector(DURATION.with_name("romaji-onset.pt"))
                    combined=fuse(scores,evidence(detector,base,hidden),updated["onset_model"]["mix"])
                updated=apply_installed(updated,combined,p,phrase_binding,tag=tag,path=phrase_path)
        except fail as exc:
            updated["phrase_end"]={"status":"fallback","reason":type(exc).__name__}
    if calibrate:
        expected=binding
        if updated.get("phrase_end",{}).get("status")=="applied":
            confidence_path=Path(phrase_confidence_path)
            expected={**phrase_binding,"phrase_end":updated["phrase_end"]["sha256"]}
            if not confidence_path.is_file():
                updated["confidence_model"]={"status":"unavailable_after_phrase_end"}
        if confidence_path.is_file():
            try:
                from .confidence import apply
                model=json.loads(confidence_path.read_text(encoding="utf-8"))
                if expected is None or model["binding"]!=expected:
                    updated["confidence_model"]={"status":"incompatible"}
                else:
                    updated=apply(updated,model,p)
                    updated["confidence_model"].update(sha256=sha256(confidence_path))
            except fail as exc:
                updated["confidence_model"]={"status":"fallback","reason":type(exc).__name__}
    return updated
