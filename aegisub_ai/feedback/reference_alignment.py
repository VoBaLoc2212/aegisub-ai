"""CL07 local synthetic review of independently paired ASS references.

No database, active editor, user media, network, permission or admission.
Reuse the shipped F1b engine via a fixed, private stdin/stdout adapter.
"""
from copy import deepcopy
from pathlib import Path
import json
import subprocess

from .contract import canonical_bytes, canonical_digest
from .reference_pairing import check_receipt, verify_pair

RUNNER = Path(__file__).resolve().parents[2] / "examples/feedback/cl07_diff.cjs"
MAX_ROWS = 512
MAX_BYTES = 1024 * 1024
MODES = {"manual_save", "imported_replacement"}


def _keys(obj, keys):
    return type(obj) is dict and set(obj) == set(keys)


def _sha(value):
    return type(value) is str and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _index(value, size):
    return type(value) is int and 0 <= value < size


def _bounded(payload, duration):
    if not _keys(payload, ("format", "lines")) or payload["format"] != "studio-subtitle-v1":
        return False
    rows = payload["lines"]
    if type(rows) is not list or len(rows) > MAX_ROWS:
        return False
    def bounds(row):
        return (type(row["start_cs"]) is int and type(row["end_cs"]) is int
                and 0 <= row["start_cs"] < row["end_cs"] <= duration)
    for row in rows:
        if not _keys(row, ("start_cs", "end_cs", "text", "units")) or not bounds(row):
            return False
        if type(row["text"]) is not str or type(row["units"]) is not list or len(row["units"]) > 512:
            return False
        for unit in row["units"]:
            if not _keys(unit, ("start_cs", "end_cs", "text", "rest")) or not bounds(unit):
                return False
    return True


