"""WL05 compositional, synthetic-only reselection / no-retention receipt.

No media filenames, real decoder, live job store or admission producer.
The caller cannot turn a pairing receipt into training consent.
"""
from collections import Counter
from copy import deepcopy
from . import acoustic_evidence as ae
from .pairing_fixtures import fixture, cases
from .reference_pairing import verify_pair
from .contract import canonical_digest

PROTOCOL = {
    "schema": "wl05-reselection-v1", "evidence": "synthetic_only",
    "positive_population": "declared_complete_supported_fixtures",
    "target_recall_numerator": 9, "target_recall_denominator": 10,
    "false_positives": 0, "p90_ms": 40,
    "raw_retained_bytes": 0, "persistent_capture_enabled": False,
}

def attempt(name, request, authority, *, terminal="success"):
    # No persistent captures are invoked, including failed transactions.
    if terminal not in ("success", "cancel_before", "cancel_after", "failure"):
        raise ValueError("unknown synthetic terminal")
    expected_source = ae.source_receipt(name)
    pair = verify_pair(request, authority)
    result = {"pairing_status": pair["status"], "pairing_reason": pair["reason"],
              "evidence_status": "blocked", "score": None,
              "temporary_bytes_after": 0, "peak_modeled_buffer_bytes": 0, "raw_retained_bytes": 0,
              "feature_retained_bytes": 0, "training_allowed": False}
    if pair["status"] != "verified":
        return result
    receipt = pair["pairing_receipt"]
    media = authority["media"][request["media_evidence_id"]]
    # Both gates are independently mandatory. Pairing does not imply
    # explicit reselection or a supported extractor clock/source.
    if (media["method"] != "explicit_reselection" or
        media["explicit_selection"] is not True or
        receipt["audio_track"] != 0 or
        receipt["source_clock"]["recording_receipt"] != expected_source or
        receipt["source_clock"]["duration_cs"] != ae.FIXTURES[name][0]):
        result["evidence_status"] = "pairing_only"
        return result
    if terminal == "cancel_before":
        result["evidence_status"] = "cancelled"
        return result
    # Disposable modeled byte buffer, exactly as CL08: no files, no
    # simulated persisted raw media or feature artifact. No returned rows.
    transient = bytearray(ae.FIXTURES[name][0] * 10)
    result["peak_modeled_buffer_bytes"] = len(transient)
    obj = None
    try:
        obj = ae.on_demand(name, explicit_reselection=True,
                           verified_source=expected_source, track=receipt["audio_track"])
        if terminal != "success":
            result["evidence_status"] = ("cancelled" if terminal == "cancel_after" else "failed")
        elif obj is not None:
            result["evidence_status"] = "scored"
            result["score"] = ae.score(name, obj)
    finally:
        if obj is not None:
            obj["rows"].clear()
        transient.clear()
        result["temporary_bytes_after"] = len(transient)
    return result

def positive_case(name):
    return fixture(track=0, decoded=ae.source_receipt(name),
                   duration=ae.FIXTURES[name][0], method="explicit_reselection")

def report():
    # Classification is fixed before any run. Unknown/ambiguous evidence
    # cannot count as observed negatives or as successful positive support.
    pair_rows = []
    for name, expected, reason, req, auth in cases():
        gold = "positive" if expected == "verified" else ("negative" if expected == "rejected" else "unknown")
        obtained = verify_pair(req, auth)
        pair_rows.append((gold, expected, reason, obtained["status"], obtained["reason"]))
    dispositions = {k:dict(Counter(row[3] for row in pair_rows if row[0]==k))
                    for k in ("positive","negative","unknown")}
    # Independently declared CL08 comparable population, all 4 recipes.
    support = []
    for name in ae.FIXTURES:
        req,auth=positive_case(name)
        support.append(attempt(name,req,auth))
    targets=sum(len(ae.FIXTURES[n][1]) for n in ae.FIXTURES)
    scores=[r["score"] for r in support if r["score"] is not None]
    hits=sum(x["matched"] for x in scores)
    extras=sum(x["false_positive"] for x in scores)
    errs=sorted(e for x in scores for e in x["errors_ms"])
    p90=errs[(9*len(errs)+9)//10-1] if errs else None
    # cancellation and failure probes excluded by preregistered population,
    # not silently removed after observing benchmark results.
    lifecycle=[]
    for terminal in ("cancel_before","cancel_after","failure"):
        req,auth=positive_case("transients")
        lifecycle.append(attempt("transients",req,auth,terminal=terminal))
    req,auth=positive_case("transients")
    bad=deepcopy(auth)
    bad["media"][req["media_evidence_id"]]["observed_track"]=1
    wrong_stream=attempt("transients",req,bad)
    # A positive pair for a different acoustic fixture still cannot score.
    foreign_req,foreign_auth=positive_case("steady")
    wrong_fixture=attempt("transients",foreign_req,foreign_auth)
    all_attempts=support+lifecycle+[wrong_stream,wrong_fixture]
    false_accept=sum(row[0]=="negative" and row[3]=="verified" for row in pair_rows)
    unknown_accept=sum(row[0]=="unknown" and row[3]=="verified" for row in pair_rows)
    return {
        "schema":"wl05-reselection-report-v1","protocol_digest":canonical_digest(PROTOCOL),
        "pairing":{"population":dict(Counter(row[0] for row in pair_rows)),
                   "dispositions":dispositions,"false_accepts":false_accept,
                   "unknown_accepts":unknown_accept,
                   "unexpected":sum((a,b)!=(c,d) for _,a,b,c,d in pair_rows)},
        "comparable":{"planned":len(support),"scored":len(scores),"targets":targets,
                      "matched":hits,"missed":targets-hits,"false_positive":extras,
                      "p90_ms":p90,"support_pass":len(scores)==len(support) and
                      targets>0 and hits*10>=targets*9 and extras==0 and p90 is not None and p90<=40},
        "lifecycle":{"states":[x["evidence_status"] for x in lifecycle],
                     "wrong_stream":wrong_stream["evidence_status"],
                     "wrong_fixture":wrong_fixture["evidence_status"],
                     "temporary_bytes_after":sum(x["temporary_bytes_after"] for x in all_attempts),
                     "peak_modeled_buffer_bytes":max(x["peak_modeled_buffer_bytes"] for x in all_attempts),
                     "raw_retained_bytes":sum(x["raw_retained_bytes"] for x in all_attempts),
                     "feature_retained_bytes":sum(x["feature_retained_bytes"] for x in all_attempts)},
        "actual_live_pairing":{"attempts":0,"positive":None,"negative":None,"unknown":None,
                               "reason":"no_authorized_independent_live_pairing_population"},
        "actual_acoustic_capture_enabled":False,"training_allowed":False,
    }
