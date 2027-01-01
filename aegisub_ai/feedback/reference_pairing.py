"""CL06 synthetic-only exact recording/reference pairing contract.

No imports from live Studio or admission producers. No file I/O, raw media
storage, permission inference, fitting or production pairing activation.
"""
from copy import deepcopy
from statistics import median_low
from types import MappingProxyType
import re
from .contract import canonical_digest

PROTOCOL = MappingProxyType({
    "schema": "cl06-pairing-protocol-v1",
    "evidence": "synthetic_only",
    "identity": "exact_container_and_independent_selected_stream_receipts",
    "clock": "centiseconds_exact_duration_track_decoder_zero_offset",
    "min_landmarks": 3,
    "min_landmark_span_cs": 100,
    "min_landmark_fraction_numerator": 1,
    "min_landmark_fraction_denominator": 2,
    "max_absolute_residual_cs": 2,
    "max_constant_shift_cs": 500,
    "max_recording_cs": 3599999,
})
_ID = re.compile(r"[0-9a-f]{32}\Z")
_SHA = re.compile(r"[0-9a-f]{64}\Z")
MAX_ENTRIES = 512
MAX_LANDMARKS = 256
REQUEST_FIELDS = {"schema","job_id","source_revision","edited_revision","retry_parent_job_id",
                  "audio_track","ass_receipt","ass_track_receipt","media_evidence_id",
                  "association_id","timing_evidence_id"}
SOURCE_FIELDS = {"job_id","source_revision","edited_revision","retry_parent_job_id",
                 "audio_track","recording_family","container_receipt","clock","state"}
MEDIA_FIELDS = {"job_id","source_revision","method","available","explicit_selection",
                "independent_decoder","container_receipt","observed_track","clock"}
ASSOCIATION_FIELDS = {"job_id","source_revision","edited_revision","retry_parent_job_id","audio_track",
                      "ass_receipt","ass_track_receipt","recording_family","reference_clock","kind","state"}
TIMING_FIELDS = {"association_receipt","job_id","source_revision","edited_revision",
                 "audio_track","ass_receipt","ass_track_receipt","independent","landmarks"}
CLOCK_FIELDS = {"recording_receipt","duration_cs","audio_track","time_base","offset_cs","decoder_receipt"}


def protocol_receipt():
    return canonical_digest(dict(PROTOCOL))


def _keys(x, fields):
    return type(x) is dict and set(x) == fields


def _id(x):
    return isinstance(x,str) and _ID.fullmatch(x) is not None and x[12]=="4" and x[16] in "89ab"


def _sha(x):
    return isinstance(x,str) and _SHA.fullmatch(x) is not None


def _int(x,a,b):
    return type(x) is int and a <= x <= b


def _clock(x):
    return (_keys(x,CLOCK_FIELDS) and _sha(x["recording_receipt"])
            and _int(x["duration_cs"],1,PROTOCOL["max_recording_cs"])
            and _int(x["audio_track"],0,255) and x["time_base"]=="cs"
            and _int(x["offset_cs"],-PROTOCOL["max_constant_shift_cs"],PROTOCOL["max_constant_shift_cs"])
            and _sha(x["decoder_receipt"]))


def _request(x):
    return (_keys(x,REQUEST_FIELDS) and x["schema"]=="cl06-pairing-request-v1"
            and _id(x["job_id"]) and (x["retry_parent_job_id"] is None or _id(x["retry_parent_job_id"]))
            and all(_sha(x[k]) for k in ("source_revision","edited_revision","ass_receipt","ass_track_receipt"))
            and _int(x["audio_track"],0,255)
            and all(x[k] is None or _id(x[k]) for k in ("media_evidence_id","association_id","timing_evidence_id")))


def _authority(x):
    return (_keys(x,{"schema","mode","sources","media","associations","timing"})
            and x["schema"]=="cl06-pairing-authority-v1" and x["mode"]=="synthetic"
            and all(type(x[k]) is dict and len(x[k])<=MAX_ENTRIES and all(_id(i) for i in x[k])
                    for k in ("sources","media","associations","timing")))


def _source(x):
    return (_keys(x,SOURCE_FIELDS) and _id(x["job_id"])
            and (x["retry_parent_job_id"] is None or _id(x["retry_parent_job_id"]))
            and all(_sha(x[k]) for k in ("source_revision","edited_revision","recording_family","container_receipt"))
            and _int(x["audio_track"],0,255) and _clock(x["clock"])
            and x["clock"]["audio_track"]==x["audio_track"] and x["clock"]["offset_cs"]==0
            and x["state"] in ("active","withdrawn","deleted"))