def _run(snapshot, selections=()):
    # Fixed checkout script, never an arbitrary command or file supplied by caller.
    raw=canonical_bytes({"snapshot": snapshot, "selections": list(selections)})
    if len(raw)>MAX_BYTES:
        raise ValueError("bounded_alignment")
    try:
        p=subprocess.run(["node", str(RUNNER)], input=raw, capture_output=True,
                         cwd=RUNNER.parent, timeout=20, check=True)
        return json.loads(p.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise ValueError("alignment_unavailable") from exc


def _status(rows):
    return [{"status":"OK","reason_codes":[]} for _ in rows]


def _span(rows):
    return (min(r["start_cs"] for r in rows), max(r["end_cs"] for r in rows))


def _overlap(a,b):
    x,y=_span(a),_span(b)
    return max(0,min(x[1],y[1])-max(x[0],y[0]))

def _actual_overlap(a,b):
    return any(_overlap([x],[y]) for x in a for y in b)


def _monotonic(rows):
    return all(a["start_cs"] <= b["start_cs"] for a,b in zip(rows,rows[1:]))


def _unit_alignment(before,after,blocked):
    """Monotone exact-label unit relations with boundary support.

    Empty rests are separate from text; grouping never swallows them.
    If competing candidates or overlapping changed labels remain, explicitly
    abstain on the remainder instead of manufacturing individual deltas.
    """
    a=[(i,j,u) for i,r in enumerate(before) for j,u in enumerate(r["units"])]
    b=[(i,j,u) for i,r in enumerate(after) for j,u in enumerate(r["units"])]
    out=[];i=j=0
    def labels(items):
        return "".join(x[2]["text"] for x in items)
    def emit(p,q,reason=None):
        nonlocal i,j
        left,right=a[i:i+p],b[j:j+q]
        x,y=[t[2] for t in left],[t[2] for t in right]
        kind="ambiguous" if reason else "one_to_one" if p==q==1 else "split" if p==1 else "merge"
        delta=None
        if x and y and not reason:
            sx,ex=_span(x);sy,ey=_span(y)
            delta={"start_cs":sy-sx,"end_cs":ey-ex,"duration_cs":(ey-sy)-(ex-sx)}
        out.append({"source_units":[[t[0],t[1]] for t in left],
                    "reference_units":[[t[0],t[1]] for t in right],
                    "kind":kind,"reason":reason,"delta":delta})
        i+=p;j+=q
    while i<len(a) or j<len(b):
        if blocked or len(a)+len(b)>4096:
            emit(len(a)-i,len(b)-j,"parent_relation_unresolved");break
        if i==len(a):
            emit(0,1,"inserted_unit");continue
        if j==len(b):
            emit(1,0,"omitted_unit");continue
        x,y=a[i][2],b[j][2]
        if x["end_cs"]<=y["start_cs"]:
            emit(1,0,"omitted_unit");continue
        if y["end_cs"]<=x["start_cs"]:
            emit(0,1,"inserted_unit");continue
        possibilities=[]
        for p,q in [(1,1)]+[(1,k) for k in range(2,7)]+[(k,1) for k in range(2,7)]:
            if i+p>len(a) or j+q>len(b):continue
            left,right=a[i:i+p],b[j:j+q]
            lu,ru=[t[2] for t in left],[t[2] for t in right]
            if labels(left)!=labels(right):continue
            if any(u["rest"] for u in lu+ru) and not (p==q==1 and x["rest"] and y["rest"]):
                continue
            if not all(_actual_overlap([u],ru) for u in lu) or not all(_actual_overlap(lu,[u]) for u in ru):continue
            possibilities.append((p,q))
        # Overlapping repeated single labels have no durable unit identity.
        repeated=(x["text"]==y["text"] and
                  (any(u["text"]==x["text"] and _overlap([u],[y]) for _,_,u in a[i+1:]) or
                   any(u["text"]==y["text"] and _overlap([u],[x]) for _,_,u in b[j+1:])))
        if len(possibilities)!=1 or repeated:
            emit(len(a)-i,len(b)-j,"unit_alignment_uncertain");break
        emit(*possibilities[0])
    return {"source_units":len(a),"reference_units":len(b),"relations":out,
            "source_reconciled":sum(len(r["source_units"]) for r in out),
            "reference_reconciled":sum(len(r["reference_units"]) for r in out)}


def _seal(result):
    result["review_receipt"]=canonical_digest(result)
    return result


def _empty(reason, pair_status="unpaired", source=None, reference=None):
    # Only structural row counts are allowed when pairing is not verified.
    def count(value):
        return len(value["lines"]) if type(value) is dict and type(value.get("lines")) is list else None
    n,m=count(source),count(reference)
    counts={"source_rows":n,"reference_rows":m,"source_unresolved":n,"reference_unresolved":m,
            "source_reconciled":n,"reference_reconciled":m,"relations":0,"approval_available":0,"abstained":0}
    return {"schema":"cl07-review-v1","status":"blocked","reason":reason,
            "pair_status":pair_status,"relations":[],"counts":counts,
            "training_allowed":False,"consent_granted":False}


def _history(history, pair, n):
    # Independently supplied, synthetic-only ledger. Fail closed for unknown
    # source revision in the same family rather than guess normalized ranges.
    if not _keys(history, ("schema","mode","entries")) or history["schema"]!="cl07-history-v1" or history["mode"]!="synthetic":
        raise ValueError("history_unavailable")
    entries=history["entries"]
    if type(entries) is not list or len(entries)>1000:
        raise ValueError("history_unavailable")
    used=set()
    keys=("workflow","recording_family","source_revision","audio_track","source_indices","event_receipt")
    seen=set()
    for e in entries:
        if (not _keys(e, keys) or type(e["workflow"]) is not str or e["workflow"] not in MODES or
                not all(_sha(e[k]) for k in ("recording_family","source_revision","event_receipt")) or
                type(e["audio_track"]) is not int or not 0<=e["audio_track"]<=255 or
                type(e["source_indices"]) is not list or not e["source_indices"] or
                not all(type(i) is int and 0<=i<MAX_ROWS for i in e["source_indices"]) or
                len(set(e["source_indices"]))!=len(e["source_indices"]) or e["event_receipt"] in seen):
            raise ValueError("history_unavailable")
        seen.add(e["event_receipt"])
        if e["recording_family"]!=pair["recording_family"] or e["audio_track"]!=pair["audio_track"]:
            continue
        if e["source_revision"]!=pair["source_revision"] or not all(_index(i,n) for i in e["source_indices"]):
            raise ValueError("cross_revision_mapping_unverified")
        used.update(e["source_indices"])
    return used


def review_reference(source, reference, request, authority, pair_receipt, history):
    """Fresh pairing and exact canonical payload binding before F1b.

    Nonverified sources never yield a positive relation. Every verified input
    row is represented, even when no relation can be approved.
    """
    decision=verify_pair(request,authority)
    if not check_receipt(pair_receipt,request,authority):
        return _empty(decision["reason"] if decision["status"]!="verified" else "pair_receipt_stale",decision["status"],source,reference)
    try:
        duration=pair_receipt["source_clock"]["duration_cs"]
        if not _bounded(source,duration) or not _bounded(reference,duration):
            return _empty("invalid_payload","verified",source,reference)
        if canonical_digest(source)!=pair_receipt["source_revision"] or canonical_digest(reference)!=pair_receipt["edited_revision"]:
            return _empty("payload_revision_mismatch","verified",source,reference)
        a,b=source["lines"],reference["lines"]
        used=_history(history,pair_receipt,len(a))
        snap={"source":source,"edited":reference,"source_status":_status(a),"edited_status":_status(b),
              "provenance":{"pairing":"paired"}}
        result=_run(snap)["result"]
        out=[]
        source_seen=[];ref_seen=[]
        monotonic=_monotonic(a) and _monotonic(b)
        for rel in result["relations"]:
            si,ri=rel["source_indices"],rel["edited_indices"]
            source_seen.extend(si);ref_seen.extend(ri)
            reason=None
            before,after=rel["before"],rel["after"]
            if not si or not ri:
                reason="omission" if si else "insertion"
            elif not monotonic:
                reason="reordered_rows"
            elif rel["ambiguous"]:
                reason=rel["ambiguity_reason"] or "many_to_many"
            elif not all(_actual_overlap([x],after) for x in before) or not all(_actual_overlap(before,[y]) for y in after):
                reason="zero_time_overlap"
            elif set(si)&used:
                reason="duplicate_source_span"
            elif not rel["content_changed"]:
                reason="no_correction"
            # A one-sided empty rest is explicitly visible in F1b change
            # reasons. No fabricated unit deltas when labels don't correspond.
            relation=deepcopy(rel)
            relation.update(reference_indices=ri,relation_kind=("omission" if not ri else "insertion" if not si else "many_to_many" if len(si)>1 and len(ri)>1 else "split" if len(ri)>1 else "merge" if len(si)>1 else "one_to_one"),
                            review_reason=reason,approval_available=reason is None,
                            pairing_receipt=pair_receipt["receipt"],
                            unit_alignment=_unit_alignment(before,after,reason not in (None,"no_correction")))
            # A timing-scoped fragment must never imply unit alignment merely
            # because line envelopes overlap. Keep uncertain labels visible.
            exact_text="".join(r["text"] for r in before)=="".join(r["text"] for r in after)
            unit_certain=all(u["reason"] is None for u in relation["unit_alignment"]["relations"])
            relation["projection_scope_availability"]={k:bool(reason is None and v and
                (k!="timing" or exact_text and unit_certain)) for k,v in rel["scope_availability"].items()}
            out.append(relation)
        if source_seen!=list(range(len(a))) or ref_seen!=list(range(len(b))):
            return _empty("denominator_mismatch","verified",source,reference)
        return _seal({"schema":"cl07-review-v1","status":"reviewable","reason":None,"pair_status":"verified",
                      "provenance":{"pairing_receipt":pair_receipt["receipt"],"job_id":pair_receipt["job_id"],
                                    "source_revision":pair_receipt["source_revision"],"edited_revision":pair_receipt["edited_revision"],
                                    "reference_ass_receipt":pair_receipt["ass_receipt"],"reference_track_receipt":pair_receipt["ass_track_receipt"],
                                    "recording_family":pair_receipt["recording_family"],"audio_track":pair_receipt["audio_track"],
                                    "history_receipt":canonical_digest(history)},
                      "relations":out,
                      "counts":{"source_rows":len(a),"reference_rows":len(b),"source_reconciled":len(source_seen),
                                "reference_reconciled":len(ref_seen),"relations":len(out),
                                "approval_available":sum(r["approval_available"] for r in out),
                                "abstained":sum(not r["approval_available"] for r in out)},
                      "training_allowed":False,"consent_granted":False})
    except (ValueError, KeyError, TypeError) as exc:
        return _empty(str(exc) if str(exc) in ("history_unavailable","cross_revision_mapping_unverified","alignment_unavailable","bounded_alignment") else "invalid_review_input","verified",source,reference)


def project_group(source,reference,request,authority,pair_receipt,history,approval):
    """Review-only F0 fragments, no event/admission. Never implicit approval.

    Group selection is explicit per relation; exceptions are visible and
    receive no projection. Fresh identity + ledger is checked before projection.
    """
    review=review_reference(source,reference,request,authority,pair_receipt,history)
    blocked=lambda reason: {"status":"blocked","reason":reason,"fragments":[],"training_allowed":False,"consent_granted":False}
    if review["status"]!="reviewable":
        return blocked(review["reason"])
    if (not _keys(approval, ("schema","review_receipt","confirmed","selections","exceptions")) or
        approval["schema"]!="cl07-approval-v1" or approval["confirmed"] is not True or
        approval["review_receipt"]!=review["review_receipt"] or type(approval["selections"]) is not list or
        type(approval["exceptions"]) is not list):
        return blocked("approval_missing_or_stale")
    by_id={r["id"]:r for r in review["relations"]}
    choices=approval["selections"]
    exceptions=approval["exceptions"]
    ids=[]
    if not choices or len(choices)>64:
        return blocked("invalid_selection")
    for s in choices:
        if not _keys(s, ("id","scopes","decision")) or type(s["id"]) is not str or s["id"] not in by_id:
            return blocked("invalid_selection")
        ids.append(s["id"])
        r=by_id[s["id"]]
        if not r["approval_available"] or type(s["decision"]) is not str or s["decision"] not in r["decisions"] or s["decision"] not in ("corrected_text","corrected_timing"):
            return blocked("relation_not_approved")
        if (type(s["scopes"]) is not list or not s["scopes"] or
            any(type(k) is not str or not r["projection_scope_availability"].get(k) for k in s["scopes"])):
            return blocked("scope_unavailable")
    if (len(ids)!=len(set(ids)) or any(type(x) is not str or x not in by_id for x in exceptions)
            or len(exceptions)!=len(set(exceptions)) or set(ids)&set(exceptions)):
        return blocked("invalid_exceptions")
    snap={"source":source,"edited":reference,"source_status":_status(source["lines"]),
          "edited_status":_status(reference["lines"]),"provenance":{"pairing":"paired"}}
    try:
        projections=_run(snap,choices)["projections"]
    except ValueError:
        return blocked("invalid_scope_or_decision")
    return {"status":"review_only","reason":None,"review_receipt":review["review_receipt"],
            "pairing_receipt":pair_receipt["receipt"],"fragments":projections,
            "exceptions":exceptions[:],"training_allowed":False,"consent_granted":False}
