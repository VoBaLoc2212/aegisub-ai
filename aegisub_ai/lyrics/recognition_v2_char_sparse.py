"""Sparse character corrections over pinned existing word intervals.

Development-only candidate. Accept only substitutions or deletions in at
most two existing units; no new timing or line expansion is allowed.
"""
import math

from ..ass import render,timestamp
from ..v2.review import reasons,mark,unit_reasons,drift_reasons
from ..v2.units import latin,tokenize
from .recognition_v2 import display_units
from .refine import choose

SPARSE_GATE={"delta":.2,"prob":.6,"maxedit":.45,"flag_only":True}
MAX_CHANGED_UNITS=2


def pinned_mapping(old,new):
    """Align new characters into old character slots without insertions."""
    n,m=len(old),len(new)
    if not m or m>n:return None
    # State is minimum changes cost. On ties prefer an exact character match.
    costs=[[math.inf]*(m+1) for _ in range(n+1)]
    back=[[False]*(m+1) for _ in range(n+1)]
    costs[0][0]=0
    for i in range(1,n+1):
        costs[i][0]=i
        for j in range(1,min(i,m)+1):
            use=costs[i-1][j-1]+int(old[i-1]!=new[j-1])
            drop=costs[i-1][j]+1
            if use<=drop:
                costs[i][j]=use;back[i][j]=True
            else:costs[i][j]=drop
    mapping=[None]*n;i,j=n,m
    while i:
        if back[i][j]:
            mapping[i-1]=new[j-1];j-=1
        i-=1
    if j:return None
    return mapping


def unit_mapping(old_units,new,lexicon,max_changed=MAX_CHANGED_UNITS):
    """Minimize character edits, then affected units; abstain on tied mappings.

    Each original unit consumes at most its own character length. Candidate
    characters are never transferred through an additional unit or timestamp.
    """
    if not new or len(new)>sum(map(len,old_units)):return None
    states={0:((0,0),[],False)}
    for old in old_units:
        next_states={}
        for i,(score,path,ambiguous) in states.items():
            for stop in range(i,min(len(new),i+len(old))+1):
                assigned=new[i:stop]
                changed=assigned!=old
                if score[1]+changed>max_changed:continue
                if assigned and changed:
                    try:base=tokenize(assigned)[0]
                    except ValueError:continue
                    if assigned not in lexicon and base!=[assigned]:continue
                mapping=pinned_mapping(old,assigned) if assigned else [None]*len(old)
                if mapping is None:continue
                edits=sum(c!=d for c,d in zip(old,mapping))
                candidate=(score[0]+edits,score[1]+changed)
                parts=path+[assigned]
                previous=next_states.get(stop)
                if previous is None or candidate<previous[0]:
                    next_states[stop]=(candidate,parts,ambiguous)
                elif candidate==previous[0] and parts!=previous[1]:
                    next_states[stop]=(candidate,previous[1],True)
        states=next_states
    found=states.get(len(new))
    return found[1] if found is not None and not found[2] else None


def sparse_line(line,proposal,lexicon,max_changed=MAX_CHANGED_UNITS):
    old_units=[latin(w["text"]) for w in line["words"]]
    if not all(old_units):return None
    new="".join(proposal["units"])
    assigned_units=unit_mapping(old_units,new,lexicon,max_changed)
    if assigned_units is None:return None
    words=[];changed=0
    for unit,w,assigned in zip(old_units,line["words"],assigned_units):
        if assigned==unit:
            words.append(w);continue
        changed+=1
        if not assigned:continue
        words.append({**w,"text":display_units([assigned],[w])[0]})
    if not words or not changed or "".join(latin(w["text"]) for w in words)!=new:return None
    st,en=words[0]["start"],words[-1]["end"]
    return {**line,"start":st,"end":en,"label":f"{timestamp(st)}  -  {timestamp(en)}",
            "text":"".join(w["text"] for w in words),"words":words}


def apply_sparse(result,proposals,lexicon,cfg=SPARSE_GATE,tag="off"):
    if len(proposals)!=len(result["lines"]):raise ValueError("Proposal count mismatch")
    lines=list(result["lines"]);count=0
    for i,(line,e) in enumerate(zip(result["lines"],proposals)):
        if line.get("recovered") or not choose(e,cfg):continue
        if not all(math.isfinite(e[k]) for k in ("delta","prob","edit","ratio")):continue
        new=sparse_line(line,e,lexicon)
        if new is None:continue
        source=result["transcript"][line["source_index"]]
        mark(new,reasons(line)|unit_reasons(new["words"])|drift_reasons(new,source["start"],source["end"]))
        lines[i]=new;count+=1
    if not count:return {**result,"recognition_v2":{"status":"candidate","corrected_lines":0}}
    lines=[{k:v for k,v in l.items() if k!="confidence"} for l in lines]
    return {**result,"lines":lines,"ass":render(lines,tag),
            "recognition_v2":{"status":"candidate","corrected_lines":count,"mode":"sparse_character"},
            "confidence_model":{"status":"incompatible","reason":"recognition_candidate_changed_timeline"}}
