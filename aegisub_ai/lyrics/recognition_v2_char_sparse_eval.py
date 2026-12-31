"""One fixed sparse-character validation diagnostic; no test access."""
from collections import Counter
import json

import numpy as np
import torch

from ..backend.manager import ComputeLock
from ..checkpoints import save_json,sha256
from ..v2.duration import Prior
from ..v2.network import labels
from ..v2.recovery import recover_result
from ..v2.units import latin
from .encoder import cache_path
from .recognition_v2_eval import RECOVERY,metrics
from .recognition_v2_char_train import CHAR_DEST,development_rows,load_character,local_path
from .recognition_v2_char import character_proposals
from .recognition_v2_char_eval import edit_breakdown
from .recognition_v2_char_sparse import apply_sparse,SPARSE_GATE,MAX_CHANGED_UNITS
from .recognition_v2_train import ROOT,DEST,SOURCE


def run():
    output=local_path(DEST/"char-sparse-correctness-validation.json")
    if output.exists():raise FileExistsError(output)
    frozen=json.loads(local_path(DEST/"char-validation.json").read_text())
    if frozen["hashes"]["character"]!=sha256(local_path(CHAR_DEST)):
        raise ValueError("Character candidate changed")
    penalty=frozen["oracle"]["selected_penalty"]
    torch.set_num_threads(4)
    dev="cuda" if torch.cuda.is_available() else "cpu"
    net,meta=load_character(CHAR_DEST,SOURCE,dev)
    rec_cfg=json.loads(local_path(RECOVERY/"selected.json").read_text())["config"]
    prior=Prior(json.loads(local_path(ROOT/"duration.json").read_text()),6.)
    baseline=next(x for x in json.loads(local_path(RECOVERY/"validation-recovery.json").read_text())["runs"] if x["config"]==rec_cfg)
    totals={"baseline":Counter(),"candidate":Counter()}
    audit={"baseline":Counter(),"candidate":Counter()}
    songs={}
    for r,digest in development_rows(ROOT,meta,"validation"):
        sid=str(r["id"]).zfill(3)
        path=local_path(RECOVERY/"validation"/(sid+".json"))
        data=json.loads(path.read_text())
        raw=json.loads(local_path(RECOVERY/"validation-retry"/path.name).read_text())
        refs=[u for l in labels(r,digest) for u in l["units"] if u["kind"]=="text"]
        if data["sha256"]!=r["sha256"] or raw["sha256"]!=r["sha256"] or data["refs"]!=refs:
            raise ValueError("Development replay identity changed")
        with np.load(local_path(path.with_suffix(".npz"))) as n:
            scores=n["scores"];vad=n["prob"]
        result=recover_result(data["result"],scores,vad,raw["decoded"],rec_cfg,prior=prior,onset_scale=1.9)
        before=metrics(result,refs)
        if any(before[k]!=baseline["songs"][sid][k] for k in ("chars","errors","hit50","hit100","check")):
            raise ValueError("Fixed baseline differs")
        hidden=torch.from_numpy(np.load(local_path(cache_path(r))))
        proposed=character_proposals(result,hidden,net,meta["lexicon"],penalty)
        got=apply_sparse(result,proposed,meta["lexicon"])
        after=metrics(got,refs)
        totals["baseline"].update(before);totals["candidate"].update(after)
        ref="".join(latin(u["label"]) for u in refs)
        for key,timeline in (("baseline",result),("candidate",got)):
            hyp="".join(latin(w["text"]) for l in timeline["lines"] for w in l["words"])
            audit[key].update(edit_breakdown(ref,hyp))
            audit[key].update(chars=len(ref),predicted_chars=len(hyp))
        songs[sid]=dict(before=before,after=after)
        print(sid,after["corrected"],after["errors"]-before["errors"],flush=True)
    a,b=totals["baseline"],totals["candidate"]
    gate=(b["errors"]<a["errors"] and b["hit100"]>=a["hit100"] and
          b["hit50"]>=a["hit50"] and b["check"]==a["check"])
    report=dict(split="validation",development_only=True,gate=gate,penalty=penalty,
                config=SPARSE_GATE,max_changed_units=MAX_CHANGED_UNITS,
                hashes=frozen["hashes"],totals={k:dict(v) for k,v in totals.items()},
                edit_audit={k:dict(v) for k,v in audit.items()},songs=songs)
    save_json(report,output)
    print(report["totals"],report["edit_audit"],"GATE",gate,flush=True)


if __name__=="__main__":
    with ComputeLock():run()