def _media(x):
    return (_keys(x,MEDIA_FIELDS) and _id(x["job_id"]) and _sha(x["source_revision"])
            and x["method"] in ("approved_job","explicit_reselection","manual_waveform","browser_audition")
            and type(x["available"]) is bool and type(x["explicit_selection"]) is bool
            and type(x["independent_decoder"]) is bool
            and (x["container_receipt"] is None or _sha(x["container_receipt"]))
            and (x["observed_track"] is None or _int(x["observed_track"],0,255))
            and (x["clock"] is None or _clock(x["clock"])))


def _association(x):
    return (_keys(x,ASSOCIATION_FIELDS) and _id(x["job_id"])
            and (x["retry_parent_job_id"] is None or _id(x["retry_parent_job_id"]))
            and all(_sha(x[k]) for k in ("source_revision","edited_revision","ass_receipt","ass_track_receipt","recording_family"))
            and _int(x["audio_track"],0,255) and _clock(x["reference_clock"])
            and x["kind"] in ("synthetic_independent_reference","filename_only","unverified")
            and x["state"] in ("active","withdrawn","deleted"))


def _binding(x,request,keys):
    return all(x[k]==request[k] for k in keys)


def _result(status,reason,*,preview=None,receipt=None):
    # A non-verified disposition cannot carry a pairing receipt.
    return {"status":status,"reason":reason,"preview":preview,"pairing_receipt":receipt,
            "editing_allowed":True,"export_allowed":True,
            "consent_granted":False,"training_allowed":False}


def _clock_difference(source,reference):
    if source["audio_track"]!=reference["audio_track"]:
        return "wrong_reference_track"
    if source["recording_receipt"]!=reference["recording_receipt"]:
        return "different_recording_or_cut"
    if source["decoder_receipt"]!=reference["decoder_receipt"] or source["time_base"]!=reference["time_base"]:
        return "decoder_or_timebase_mismatch"
    if source["duration_cs"]!=reference["duration_cs"]:
        return "duration_or_cut_mismatch"
    return None


def _landmarks(t,request,assoc,duration):
    if not _keys(t,TIMING_FIELDS) or type(t["independent"]) is not bool:
        return None,"timing_evidence_invalid"
    if not t["independent"]:
        return None,"timing_not_independent"
    keys=("job_id","source_revision","edited_revision","audio_track","ass_receipt","ass_track_receipt")
    if not _binding(t,request,keys) or t["association_receipt"]!=canonical_digest(assoc):
        return None,"timing_evidence_stale"
    points=t["landmarks"]
    if not isinstance(points,list) or len(points)>MAX_LANDMARKS:
        return None,"timing_evidence_invalid"
    if len(points)<PROTOCOL["min_landmarks"]:
        return None,"landmarks_insufficient"
    previous=(-1,-1)
    for p in points:
        if (not isinstance(p,list) or len(p)!=2 or not _int(p[0],0,duration)
                or not _int(p[1],0,min(PROTOCOL["max_recording_cs"],duration+PROTOCOL["max_constant_shift_cs"]))
                or p[0]<=previous[0] or p[1]<=previous[1]):
            return None,"timing_evidence_invalid"
        previous=tuple(p)
    span=points[-1][0]-points[0][0]
    if span<PROTOCOL["min_landmark_span_cs"] or span*PROTOCOL["min_landmark_fraction_denominator"]<duration*PROTOCOL["min_landmark_fraction_numerator"]:
        return None,"landmarks_insufficient"
    return [b-a for a,b in points],None


