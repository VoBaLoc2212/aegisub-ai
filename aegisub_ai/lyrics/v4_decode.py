"""Candidate-only V4 character CTC and constrained acoustic timing refinement."""
from collections import Counter
from copy import deepcopy
from itertools import groupby
import math
import string
from time import perf_counter

import numpy as np
import torch

from ..ass import render, timestamp
from ..v2.review import reasons, mark, unit_reasons, LOW_ONSET, UNIT_DURATION
from ..v2.units import latin
from .recognition_v2_char import prefix_beam, segment_units, viterbi_probability
from .recognition_v2_char_sparse import sparse_line
from .recognition_v2_eval import cer_distance
from .refine import ctc_score
from .timing_refine import fit, risk
from .v4_nbest import SearchPolicy, search_nbest

ALPHABET = string.ascii_lowercase
INDEX = {c:i for i,c in enumerate(ALPHABET)}
BLANK = len(ALPHABET)
SOFT = {LOW_ONSET, UNIT_DURATION, "LOW_ASR_CONFIDENCE", "UNCERTAIN_READING",
        "TIMING_DRIFT", "HIGH_UNIT_ERROR_RISK", "V4_UNIT_ERROR_RISK"}
# Any hard, unknown or recovered warning stays reviewable. Corrections are
# tagged explicitly, rather than treating character likelihood as certainty.
HARD_CHANGE = "V4_RECOGNITION_CHANGE"


def sigmoid(x):
    return 1/(1+np.exp(-np.clip(x,-25,25)))


@torch.inference_mode()
def predict(net, hidden, block=1024, context=64):
    """Bound memory and keep actual frames (no crop/pad clock drift)."""
    if hidden.ndim != 2 or not len(hidden) or block < 1 or context < 0:
        raise ValueError("Invalid feature array")
    device = next(net.parameters()).device
    result = {"char":[], "edges":[], "vad":[]}
    for a in range(0,len(hidden),block):
        b = min(len(hidden),a+block)
        l,r = max(0,a-context),min(len(hidden),b+context)
        out = net(hidden[l:r][None].to(device,dtype=torch.float32))
        sl = slice(a-l,b-l)
        lp = out["char_logits"][0,sl].float().log_softmax(-1).cpu().numpy()
        heads = [out[k][0,sl].float().cpu().numpy()
                 for k in ("onset_logits","offset_logits","log_duration","vad_logits")]
        if lp.shape != (b-a, len(ALPHABET)+1) or any(h.shape != (b-a,) for h in heads):
            raise ValueError("Model frame or vocabulary mismatch")
        result["char"].append(lp)
        result["edges"].append(np.stack((sigmoid(heads[0]),sigmoid(heads[1]),
                               10*np.exp(np.clip(heads[2],-2.3,3.5))),1))
        result["vad"].append(sigmoid(heads[3]))
    got = {k:np.concatenate(v,axis=0) for k,v in result.items()}
    if any(not np.isfinite(v).all() for v in got.values()):
        raise ValueError("Nonfinite acoustic outputs")
    return got


def greedy_ids(lp):
    return [int(c) for c,_ in groupby(np.argmax(lp,axis=-1)) if c!=BLANK]


def text_of(ids):
    return "".join(ALPHABET[i] for i in ids)


def ids_of(text):
    return [INDEX[c] for c in text]


def mixed_logp(a,b):
    if a.shape != b.shape:
        raise ValueError("Paired feature clocks differ")
    return np.logaddexp(a,b)-math.log(2)


