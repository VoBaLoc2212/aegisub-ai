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


def _mapping_diagnostic(old_units, new, lexicon, max_changed, found):
    """Diagnostic-only exact reachability; do not alter the legacy DP.

    Separate independent blockers from the combined constraints. A rejected
    *transition* is not proof that every complete mapping fails that rule.
    """
    flags=[]
    def verdict(reason, **evidence):
        return dict(first_rejection=reason, secondary_flags=sorted(flags), **evidence)
    if not new:
        return verdict("empty_candidate")
    if len(new)>sum(map(len,old_units)):
        return verdict("length_overflow")
    token_cache={}
    pin_cache={}
    def token_ok(old, assigned):
        if not assigned or assigned==old:
            return True
        if assigned not in token_cache:
            try:
                base=tokenize(assigned)[0]
                token_cache[assigned]=assigned in lexicon or base==[assigned]
            except ValueError:
                token_cache[assigned]=False
        return token_cache[assigned]
    def reachable(limit, tokens):
        states={(0,0)}
        for old in old_units:
            nxt=set()
            for i,changed_count in states:
                for stop in range(i,min(len(new),i+len(old))+1):
                    assigned=new[i:stop]
                    changes=changed_count+(assigned!=old)
                    if limit is not None and changes>limit:
                        continue
                    if tokens and not token_ok(old,assigned):
                        continue
                    if assigned:
                        key=(old,assigned)
                        if key not in pin_cache:pin_cache[key]=pinned_mapping(old,assigned) is not None
                        if not pin_cache[key]:continue
                    nxt.add((stop,changes if limit is not None else 0))
            states=nxt
        return any(i==len(new) for i,_ in states)
    capacity=reachable(None,False)
    changed=reachable(max_changed,False)
    tokens=reachable(None,True)
    combined=reachable(max_changed,True)
    if not capacity:flags.append("per_unit_capacity")
    if not changed:flags.append("changed_unit_limit")
    if not tokens:flags.append("invalid_token_or_lexicon")
    if not combined:flags.append("combined_constraints")
    if found is not None and found[2]:
        reason="tied_mapping"
    elif not capacity:
        reason="per_unit_capacity"
    elif not changed:
        reason="changed_unit_limit"
    elif not combined:
        # The changed-only path exists; token checks eliminate every path
        # obeying that earlier rule, possibly only in combination.
        reason="invalid_token_or_lexicon"
    else:
        # The legacy DP keeps only the lexicographically best state at each
        # offset. Exact reachability cannot explain all pruning; do not invent
        # a root cause for a reachable-but-rejected terminal state.
        reason="unknown_legacy_dp"
    return verdict(reason, capacity_path=capacity, changed_limit_path=changed,
                   token_path=tokens, combined_path=combined)


def unit_mapping(old_units,new,lexicon,max_changed=MAX_CHANGED_UNITS, *, diagnostic=None):
    """Minimize character edits, then affected units; abstain on tied mappings.

    Each original unit consumes at most its own character length. Candidate
    characters are never transferred through an additional unit or timestamp.
    """
    if not new or len(new)>sum(map(len,old_units)):
        if diagnostic is not None:
            diagnostic.update(_mapping_diagnostic(old_units,new,lexicon,max_changed,None))
        return None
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
    result=found[1] if found is not None and not found[2] else None
    if diagnostic is not None:
        if result is None:
            diagnostic.update(_mapping_diagnostic(old_units,new,lexicon,max_changed,found))
        else:
            diagnostic.update(first_rejection=None,secondary_flags=[])
    return result


def sparse_line(line,proposal,lexicon,max_changed=MAX_CHANGED_UNITS, *, diagnostic=None):
    old_units=[latin(w["text"]) for w in line["words"]]
    if not all(old_units):
        if diagnostic is not None:
            diagnostic.update(first_rejection="invalid_incumbent_unit",secondary_flags=[])
        return None
    new="".join(proposal["units"])
    assigned_units=unit_mapping(old_units,new,lexicon,max_changed,diagnostic=diagnostic)
    if assigned_units is None:return None
    words=[];changed=0
    for unit,w,assigned in zip(old_units,line["words"],assigned_units):
        if assigned==unit:
            words.append(w);continue
        changed+=1
        if not assigned:continue
        words.append({**w,"text":display_units([assigned],[w])[0]})
    if not words or not changed or "".join(latin(w["text"]) for w in words)!=new:
        if diagnostic is not None:
            diagnostic["first_rejection"]=("empty_rewrite" if not words else
                "unchanged_rewrite" if not changed else "final_text_invariant")
        return None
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
