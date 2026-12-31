"""Fine-tune the Japanese singing head on matched original and foreground audio."""
from collections import Counter
import json

import torch

from ..backend.manager import ComputeLock
from ..checkpoints import label_digest, save_json, sha256
from ..v2.features import inventory
from ..v2.network import labels
from ..v2.units import latin
from ..workspace_guard import inside, PROJECT
from .foreground import CACHE, RUN, PREVIOUS
from .recognition_v2_train import train
from .segment_train import CORPUS, DATA, extra_batches, verify


def paired_transcripts(meta, vocab):
    return extra_batches(meta, vocab) + extra_batches(meta, vocab, CACHE)


def fit_dictionary(rows, snap):
    counts = Counter()
    pairs = Counter()

    def observe(units):
        ids = [latin(x) for x in units if latin(x)]
        counts.update(ids)
        pairs.update(a + " " + b for a,b in zip(ids, ids[1:]))

    for r in rows:
        if r["split"] == "train":
            for line in labels(r, label_digest(snap, r)):
                observe([u["label"] for u in line["units"] if u["kind"] == "text"])
    extra = json.loads((CORPUS/"recognition-only/manifest.json").read_text())
    path = inside(PROJECT, extra["transcripts"])
    if sha256(path) != extra["transcript_sha256"] or extra["split"] != "train":
        raise ValueError("Invalid transcript")
    for s in path.read_text(encoding="utf8").splitlines():
        observe(json.loads(s)["units"])
    return dict(units=counts, pairs=pairs, manifest=snap["manifest_sha256"],
                transcript=extra["transcript_sha256"], version=1)


if __name__ == "__main__":
    with ComputeLock():
        inside(PROJECT, RUN)
        parent = PREVIOUS/"ctc.pt"
        rows = inventory(DATA)
        snap = verify(rows, torch.load(parent, map_location="cpu", weights_only=True))
        train(DATA, parent, RUN/"ctc.pt", epochs=5, seed=619, device="cuda",
              transcript_batches=paired_transcripts, paired_cache=CACHE)
        save_json(fit_dictionary(rows, snap), RUN/"readings.json")
