"""Candidate-only staged training of Singing V4 (character CTC + timing heads)."""
import argparse
from collections import Counter
from dataclasses import dataclass
import hashlib
import json
import math
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn

from ..backend.manager import ComputeLock
from ..checkpoints import label_digest, save_candidate, save_json, sha256
from ..v2.network import labels
from ..workspace_guard import PROJECT, inside
from .encoder import CACHE, DIM, REVISION, cache_path
from .foreground import CACHE as FOREGROUND, RUN
from .recognition_v2_train import spans
from .v4_model import (SingingV4, VERSION, CHARS, BLANK, encode_text,
                       greedy_text, minimum_frames, timing_targets, timing_loss,
                       load_model)
from .v4_data import load_corpus, augment_clip, timing_weight

PARENT=RUN/"ctc.pt"


@dataclass
class Clip:
    x: torch.Tensor
    y: torch.Tensor | None
    ids: list
    a: int
    b: int
    lo: int
    hi: int
    row: str


def cache_view(r, cache_dir):
    path=inside(PROJECT,cache_path(r,cache_dir))
    if not path.is_file():
        raise FileNotFoundError(f"Missing staged features: {path}")
    mem=np.load(path,mmap_mode="c")
    if mem.ndim!=2 or mem.shape[1]!=DIM or not np.isfinite(mem).all():
        raise ValueError(f"Incorrect feature cache for {r['id']}")
    return torch.from_numpy(mem),sha256(path)


