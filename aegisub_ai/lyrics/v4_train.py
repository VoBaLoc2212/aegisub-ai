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


def cohort_selection(rows,snapshot,extra,cohort):
    """A profile must select only verified train IDs, never held-out IDs."""
    timed={str(r["id"]) for r in rows if r["split"]=="train"}
    weak={str(r["id"]) for r in (extra if isinstance(extra,list) else [extra])}
    full=timed|weak
    if cohort is None:
        return full,None
    from .v4_cohort import read_cohort
    selected,meta=read_cohort(inside(PROJECT,cohort),rows,snapshot,extra)
    selected={str(i) for i in selected}
    if not selected or not selected<=full:
        raise ValueError("Cohort includes unavailable or held-out train IDs")
    if (set(map(str,meta["selected_ids"]))!=selected
            or set(map(str,meta["timing_ids"]))!=selected&timed
            or set(map(str,meta["recognition_only_ids"]))!=selected&weak
            or meta["source_manifest_sha256"]!=snapshot["manifest_sha256"]):
        raise ValueError("Cohort profile identity mismatch")
    return selected,dict(meta,full_source_train_ids=sorted(full),
                         excluded_train_ids=sorted(full-selected))


def clips_for_stage(clips,stage):
    if stage=="A":
        return [p for p in clips if p.ids]
    if stage=="B":
        return [p for p in clips if p.y is not None]
    if stage=="C":
        return [p for p in clips if p.ids or p.y is not None]
    raise ValueError("Unknown training stage")


def cohort_optimization(parts,rows,extra_identity,cohort_info,stages):
    """Record actual optimization separately from all prior parent exposure."""
    selected=set(cohort_info["selected_ids"])
    actual={p.row for p in parts["train"] if p.ids or p.y is not None}
    if actual!=selected:
        raise ValueError("Selected cohort rows do not match usable optimization clips")
    timed={str(r["id"]):r for r in rows if r["split"]=="train"}
    identities=[]
    for row_id in sorted(actual):
        if row_id in timed:
            r=timed[row_id]
            identities.append(dict(id=row_id,audio=r["sha256"],group=str(r["group"]),
                                   supervision="timing_and_recognition"))
        else:
            if row_id not in cohort_info["recognition_only_ids"]:
                raise ValueError("Unknown optimization row")
            identities.append(dict(id=row_id,audio=extra_identity["audio"],group=extra_identity["group"],
                                   supervision="recognition_only"))
    by_stage={}
    for stage,_,_ in stages:
        clips=clips_for_stage(parts["train"],stage)
        counts=Counter(p.row for p in clips)
        if not clips:
            raise ValueError("Selected cohort has no optimization clips for stage "+stage)
        by_stage[stage]=dict(train_ids=sorted(counts),clips=len(clips),
                             clips_per_row=dict(sorted(counts.items())))
    return dict(profile=cohort_info["profile"],selection_sha256=cohort_info["selection_sha256"],
                train_ids=sorted(actual),train_pairs=len(actual),source_identities=identities,
                groups=sorted({r["group"] for r in identities}),
                stages=by_stage,exposure_policy="full-parent-and-verified-corpus-not-unseen")


def collect(parent,cohort=None):
    rows,snapshot,extra=load_corpus(parent=parent)
    return _collect_verified(rows,snapshot,extra,cohort)


def collect_expanded(parent,root,feature_index,cohort=None):
    """Opt-in staging/clip preflight; not a changed-corpus resume or train run."""
    from .v4_expanded import verify_expanded, verify_feature_index
    rows,snapshot,extra,lineage=verify_expanded(root,parent)
    feature_id=verify_feature_index(rows,extra,feature_index)
    result=_collect_verified(rows,snapshot,extra,cohort)
    # Recheck exact receipt after loading the actual cached arrays.
    index=inside(PROJECT,feature_index)
    expected=json.loads(index.read_text(encoding="utf-8-sig"))
    expected={str(e["id"]):(e["mixed"],e["foreground"]) for e in expected}
    actual={e["id"]:(e["mixed"],e["foreground"]) for e in result[4]}
    if actual!=expected or sha256(index)!=feature_id:
        raise ValueError("Feature identity changed while collecting clips")
    return result,lineage