def unit_spans(lp, ids):
    """Highest-scoring CTC state path; every emitted char used once."""
    lp = np.asarray(lp)
    if not ids or len(lp) < len(ids)+sum(a==b for a,b in zip(ids,ids[1:])):
        return None
    st = np.full(2*len(ids)+1,BLANK,dtype=int)
    st[1::2] = ids
    n = len(st)
    last = np.full(n,-np.inf)
    last[0],last[1]=lp[0,BLANK],lp[0,ids[0]]
    back = np.zeros((len(lp),n),dtype=np.uint8)
    jump = np.zeros(n,dtype=bool)
    jump[2:] = (st[2:]!=BLANK)&(st[2:]!=st[:-2])
    for t in range(1,len(lp)):
        prev1 = np.r_[-np.inf,last[:-1]]
        prev2 = np.r_[-np.inf,-np.inf,last[:-2]]
        prev2[~jump] = -np.inf
        choices = np.stack((last,prev1,prev2))
        back[t] = choices.argmax(0)
        last = choices.max(0)+lp[t,st]
    pos = n-1 if last[-1]>=last[-2] else n-2
    if not np.isfinite(last[pos]):
        return None
    starts=np.full(len(ids),len(lp),dtype=int)
    ends=np.zeros(len(ids),dtype=int)
    for t in range(len(lp)-1,-1,-1):
        if pos%2:
            k=pos//2
            starts[k]=min(starts[k],t)
            ends[k]=max(ends[k],t+1)
        if t:
            pos-=int(back[t,pos])
    if np.any(ends<=starts) or np.any(starts[1:]<ends[:-1]):
        return None
    return list(zip(starts.tolist(),ends.tolist()))


class DecoderTrace:
    """Opt-in in-memory diagnostic; never part of result or serving artifacts.

    One instance describes one baseline's phrase list. A design may be
    evaluated more than once with different configs using the same proposals.
    Records contain private hypothesis text and must stay local.
    """

    def __init__(self):
        self._phrases = {}
        self._runs = []

    def _start(self, phrase_index, old, line):
        if type(phrase_index) is not int or phrase_index < 0:
            raise ValueError("Trace requires a nonnegative phrase_index")
        if phrase_index in self._phrases:
            raise ValueError("Duplicate trace phrase_index")
        row = dict(phrase_id=f"p{phrase_index}", phrase_index=phrase_index,
                   baseline_text=old, start=line["start"], end=line["end"],
                   generation_skips=[], candidates=[])
        self._phrases[phrase_index] = row
        return row

    def _design_rows(self, items):
        if sorted(self._phrases) != list(range(len(items))):
            raise ValueError("Trace phrase set differs from design inputs")
        rows = []
        for i, pp in enumerate(items):
            phrase = self._phrases[i]
            survivors = sorted((c for c in phrase["candidates"] if c["outcome"] == "survived"),
                               key=lambda c:c["rank"])
            if len(survivors) != len(pp) or any(
                    c["text"] != "".join(e["units"]) for c,e in zip(survivors,pp)):
                raise ValueError("Trace proposal list differs from design inputs")
            rows.append(dict(phrase_id=phrase["phrase_id"], applied_candidate_id=None,
                             fallback_reason=None, candidates=[
                                 dict(candidate_id=c["candidate_id"], rank=c["rank"])
                                 for c in survivors]))
        return rows

    def to_dict(self):
        """Return detached JSON-safe records; check conservation before export."""
        phrases = [self._phrases[i] for i in sorted(self._phrases)]
        candidates = [c for p in phrases for c in p["candidates"]]
        generation = dict(unique=len(candidates),
                          rejected=sum(c["outcome"]=="rejected" for c in candidates),
                          survived=sum(c["outcome"]=="survived" for c in candidates),
                          skipped_searches=sum(len(p["generation_skips"]) for p in phrases),
                          rejection_reasons=dict(sorted(Counter(c["reason"] for c in candidates
                                              if c["outcome"]=="rejected").items())),
                          skip_reasons=dict(sorted(Counter(s["stage"]+":"+s["reason"]
                                          for p in phrases for s in p["generation_skips"]).items())))
        if generation["unique"] != generation["rejected"] + generation["survived"]:
            raise ValueError("Unaccounted generated candidate")
        runs = []
        for run in self._runs:
            rows = run["phrases"]
            outcomes = [c for p in rows for c in p["candidates"]]
            counts = dict(considered=len(outcomes), rejected=sum(c["outcome"]=="rejected" for c in outcomes),
                          applied=sum(c["outcome"]=="applied" for c in outcomes),
                          not_evaluated=sum(c["outcome"]=="not_evaluated" for c in outcomes),
                          fallback_phrases=sum(p["applied_candidate_id"] is None for p in rows),
                          rejection_reasons=dict(sorted(Counter(c["reason"] for c in outcomes
                                              if c["outcome"]=="rejected").items())),
                          not_evaluated_reasons=dict(sorted(Counter(c["reason"] for c in outcomes
                                                  if c["outcome"]=="not_evaluated").items())),
                          fallback_reasons=dict(sorted(Counter(p["fallback_reason"] for p in rows
                                               if p["applied_candidate_id"] is None).items())))
            if (counts["considered"] != generation["survived"] or
                counts["considered"] != counts["rejected"] + counts["applied"] + counts["not_evaluated"]):
                raise ValueError("Unaccounted design candidate")
            runs.append({**run, "counts":counts})
        return deepcopy(dict(schema_version=1, generation_counts=generation, phrases=phrases,
                             design_runs=runs))


