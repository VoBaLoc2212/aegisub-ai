"""Local paired evaluation for endpoint-only refinement.

Validation selects the release heuristic. Evaluation of test uses a frozen
configuration file and unchanged baseline matches. References and decoded
audio never enter the runtime refinement.
"""
import argparse,json,itertools
from pathlib import Path
from collections import defaultdict
import numpy as np

from ..checkpoints import sha256,save_json
from ..lyrics.encoder import WEIGHTS
from .features import MODEL
from .duration import DEPLOYED as DURATION,Prior
from .vad import DEPLOYED as VAD
from .quality import PROFILE
from .units import latin
from .recovery import recover_result
from .onset_eval import matches
from .phrase_end import VERSION,DEFAULT,refine_phrase_ends,endpoint,smoothed

ROOT=Path("outputs/recovery-v1")
ONSET=Path("outputs/onset-v1")

def pair(refs,predicted,tolerance=150):
    """Max-cardinality, min-onset-distance chronological same-text matches."""
    n,m=len(refs),len(predicted)
    a=[latin(r["label"]) for r in refs]
    b=[latin(w["text"]) for w in predicted]
    prev=[0.]*(m+1)
    trace=np.zeros((n+1,m+1),np.uint8)
    for i,r in enumerate(refs,1):
        current=[0.]*(m+1)
        for j,w in enumerate(predicted,1):
            if prev[j]>=current[j-1]:
                val=prev[j];direction=1
            else:
                val=current[j-1];direction=2
            distance=abs(r["start_cs"]-w["start"])
            if a[i-1] and a[i-1]==b[j-1] and distance<=tolerance:
                cost=prev[j-1]+1000000-distance
                if cost>=val:
                    val=cost;direction=3
            current[j]=val;trace[i,j]=direction
        prev=current
    pairs=[]
    i,j=n,m
    while i and j:
        step=trace[i,j]
        if step==3:
            pairs.append((i-1,j-1));i-=1;j-=1
        elif step==1:i-=1
        else:j-=1
    return pairs[::-1]

def flattened(result):
    return [{**w,"final":j==len(l["words"])-1,"line":i}
            for i,l in enumerate(result["lines"]) for j,w in enumerate(l["words"])]

def read_cases(split,root=ROOT,onset=ONSET):
    manifest={str(x["id"]).zfill(3):x for x in json.loads((onset/"manifest.json").read_text())}
    expected={k for k,v in manifest.items() if v["split"]==split.removeprefix("legacy-")
              and (not split.startswith("legacy-") or v["original_split"]=="test")}
    paths=sorted((root/split).glob("*.json"))
    if {p.stem for p in paths}!=expected:
        raise ValueError("Incomplete benchmark partition")
    cfg=json.loads((root/"selected.json").read_text())["config"]
    prior=Prior(json.loads((DURATION if split=="legacy-test" else onset/"duration.json").read_text()),6)
    for p in paths:
        data=json.loads(p.read_text())
        row=manifest[p.stem]
        refs=[]
        label_file=(onset/row["wav"]).with_suffix(".labels.jsonl")
        for line in map(json.loads,label_file.read_text(encoding="utf-8-sig").splitlines()):
            units=[u for u in line["units"] if u["kind"]=="text"]
            for i,u in enumerate(units):
                refs.append({**u,"final":i==len(units)-1,"line_end":line["end_cs"]})
        frozen=[{k:v for k,v in r.items() if k not in ("final","line_end")} for r in refs]
        if frozen!=data["refs"] or data["sha256"]!=row["sha256"]:
            raise ValueError("Reference/cache mismatch")
        with np.load(p.with_suffix(".npz")) as cached:
            scores,probability=cached["scores"],cached["prob"]
        retry=json.loads((root/(split+"-retry")/p.name).read_text())
        if retry["sha256"]!=data["sha256"]:
            raise ValueError("Retry/cache mismatch")
        base=recover_result(data["result"],scores,probability,retry["decoded"],cfg,
                            prior=prior,onset_scale=1.9,tag="off")
        pred=flattened(base)
        yield p.stem,base,refs,pair(refs,pred),scores,probability

def metrics(errors):
    x=np.array(errors,dtype=float)*10
    if not len(x):
        return {"n":0}
    return dict(n=len(x),signed_median_ms=float(np.median(x)),mae_ms=float(np.mean(abs(x))),
                median_abs_ms=float(np.median(abs(x))),p90_abs_ms=float(np.percentile(abs(x),90)),
                within_50ms=int((abs(x)<=50).sum()),within_100ms=int((abs(x)<=100).sum()),
                within_250ms=int((abs(x)<=250).sum()))