def _collect_verified(rows,snapshot,extra,cohort=None):
    selected,cohort_info=cohort_selection(rows,snapshot,extra,cohort)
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
        # The full development feature identity remains immutable even when
        # a train row is not optimized. Validation always builds the same clips.
        if r["split"]=="train" and str(r["id"]) not in selected:
            continue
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
    # Transcript-only sources: no per-frame timings, counts, or pseudo labels.
    n_extra=0
    weak_identities={}
    expanded=isinstance(extra,list)
    for weak in extra if expanded else [extra]:
        wav=inside(PROJECT,weak["wav"])
        transcripts=inside(PROJECT,weak["transcripts"])
        x,h=cache_view(weak,CACHE)
        fg,hfg=cache_view(weak,FOREGROUND)
        if len(x)!=len(fg) or abs(len(x)-float(weak["audio_seconds"])*50)>2:
            raise ValueError("Transcript-only clock mismatch")
        sid=str(weak["id"])
        identities.append(dict(id=sid,split="train",mixed=h,foreground=hfg))
        usable=0
        if sid in selected:
            for line in transcripts.read_text(encoding="utf-8-sig" if expanded else "utf8").splitlines():
                if expanded and not line.strip():
                    continue
                row=json.loads(line)
                a=max(0,row["clip_start_cs"]//2)
                b=min(len(x),(row["clip_end_cs"]+1)//2)
                ids=encode_text(row["units"])
                if not ids or b-a<minimum_frames(ids):
                    omitted["train"]["clips"]+=2
                    omitted["train"]["characters"]+=2*len(ids)
                    continue
                for view in (x,fg):
                    parts["train"].append(Clip(view,None,ids,a,b,a,b,sid))
                    usable+=1
            if not usable:
                raise ValueError("Missing training data")
        n_extra+=usable
        weak_identities[sid]=dict(audio=sha256(wav),group=str(weak["group"]),transcript=sha256(transcripts))
    if not all(parts.values()):
        raise ValueError("Missing training data")
    extra_identity=weak_identities if expanded else next(iter(weak_identities.values()))
    result=(parts,rows,snapshot,extra_identity,identities,omitted,n_extra)
    if cohort_info is not None or expanded:
        actual={p.row for p in parts["train"] if p.ids or p.y is not None}
        if actual!=selected:
            raise ValueError("Selected cohort includes a row without usable optimization clips")
        if cohort_info is not None:
            return (*result,cohort_info)
    return result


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


# Train-only sequence ranking settings fixed before evaluation. No extra
# examples are sampled: at most 20% of the ordinary clips receive ranking.
RANK_FRACTION=.20
RANK_GROUP_CAP=.45
RANK_MARGIN=.15
RANK_CAP=2.
RANK_WEIGHT=.25


def trusted_timing(item):
    return (item.y is not None and item.b>item.a and
            float(item.y[item.a:item.b,5].max())>=.999)


def greedy_ids(logits):
    """The actual CTC best-path hypothesis, collapsed without new text."""
    path=logits.argmax(-1).tolist()
    return [v for i,v in enumerate(path) if v!=BLANK and (i==0 or v!=path[i-1])]


@torch.inference_mode()
def mine_sequence_negatives(net, clips, device, batch_size=24):
    """Run the frozen compatible parent on TRAIN clips only.

    A negative is a distinct, nonempty, feasible *actual* parent greedy
    sequence on the same immutable original/foreground feature crop. Lower
    timing-weight and transcript-only clips are never sent for negative mining.
    """
    net.eval()
    negatives=[None]*len(clips)
    order=sorted((i for i,q in enumerate(clips) if q.ids and trusted_timing(q)),
                 key=lambda i:clips[i].b-clips[i].a)
    for start in range(0,len(order),batch_size):
        ids=order[start:start+batch_size]
        windows=[crop(clips[i]) for i in ids]
        x=nn.utils.rnn.pad_sequence([w[0] for w in windows],batch_first=True).to(device,dtype=torch.float32)
        with torch.autocast(device_type=device,dtype=torch.bfloat16,enabled=device=="cuda"):
            pred=net(x)["char_logits"].float().cpu()
        for k,(i,(xx,_,target)) in enumerate(zip(ids,windows,strict=True)):
            hypothesis=greedy_ids(pred[k,:len(xx)])
            if (hypothesis and hypothesis!=target and
                len(xx)>=max(minimum_frames(target),minimum_frames(hypothesis))):
                reference="".join(CHARS[c] for c in target)
                predicted="".join(CHARS[c] for c in hypothesis)
                negatives[i]=dict(ids=hypothesis,cer=cer_distance(reference,predicted)/len(reference))
    return negatives,len(order)


def sequence_ranking_plan(clips, negatives, groups, seed):
    """Select a deterministic bounded subset using only mined train errors."""
    if len(clips)!=len(negatives):
        raise ValueError("Clip/negative mismatch")
    eligible=[]
    group_ids=[str(groups[q.row]) for q in clips]
    for i,(q,n) in enumerate(zip(clips,negatives,strict=True)):
        if n is None:
            continue
        ids=n["ids"]
        if not trusted_timing(q) or not q.ids or not ids or ids==q.ids:
            raise ValueError("Invalid or untrusted sequence negative")
        if any(not isinstance(v,int) or not 0<=v<BLANK for v in ids):
            raise ValueError("Invalid negative alphabet")
        if min(q.hi,q.b+6)-max(q.lo,q.a-6)<max(minimum_frames(ids),minimum_frames(q.ids)):
            raise ValueError("Infeasible sequence negative")
        if not math.isfinite(n["cer"]) or n["cer"]<=0:
            raise ValueError("Invalid negative CER")
        reference="".join(CHARS[c] for c in q.ids)
        predicted="".join(CHARS[c] for c in ids)
        if not math.isclose(n["cer"],cer_distance(reference,predicted)/len(reference),abs_tol=1.e-9):
            raise ValueError("Negative CER mismatch")
        eligible.append(i)
    if not eligible:
        raise ValueError("No feasible trusted training sequence negatives")
    counts=Counter(group_ids[i] for i in eligible)
    cap={g:max(1,math.ceil(RANK_GROUP_CAP*n)) for g,n in counts.items()}
    group_median=float(np.median(list(counts.values())))
    rng=np.random.default_rng(np.random.SeedSequence([seed,58310]))
    weights=np.asarray([.35+min(negatives[i]["cer"],1.5)+
                        .25*min(1.,math.sqrt(group_median/counts[group_ids[i]]))
                        for i in eligible])
    keys=-np.log(np.maximum(rng.random(len(eligible)),1.e-12))/weights
    target=max(1,int(len(clips)*RANK_FRACTION)) if len(clips)>=5 else 0
    if not target:
        raise ValueError("Too few training clips for bounded ranking")
    selected=[]
    used=Counter()
    for pos in np.argsort(keys,kind="stable"):
        if len(selected)>=target:
            break
        i=eligible[int(pos)]; g=group_ids[i]
        if used[g]>=cap[g]:
            continue
        selected.append(dict(index=i,negative_ids=negatives[i]["ids"],
                             cer=negatives[i]["cer"],group=g))
        used[g]+=1
    return dict(entries=selected,base_clips=len(clips),eligible_pairs=len(eligible),
                selected_pairs=len(selected),selected_fraction=len(selected)/len(clips),
                groups_selected=len(used),mean_selected_parent_cer=float(np.mean([e["cer"] for e in selected])))


def sequence_rank_loss(logits,lengths,positive,negative):
    """Bounded hinge on normalized per-character CTC sequence NLL.

    For a feasible selected clip, require NLL(positive)/chars + margin
    <= NLL(parent negative)/chars. This rewards the correct sequence and
    penalizes the frozen wrong one on exactly the same augmented features.
    Ordinary CTC/timing losses remain unchanged. An infeasible pair after
    time warp is skipped, never assigned a synthetic transcript/timestamp.
    """
    if len(positive)!=len(negative) or len(positive)!=logits.shape[0] or len(lengths)!=len(positive):
        raise ValueError("Invalid sequence ranking batch")
    eligible=[]
    for i,(p,n) in enumerate(zip(positive,negative,strict=True)):
        if n is None:
            continue
        if not p or not n or p==n:
            raise ValueError("Invalid sequence ranking pair")
        if any(not 0<=v<BLANK for v in list(p)+list(n)):
            raise ValueError("Invalid sequence ranking alphabet")
        if int(lengths[i])<max(minimum_frames(p),minimum_frames(n)):
            continue
        eligible.append(i)
    if not eligible:
        return logits.sum()*0.,0
    logp=logits[eligible].float().log_softmax(-1).transpose(0,1)
    input_lengths=lengths[eligible].to(dtype=torch.long,device="cpu")
    def nll(items):
        target=torch.tensor([v for ix in eligible for v in items[ix]],
                            dtype=torch.long,device=logits.device)
        sizes=torch.tensor([len(items[ix]) for ix in eligible],dtype=torch.long)
        cost=nn.functional.ctc_loss(logp,target,input_lengths,sizes,
                                    blank=BLANK,reduction="none",zero_infinity=False)
        return cost/sizes.to(logits.device)
    p=nll(positive)
    n=nll(negative)
    if not (torch.isfinite(p).all() and torch.isfinite(n).all()):
        raise ValueError("Nonfinite sequence ranking CTC score")
    raw=torch.relu(RANK_MARGIN+p-n)
    bounded=RANK_CAP*torch.tanh(raw/RANK_CAP)
    # Divide by all ordinary clips, not merely selected clips, to constrain
    # the auxiliary gradient even in batches with very few ranked pairs.
    return bounded.sum()/len(positive),len(eligible)


def fixed_budget(values):
    if values is None or all(v is None for v in values):
        return None
    if len(values)!=3 or any(type(v) is not int or v<1 for v in values):
        raise ValueError("Provide positive --updates-a, --updates-b and --updates-c together")
    return dict(zip(("A","B","C"),values))


def budget_batches(items,rng,batch_size,updates):
    """Deterministic shuffled full-size batches, cycling until exact budget."""
    if len(items)<batch_size or updates<1:
        raise ValueError("Fixed update budget needs at least one full batch")
    # Use length-bucketed batches as legacy; rotate the remainder by shuffling
    # the input first so equal-length examples are not permanently excluded.
    done=0
    while done<updates:
        chosen=list(items)
        rng.shuffle(chosen)
        chosen=chosen[:len(chosen)//batch_size*batch_size]
        for batch in batches(chosen,rng,batch_size):
            if len(batch)!=batch_size:
                continue
            yield batch
            done+=1
            if done==updates:
                return


def train(output,epochs_a=4,epochs_b=3,epochs_c=3,seed=931,device="cuda",
          batch_size=24,resume=None,hard_mining=False,sequence_ranking=False,cohort=None,
          expanded_root=None,feature_index=None,updates=None):
    out=inside(PROJECT,output)
    if not out.is_relative_to(PROJECT/"outputs") or out.exists():
        raise ValueError("Select an unused experiment directory under outputs/")
    if device not in ("cpu","cuda") or (device=="cuda" and not torch.cuda.is_available()):
        raise ValueError("Requested device unavailable")
    if min(epochs_a,epochs_b,epochs_c)<1 or not 1<=batch_size<=64:
        raise ValueError("Positive epochs and valid batch size required")
    if hard_mining and not resume:
        raise ValueError("--hard-mining requires a compatible frozen V4 --resume checkpoint")
    if sequence_ranking and not resume:
        raise ValueError("--sequence-ranking requires a compatible frozen V4 --resume checkpoint")
    if hard_mining and sequence_ranking:
        raise ValueError("Hard mining and sequence ranking are separate controlled experiments")
    budget=fixed_budget(updates)
    expanded=expanded_root is not None
    if expanded and (expanded_root is None or feature_index is None or resume or cohort or not budget):
        raise ValueError("Expanded mode requires root, feature receipt, fresh full-pool training and all update budgets")
    if feature_index is not None and not expanded and not budget:
        raise ValueError("Explicit legacy receipts require a fresh fixed-budget run")
    if budget and (resume or cohort or hard_mining or sequence_ranking):
        raise ValueError("Fixed-budget comparisons require fresh full-pool training")
    torch.manual_seed(seed)
    torch.set_num_threads(4)
    if device=="cuda":
        torch.backends.cudnn.allow_tf32=True
        torch.set_float32_matmul_precision("high")
    rng=np.random.default_rng(seed)
    parent_path=inside(PROJECT,PARENT)
    pm=torch.load(parent_path,map_location="cpu",weights_only=True)
    # Preserve the original no-cohort collect API for existing callers.
    if expanded:
        collected,lineage=collect_expanded(parent_path,expanded_root,feature_index)
    else:
        collected=collect(pm) if cohort is None else collect(pm,cohort=cohort)
    parts,rows,snapshot,extra,feature_id,omitted,n_extra=collected[:7]
    cohort_info=collected[7] if cohort is not None else None
    if feature_index is not None and not expanded:
        from .v4_expanded import verify_feature_index
        _,_,weak_row=load_corpus(parent=pm)
        receipt_sha=verify_feature_index(rows,[weak_row],feature_index)
        receipt=json.loads(inside(PROJECT,feature_index).read_text(encoding="utf-8-sig"))
        if {str(e["id"]):(e["mixed"],e["foreground"]) for e in receipt}!={e["id"]:(e["mixed"],e["foreground"]) for e in feature_id}:
            raise ValueError("Legacy feature receipt differs from collected caches")
    weak=list(extra.values()) if expanded else [extra]
    metadata=dict(version=VERSION,base=REVISION,alphabet=CHARS,seed=seed,
                  parent_sha256=sha256(parent_path),provenance=snapshot,
                  manifest=snapshot["manifest_sha256"],recognition_only=extra,
                  feature_sha256=feature_id,
                  used=[r["sha256"] for r in rows if r["split"]!="test"]+[e["audio"] for e in weak],
                  groups=[str(r["group"]) for r in rows if r["split"]!="test"]+[e["group"] for e in weak])
    if expanded:
        from .v4_context import context_receipt
        metadata["expanded_context"]=context_receipt(expanded_root,feature_index,lineage,feature_id)
        if metadata["expanded_context"]["lineage"]["parent_sha256"]!=metadata["parent_sha256"]:
            raise ValueError("Parent changed during collection")
    if budget:
        metadata["fixed_update_budget"]=budget
        if feature_index is not None and not expanded:
            metadata["legacy_feature_receipt"]={"path":inside(PROJECT,feature_index).relative_to(PROJECT).as_posix(),"sha256":receipt_sha}
        metadata["optimizer_batch_size"]=batch_size
        metadata["selection_policy"]="terminal-fixed-steps-per-stage"
    # Always start a fresh optimizer. Starting a new run from a compatible
    # candidate is explicit continuation, not exact optimizer crash recovery.
    stages=[("A",epochs_a,.0005),("B",epochs_b,.002),("C",epochs_c,.00012)]
    if budget:
        stages=[(s,1,lr) for s,_,lr in stages]
    if resume:
        source=inside(PROJECT,resume)
        net,old=load_model(source,device)
        if old.get("expanded_context") is not None:
            raise ValueError("Expanded checkpoints cannot resume in legacy mode")
        for k in ("parent_sha256","provenance","recognition_only","feature_sha256","alphabet","base"):
            if old.get(k)!=metadata[k]:
                raise ValueError(f"Resume provenance mismatch: {k}")
        metadata["resume_sha256"]=sha256(source)
        metadata["resume_from_stage"]=old.get("stage")
        if cohort_info is not None and old.get("optimization") is not None:
            metadata["resume_optimization"]=old["optimization"]
        stages=[("C",epochs_c,.00012)]
    else:
        net=SingingV4().initialize(parent_path).to(device)
    if cohort_info is not None:
        # "used"/"groups"/feature_sha256 and provenance remain full verified
        # source exposure as the initialized V3/previous V4 models already
        # saw those train pairs. The cohort is not a new blind partition.
        metadata["cohort"]={k:v for k,v in cohort_info.items()
                            if k not in ("full_source_train_ids","excluded_train_ids")}
        metadata["optimization"]=dict(cohort_optimization(parts,rows,extra,cohort_info,stages),
                                      full_source_train_ids=cohort_info["full_source_train_ids"],
                                      excluded_train_ids=cohort_info["excluded_train_ids"])
    curriculum=None
    curriculum_log=[]
    rank_plan=None
    rank_by_clip={}
    if sequence_ranking:
        base_train=[p for p in parts["train"] if p.ids or p.y is not None]
        groups={str(r["id"]):str(r["group"]) for r in rows if r["split"]=="train"}
        for p in base_train:
            if p.row not in groups:
                if p.y is not None:
                    raise ValueError("Unknown timed training row")
                groups[p.row]=extra["group"]
        negatives,scored=mine_sequence_negatives(net,base_train,device,batch_size)
        rank_plan=sequence_ranking_plan(base_train,negatives,groups,seed)
        rank_by_clip={id(base_train[e["index"]]):e["negative_ids"] for e in rank_plan["entries"]}
        digest=hashlib.sha256(json.dumps(rank_plan,separators=(",",":"),sort_keys=True).encode("utf8")).hexdigest()
        metadata["sequence_ranking"]=dict(policy="actual-frozen-parent-ctc-sequence-margin-v1",
            scoring_checkpoint=metadata["resume_sha256"],plan_sha256=digest,
            train_clips=rank_plan["base_clips"],scored_clips=scored,
            eligible_pairs=rank_plan["eligible_pairs"],selected_pairs=rank_plan["selected_pairs"],
            selected_fraction=rank_plan["selected_fraction"],cap_fraction=RANK_FRACTION,
            group_pair_cap=RANK_GROUP_CAP,margin=RANK_MARGIN,loss_cap=RANK_CAP,
            auxiliary_weight=RANK_WEIGHT,uncertain_timing_mined=False,
            transcript_only_mined=False,extra_training_clips=0,
            mean_selected_parent_cer=rank_plan["mean_selected_parent_cer"])
        print("SEQUENCE_RANKING",metadata["sequence_ranking"],flush=True)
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
    if rank_plan is not None:
        # The token IDs are private derived audio hypotheses; only this
        # ignored experiment directory contains them, never the source repo.
        save_json(rank_plan,out/"sequence_ranking_plan.json")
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
        ranking_count=0
        ranking_cost=0.
        if training and rank_plan is not None:
            if stage!="C":
                raise ValueError("Sequence ranking requires resumed Stage C")
            rank,ranking_count=sequence_rank_loss(logits,lengths,tt,[rank_by_clip.get(id(q)) for q in batch])
            value=value+RANK_WEIGHT*rank
            ranking_cost=float(rank.detach())*len(batch)
        if not torch.isfinite(value):
            raise ValueError("Nonfinite training loss")
        if training:
            return value,ranking_count,ranking_cost
        predictions=logits.detach().cpu()
        errs=sum(cer_distance("".join(CHARS[c] for c in tt[i]),greedy_text(predictions[i,:int(lengths[i])])) for i in indices)
        nchars=sum(len(tt[i]) for i in indices)
        return dict(ctc=float(ctc),timing=float(tloss),vad=float(components[0]),
                    onset=float(components[1]),offset=float(components[2]),
                    duration=float(components[3]),errors=errs,characters=nchars)

    selected={}
    actual_updates={}
    for stage,epochs,lr in stages:
        net.set_stage(stage)
        opt=torch.optim.AdamW([p for p in net.parameters() if p.requires_grad],lr=lr,weight_decay=.01)
        schedule=torch.optim.lr_scheduler.CosineAnnealingLR(opt,budget[stage] if budget else epochs,eta_min=lr*.15)
        tr=clips_for_stage(parts["train"],stage)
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
            epoch_rank_count=0
            epoch_rank_cost=0.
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
            stream=(budget_batches(epoch_train,rng,batch_size,budget[stage])
                    if budget else batches(epoch_train,rng,batch_size))
            for batch in stream:
                opt.zero_grad(set_to_none=True)
                loss,rank_count,rank_cost=step(batch,stage,True)
                epoch_rank_count+=rank_count
                epoch_rank_cost+=rank_cost
                loss.backward()
                torch.nn.utils.clip_grad_norm_(net.parameters(),1.)
                opt.step();costs.append(float(loss.detach()))
                actual_updates[stage]=actual_updates.get(stage,0)+1
                if budget:
                    schedule.step()
            if budget:
                if actual_updates.get(stage)!=budget[stage]:
                    raise ValueError("Incomplete fixed update budget")
                metadata["actual_optimizer_updates"]=dict(actual_updates)
            else:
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
            if budget:
                item["optimizer_updates"]=actual_updates[stage]
            if epoch_curriculum is not None:
                item["hard_mining"]=epoch_curriculum
            if rank_plan is not None:
                item["sequence_ranking"]=dict(selected_pairs=rank_plan["selected_pairs"],
                    applied_pairs=epoch_rank_count,
                    skipped_after_augmentation=rank_plan["selected_pairs"]-epoch_rank_count,
                    mean_bounded_pair_loss=epoch_rank_cost/max(1,epoch_rank_count))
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
    if budget:
        summary["actual_optimizer_updates"]=dict(actual_updates)
        save_json(summary,out/"manifest.json",first=False)
    save_candidate(final,out/"model.pt",first=True)
    save_json(dict(selected=selected,checkpoint_sha256=sha256(out/"model.pt"),
                   model_bytes=(out/"model.pt").stat().st_size),out/"selected.json")
    print("MODEL",out/"model.pt",sha256(out/"model.pt"),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--expanded-root",type=Path)
    p.add_argument("--feature-index",type=Path)
    for stage in "abc":
        p.add_argument("--updates-"+stage,type=int)
    p.add_argument("--epochs-a",type=int,default=4)
    p.add_argument("--epochs-b",type=int,default=3)
    p.add_argument("--epochs-c",type=int,default=3)
    p.add_argument("--seed",type=int,default=931)
    p.add_argument("--device",choices=("cuda","cpu"),default="cuda")
    p.add_argument("--batch-size",type=int,default=24)
    p.add_argument("--resume",type=Path)
    p.add_argument("--hard-mining",action="store_true",help="Score train-only using frozen resume parent; add bounded hard examples")
    p.add_argument("--sequence-ranking",action="store_true",help="Rank correct CTC sequence above actual frozen parent wrong hypotheses on bounded trusted train clips")
    p.add_argument("--cohort",type=Path,help="Verified train-only cohort profile; retain full parent exposure and fixed validation/test")
    a=p.parse_args()
    with ComputeLock():
        train(a.output,a.epochs_a,a.epochs_b,a.epochs_c,a.seed,a.device,a.batch_size,a.resume,a.hard_mining,a.sequence_ranking,a.cohort,a.expanded_root,a.feature_index,(a.updates_a,a.updates_b,a.updates_c))