def collect(parent):
    rows,snapshot,extra=load_corpus(parent=parent)
    parts={"train":[],"validation":[]}
    identities=[]
    omitted={k:{"clips":0,"characters":0} for k in parts}
    for r in rows:
        if r["split"] not in parts:
            continue
        x,h=cache_view(r,CACHE)
        fg,hfg=cache_view(r,FOREGROUND)
        if len(x)!=len(fg) or abs(len(x)-float(r["audio_seconds"])*50)>2:
            raise ValueError(f"Clock mismatch for {r['id']}")
        identities.append(dict(id=str(r["id"]),split=r["split"],mixed=h,foreground=hfg))
        ls=labels(r,label_digest(snapshot,r))
        y=timing_targets(ls,len(x))
        if r["split"]=="train":
            weight=timing_weight(r)
            y[:,4:6]*=weight
        groups=spans(ls)
        for k,g in enumerate(groups):
            a=max(0,g[0]["start_cs"]//2)
            b=min(len(x),(g[-1]["end_cs"]+1)//2)
            lo=max(0,(groups[k-1][-1]["end_cs"]+1)//2 if k else 0)
            hi=min(len(x),groups[k+1][0]["start_cs"]//2 if k+1<len(groups) else len(x))
            lo,hi=min(a,lo),max(b,hi)
            ids=encode_text([u["label"] for u in g])
            if not ids or min(hi,b+6)-max(lo,a-6)<minimum_frames(ids):
                omitted[r["split"]]["clips"]+=2
                omitted[r["split"]]["characters"]+=2*len(ids)
                # Stage B can still use trustworthy timing from a CTC-impossible
                # clip; omit its transcript from recognition.
                ids=[]
            if b<=a:
                continue
            for view in (x,fg):
                parts[r["split"]].append(Clip(view,y,ids,a,b,lo,hi,str(r["id"])))
    # Transcript-only recording: no per-frame timings, counts, or pseudo labels.
    wav=inside(PROJECT,extra["wav"])
    transcripts=inside(PROJECT,extra["transcripts"])
    x,h=cache_view(extra,CACHE)
    fg,hfg=cache_view(extra,FOREGROUND)
    if len(x)!=len(fg) or abs(len(x)-float(extra["audio_seconds"])*50)>2:
        raise ValueError("Transcript-only clock mismatch")
    identities.append(dict(id=str(extra["id"]),split="train",mixed=h,foreground=hfg))
    n_extra=0
    for s in transcripts.read_text(encoding="utf8").splitlines():
        row=json.loads(s)
        a=max(0,row["clip_start_cs"]//2)
        b=min(len(x),(row["clip_end_cs"]+1)//2)
        ids=encode_text(row["units"])
        if not ids or b-a<minimum_frames(ids):
            omitted["train"]["clips"]+=2
            omitted["train"]["characters"]+=2*len(ids)
            continue
        for view in (x,fg):
            parts["train"].append(Clip(view,None,ids,a,b,a,b,str(extra["id"])))
            n_extra+=1
    if not n_extra or not all(parts.values()):
        raise ValueError("Missing training data")
    extra_identity=dict(audio=sha256(wav),group=str(extra["group"]),transcript=sha256(transcripts))
    return parts, rows, snapshot, extra_identity, identities, omitted, n_extra


def crop(item,rng=None):
    if rng is None:
        a,b=max(item.lo,item.a-6),min(item.hi,item.b+6)
    else:
        a,b=max(item.lo,item.a-int(rng.integers(0,13))),min(item.hi,item.b+int(rng.integers(0,13)))
    if b-a<minimum_frames(item.ids):
        a,b=max(item.lo,item.a-6),min(item.hi,item.b+6)
    x=item.x[a:b]
    y=item.y[a:b] if item.y is not None else None
    if rng is not None:
        speed=float(rng.choice([.9,.95,1.,1.,1.,1.05,1.1]))
        if len(x)/speed<minimum_frames(item.ids)+1:
            speed=1.
        noise=float(rng.choice([0.,0.,.012,.02]))
        gain=float(rng.choice([.96,1.,1.,1.04]))
        x,y=augment_clip(x,y,rng,split="train",speed=speed,noise_std=noise,gain=gain)
    return x,y,item.ids


def batches(items,rng=None,batch_size=24):
    chosen=sorted(items,key=lambda q:q.b-q.a)
    bs=[chosen[i:i+batch_size] for i in range(0,len(chosen),batch_size)]
    if rng is not None:
        rng.shuffle(bs)
    return bs


def cer_distance(a,b):
    # Bit-vector Levenshtein. Characters only, no unknown-token placeholders.
    if not a:return len(b)
    matches={}
    for i,ch in enumerate(a):matches[ch]=matches.get(ch,0)|(1<<i)
    mask=(1<<len(a))-1; high=1<<(len(a)-1)
    pv=mask; mv=0; score=len(a)
    for ch in b:
        eq=matches.get(ch,0); xv=eq|mv
        xh=(((eq&pv)+pv)^pv)|eq
        ph=mv|~(xh|pv); mh=pv&xh
        score+=int(bool(ph&high))-int(bool(mh&high))
        ph=(ph<<1)|1; mh<<=1
        pv=(mh|~(xv|ph))&mask; mv=(ph&xv)&mask
    return score


# Fixed before any validation or held-out comparison. Oversampling adds at
# most 30% clips per epoch; original clips always remain in the training set.
HARD_FRACTION=.30
HARD_GROUP_CAP=.65


@torch.inference_mode()
def score_training_clips(net, clips, device, batch_size=24):
    """Greedy character CER of unaugmented TRAIN clips; weights are frozen.

    Caller supplies exclusively the verified training partition. No reference
    text or predictions are persisted, only per-clip numeric scores.
    """
    net.eval()
    scores=[None]*len(clips)
    order=sorted((i for i,q in enumerate(clips) if q.ids), key=lambda i:clips[i].b-clips[i].a)
    for start in range(0,len(order),batch_size):
        ids=order[start:start+batch_size]
        windows=[crop(clips[i]) for i in ids]
        xs=[t[0] for t in windows]
        x=nn.utils.rnn.pad_sequence(xs,batch_first=True).to(device,dtype=torch.float32)
        with torch.autocast(device_type=device,dtype=torch.bfloat16,enabled=device=="cuda"):
            pred=net(x)["char_logits"].float().cpu()
        for k,(i,(xx,_,target)) in enumerate(zip(ids,windows,strict=True)):
            if len(xx)<minimum_frames(target):
                continue
            reference="".join(CHARS[c] for c in target)
            scores[i]=cer_distance(reference,greedy_text(pred[k,:len(xx)]))/len(reference)
    return scores


def _grams(ids):
    return [(c,) for c in ids]+list(zip(ids,ids[1:]))


def hard_mining_plan(clips, scores, groups):
    """Freeze train-only character hardness, rarity and group balance.

    Extra clips must have fully trusted timing weight. Lower-weight rows and
    transcript-only samples participate exactly once as before; the curriculum
    never amplifies their uncertain timestamp evidence.
    """
    if len(clips)!=len(scores):
        raise ValueError("Clip/score mismatch")
    if any(r is not None and (not math.isfinite(r) or r<0) for r in scores):
        raise ValueError("Invalid parent character error")
    group_ids=[str(groups[q.row]) for q in clips]
    group_sizes=Counter(group_ids)
    grams=Counter(g for q in clips for g in _grams(q.ids))
    median_group=float(np.median(list(group_sizes.values()))) if group_sizes else 1.
    rare=[]
    for q in clips:
        gs=_grams(q.ids)
        rare.append(float(np.mean([1/math.sqrt(grams[g]) for g in gs])) if gs else 0.)
    scale=max(rare,default=0.) or 1.
    weights=[]
    for i,(q,r) in enumerate(zip(clips,scores,strict=True)):
        trusted=(q.y is not None and q.b>q.a and
                 float(q.y[q.a:q.b,5].max())>=.999)
        if r is None or not trusted or not q.ids:
            weights.append(0.)
            continue
        # Character errors dominate, with a bounded train-only rarity bonus
        # for uncommon chars/bigrams and smaller song groups. Clip CER is
        # capped so severe outliers cannot monopolize the extra batches.
        rarity=rare[i]/scale
        group_bonus=min(1.,math.sqrt(median_group/group_sizes[group_ids[i]]))
        weights.append(.25+2.*min(1.5,r)+.6*rarity+.25*group_bonus)
    eligible=sum(w>0 for w in weights)
    target=int(len(clips)*HARD_FRACTION)
    if target and not eligible:
        raise ValueError("No trusted training clips eligible for hard mining")
    valid_scores=[float(r) for r in scores if r is not None]
    return dict(scores=scores,weights=weights,groups=group_ids,
                eligible=eligible,scored=len(valid_scores),base_clips=len(clips),
                target_extra=target,mean_train_cer=float(np.mean(valid_scores)) if valid_scores else 0.,
                mean_eligible_cer=float(np.mean([scores[i] for i,w in enumerate(weights) if w>0])) if eligible else 0.)


def hard_mining_indices(plan, seed, epoch):
    """Deterministic weighted sampling without replacement, per-group cap."""
    w=np.asarray(plan["weights"],dtype=float)
    ids=np.flatnonzero(w>0)
    group_ids=plan["groups"]
    counts=Counter(group_ids[i] for i in ids)
    cap={g:max(1,math.ceil(HARD_GROUP_CAP*n)) for g,n in counts.items()}
    rng=np.random.default_rng(np.random.SeedSequence([seed,41900,epoch]))
    # Exponential race is a deterministic weighted random permutation. Each
    # extra index occurs only once, with per-group limits and global cap.
    keys=-np.log(np.maximum(rng.random(len(ids)),1.e-12))/w[ids]
    extras=[]
    used=Counter()
    for pos in np.argsort(keys,kind="stable"):
        if len(extras)>=plan["target_extra"]:
            break
        i=int(ids[pos]); g=group_ids[i]
        if used[g]>=cap[g]:
            continue
        extras.append(i); used[g]+=1
    return extras


def hard_mining_epoch(plan, extras, epoch):
    return dict(epoch=epoch,base_clips=plan["base_clips"],extra_clips=len(extras),
                fraction=len(extras)/max(1,plan["base_clips"]),
                max_multiplicity=2 if extras else 1,
                mean_extra_cer=float(np.mean([plan["scores"][i] for i in extras])) if extras else 0.,
                selection_sha256=hashlib.sha256(json.dumps(extras,separators=(",",":")).encode("ascii")).hexdigest(),
                groups_added=len({plan["groups"][i] for i in extras}))


def train(output,epochs_a=4,epochs_b=3,epochs_c=3,seed=931,device="cuda",
          batch_size=24,resume=None,hard_mining=False):
    out=inside(PROJECT,output)
    if not out.is_relative_to(PROJECT/"outputs") or out.exists():
        raise ValueError("Select an unused experiment directory under outputs/")
    if device not in ("cpu","cuda") or (device=="cuda" and not torch.cuda.is_available()):
        raise ValueError("Requested device unavailable")
    if min(epochs_a,epochs_b,epochs_c)<1 or not 1<=batch_size<=64:
        raise ValueError("Positive epochs and valid batch size required")
    if hard_mining and not resume:
        raise ValueError("--hard-mining requires a compatible frozen V4 --resume checkpoint")
    torch.manual_seed(seed)
    torch.set_num_threads(4)
    if device=="cuda":
        torch.backends.cudnn.allow_tf32=True
        torch.set_float32_matmul_precision("high")
    rng=np.random.default_rng(seed)
    parent_path=inside(PROJECT,PARENT)
    pm=torch.load(parent_path,map_location="cpu",weights_only=True)
    parts,rows,snapshot,extra,feature_id,omitted,n_extra=collect(pm)
    metadata=dict(version=VERSION,base=REVISION,alphabet=CHARS,seed=seed,
                  parent_sha256=sha256(parent_path),provenance=snapshot,
                  manifest=snapshot["manifest_sha256"],recognition_only=extra,
                  feature_sha256=feature_id,
                  used=[r["sha256"] for r in rows if r["split"]!="test"]+[extra["audio"]],
                  groups=[str(r["group"]) for r in rows if r["split"]!="test"]+[extra["group"]])
    # Always start a fresh optimizer. Starting a new run from a compatible
    # candidate is explicit continuation, not exact optimizer crash recovery.
    stages=[("A",epochs_a,.0005),("B",epochs_b,.002),("C",epochs_c,.00012)]
    if resume:
        source=inside(PROJECT,resume)
        net,old=load_model(source,device)
        for k in ("parent_sha256","provenance","recognition_only","feature_sha256","alphabet","base"):
            if old.get(k)!=metadata[k]:
                raise ValueError(f"Resume provenance mismatch: {k}")
        metadata["resume_sha256"]=sha256(source)
        metadata["resume_from_stage"]=old.get("stage")
        stages=[("C",epochs_c,.00012)]
    else:
        net=SingingV4().initialize(parent_path).to(device)
    curriculum=None
    curriculum_log=[]
    if hard_mining:
        # Resume metadata was verified against the precise corpus and feature
        # caches before the parent is evaluated. Only TRAIN clips are scored.
        base_train=[p for p in parts["train"] if p.ids or p.y is not None]
        groups={str(r["id"]):str(r["group"]) for r in rows if r["split"]=="train"}
        # Extra transcript-only pair is identified by its original row ID.
        for p in base_train:
            if p.row not in groups:
                if p.y is not None:
                    raise ValueError("Unknown timed training row")
                groups[p.row]=extra["group"]
        scores=score_training_clips(net,base_train,device,batch_size)
        curriculum=hard_mining_plan(base_train,scores,groups)
        digest=hashlib.sha256(json.dumps(curriculum,separators=(",",":"),sort_keys=True).encode("utf8")).hexdigest()
        metadata["hard_mining"]=dict(policy="frozen-train-character-cer-rare-ngrams-v1",
            scoring_checkpoint=metadata["resume_sha256"],plan_sha256=digest,
            cap_fraction=HARD_FRACTION,group_extra_cap=HARD_GROUP_CAP,
            max_extra_per_clip=1,uncertain_timing_oversampled=False,
            train_clips=curriculum["base_clips"],scored_clips=curriculum["scored"],
            eligible_clips=curriculum["eligible"],mean_train_cer=curriculum["mean_train_cer"],
            mean_eligible_cer=curriculum["mean_eligible_cer"])
        print("HARD_MINING",metadata["hard_mining"],flush=True)
    out.mkdir(parents=True,exist_ok=False)
    if curriculum is not None:
        save_json(curriculum,out/"hard_mining_plan.json")
    summary=dict({k:v for k,v in metadata.items() if k not in ("used","groups")},
                 source_clips={k:len(v) for k,v in parts.items()},
                 transcript_only_clips=n_extra,ctc_omitted=omitted,
                 stages=[dict(stage=s,epochs=e,learning_rate=lr) for s,e,lr in stages],
                 optimizer_reset_on_resume=True,
                 augmentations={"feature_speed":[.9,1.1],"feature_noise_std":[0,.02],
                                "feature_gain":[.96,1.04],"validation_augmented":False})
    save_json(summary,out/"manifest.json")
    print("Device",device,"clips",summary["source_clips"],"CTC omitted",omitted,
          "transcript-only",n_extra,flush=True)
    crit=nn.CTCLoss(blank=BLANK,reduction="mean",zero_infinity=True)
    history=[]
    start=time.monotonic()

    def step(batch,stage,training):
        items=[crop(q,rng if training else None) for q in batch]
        xx,yy,tt=zip(*items)
        lengths=torch.tensor([len(x) for x in xx],dtype=torch.long)
        x=nn.utils.rnn.pad_sequence(xx,batch_first=True).to(device,dtype=torch.float32)
        y=nn.utils.rnn.pad_sequence([v if v is not None else torch.zeros(len(z),6) for v,z in zip(yy,xx)],batch_first=True).to(device)
        with torch.autocast(device_type=device,dtype=torch.bfloat16,enabled=device=="cuda"):
            got=net(x)
        logits=got["char_logits"].float()
        indices=[i for i,t in enumerate(tt) if t and len(xx[i])>=minimum_frames(t)]
        if indices:
            targets=torch.tensor([i for ix in indices for i in tt[ix]],dtype=torch.long,device=device)
            lt=torch.tensor([len(tt[ix]) for ix in indices],dtype=torch.long)
            ctc=crit(logits[indices].log_softmax(-1).transpose(0,1),targets,lengths[indices],lt)
        else:
            ctc=logits.sum()*0.
        tloss,components=timing_loss(got,y)
        value=ctc if stage=="A" else tloss if stage=="B" else ctc+.45*tloss
        if not torch.isfinite(value):
            raise ValueError("Nonfinite training loss")
        if training:
            return value
        predictions=logits.detach().cpu()
        errs=sum(cer_distance("".join(CHARS[c] for c in tt[i]),greedy_text(predictions[i,:int(lengths[i])])) for i in indices)
        nchars=sum(len(tt[i]) for i in indices)
        return dict(ctc=float(ctc),timing=float(tloss),vad=float(components[0]),
                    onset=float(components[1]),offset=float(components[2]),
                    duration=float(components[3]),errors=errs,characters=nchars)

    selected={}
    for stage,epochs,lr in stages:
        net.set_stage(stage)
        opt=torch.optim.AdamW([p for p in net.parameters() if p.requires_grad],lr=lr,weight_decay=.01)
        schedule=torch.optim.lr_scheduler.CosineAnnealingLR(opt,epochs,eta_min=lr*.15)
        tr=[p for p in parts["train"] if (p.y is not None if stage=="B" else bool(p.ids) if stage=="A" else bool(p.ids) or p.y is not None)]
        best=math.inf
        path=out/("stage_"+stage.lower()+".pt")
        for epoch in range(1,epochs+1):
            net.train()
            if stage=="B":
                # Freeze recognition representation including dropout when the
                # timing head is trained independently.
                for name in ("reduce","local","adapter","head_norm","char"):
                    getattr(net,name).eval()
            costs=[]
            epoch_train=tr
            epoch_curriculum=None
            if curriculum is not None:
                # Hard mining is valid only for resumed Stage C, where tr is
                # the same verified base_training list used in frozen scoring.
                if stage!="C" or len(tr)!=curriculum["base_clips"]:
                    raise ValueError("Unexpected curriculum training set")
                extra_indices=hard_mining_indices(curriculum,seed,epoch)
                epoch_train=list(tr)+[tr[j] for j in extra_indices]
                epoch_curriculum=hard_mining_epoch(curriculum,extra_indices,epoch)
                curriculum_log.append({**epoch_curriculum,"indices":extra_indices})
                save_json(curriculum_log,out/"hard_mining_epochs.json",first=epoch==1)
            for batch in batches(epoch_train,rng,batch_size):
                opt.zero_grad(set_to_none=True)
                loss=step(batch,stage,True)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(net.parameters(),1.)
                opt.step();costs.append(float(loss.detach()))
            schedule.step()
            net.eval()
            with torch.inference_mode():
                vals=[step(batch,stage,False) for batch in batches(parts["validation"],None,batch_size)]
            agg={k:float(np.mean([v[k] for v in vals])) for k in ("ctc","timing","vad","onset","offset","duration")}
            agg.update(errors=sum(v["errors"] for v in vals),characters=sum(v["characters"] for v in vals))
            if not agg["characters"]:
                raise ValueError("No validation characters")
            agg["cer"]=agg["errors"]/agg["characters"]
            score=agg["cer"] if stage=="A" else agg["timing"] if stage=="B" else agg["cer"]+.10*agg["timing"]
            item=dict(stage=stage,epoch=epoch,train=float(np.mean(costs)),
                      validation=agg,score=score,elapsed=round(time.monotonic()-start,2))
            if epoch_curriculum is not None:
                item["hard_mining"]=epoch_curriculum
            history.append(item);print(item,flush=True)
            if score<best:
                payload={**metadata,"stage":stage,"epoch":epoch,"validation":agg,"score":score,
                         "state":{k:v.detach().cpu() for k,v in net.state_dict().items()}}
                save_candidate(payload,path,first=not math.isfinite(best))
                best=score
                selected[stage]=item
            save_candidate({**metadata,"stage":stage,"epoch":epoch,"validation":agg,"score":score,
                            "state":{k:v.detach().cpu() for k,v in net.state_dict().items()}},
                           out/"latest.pt",first=len(history)==1)
            save_json(history,out/"history.json",first=len(history)==1)
        net,checkpoint=load_model(path,device)
        print("Selected",stage,checkpoint["epoch"],checkpoint["validation"],flush=True)

    # Every stage checkpoint and final file is candidate-only. The final
    # model is the best joint-stage candidate selected on validation.
    final=torch.load(out/"stage_c.pt",map_location="cpu",weights_only=True)
    final["stage_selections"]=selected
    save_candidate(final,out/"model.pt",first=True)
    save_json(dict(selected=selected,checkpoint_sha256=sha256(out/"model.pt"),
                   model_bytes=(out/"model.pt").stat().st_size),out/"selected.json")
    print("MODEL",out/"model.pt",sha256(out/"model.pt"),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--epochs-a",type=int,default=4)
    p.add_argument("--epochs-b",type=int,default=3)
    p.add_argument("--epochs-c",type=int,default=3)
    p.add_argument("--seed",type=int,default=931)
    p.add_argument("--device",choices=("cuda","cpu"),default="cuda")
    p.add_argument("--batch-size",type=int,default=24)
    p.add_argument("--resume",type=Path)
    p.add_argument("--hard-mining",action="store_true",help="Score train-only using frozen resume parent; add bounded hard examples")
    a=p.parse_args()
    with ComputeLock():
        train(a.output,a.epochs_a,a.epochs_b,a.epochs_c,a.seed,a.device,a.batch_size,a.resume,a.hard_mining)