def _trace_number(value):
    return float(value) if math.isfinite(value) else None


def _trace_outcome(candidate, outcome, reason=None):
    if candidate is not None:
        candidate.update(outcome=outcome, reason=reason)


def proposals(line, raw, foreground, lexicon, local=None, *, trace=None, phrase_index=None,
              search_policy=None, search_observer=None):
    # Never access reference lyrics; all hypotheses come from the provided
    # audio's paired acoustic views, limited to this existing phrase window.
    old = "".join(latin(w["text"]) for w in line["words"])
    if search_policy is not None and not isinstance(search_policy, SearchPolicy):
        raise TypeError("Explicit SearchPolicy required")
    if search_observer is not None and search_policy is None:
        raise ValueError("Search timing requires an opt-in search policy")
    row = trace._start(phrase_index,old,line) if trace is not None else None
    search = None
    if row is not None and search_policy is not None:
        search = row["search"] = dict(policy=search_policy.name,width=search_policy.width,
            n=search_policy.n,bypass_agreement=search_policy.bypass_agreement,
            triggered=False,attempted=False,trigger_reason=None,skip_reason=None,
            returned=0,short_list=False,ties=0,returned_ties=0,duplicates=0,unique_added=0)
    def skip_search(reason):
        if search is not None:
            search["skip_reason"]=reason
    if not old or line.get("recovered"):
        skip_search("empty_baseline" if not old else "recovered")
        if row is not None:
            row["generation_skips"].append(dict(stage="all",reason="empty_baseline" if not old else "recovered"))
        return []
    a=max(0,line["start"]//2-4)
    b=min(len(raw["char"]),(line["end"]+1)//2+4)
    if row is not None:
        row["window"]=[a,b]
    if b-a<4 or b-a>650:
        skip_search("invalid_window")
        if row is not None:
            row["generation_skips"].append(dict(stage="all",reason="invalid_window"))
        return []
    r,f=(raw["char"][a:b],foreground["char"][a:b]) if local is None else local
    if r.shape!=(b-a,BLANK+1) or f.shape!=r.shape:
        raise ValueError("Wrong local CTC window")
    mix=mixed_logp(r,f)
    # Search greedy hypotheses of both views plus a length-penalized
    # prefix beam over the mean posterior, so repeated characters can be
    # retained when a blank supplies evidence. Bound speculative length.
    greedy=[tuple(greedy_ids(v)) for v in (r,f,mix)]
    # Keep original set iteration/tie precedence: tracing must not change
    # the order of proposals even when every ranking score is equal.
    ids={q for q in greedy}
    records={}
    def record(q, source):
        if row is None:
            return
        if q not in records:
            c=dict(candidate_id=f'{row["phrase_id"]}:c{len(records)}',
                   text=text_of(q), sources=[], outcome=None, reason=None)
            records[q]=c
            row["candidates"].append(c)
        records[q]["sources"].append(source)
    if row is not None:
        for q,source in zip(greedy,("raw_greedy","foreground_greedy","mixed_greedy")):
            record(q,source)
    agreement=ids=={tuple(ids_of(old))}
    bypass=agreement and search_policy is not None and search_policy.bypass_agreement
    if agreement and not bypass:
        skip_search("greedy_agreement")
        if row is not None:
            row["generation_skips"].extend([dict(stage="beam",reason="greedy_agreement"),
                                            dict(stage="candidate_scoring",reason="greedy_agreement")])
            for c in records.values():
                _trace_outcome(c,"rejected","same_as_baseline")
        return []
    if bypass or line["review"] or text_of(greedy[2])!=old:
        if search_policy is None:
            # Historical default: no new metadata and exactly the old beam call.
            beam=tuple(prefix_beam(mix,.25,width=5,top=5))
            ids.add(beam)
            record(beam,"mixed_beam")
        else:
            if search is not None:
                search.update(triggered=True,attempted=True,
                    trigger_reason="greedy_agreement_bypass" if bypass else
                    "review_flag" if line["review"] else "mixed_differs")
            started=perf_counter() if search_observer is not None else None
            beam_result=search_nbest(mix,search_policy)
            if started is not None:
                search_observer(perf_counter()-started)
            if search is not None:
                search.update(returned=len(beam_result.hypotheses),
                    short_list=len(beam_result.hypotheses)<search_policy.n,
                    ties=beam_result.ties,returned_ties=beam_result.returned_ties)
            for rank,(beam,score) in enumerate(beam_result.hypotheses,1):
                if search is not None:
                    search["duplicates" if beam in ids else "unique_added"]+=1
                ids.add(beam)
                record(beam,"mixed_beam")
                if row is not None:
                    records[beam].update(beam_rank=rank,beam_score=_trace_number(score))
    else:
        skip_search("mixed_matches_unflagged")
        if row is not None:
            row["generation_skips"].append(dict(stage="beam",reason="mixed_matches_unflagged"))
    old_ids=ids_of(old)
    rv,fv=[torch.from_numpy(v.copy()) for v in (r,f)]
    base=[ctc_score(v,old_ids,BLANK) for v in (rv,fv)]
    if row is not None:
        row["baseline_scores"]=[_trace_number(q) for q in base]
    if not all(math.isfinite(q) for q in base):
        if row is not None:
            row["generation_skips"].append(dict(stage="candidate_scoring",reason="nonfinite_baseline"))
            for c in records.values():
                _trace_outcome(c,"rejected","nonfinite_baseline")
        return []
    out=[]
    for q in ids:
        c=records.get(q)
        text=text_of(q)
        if not text:
            _trace_outcome(c,"rejected","empty_text")
            continue
        if text==old:
            _trace_outcome(c,"rejected","same_as_baseline")
            continue
        ratio=len(text)/len(old)
        if c is not None:
            c["ratio"]=ratio
        if not .70<=ratio<=1.12:
            _trace_outcome(c,"rejected","length_ratio")
            continue
        ed=cer_distance(old,text)/len(old)
        if c is not None:
            c["edit"]=ed
        if ed>.45:
            _trace_outcome(c,"rejected","edit_distance")
            continue
        d=[ctc_score(v,list(q),BLANK)-k for v,k in zip((rv,fv),base)]
        if c is not None:
            c["view_deltas"]=[_trace_number(k) for k in d]
        if not all(math.isfinite(k) for k in d):
            _trace_outcome(c,"rejected","nonfinite_view_delta")
            continue
        if min(d)<-.025:
            _trace_outcome(c,"rejected","paired_view_delta")
            continue
        # Independent likelihood support is essential: one strong view
        # must not conceal a contradiction in the other.
        p=viterbi_probability(mix,list(q))
        units=segment_units(text,lexicon,line["words"])
        if c is not None:
            c["prob"]=_trace_number(p)
        if not units or "".join(units)!=text:
            _trace_outcome(c,"rejected","segmentation")
            continue
        spans=unit_spans(mix,list(q))
        out.append(dict(units=units,delta=float(sum(d)/2),min_delta=float(min(d)),
                        prob=p,edit=ed,ratio=ratio,flag=line["review"],
                        clip=a,spans=spans))
        if c is not None:
            c.update(units=list(units), delta=float(sum(d)/2), min_delta=float(min(d)),
                     clip=a, spans=None if spans is None else [list(z) for z in spans])
            _trace_outcome(c,"survived")
    ranked=sorted(out,key=lambda q:(q["delta"],q["prob"],-q["edit"]),reverse=True)
    if row is not None:
        for rank,e in enumerate(ranked,1):
            records[tuple(ids_of("".join(e["units"])))]["rank"]=rank
    return ranked

def new_line(line, e, mode, lexicon, segment, *, failure=None, diagnostic=None):
    def reject(reason, detail=None):
        if failure is not None:
            failure["reason"]=reason
        if diagnostic is not None and diagnostic.get("first_rejection") is None:
            diagnostic["first_rejection"]=detail or reason
        return None
    if diagnostic is not None:
        diagnostic.update(first_rejection=None,secondary_flags=[])
    if mode=="sparse":
        result=sparse_line(line,e,lexicon,max_changed=2,diagnostic=diagnostic)
        if result is None:
            return reject("sparse_mapping")
    elif mode=="aligned":
        spans=e["spans"]
        if not spans:
            return reject("aligned_missing_spans")
        if diagnostic is not None and len(spans)==sum(map(len,e["units"])):
            # Independent raw-span flags inspect every unit, even when the
            # actual mapper stops after the first short/invalid interval.
            flags=set();pos=0;previous=None
            for token in e["units"]:
                n=len(token)
                raw_a=2*(e["clip"]+spans[pos][0]);raw_b=2*(e["clip"]+spans[pos+n-1][1])
                if raw_a<line["start"] or raw_b>line["end"]:flags.add("clipped_span")
                if previous is not None and raw_a<previous:flags.add("overlap")
                if raw_b-raw_a<8:flags.add("short_ctc_unit")
                previous=raw_b;pos+=n
            diagnostic["secondary_flags"]=sorted(flags)
        words=[]; pos=0; cursor=line["start"]
        for token in e["units"]:
            n=len(token)
            raw_a=2*(e["clip"]+spans[pos][0])
            raw_b=2*(e["clip"]+spans[pos+n-1][1])
            a=max(cursor,line["start"],raw_a)
            b=min(line["end"],raw_b)
            if diagnostic is not None:
                flags=set(diagnostic["secondary_flags"])
                if raw_a<line["start"] or raw_b>line["end"]:flags.add("clipped_span")
                if raw_a<cursor and cursor>line["start"]:flags.add("overlap")
                if raw_b-raw_a<8:flags.add("short_ctc_unit")
                if b-a<8:flags.add("short_output_unit")
                diagnostic["secondary_flags"]=sorted(flags)
            if b-a<8:
                detail=("short_ctc_unit" if raw_b-raw_a<8 else
                        "overlap_duration" if raw_a<cursor and cursor>line["start"] else
                        "clipped_duration" if raw_a<line["start"] or raw_b>line["end"] else
                        "unknown_short_duration")
                return reject("aligned_short_unit",detail)
            words.append(dict(text=token,start=a,end=b,prob=float(e["prob"]),
                              segment=segment,plain=False))
            pos+=n;cursor=b
        if pos!=len(spans) or not words:
            return reject("aligned_span_count")
        result=dict(line,start=words[0]["start"],end=words[-1]["end"],words=words,
                    label=f'{timestamp(words[0]["start"])} - {timestamp(words[-1]["end"])}',
                    text="".join(w["text"] for w in words))
    else:
        raise ValueError("Unknown correction mode")
    result=deepcopy(result)
    result.pop("confidence",None)
    mark(result,reasons(line)|unit_reasons(result["words"])|{HARD_CHANGE})
    result["v4_original_line"]=dict(start=line["start"],end=line["end"],
                                    text=line["text"],words=deepcopy(line["words"]))
    result["v4_recognition"]={k:v for k,v in e.items() if k not in ("spans","units")}
    return result


def local_candidates(center,lo,hi,radius):
    return sorted({center}|{t for t in range(max(lo,center-radius*2),min(hi,center+radius*2)+1)
                           if t%2==0}) if lo<=center<=hi else []


def refine_timing(line, z, radius):
    """Local onset/offset/duration objective; preserve order and line extent."""
    if line.get("recovered") or radius<=0:
        return False
    ws=line["words"]
    start,end=line["start"],line["end"]
    changed=False
    def edge(t,k):
        return float(z[min(len(z)-1,max(0,t//2)),k])
    def duration_cost(a,b):
        expect=max(2.,2*edge(a,2))
        return min(2.,abs(math.log(max(1,b-a)/expect)))
    for i,w in enumerate(ws):
        a,b=w["start"],w["end"]
        mind=min(8,b-a)
        prev=ws[i-1] if i else None
        shared=prev is not None and prev["end"]==a
        lo=(prev["start"]+min(8,prev["end"]-prev["start"]) if shared else
            prev["end"] if prev is not None else start)
        hi=b-mind
        def onset_value(t):
            v=edge(t,0)-.16*duration_cost(t,b)-.02*abs(t-a)
            if shared:
                v+=.75*edge(t,1)-.10*duration_cost(prev["start"],t)
            return v
        values=local_candidates(a,lo,hi,radius)
        if values:
            t=max(values,key=lambda t:(onset_value(t),-abs(t-a)))
            if t!=a and edge(t,0)>=.30 and onset_value(t)>onset_value(a)+.045:
                if shared:
                    prev["end"]=t
                w["start"]=a=t
                changed=True
        # Re-estimate probability at the actual boundary, not a hidden peak.
        w["prob"]=round(edge(a,0),4)
        # Next unit handles contiguous shared edge jointly.
        nxt=ws[i+1] if i+1<len(ws) else None
        if nxt is not None and nxt["start"]==b:
            continue
        lo=a+mind
        hi=nxt["start"] if nxt is not None else end
        def offset_value(t):
            return edge(t,1)-.20*duration_cost(a,t)-.02*abs(t-b)
        values=local_candidates(b,lo,hi,radius)
        if values:
            t=max(values,key=lambda t:(offset_value(t),-abs(t-b)))
            if t!=b and edge(t,1)>=.30 and offset_value(t)>offset_value(b)+.045:
                w["end"]=t;changed=True
    line.update(start=ws[0]["start"],end=ws[-1]["end"])
    line["label"]=f'{timestamp(line["start"])} - {timestamp(line["end"])}'
    return changed


def features(line, raw, foreground):
    a=max(0,line["start"]//2); b=min(len(raw["char"]),(line["end"]+1)//2)
    text="".join(latin(w["text"]) for w in line["words"])
    r,f=raw["char"][a:b],foreground["char"][a:b]
    if b<=a or not text:
        raise ValueError("Invalid line feature window")
    preds=[text_of(greedy_ids(v)) for v in (r,f)]
    errors=[min(2.,cer_distance(text,v)/len(text)) for v in preds]
    z=raw["edges"]
    ws=line["words"]
    starts=np.array([min(len(z)-1,w["start"]//2) for w in ws])
    ends=np.array([min(len(z)-1,w["end"]//2) for w in ws])
    lengths=np.array([w["end"]-w["start"] for w in ws])
    res=np.abs(np.log(np.maximum(1,lengths)/(2*z[starts,2])))
    on=z[starts,0];off=z[ends,1]
    # The probability/risk head is trained independently on validation outcomes.
    return [*errors,min(2.,cer_distance(*preds)/max(1,len(preds[0]),len(preds[1]))),
            float(on.mean()),float(on.min()),float((on<.25).mean()),float(off.mean()),
            float(res.mean()),float(res.max()),float(raw["vad"][a:b].mean()),
            float(foreground["vad"][a:b].mean()),math.log1p(len(ws)),
            *[int(k in reasons(line)) for k in sorted(SOFT)]]


def pre_calibration(line):
    """Use independent warnings, not a prior calibrator fitted on all val songs."""
    out=dict(line)
    if "timing_warnings" in line:
        codes=set(line["timing_warnings"]) | (reasons(line)-SOFT)
        mark(out,codes)
    return out


def mandatory(line):
    return bool(reasons(line)-SOFT or line.get("recovered")
                or any(w["end"]-w["start"]<8 or w["end"]-w["start"]>180
                       for w in line["words"]))


def verify_result(result, baseline):
    if len(result["lines"])!=len(baseline["lines"]):
        raise ValueError("V4 cannot hide review by changing line count")
    previous=0
    for i,(l,old) in enumerate(zip(result["lines"],baseline["lines"],strict=True)):
        if not (old["start"]<=l["start"]<l["end"]<=old["end"]<=result["duration"]):
            raise ValueError("Unbounded line refinement")
        # Some historical files have overlapping line intervals. Do not
        # introduce a new/worse overlap beyond the original baseline.
        if i and l["start"]<previous:
            if old["start"]>=baseline["lines"][i-1]["end"]:
                raise ValueError("New overlap")
        cursor=l["start"]
        if not l["words"]:
            raise ValueError("Empty line")
        for w in l["words"]:
            if not cursor<=w["start"]<w["end"]<=l["end"] or w["segment"]!=i:
                raise ValueError("Invalid word interval")
            cursor=w["end"]
        if not reasons(old)-SOFT <= reasons(l):
            raise ValueError("Dropped protected reason")
        if old.get("recovered") and (l["words"]!=old["words"] or l["text"]!=old["text"]):
            raise ValueError("Changed recovered line")
        previous=l["end"]


def design(baseline, raw, foreground, items, cfg, lexicon, *, trace=None):
    if len(items)!=len(baseline["lines"]):
        raise ValueError("Proposal count mismatch")
    traced=trace._design_rows(items) if trace is not None else None
    result=deepcopy(baseline)
    lines=[];matrix=[];corrected=moved=0
    for i,(line,pp) in enumerate(zip(result["lines"],items,strict=True)):
        original=deepcopy(line)
        line=pre_calibration(line)
        mode=cfg["mode"]
        row=traced[i] if traced is not None else None
        if mode!="none" and not line.get("recovered") and (line["review"] or not cfg["flag_only"]):
            for j,e in enumerate(pp):
                c=row["candidates"][j] if row is not None else None
                reason=("delta_threshold" if e["delta"]<cfg["delta"] else
                        "min_delta_threshold" if e["min_delta"]<cfg["min_delta"] else
                        "prob_threshold" if e["prob"]<cfg["prob"] else
                        "edit_threshold" if e["edit"]>cfg["edit"] else None)
                if reason is not None:
                    _trace_outcome(c,"rejected",reason)
                    continue
                failure={} if c is not None else None
                got=new_line(line,e,mode,lexicon,i,failure=failure) if c is not None else new_line(line,e,mode,lexicon,i)
                if got is not None:
                    line=got;corrected+=1
                    if row is not None:
                        _trace_outcome(c,"applied")
                        row["applied_candidate_id"]=c["candidate_id"]
                        for later in row["candidates"][j+1:]:
                            _trace_outcome(later,"not_evaluated","earlier_candidate_applied")
                    break
                if c is not None:
                    _trace_outcome(c,"rejected",failure["reason"])
            if row is not None and row["applied_candidate_id"] is None:
                row["fallback_reason"]="all_candidates_rejected" if pp else "no_generated_survivors"
        elif row is not None:
            gate=("mode_none" if mode=="none" else "recovered" if line.get("recovered") else "flag_only")
            row["fallback_reason"]=gate
            for c in row["candidates"]:
                _trace_outcome(c,"not_evaluated",gate)
        if cfg["radius"] and not line.get("recovered"):
            if refine_timing(line,raw["edges"],cfg["radius"]):
                moved+=1
            mark(line,(reasons(line)-{LOW_ONSET,UNIT_DURATION})|unit_reasons(line["words"]))
        line["v4_previous_review"]=original["review"]
        line["v4_previous_reasons"]=sorted(reasons(original))
        matrix.append(features(line,raw,foreground))
        lines.append(line)
        if row is not None:
            row["final_text"]=line["text"]
            row["final_start"]=line["start"]
            row["final_end"]=line["end"]
            row["final_review"]=bool(line["review"])
            row["final_review_reasons"]=sorted(reasons(line))
    result.update(lines=lines,ass=render(lines,"kf"),
                  v4={"status":"candidate","corrected_lines":corrected,"moved_lines":moved})
    verify_result(result,baseline)
    if traced is not None:
        trace._runs.append(dict(run_index=len(trace._runs), config=deepcopy(cfg), phrases=traced))
    return result,np.asarray(matrix,dtype=float)

def calibrate(result, probabilities, threshold, baseline):
    lines=[]
    for line,p in zip(result["lines"],probabilities,strict=True):
        if not 0<=p<=1:
            raise ValueError("Invalid calibrated risk")
        l=dict(line,v4_unit_error_risk=float(p),v4_timing_warnings=sorted(reasons(line)))
        if mandatory(line) or p>=threshold:
            mark(l,reasons(line) or {"V4_UNIT_ERROR_RISK"})
        else:
            mark(l,set())
        lines.append(l)
    got=dict(result,lines=lines,ass=render(lines,"kf"),
             v4={**result["v4"],"risk_threshold":threshold})
    verify_result(got,baseline)
    return got
