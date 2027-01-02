"""Opt-in local preview. Does not replace installed models or change Studio defaults."""
import argparse
import json
from pathlib import Path

import torch

from ..backend.manager import ComputeLock
from ..checkpoints import save_json, sha256
from ..recognize import MAX_AUDIO_TRACK, decode
from ..v2.automatic import automatic_project, transcriber
from ..v2.duration import Prior, retime
from ..v2.features import features
from ..v2.network import load_model, predict
from ..v2.onset import evidence, fuse, load_detector
from ..v2.onset_eval import best_config
from ..v2.recovery import decode_windows, recover_result
from ..v2.vad import load_vad, probabilities, uncovered_regions
from ..workspace_guard import PROJECT, inside
from .recognition_v2_eval import ROOT, RECOVERY
from .refine import refine_audio
from .segment import acoustic_evidence, decode as segment_decode
from .segment_train import DEST, boundary_net
from .sequence_train import load_sequence


def preview(media, device, track=0, *, return_inputs=False):
    frozen = json.loads((DEST/"evaluation/frozen.json").read_text())
    validation = json.loads((ROOT/"validation.json").read_text())
    stack = dict(timing=ROOT/"control.pt", onset=ROOT/"onset.pt",
                 lyrics=ROOT/"ctc.pt", duration=ROOT/"duration.json")
    if not frozen["passed"] or validation["hashes"] != {k:sha256(v) for k,v in stack.items()}:
        raise ValueError("Research stack changed")
    for p in (DEST/"ctc.pt", DEST/"boundary.pt", ROOT/"duration.json", RECOVERY/"selected.json",
              Path(__file__).with_name("segment.py")):
        if sha256(p) != frozen["hashes"][p.name]:
            raise ValueError("Changed candidate dependency")
    if sha256(RECOVERY/"vad.pt") != "76783e1e5b5d84972d881ece17f358ef95fd123f845a884894198748bbc4c9c1":
        raise ValueError("Singing VAD changed")
    mix, scale, weight = best_config(validation["runs"])
    prior = Prior(json.loads(stack["duration"].read_text()), weight)
    torch.set_num_threads(4)
    audio = decode(media, track)
    if not 0 < len(audio) <= 65534 * 320:
        raise ValueError("Empty or oversized track")
    base = features(audio)
    scores = predict(load_model(stack["timing"])[0], base)
    whisper = transcriber("small", device)
    segments = list(whisper.transcribe(audio, language="ja", task="transcribe", word_timestamps=True,
                                      temperature=0., beam_size=5, condition_on_previous_text=False,
                                      vad_filter=False)[0])
    raw = automatic_project(scores, segments, (len(audio)+159)//160, tag="kf")
    refined, hidden = refine_audio(raw, scores, segments, audio, "kf", device,
                                   stack["lyrics"], return_hidden=True)
    combined = fuse(scores, evidence(load_detector(stack["onset"])[0], base, hidden), mix)
    timed = retime(refined, combined, prior, tag="kf", onset_scale=scale)
    vad = probabilities(load_vad(RECOVERY/"vad.pt")[0], base)
    rc = json.loads((RECOVERY/"selected.json").read_text())["config"]
    windows = uncovered_regions(timed, vad, **{k:rc[k] for k in
                                ("threshold", "minimum", "margin", "max_frames", "limit")})
    result = recover_result(timed, combined, vad, decode_windows(audio, windows, whisper),
                            rc, "kf", prior, scale)
    net, meta = load_sequence(DEST/"ctc.pt", device)
    boundary = boundary_net()
    boundary.load_state_dict(torch.load(DEST/"boundary.pt", weights_only=True, map_location="cpu")["state"])
    inputs = acoustic_evidence(result, hidden, net, meta["vocab"], boundary.eval().to(device), vad)
    cfg = frozen["config"]
    variants = dict(baseline=result, no_rewrite=segment_decode(result, combined, inputs, prior, dict(cfg, ctc=None)),
                full=segment_decode(result, combined, inputs, prior, cfg))
    if return_inputs:
        return variants, audio, hidden, combined, prior, whisper
    return variants


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("media", type=Path)
    parser.add_argument("output", type=Path, help="Fresh directory under outputs/")
    parser.add_argument("--track", type=int, choices=range(MAX_AUDIO_TRACK + 1), default=0, metavar="0..100")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cuda")
    args = parser.parse_args()
    out = inside(PROJECT, args.output)
    if not out.is_relative_to(PROJECT/"outputs") or out.exists():
        raise ValueError("Choose a new output directory under outputs/")
    with ComputeLock():
        variants = preview(inside(PROJECT, args.media), args.device, args.track)
        out.mkdir(parents=True, exist_ok=False)
        for name, result in variants.items():
            with (out/(name+".ass")).open("x", encoding="utf-8-sig") as f:
                f.write(result["ass"])
            save_json(result, out/(name+".json"))
            print(name, len(result["lines"]), "lines", sum(l["review"] for l in result["lines"]), "CHECK")