def experiment(split,config,root=ROOT,onset=ONSET):
    aggregate=defaultdict(lambda:[[],[]])
    details={}
    total=dict(lines=0,changed_lines=0,check_before=0,check_after=0,
               hit50=0,hit100=0,reference_units=0)
    for sid,base,refs,pairs,scores,p in read_cases(split,root,onset):
        updated=refine_phrase_ends(base,scores,p,config)
        old,new=flattened(base),flattened(updated)
        if [(w["text"],w["start"]) for w in old]!=[(w["text"],w["start"]) for w in new]:
            raise ValueError("Endpoint-only invariant violated")
        local=defaultdict(lambda:[[],[]])
        for i,j in pairs:
            r,a,b=refs[i],old[j],new[j]
            groups=["all_matched"]
            if a["final"]:groups.append("predicted_final")
            if r["final"]:groups.append("reference_final")
            if not a["final"] and not r["final"]:groups.append("internal")
            if a["final"] and not r["final"]:groups.append("predicted_final_ref_internal")
            if a["final"] and r["final"]:
                groups.append("matched_final")
                if r["end_cs"]-r["start_cs"]>=100:
                    groups.append("sustained_final_1000ms")
                if r["end_cs"]-r["start_cs"]>=60:
                    groups.append("long_final_600ms")
                if abs(a["start"]-r["start_cs"])<=10:
                    groups.append("matched_final_onset_100ms")
                for k,v in enumerate([a,b]):
                    # Manual ASS line endpoint separate from last sung unit.
                    local["matched_phrase_end"][k].append(v["end"]-r["line_end"])
                    aggregate["matched_phrase_end"][k].append(v["end"]-r["line_end"])
            for group in groups:
                for k,v in enumerate([a,b]):
                    error=v["end"]-r["end_cs"]
                    local[group][k].append(error);aggregate[group][k].append(error)
        m=dict(lines=len(base["lines"]),changed_lines=updated["phrase_end"]["changed_lines"],
               check_before=sum(l["review"] for l in base["lines"]),
               check_after=sum(l["review"] for l in updated["lines"]),
               hit50=matches(refs,old,5),hit100=matches(refs,old,10),reference_units=len(refs))
        if m["hit50"]!=matches(refs,new,5) or m["hit100"]!=matches(refs,new,10):
            raise ValueError("Onset agreement changed")
        for k,v in m.items():total[k]+=v
        details[sid]={**m,"cohorts":{key:{"before":metrics(v[0]),"after":metrics(v[1])}
                                    for key,v in local.items()}}
    summary={k:{"before":metrics(v[0]),"after":metrics(v[1])} for k,v in aggregate.items()}
    return dict(version=VERSION,split=split,config=config,total=total,cohorts=summary,songs=details)

def select_validation(root=ROOT,onset=ONSET):
    """Replay the release-snap grid using validation only, fixed pairs."""
    cases=[]
    for sid,base,refs,pairs,scores,p in read_cases("validation",root,onset):
        mapping={j:i for i,j in pairs}
        lines=base["lines"]
        index=-1
        rows=[]
        for i,l in enumerate(lines):
            index+=len(l["words"])
            w=l["words"][-1]
            a,b=w["start"]//2,w["end"]//2
            limit=min(len(p)-1,base["duration"]//2,
                      lines[i+1]["start"]//2 if i+1<len(lines) else base["duration"]//2)
            r=refs[mapping[index]] if index in mapping else None
            rows.append((a,b,limit,r,w["end"]))
        cases.append((sid,smoothed(p,5),scores[:,-1],rows))
    records=[]
    for threshold,quiet,maximum in itertools.product((.35,.5,.65,.8),(3,5,8),(25,50,75,100,150)):
        config={**DEFAULT,"threshold":threshold,"quiet_frames":quiet,"max_extend_frames":maximum}
        finals=[[],[]];internal=[[],[]]
        changed=0
        for sid,p,offset,rows in cases:
            for a,b,limit,ref,end in rows:
                candidate=endpoint(a,b,limit,p,offset,config)
                changed+=candidate!=b
                if ref is None:
                    continue
                cohort=finals if ref["final"] else internal
                cohort[0].append(end-ref["end_cs"])
                cohort[1].append((candidate*2 if candidate!=b else end)-ref["end_cs"])
        f0,f1=map(np.asarray,finals)
        i0,i1=map(np.asarray,internal)
        # All units are centiseconds. Penalize harm to a predicted-final
        # unit whose matched reference unit is actually internal.
        objective=float(np.mean(abs(f1))+.15*np.percentile(abs(f1),90)
                        +2*max(0,np.mean(abs(i1))-np.mean(abs(i0))))
        records.append(dict(config=config,objective=objective,changed=changed,
                            final_before=metrics(f0),final_after=metrics(f1),
                            internal_before=metrics(i0),internal_after=metrics(i1)))
    best=min(records,key=lambda x:(x["objective"],x["config"]["max_extend_frames"],
                                   x["config"]["quiet_frames"]))
    return dict(split="validation",best=best,trials=records)


def binding():
    return dict(timing=sha256(MODEL),lyrics=sha256(WEIGHTS),duration=sha256(DURATION),
                onset=sha256(DURATION.with_name("romaji-onset.pt")),vad=sha256(VAD),
                recovery=sha256(PROFILE))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split",choices=["select","validation","test","legacy-test"])
    parser.add_argument("--root",type=Path,default=ROOT)
    parser.add_argument("--onset-root",type=Path,default=ONSET)
    parser.add_argument("--selected",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if args.split=="select":
        selection=select_validation(args.root,args.onset_root)
        save_json(selection,args.output)
        print(json.dumps(selection["best"]),flush=True)
        return
    if args.split=="validation":
        config=select_validation(args.root,args.onset_root)["best"]["config"]
        report=experiment(args.split,config,args.root,args.onset_root)
        before=report["cohorts"]["matched_final"]["before"];after=report["cohorts"]["matched_final"]["after"]
        if not (after["mae_ms"]<before["mae_ms"] and after["p90_abs_ms"]<before["p90_abs_ms"]):
            raise ValueError("Validation did not improve endpoints")
        save_json(dict(version=VERSION,config=config,binding=binding(),
                       validated=True),args.selected)
    else:
        model=json.loads(args.selected.read_text())
        if not model["validated"] or model["version"]!=VERSION:
            raise ValueError("Missing frozen validation selection")
        report=experiment(args.split,model["config"],args.root,args.onset_root)
    save_json(report,args.output)
    print(json.dumps({k:v for k,v in report.items() if k!="songs"}),flush=True)

if __name__=="__main__":
    main()
