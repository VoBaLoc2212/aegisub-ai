"""WL15 synthetic-only canonical-cut protocol; no fitted predictor or media IO."""
from copy import deepcopy
from unicodedata import normalize
from .ka07_segmentation import source_map, _spans, _locks, cuts
from .ka09_protocol import digest

def rules():
    return {"schema":"wl15-cut-v1","offset":"NFC code point, exact row-local source mapping; no reading inverse",
            "cuts":"unique internal offsets; compare fixed pre-registered reference cuts, not candidate token ids",
            "legal":"KA07 conservative letters, no combining/romaji digraph interior; never move pipes, anchors, rests or gaps",
            "preview":"synthetic user-specified cuts only; no automatic timing interpolation, no mutation or fitting",
            "timing":"only uniquely identical canonical spans/text/rest on same fixed row; changed or ambiguous spans unmatched",
            "coverage":"all registered rows including abstentions, unknown gold separate; no silent exclusion",
            "owner_acceptance":"unavailable; preview is not accepted preference or acoustic gold"}

def _require(ok, reason):
    if not ok:
        raise ValueError(reason)

def _canonical(row):
    _require(row["text"] == normalize("NFC", row["text"]), "non_nfc_source")
    spans=_spans(row)
    _require(all(u["text"] == normalize("NFC", u["text"]) for _,_,u in spans), "non_nfc_unit")
    return spans

def _cut_set(values,n):
    _require(isinstance(values,(list,tuple)) and all(type(x) is int and 0<x<n for x in values)
             and sorted(set(values))==list(values), "invalid_cut_set")
    return set(values)

def preview(row, surface, target, *, body_span=None, kind="source-span", uncertain=False, confirmed=()):
    """Return an isolated cut-only preview, never a retimed karaoke row."""
    spans=_canonical(row)
    m=source_map(surface,row["text"],body_span=body_span,kind=kind,uncertain=uncertain)
    before=set(cuts(row)); n=len(row["text"])
    locked=_locks(row,_cut_set(confirmed,n),spans)|set(m["locked_pipes"])
    target=_cut_set(target,n)
    reason=m["reason"]
    if not reason and not locked<=before: reason="source_lock_not_present"
    if not reason and not locked<=target: reason="locked_boundary"
    if not reason and not before^target<=set(m["legal_cuts"]): reason="illegal_cut"
    if not reason and any(a<c<b for a,b,u in spans if u["rest"] or
         "locked_start_cs" in u or "locked_end_cs" in u for c in before^target): reason="locked_span"
    if not reason and before==target: reason="no_change"
    # Snapshot binds proposal to immutable source row, including anchors/rests.
    return {"schema":"wl15-cut-preview-v1","status":"abstain" if reason else "preview",
            "reason":reason,"source_receipt":digest(row),"source":deepcopy(row),
            "before":sorted(before),"after":sorted(before if reason else target),
            "locked":sorted(locked),"canonical_segments":deepcopy(m["segments"]),
            "actual_timing_changed":False,"training_allowed":False}

def reject(current,proposal):
    _require(digest(current)==proposal["source_receipt"],"stale_preview")
    return deepcopy(current)

def span_support(reference,prediction):
    """Count support only, never fabricate timings across different spans."""
    _require(reference["id"]==prediction["id"],"row_identity_mismatch")
    _require(reference["text"]==prediction["text"],"text_mismatch")
    def index(row):
        out={}
        for a,b,u in _canonical(row):
            out.setdefault((a,b,u["text"],u["rest"]),[]).append(u)
        return out
    a,b=index(reference),index(prediction)
    comparable=sum(len(a[k])==len(b[k])==1 for k in a.keys()&b.keys())
    return {"reference":sum(map(len,a.values())),"predicted":sum(map(len,b.values())),
            "comparable":comparable,"unmatched_reference":sum(map(len,a.values()))-comparable,
            "extra_predictions":sum(map(len,b.values()))-comparable}

def register(registered):
    ids=[case["id"] for case in registered]
    _require(len(ids)==len(set(ids)),"roster_mismatch")
    for case in registered:
        _canonical(case["row"])
        if case["gold"] is not None: _cut_set(case["gold"],len(case["row"]["text"]))
    return digest({"rules":rules(),"roster":sorted(registered,key=lambda c:c["id"])})

def score_registered(registered,outcomes,receipt):
    """Gold and expected identities fixed before preview. Missing/abstain keep baseline."""
    _require(receipt==register(registered),"registration_changed")
    ids=[row["id"] for row in registered]
    _require(len(ids)==len(set(ids)) and set(outcomes)<=set(ids),"roster_mismatch")
    counts={"rows":len(ids),"known_gold_rows":0,"unknown_gold_rows":0,"preview_rows":0,
            "abstain_rows":0,"missing_rows":0,"before":{"tp":0,"fp":0,"fn":0},
            "after":{"tp":0,"fp":0,"fn":0}}
    for case in registered:
        row=case["row"]; _canonical(row)
        before=set(cuts(row)); after=before; p=outcomes.get(case["id"])
        if p is None: counts["missing_rows"]+=1
        else:
            _require(p["source_receipt"]==digest(row) and p["before"]==sorted(before),"stale_preview")
            _require(p["status"] in ("abstain","preview"),"invalid_status")
            if p["status"]=="preview":
                after=_cut_set(p["after"],len(row["text"]))
                counts["preview_rows"]+=1
            else: counts["abstain_rows"]+=1
        if case["gold"] is None:
            counts["unknown_gold_rows"]+=1; continue
        gold=_cut_set(case["gold"],len(row["text"]))
        counts["known_gold_rows"]+=1
        for key,x in (("before",before),("after",after)):
            c=counts[key]; c["tp"]+=len(x&gold); c["fp"]+=len(x-gold); c["fn"]+=len(gold-x)
    def rate(a,b): return {"numerator":a,"denominator":b,"value":a/b if b else None}
    for name in ("before","after"):
        c=counts[name]; c["precision"]=rate(c["tp"],c["tp"]+c["fp"]); c["recall"]=rate(c["tp"],c["tp"]+c["fn"])
    counts["coverage"]=rate(counts["preview_rows"],counts["rows"])
    return counts
