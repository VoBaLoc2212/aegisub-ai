"""Invented CL06 fixture registry; no user-data paths, titles or lyrics."""
import json
from copy import deepcopy
from collections import Counter
from .contract import canonical_digest
from .reference_pairing import verify_pair, protocol_receipt


def uid(n):
    return f"000000000000400080000000{n:08x}"


def sha(n):
    return f"{n:064x}"


def fixture(*, track=1, container=None, decoded=None, duration=400, method="approved_job"):
    job,media_id,assoc_id,timing_id=map(uid,(1,2,3,4))
    clock={"recording_receipt":decoded or sha(11),"duration_cs":duration,
           "audio_track":track,"time_base":"cs","offset_cs":0,"decoder_receipt":sha(12)}
    request={"schema":"cl06-pairing-request-v1","job_id":job,"source_revision":sha(21),
             "edited_revision":sha(22),"retry_parent_job_id":None,"audio_track":track,
             "ass_receipt":sha(31),"ass_track_receipt":sha(32),"media_evidence_id":media_id,
             "association_id":assoc_id,"timing_evidence_id":timing_id}
    source={k:request[k] for k in ("job_id","source_revision","edited_revision","retry_parent_job_id","audio_track")}
    source.update(recording_family=sha(41),container_receipt=container or sha(42),clock=deepcopy(clock),state="active")
    media={"job_id":job,"source_revision":request["source_revision"],"method":method,
           "available":True,"explicit_selection":method=="explicit_reselection","independent_decoder":True,
           "container_receipt":source["container_receipt"],"observed_track":track,"clock":deepcopy(clock)}
    assoc={k:request[k] for k in ("job_id","source_revision","edited_revision","retry_parent_job_id","audio_track","ass_receipt","ass_track_receipt")}
    assoc.update(recording_family=source["recording_family"],reference_clock=deepcopy(clock),
                 kind="synthetic_independent_reference",state="active")
    evidence={k:request[k] for k in ("job_id","source_revision","edited_revision","audio_track","ass_receipt","ass_track_receipt")}
    points=[duration//8,duration*2//5,duration*3//4]
    evidence.update(association_receipt=canonical_digest(assoc),independent=True,landmarks=[[n,n] for n in points])
    authority={"schema":"cl06-pairing-authority-v1","mode":"synthetic","sources":{job:source},
               "media":{media_id:media},"associations":{assoc_id:assoc},"timing":{timing_id:evidence}}
    return request,authority


def refresh_timing(request,authority):
    authority["timing"][request["timing_evidence_id"]]["association_receipt"]=canonical_digest(
        authority["associations"][request["association_id"]])


def cases():
    result=[]
    def add(name,expected,reason,modify=lambda r,a:None,**kwargs):
        r,a=fixture(**kwargs);modify(r,a);result.append((name,expected,reason,r,a))
    def source(r,a):return a["sources"][r["job_id"]]
    def media(r,a):return a["media"][r["media_evidence_id"]]
    def assoc(r,a):return a["associations"][r["association_id"]]
    def timing(r,a):return a["timing"][r["timing_evidence_id"]]
    add("matching_trusted_job","verified","synthetic_exact_pair")
    # No file-name field in request or trusted authority. Same content under a
    # reselected name is exactly the same identity test, not a filename test.
    add("renamed_same_bytes_explicit_reselection","verified","synthetic_exact_pair",method="explicit_reselection")
    add("same_title_different_bytes","rejected","container_identity_mismatch",lambda r,a:media(r,a).update(container_receipt=sha(999)),method="explicit_reselection")
    add("different_selected_stream_bytes","rejected","different_recording_or_cut",lambda r,a:media(r,a)["clock"].update(recording_receipt=sha(999)))
    add("manual_waveform_wrong_track","rejected","wrong_audio_track",lambda r,a:media(r,a).update(method="manual_waveform",observed_track=0,independent_decoder=False,clock=None))
    add("browser_default_unknown","unpaired","browser_track_unverified",lambda r,a:media(r,a).update(method="browser_audition",observed_track=None,independent_decoder=False,clock=None))
    add("waveform_same_ordinal_not_proof","unpaired","waveform_not_pairing_evidence",lambda r,a:media(r,a).update(method="manual_waveform",observed_track=0,independent_decoder=False,clock=None),track=0)
    add("deleted_media","unpaired","media_evidence_missing_or_deleted",lambda r,a:media(r,a).update(available=False))
    add("missing_decode","unpaired","selected_stream_decode_unverified",lambda r,a:media(r,a).update(independent_decoder=False))
    add("implicit_reselection","unpaired","media_reselection_not_explicit",lambda r,a:media(r,a).update(explicit_selection=False),method="explicit_reselection")
    add("filename_association","unpaired","reference_association_unverified",lambda r,a:assoc(r,a).update(kind="filename_only"))
    add("missing_association","unpaired","reference_association_missing",lambda r,a:r.update(association_id=None))
    add("alternate_cut","rejected","different_recording_or_cut",lambda r,a:assoc(r,a)["reference_clock"].update(recording_receipt=sha(700)))
    add("shortened_cut_same_digest_claim","rejected","duration_or_cut_mismatch",lambda r,a:assoc(r,a)["reference_clock"].update(duration_cs=399))
    add("reference_wrong_track","rejected","wrong_reference_track",lambda r,a:assoc(r,a)["reference_clock"].update(audio_track=0))
    add("decoder_clock_changed","rejected","decoder_or_timebase_mismatch",lambda r,a:assoc(r,a)["reference_clock"].update(decoder_receipt=sha(777)))
    def shift(r,a):
        assoc(r,a)["reference_clock"]["offset_cs"]=10
        timing(r,a)["landmarks"]=[[x,y+10] for x,y in timing(r,a)["landmarks"]]
        refresh_timing(r,a)
    add("constant_shift","ambiguous","constant_shift_confirmation_required",shift)
    def drift(r,a):
        timing(r,a)["landmarks"]=[[x,y+d] for (x,y),d in zip(timing(r,a)["landmarks"],(0,5,20),strict=True)]
    add("tempo_drift","rejected","nonconstant_shift_or_drift",drift)
    add("insufficient_landmarks","unpaired","landmarks_insufficient",lambda r,a:timing(r,a).update(landmarks=[[50,50],[60,60],[70,70]]))
    add("timing_from_ai_not_independent","unpaired","timing_not_independent",lambda r,a:timing(r,a).update(independent=False))
    add("missing_timing","unpaired","independent_timing_missing",lambda r,a:r.update(timing_evidence_id=None))
    add("stale_timing_revision","unpaired","timing_evidence_stale",lambda r,a:timing(r,a).update(edited_revision=sha(777)))
    add("withdrawn_reference","rejected","reference_association_withdrawn",lambda r,a:assoc(r,a).update(state="withdrawn"))
    add("stale_saved_revision","rejected","stale_source_revision_or_track",lambda r,a:source(r,a).update(edited_revision=sha(555)))
    add("retry_changed","rejected","stale_source_revision_or_track",lambda r,a:source(r,a).update(retry_parent_job_id=uid(71)))
    add("source_deleted","rejected","source_unavailable_or_withdrawn",lambda r,a:source(r,a).update(state="deleted"))
    add("ass_selected_track_changed","rejected","reference_provenance_mismatch",lambda r,a:r.update(ass_track_receipt=sha(901)))
    add("conflicting_association","ambiguous","multiple_reference_associations",lambda r,a:a["associations"].update({uid(99):deepcopy(assoc(r,a))}))
    add("non_synthetic_authority","unpaired","synthetic_authority_unavailable",lambda r,a:a.update(mode="real"))
    return result


def aggregate():
    counts,reasons=Counter(),Counter()
    false_accepts=0;wrong=0
    for name,expected,expected_reason,r,a in cases():
        result=verify_pair(r,a)
        counts[result["status"]]+=1;reasons[result["reason"]]+=1
        false_accepts+=expected!="verified" and result["status"]=="verified"
        wrong+=result["status"]!=expected or result["reason"]!=expected_reason
    return {"schema":"cl06-synthetic-pairing-report-v1","protocol_receipt":protocol_receipt(),
            "case_count":sum(counts.values()),"dispositions":dict(counts),"reasons":dict(reasons),
            "false_accepts":false_accepts,"unexpected_outcomes":wrong,"production_pairing_enabled":False,
            "consent_granted":False,"training_allowed":False}


if __name__=="__main__":
    print(json.dumps(aggregate(),sort_keys=True,indent=2))