def verify_pair(request,authority):
    """Evaluate only the explicit synthetic fixture authority, never filenames."""
    unpaired=lambda reason:_result("unpaired",reason)
    reject=lambda reason:_result("rejected",reason)
    if not _request(request):
        return reject("invalid_request")
    if not _authority(authority):
        return unpaired("synthetic_authority_unavailable")
    source=authority["sources"].get(request["job_id"])
    if not _source(source):
        return unpaired("source_authority_missing")
    if source["state"]!="active":
        return reject("source_unavailable_or_withdrawn")
    if not _binding(source,request,("job_id","source_revision","edited_revision","retry_parent_job_id","audio_track")):
        return reject("stale_source_revision_or_track")
    media=authority["media"].get(request["media_evidence_id"])
    if not _media(media) or not media["available"]:
        return unpaired("media_evidence_missing_or_deleted")
    if not _binding(media,request,("job_id","source_revision")):
        return reject("media_evidence_stale")
    if media["container_receipt"] is None:
        return unpaired("container_identity_unavailable")
    if media["container_receipt"]!=source["container_receipt"]:
        return reject("container_identity_mismatch")
    # Matching container bytes are not evidence for the chosen audio stream.
    if media["observed_track"] is None or media["method"]=="browser_audition":
        return unpaired("browser_track_unverified")
    if media["observed_track"]!=source["audio_track"]:
        return reject("wrong_audio_track")
    if media["method"]=="manual_waveform":
        return unpaired("waveform_not_pairing_evidence")
    if not media["independent_decoder"] or media["clock"] is None:
        return unpaired("selected_stream_decode_unverified")
    if media["method"]=="explicit_reselection" and not media["explicit_selection"]:
        return unpaired("media_reselection_not_explicit")
    if media["clock"]!=source["clock"]:
        return reject(_clock_difference(source["clock"],media["clock"]) or "source_clock_mismatch")

    assoc=authority["associations"].get(request["association_id"])
    if not _association(assoc):
        return unpaired("reference_association_missing")
    if assoc["state"]!="active":
        return reject("reference_association_withdrawn")
    if assoc["kind"]!="synthetic_independent_reference":
        return unpaired("reference_association_unverified")
    keys=("job_id","source_revision","edited_revision","retry_parent_job_id","audio_track","ass_receipt","ass_track_receipt")
    if not _binding(assoc,request,keys) or assoc["recording_family"]!=source["recording_family"]:
        return reject("reference_provenance_mismatch")
    competitors=[v for v in authority["associations"].values() if _association(v)
                 and v["state"]=="active" and v["kind"]=="synthetic_independent_reference"
                 and v["ass_receipt"]==request["ass_receipt"] and v["ass_track_receipt"]==request["ass_track_receipt"]
                 and v["edited_revision"]==request["edited_revision"]]
    if len(competitors)!=1:
        return _result("ambiguous","multiple_reference_associations")
    clock,reference=source["clock"],assoc["reference_clock"]
    conflict=_clock_difference(clock,reference)
    if conflict:
        return reject(conflict)

    evidence=authority["timing"].get(request["timing_evidence_id"])
    if evidence is None:
        return unpaired("independent_timing_missing")
    deltas,error=_landmarks(evidence,request,assoc,clock["duration_cs"])
    if error:
        return unpaired(error)
    shift=median_low(deltas);tolerance=PROTOCOL["max_absolute_residual_cs"]
    if any(abs(d-shift)>tolerance for d in deltas):
        return reject("nonconstant_shift_or_drift")
    if abs(shift)>PROTOCOL["max_constant_shift_cs"]:
        return reject("shift_out_of_bound")
    if reference["offset_cs"]!=0 or any(abs(d)>tolerance for d in deltas):
        if reference["offset_cs"] not in (0,shift) or abs(shift)<=tolerance:
            return _result("ambiguous","clock_offset_conflicts")
        preview={"schema":"cl06-shift-preview-v1","request_receipt":canonical_digest(request),
                 "association_receipt":canonical_digest(assoc),"timing_receipt":canonical_digest(evidence),
                 "observed_reference_minus_source_cs":shift,"proposed_reference_shift_cs":-shift,
                 "support":len(deltas),"maximum_residual_cs":max(abs(d-shift) for d in deltas),
                 "requires_explicit_confirmation":True,"timestamps_modified":False}
        preview["preview_receipt"]=canonical_digest(preview)
        return _result("ambiguous","constant_shift_confirmation_required",preview=preview)
    # F5's identical zero-offset clock invariant is retained without coercion.
    if reference!=clock:
        return reject("reference_clock_mismatch")

    payload={"schema":"cl06-pairing-receipt-v1","evidence":"synthetic_only",
             "protocol_receipt":protocol_receipt(),"request_receipt":canonical_digest(request),
             "job_id":request["job_id"],"source_revision":request["source_revision"],
             "edited_revision":request["edited_revision"],"retry_parent_job_id":request["retry_parent_job_id"],
             "audio_track":request["audio_track"],"ass_receipt":request["ass_receipt"],
             "ass_track_receipt":request["ass_track_receipt"],"recording_family":source["recording_family"],
             "source_clock":deepcopy(clock),"reference_clock":deepcopy(reference),
             "source_evidence_receipt":canonical_digest(source),"media_evidence_receipt":canonical_digest(media),
             "association_receipt":canonical_digest(assoc),"timing_receipt":canonical_digest(evidence),
             "consent_granted":False,"training_allowed":False}
    payload["receipt"]=canonical_digest(payload)
    return _result("verified","synthetic_exact_pair",receipt=payload)


def confirm_shift(request,authority,confirmation):
    """Confirm a preview only. A newly saved/reviewed normalized revision is required."""
    current=verify_pair(request,authority)
    preview=current["preview"]
    if (preview is None or not _keys(confirmation,{"schema","confirmed","preview_receipt"})
            or confirmation["schema"]!="cl06-shift-confirmation-v1" or confirmation["confirmed"] is not True
            or confirmation["preview_receipt"]!=preview["preview_receipt"]):
        return _result("unpaired","shift_confirmation_missing_or_stale")
    return _result("unpaired","confirmed_preview_requires_new_revision",preview=deepcopy(preview))


def check_receipt(receipt,request,authority):
    """Re-evaluate live trusted synthetic state; a copied receipt is not authority."""
    fresh=verify_pair(request,authority)
    return bool(fresh["status"]=="verified" and type(receipt) is dict
                and receipt==fresh["pairing_receipt"])
