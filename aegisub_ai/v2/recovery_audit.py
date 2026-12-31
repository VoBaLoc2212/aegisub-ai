"""Local gap audit on cached ASR, without exposing reference text."""
import argparse, json
from pathlib import Path
from collections import Counter
import numpy as np
import torch

from aegisub_ai.backend.manager import ComputeLock
from aegisub_ai.checkpoints import evaluation_split,label_digest,sha256,save_json
from aegisub_ai.lyrics.encoder import cache_path, WEIGHTS,RUN
from aegisub_ai.lyrics.evaluate import metrics,cached_input
from aegisub_ai.lyrics.refine import refine_result
from aegisub_ai.lyrics.sequence_train import load_sequence
from aegisub_ai.v2.automatic import automatic_project
from aegisub_ai.v2.duration import Prior,retime,DEPLOYED
from aegisub_ai.v2.features import inventory,MODEL,EXPANDED
from aegisub_ai.v2.network import labels,load_model,predict
from aegisub_ai.v2.onset import load_detector,evidence,fuse
from aegisub_ai.v2.onset_eval import read_segments,measure
from aegisub_ai.v2.onset_train import base_cache
from aegisub_ai.v2.vad import load_vad,probabilities,targets,uncovered_regions

ROOT=Path("outputs/onset-v1")
DEST=Path("outputs/recovery-v1")
EXTRA=Path("outputs/expanded-v2/features")

def overlap(a,b,mask):
    return int(mask[max(0,a):min(len(mask),b)].sum())

def audit_skip(result,segments,truth,refs):
    retained=Counter((s["japanese"],s["start"],s["end"]) for s in result["transcript"] if s["rows"])
    mask=np.zeros(len(truth),dtype=bool);n=0
    for s in segments:
        a=max(0,round(s.start*50));b=min(len(truth),round(s.end*50))
        k=(s.text.strip(),2*a,min(result["duration"],2*b))
        if retained[k]:retained[k]-=1
        else:mask[a:b]=True;n+=1
    covered=np.zeros(len(truth),dtype=bool)
    for l in result["lines"]:
        for w in l["words"]:covered[w["start"]//2:(w["end"]+1)//2]=True
    touched=missed=total_missed=0
    for r in refs:
        a,b=r["start_cs"]//2,(r["end_cs"]+1)//2
        under=overlap(a,b,covered)*2<b-a
        if under:total_missed+=1
        if overlap(a,b,mask)*2>b-a:
            touched+=1
            missed+=under
    return dict(skipped=n,reported=result["skipped"],skipped_ref_units=touched,skipped_uncovered=missed,all_uncovered_ref_units=total_missed)

def build(split,legacy=False):
    torch.set_num_threads(4)
    vad,vm=load_vad(DEST/"vad.pt")
    onset,om=load_detector(ROOT/"onset.pt")
    timing,tm=load_model(MODEL if legacy else ROOT/"control.pt")
    ctc,cm=load_sequence(WEIGHTS if legacy else ROOT/"ctc.pt")
    dataset=EXPANDED if legacy else ROOT
    if legacy:
        rows,snap=evaluation_split(inventory(dataset),split,tm,cm)
        evaluation_split(inventory(ROOT),split,om,vm)
        allowed={x["audio"] for x in om["provenance"]["splits"][split]}
        if any(r["sha256"] not in allowed for r in rows):raise ValueError("VAD/onset holdout mismatch")
    else:rows,snap=evaluation_split(inventory(dataset),split,tm,cm,om,vm)
    duration_model=json.loads((DEPLOYED if legacy else ROOT/"duration.json").read_text())
    out=DEST/("legacy-"+split if legacy else split)
    out.mkdir(exist_ok=True)
    for row in rows:
        sid=str(row["id"]).zfill(3)
        p=out/(sid+".json")
        if p.exists():continue
        duration,segs=read_segments(ROOT/"raw"/(sid+".json"),row)
        base=np.load(base_cache(row,EXTRA));hidden=torch.from_numpy(np.load(cache_path(row)))
        scores=predict(timing,base)
        initial=automatic_project(scores,segs,duration)
        refined=refine_result(initial,scores,segs,hidden,ctc,cm["vocab"])
        combined=fuse(scores,evidence(onset,base,hidden),.75)
        result=retime(refined,combined,Prior(duration_model,6),tag="off",onset_scale=1.9)
        prob=probabilities(vad,base)
        ls=labels(row,label_digest(snap,row))
        refs=[u for l in ls for u in l["units"] if u["kind"]=="text"]
        truth=targets(ls,len(prob)).astype(bool)
        pred=prob>=.5;old=scores[:,-3]>0
        def counts(x):return dict(tp=int((x&truth).sum()),fp=int((x&~truth).sum()),fn=int((~x&truth).sum()))
        configs=[]
        config=json.loads((DEST/'selected.json').read_text())['config'] if split=='test' or legacy else None
        for th in ((config['threshold'],) if config else (.65,.75,.85,.9)):
            for minute in ((config['minimum'],) if config else (25,40,60)):
                gaps=uncovered_regions(result,prob,threshold=th,minimum=minute)
                mask=np.zeros(len(prob),dtype=bool)
                for a,b in gaps:mask[a:b]=True
                ref_units=sum(overlap(r["start_cs"]//2,(r["end_cs"]+1)//2,mask)*2>(r["end_cs"]+1)//2-r["start_cs"]//2 for r in refs)
                configs.append(dict(threshold=th,minimum=minute,windows=len(gaps),frames=int(mask.sum()),true=int((mask&truth).sum()),ref_units=ref_units))
        save_json(dict(sha256=row["sha256"],truth_counts=counts(pred),old_counts=counts(old),
                       baseline=measure(result,refs),cer=metrics(result,refs),
                       skipped_audit=audit_skip(result,segs,truth,refs),configs=configs,
                       result=result,refs=refs),p)
        np.savez_compressed(out/(sid+".npz"),scores=combined,prob=prob,truth=truth)
        print(sid,configs[0 if config else 4],flush=True)
    rows=[json.loads(p.read_text()) for p in out.glob("*.json")]
    cfg={}
    for r in rows:
        for x in r["configs"]:
            k=(x["threshold"],x["minimum"])
            cfg.setdefault(k,Counter()).update({a:x[a] for a in ("windows","frames","true","ref_units")})
    sums={k:dict(sum((Counter(r[k]) for r in rows),Counter())) for k in ("truth_counts","old_counts","baseline","cer","skipped_audit")}
    report=dict(split=split,legacy=legacy,models=dict(vad=sha256(DEST/"vad.pt"),onset=sha256(ROOT/"onset.pt")),totals=sums,
                configurations=[dict(threshold=k[0],minimum=k[1],**v,precision=v["true"]/max(1,v["frames"])) for k,v in cfg.items()])
    save_json(report,DEST/("audit-"+("legacy-" if legacy else "")+split+".json"))
    print(json.dumps(report),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("split",choices=("validation","test"));p.add_argument("--legacy",action="store_true")
    p.add_argument("--onset-root",type=Path,default=ROOT)
    p.add_argument("--root",type=Path,default=DEST)
    p.add_argument("--extra-cache",type=Path,default=EXTRA)
    args=p.parse_args()
    ROOT,DEST,EXTRA=args.onset_root,args.root,args.extra_cache
    with ComputeLock():build(args.split,args.legacy)
