"""F5/CL09 wholly synthetic admission and revocation fixtures."""
from copy import deepcopy
import json
import unittest

from aegisub_ai.feedback import admission as a
from aegisub_ai.feedback.contract import canonical_digest, validate_record


def uid(n):
    return f"000000000000400080000000{n:08x}"


def sha(n):
    return f"{n:064x}"


def timing(before=True, end=None):
    finish = end if end is not None else (200 if before else 210)
    mid = 140 if before else 150
    return [{"start_cs": 100, "end_cs": finish, "units": [
        {"start_cs": 100, "end_cs": mid, "rest": False},
        {"start_cs": mid, "end_cs": finish, "rest": False}]}]


def text(before=True):
    return [{"text": "ta na" if before else "ta mi",
             "units": [{"text": "ta ", "rest": False},
                       {"text": "na" if before else "mi", "rest": False}]}]


def record(n, *, family=1, job=1, kind="timing", acoustic=None):
    payload = {"timing": {"before": timing(), "after": timing(False)}}
    event_kind, operation, decision = "explicit_confirmation", "timing", "corrected_timing"
    purposes, rights = ["model_research"], True
    if kind == "text":
        operation, decision = "text", "corrected_text"
        payload = {"text": {"before": text(), "after": text(False)}}
    elif kind == "personal":
        event_kind, operation, decision = "personal_style", "style", "intentional_style"
        purposes, rights = ["local_review"], False
    elif kind == "preference":
        event_kind, operation, decision = "preference", "preference", "preferred_a"
        payload["preference"] = {"task":"timing", "candidate_a":sha(333), "candidate_b":sha(334)}
    elif kind == "ai":
        event_kind, operation, decision = "ai_assessment", "assessment", "assessment_pass"
        payload["assessment"] = {"task":"timing", "reviewer_receipt":sha(335)}
    elif kind == "unchanged":
        operation, decision = "unchanged", "confirmed_unchanged"
        payload["timing"]["after"] = timing()
    elif kind == "unconfirmed":
        event_kind, decision = "human_edit", "unconfirmed"
    if acoustic in ("features", "audio"):
        payload[acoustic] = {"sha256": sha(501)}
    scopes = [key for key in payload if key not in ("preference", "assessment")]
    return validate_record({
        "schema_version":1, "event_id":uid(n+100), "idempotency_key":uid(n+200),
        "created_at":"2027-01-01T00:00:01.000Z", "parent_event_ids":[],
        "supersedes_event_id":None,
        "provenance":{"pairing":"paired", "job_id":uid(job), "retry_parent_job_id":None,
                      "recording_family":sha(family), "audio_track":0, "time_base":"cs",
                      "model_receipt":sha(51), "decoder_receipt":sha(52),
                      "source_revision":sha(1000+job), "edited_revision":sha(2000+n)},
        "event_kind":event_kind, "operation":operation, "decision":decision,
        "relation_status":"certain",
        "consent":{"version":1, "destination":"local_only", "scopes":scopes,
                   "purposes":purposes, "granted_at":"2027-01-01T00:00:00.000Z",
                   "withdrawn_at":None, "rights_confirmed":rights},
        "payload":payload,
    })


def context():
    return {
        "schema":"f5-authority-v1", "mode":"synthetic",
        "research_authorized":True, "personal_authorized":True,
        "producers":{"manual_save":sha(21),"imported_replacement":sha(22),"generate_history":sha(23)},
        "family_splits":{sha(i):"train" for i in range(1, 10)},
        "extractors":{sha(600):{"frame_step_cs":2}},
        "events":{},
    }


def bind(authority, r, *, source="manual_save", span=(0,2), acoustic=None, input_id=None):
    p = r["provenance"]
    clock = {"recording_receipt":canonical_digest({"family":p["recording_family"]}),
             "duration_cs":1000, "audio_track":p["audio_track"], "time_base":"cs",
             "offset_cs":0, "decoder_receipt":p["decoder_receipt"]}
    evidence = None
    if acoustic is not None:
        evidence = {"kind":acoustic, "receipt":sha(501), "authorized":True,
                    "clock":deepcopy(clock),
                    "extractor_receipt":sha(600) if acoustic=="features" else None,
                    "frame_origin_cs":0 if acoustic=="features" else None,
                    "frame_step_cs":2 if acoustic=="features" else None,
                    "frames":500 if acoustic=="features" else None}
    binding = {"source":source, "producer_receipt":authority["producers"][source],
               "provenance":deepcopy(p), "family_lyric_receipt":sha(700),
               "span_start":span[0], "span_end":span[1], "language":"romaji",
               "normalization_receipt":sha(701), "unit_alignment_receipt":sha(702),
               "text_invariant":True, "source_clock":clock, "reference_clock":deepcopy(clock),
               "target_window_cs":[100,220], "acoustic":evidence,
               "preference_candidates":deepcopy(r["payload"].get("preference"))}
    authority["events"][r["event_id"]] = {"record":deepcopy(r), "body_receipt":canonical_digest(r),
        "state":"confirmed-local", "active":True, "superseded_by":None,
        "moderation":{"decision":"approved","receipt":sha(750)}, "binding":binding}
    return {"input_id":input_id or uid(int(r["event_id"][-8:],16)+10000),
            "event_id":r["event_id"], "source":source,
            "kind":"event", "producer_receipt":authority["producers"][source], "record":deepcopy(r)}


def observation(n, source, kind, body=None):
    return {"input_id":uid(n+9000),"event_id":None,"source":source, "kind":kind,
            "producer_receipt":None, "record":body}


def report(submissions, auth):
    return a.build_manifest(submissions, auth)


def entry(result, submission):
    return next(e for e in result["manifest"]["entries"] if e["input_id"]==submission["input_id"])


def disposition(result, submission):
    row = entry(result, submission)
    return row["primary"], row["reason"]


def withdraw(auth, submission, state="withdrawn"):
    event = auth["events"][submission["record"]["event_id"]]
    event.update(state=state, active=False, superseded_by=None, record=None, body_receipt=None)


def synthetic_matrix():
    """One bounded mixed source-by-disposition scenario for the public report."""
    auth=context()
    auth["family_splits"].update({sha(i):"train" for i in range(10,13)})
    auth["family_splits"][sha(8)]="frozen_test"
    m=bind(auth,record(1,acoustic="features"),acoustic="features")
    i=bind(auth,record(2,job=2,acoustic="features"),source="imported_replacement",acoustic="features")
    h=bind(auth,record(3,job=3),source="generate_history")
    draft=observation(4,"manual_save","draft")
    original=observation(5,"generate_history","ai_original")
    text_only=bind(auth,record(6,family=2,kind="text"))
    acoustic_text=bind(auth,record(7,family=3,kind="text",acoustic="features"),
                       source="imported_replacement",acoustic="features")
    personal=bind(auth,record(8,family=4,kind="personal"))
    preference=bind(auth,record(9,family=5,kind="preference"))
    ai=bind(auth,record(10,family=6,kind="ai"))
    shifted=bind(auth,record(11,family=7),source="imported_replacement")
    auth["events"][shifted["event_id"]]["binding"]["reference_clock"]["offset_cs"]=5
    heldout=bind(auth,record(12,family=8))
    withdrawn=bind(auth,record(13,family=9))
    withdraw(auth,withdrawn); withdrawn["record"]=None
    conflict_a=bind(auth,record(14,family=10,acoustic="features"),acoustic="features")
    rb=record(15,family=10,job=2)
    rb["payload"]["timing"]["after"]=timing(False,220)
    conflict_b=bind(auth,rb,source="imported_replacement")
    bad_feature=bind(auth,record(16,family=11,acoustic="features"),
                     source="imported_replacement",acoustic="features")
    auth["events"][bad_feature["event_id"]]["binding"]["acoustic"]["frame_step_cs"]=3
    activity=observation(17,"generate_history","activity")
    local=record(19,family=12)
    local["consent"].update(purposes=["local_review"],rights_confirmed=False)
    review_only=bind(auth,local)
    return [m,i,h,draft,original,text_only,acoustic_text,personal,preference,ai,shifted,
            heldout,withdrawn,conflict_a,conflict_b,bad_feature,activity,None,review_only],auth


class CrossSourceTests(unittest.TestCase):
    def test_report_matrix_reconciles_all_sources_and_tasks(self):
        submissions,auth=synthetic_matrix()
        aggregate=report(submissions,auth)["report"]
        self.assertEqual(aggregate["inputs"],19)
        self.assertEqual(aggregate["primary_dispositions"],
                         {"admitted":6,"duplicate":1,"quarantined":5,"excluded":6,"ai_only":1})
        self.assertEqual(aggregate["source_by_disposition"]["manual_save"],
                         {"admitted":4,"duplicate":0,"quarantined":2,"excluded":3,"ai_only":1})
        self.assertEqual(aggregate["source_by_disposition"]["imported_replacement"],
                         {"admitted":2,"duplicate":1,"quarantined":2,"excluded":0,"ai_only":0})
        self.assertEqual(aggregate["source_by_disposition"]["generate_history"]["excluded"],3)
        expected={"timing_only":2,"text_only":2,"acoustic_timing":1,"acoustic_text":1,
                  "human_preference":1,"personal_style":1}
        self.assertEqual({k:v["eligible_examples"] for k,v in aggregate["tasks"].items()},expected)
        self.assertEqual(aggregate["tasks"]["acoustic_timing"]["reasons"]["feature_clock_incompatible"],1)
        self.assertTrue(aggregate["reconciles"])
        self.assertEqual(report(submissions,auth),report(list(reversed(submissions)),auth))

    def test_three_sources_single_approved_target(self):
        auth = context()
        m = bind(auth, record(1, acoustic="features"), acoustic="features")
        i = bind(auth, record(2, job=2, acoustic="features"),
                 source="imported_replacement", acoustic="features")
        h = observation(3, "generate_history", "activity")
        draft = observation(4, "manual_save", "draft")
        original = observation(5, "generate_history", "ai_original")
        result = report([i, h, m, draft, original], auth)
        r = result["report"]
        self.assertEqual(r["primary_dispositions"],
                         {"admitted":1,"duplicate":1,"quarantined":0,"excluded":3,"ai_only":0})
        self.assertEqual(r["source_by_disposition"]["manual_save"]["admitted"],1)
        self.assertEqual(r["source_by_disposition"]["imported_replacement"]["duplicate"],1)
        self.assertEqual(r["source_by_disposition"]["generate_history"]["excluded"],2)
        for task in ("timing_only","acoustic_timing"):
            self.assertEqual(r["tasks"][task]["eligible_examples"],1)
            self.assertEqual(r["tasks"][task]["eligible_recording_groups"],1)
            self.assertEqual(r["tasks"][task]["agreement_groups"],1)
        self.assertEqual(entry(result,m)["eligible_tasks"],["acoustic_timing","timing_only"])
        self.assertTrue(r["reconciles"])
        self.assertFalse(r["training_allowed"])
        self.assertFalse(r["external_transfer_allowed"])
        self.assertTrue(all(not v["downstream_go"] for v in r["tasks"].values()))
        self.assertNotIn(uid(101),json.dumps(r))

    def test_manifest_order_independent(self):
        auth=context()
        m=bind(auth,record(1))
        i=bind(auth,record(2,job=2),source="imported_replacement")
        h=observation(3,"generate_history","activity")
        self.assertEqual(report([m,i,h],auth),report([h,i,m],auth))

    def test_history_cannot_be_promoted_by_confirmed_body(self):
        auth=context()
        h=bind(auth,record(1),source="generate_history")
        r=report([h],auth)
        self.assertEqual(disposition(r,h),("excluded","history_not_label"))
        self.assertTrue(all(not t["eligible_examples"] for t in r["report"]["tasks"].values()))

    def test_draft_with_body_and_original_ai_are_not_targets(self):
        auth=context()
        d=observation(1,"manual_save","draft",record(1))
        o=observation(2,"generate_history","ai_original",record(2))
        r=report([d,o],auth)
        self.assertEqual(disposition(r,d),("excluded","unreviewed_draft"))
        self.assertEqual(disposition(r,o),("excluded","original_ai_not_target"))
        self.assertTrue(all(e["body_receipt"] is None for e in r["manifest"]["entries"]))

    def test_conflicting_targets_quarantine_both_and_paired_route(self):
        auth=context()
        m=bind(auth,record(1,acoustic="features"),acoustic="features")
        other=record(2,job=2)
        other["payload"]["timing"]["after"]=timing(False,220)
        i=bind(auth,other,source="imported_replacement")
        r=report([m,i],auth)
        self.assertEqual(r["report"]["primary_dispositions"]["quarantined"],2)
        self.assertEqual(r["report"]["tasks"]["timing_only"]["conflict_groups"],1)
        self.assertEqual(entry(r,m)["tasks"]["acoustic_timing"]["reason"],"base_target_conflict")
        self.assertEqual(r["report"]["tasks"]["acoustic_timing"]["eligible_examples"],0)

    def test_partial_overlap_not_independent_votes(self):
        auth=context()
        m=bind(auth,record(1),span=(0,2))
        i=bind(auth,record(2,job=2),source="imported_replacement",span=(1,3))
        r=report([m,i],auth)
        self.assertEqual(r["report"]["primary_dispositions"]["quarantined"],2)
        self.assertEqual(r["report"]["tasks"]["timing_only"]["conflict_groups"],1)

    def test_disjoint_targets_same_family_count_one_recording_group(self):
        auth=context()
        m=bind(auth,record(1),span=(0,2))
        i=bind(auth,record(2,job=2),source="imported_replacement",span=(2,4))
        r=report([m,i],auth)["report"]["tasks"]["timing_only"]
        self.assertEqual((r["eligible_examples"],r["eligible_recording_groups"]),(2,1))

    def test_conflicting_family_map_cannot_fake_disjoint_offsets(self):
        auth=context()
        m=bind(auth,record(1),span=(0,2))
        i=bind(auth,record(2,job=2),source="imported_replacement",span=(10,12))
        auth["events"][i["record"]["event_id"]]["binding"]["family_lyric_receipt"]=sha(999)
        r=report([m,i],auth)
        self.assertEqual(r["report"]["primary_dispositions"]["quarantined"],2)
        self.assertEqual(entry(r,m)["tasks"]["timing_only"]["reason"],"conflicting_family_lyric_map")

    def test_replayed_same_event_not_multiplied(self):
        auth=context()
        m=bind(auth,record(1))
        replay=deepcopy(m)
        replay["input_id"]=uid(999)
        r=report([m,replay],auth)
        self.assertEqual(r["report"]["primary_dispositions"]["admitted"],1)
        self.assertEqual(r["report"]["primary_dispositions"]["duplicate"],1)
        self.assertEqual(r["report"]["tasks"]["timing_only"]["agreement_groups"],0)

    def test_duplicate_input_id_quarantines_both(self):
        auth=context()
        m=bind(auth,record(1))
        r=report([m,deepcopy(m)],auth)
        self.assertEqual(r["report"]["primary_dispositions"]["quarantined"],2)
        self.assertTrue(all(e["reason"]=="duplicate_input_id" for e in r["manifest"]["entries"]))

    def test_conflicting_idempotency_in_authority_not_even_if_unsubmitted(self):
        auth=context()
        m=bind(auth,record(1))
        other=record(2)
        other["idempotency_key"]=m["record"]["idempotency_key"]
        bind(auth,other)
        r=report([m],auth)
        self.assertEqual(entry(r,m)["tasks"]["timing_only"]["reason"],"idempotency_conflict")
        self.assertEqual(r["report"]["primary_dispositions"]["quarantined"],1)


class TaskScopeTests(unittest.TestCase):
    def test_text_only_permission_does_not_authorize_timing_or_acoustic(self):
        auth=context()
        m=bind(auth,record(1,kind="text"))
        r=report([m],auth)
        self.assertEqual(entry(r,m)["eligible_tasks"],["text_only"])
        self.assertEqual(entry(r,m)["tasks"]["acoustic_text"]["reason"],"acoustic_evidence_missing")
        self.assertEqual(entry(r,m)["tasks"]["timing_only"]["status"],"not_applicable")

    def test_acoustic_text_explicit_feature_scope(self):
        auth=context()
        m=bind(auth,record(1,kind="text",acoustic="features"),acoustic="features")
        r=report([m],auth)
        self.assertEqual(entry(r,m)["eligible_tasks"],["acoustic_text","text_only"])

    def test_acoustic_audio_explicit_scope_and_clock(self):
        auth=context()
        m=bind(auth,record(1,acoustic="audio"),acoustic="audio")
        self.assertEqual(entry(report([m],auth),m)["eligible_tasks"],["acoustic_timing","timing_only"])

    def test_personal_profile_only_and_separate_permission(self):
        auth=context()
        auth["research_authorized"]=False
        m=bind(auth,record(1,kind="personal"))
        r=report([m],auth)
        self.assertEqual(entry(r,m)["eligible_tasks"],["personal_style"])
        auth["personal_authorized"]=False
        r=report([m],auth)
        self.assertEqual(disposition(r,m),("excluded","personal_authorization_missing"))

    def test_preference_is_never_text_or_timing_target(self):
        auth=context()
        m=bind(auth,record(1,kind="preference"))
        self.assertEqual(entry(report([m],auth),m)["eligible_tasks"],["human_preference"])

    def test_preference_reversal_same_winner_dedup(self):
        auth=context()
        m=bind(auth,record(1,kind="preference"))
        other=record(2,job=2,kind="preference")
        pair=other["payload"]["preference"]
        pair["candidate_a"],pair["candidate_b"]=pair["candidate_b"],pair["candidate_a"]
        other["decision"]="preferred_b"
        i=bind(auth,other,source="imported_replacement")
        r=report([m,i],auth)["report"]["tasks"]["human_preference"]
        self.assertEqual((r["eligible_examples"],r["agreement_groups"]),(1,1))

    def test_conflicting_preference_and_unverified_candidates(self):
        auth=context()
        m=bind(auth,record(1,kind="preference"))
        other=record(2,job=2,kind="preference")
        other["decision"]="preferred_b"
        i=bind(auth,other,source="imported_replacement")
        self.assertEqual(report([m,i],auth)["report"]["tasks"]["human_preference"]["conflict_groups"],1)
        auth["events"][i["record"]["event_id"]]["binding"]["preference_candidates"]=None
        r=report([m,i],auth)
        self.assertEqual(disposition(r,i),("quarantined","preference_candidates_unverified"))

    def test_ai_assessment_never_human_reference(self):
        auth=context()
        m=bind(auth,record(1,kind="ai"))
        r=report([m],auth)
        self.assertEqual(disposition(r,m),("ai_only","agent_label_separate"))
        self.assertEqual(entry(r,m)["eligible_tasks"],[])

    def test_unchanged_unconfirmed_and_no_research_authorization(self):
        auth=context()
        u=bind(auth,record(1,kind="unchanged"))
        d=bind(auth,record(2,kind="unconfirmed"))
        m=bind(auth,record(3))
        auth["research_authorized"]=False
        r=report([u,d,m],auth)
        self.assertEqual(disposition(r,u),("excluded","unchanged_or_status_only"))
        self.assertEqual(disposition(r,d),("excluded","unconfirmed_or_uncertain"))
        self.assertEqual(disposition(r,m),("excluded","research_authorization_missing"))

    def test_local_review_only_not_research_and_no_real_mode(self):
        auth=context()
        r=record(1)
        r["consent"].update(purposes=["local_review"],rights_confirmed=False)
        m=bind(auth,r)
        self.assertEqual(disposition(report([m],auth),m),("excluded","research_consent_missing"))
        auth["mode"]="measured"
        with self.assertRaisesRegex(a.AdmissionError,"non_synthetic_authority_forbidden"):
            report([m],auth)

    def test_share_consent_never_enables_external_transfer(self):
        auth=context()
        r=record(1)
        r["consent"]["destination"]="authorized_share"
        m=bind(auth,r)
        result=report([m],auth)
        self.assertEqual(entry(result,m)["eligible_tasks"],["timing_only"])
        self.assertFalse(result["report"]["external_transfer_allowed"])
        self.assertFalse(result["report"]["training_allowed"])

    def test_timing_text_invariant_no_silent_text_change(self):
        auth=context()
        r=record(1)
        r["consent"]["scopes"].append("text")
        r["payload"]["text"]={"before":text(),"after":text(False)}
        m=bind(auth,r)
        result=report([m],auth)
        self.assertEqual(disposition(result,m),("quarantined","timing_text_invariant_unverified"))

    def test_legitimate_split_preserves_exact_text_without_row_shape_equality(self):
        auth=context()
        r=record(1)
        r["operation"]="split"
        r["payload"]["timing"]["after"]=[
            {"start_cs":100,"end_cs":150,"units":[{"start_cs":100,"end_cs":150,"rest":False}]},
            {"start_cs":150,"end_cs":210,"units":[{"start_cs":150,"end_cs":210,"rest":False}]}]
        r["payload"]["text"]={"before":text(),"after":[
            {"text":"ta ","units":[{"text":"ta ","rest":False}]},
            {"text":"na","units":[{"text":"na","rest":False}]}]}
        r["consent"]["scopes"].append("text")
        m=bind(auth,r)
        self.assertEqual(entry(report([m],auth),m)["eligible_tasks"],["timing_only"])


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.auth=context()
        self.m=bind(self.auth,record(1,acoustic="features"),acoustic="features")
        self.state=self.auth["events"][self.m["record"]["event_id"]]
        self.b=self.state["binding"]

    def r(self):
        return report([self.m],self.auth)

    def test_heldout_and_unknown_families_block(self):
        family=self.m["record"]["provenance"]["recording_family"]
        for split in ("validation","frozen_test",["train","validation"],["frozen_test","train"]):
            self.auth["family_splits"][family]=split
            self.assertEqual(disposition(self.r(),self.m),("quarantined","heldout_family_overlap"))
        self.auth["family_splits"][family]=["train","unknown"]
        self.assertEqual(disposition(self.r(),self.m),("quarantined","family_split_unverified"))
        self.auth["family_splits"][family]=["train"]
        self.assertIn("timing_only",entry(self.r(),self.m)["eligible_tasks"])
        del self.auth["family_splits"][family]
        self.assertEqual(disposition(self.r(),self.m),("quarantined","family_split_unverified"))

    def test_unverified_producer_and_missing_provenance(self):
        self.auth["producers"]["manual_save"]=None
        self.assertEqual(disposition(self.r(),self.m),("quarantined","producer_unavailable"))
        self.auth["producers"]["manual_save"]=sha(21)
        self.b["provenance"]=None
        self.assertEqual(disposition(self.r(),self.m),("quarantined","provenance_mismatch"))

    def test_producer_receipt_wrong_and_body_authority_mismatch(self):
        self.m["producer_receipt"]=sha(999)
        self.assertEqual(disposition(self.r(),self.m),("quarantined","producer_unverified"))
        self.m["producer_receipt"]=sha(21)
        self.state["body_receipt"]=sha(999)
        self.assertEqual(disposition(self.r(),self.m),("quarantined","authority_body_mismatch"))

    def test_shifted_media_and_track_mismatch(self):
        self.b["reference_clock"]["offset_cs"]=1
        self.assertEqual(disposition(self.r(),self.m),("quarantined","recording_or_clock_mismatch"))
        self.b["reference_clock"]=deepcopy(self.b["source_clock"])
        self.b["reference_clock"]["recording_receipt"]=sha(999)
        self.assertEqual(disposition(self.r(),self.m),("quarantined","recording_or_clock_mismatch"))
        self.b["reference_clock"]=deepcopy(self.b["source_clock"])
        self.b["source_clock"]["audio_track"]=self.b["reference_clock"]["audio_track"]=1
        self.assertEqual(disposition(self.r(),self.m),("quarantined","recording_or_clock_mismatch"))

    def test_nonmonotonic_line_timing_invalid_even_if_f0_accepts(self):
        auth=context()
        r=record(1)
        r["operation"]="split"
        r["payload"]["timing"]["after"]=[
            {"start_cs":100,"end_cs":160,"units":[{"start_cs":100,"end_cs":160,"rest":False}]},
            {"start_cs":150,"end_cs":210,"units":[{"start_cs":150,"end_cs":210,"rest":False}]}]
        validate_record(r)
        m=bind(auth,r)
        self.assertEqual(disposition(report([m],auth),m),("quarantined","nonmonotonic_timing"))

    def test_invalid_f0_unit_span_and_unsupported_language(self):
        self.m["record"]["payload"]["timing"]["after"][0]["units"][0]["start_cs"]=99
        self.assertEqual(disposition(self.r(),self.m),("quarantined","invalid_f0_record"))
        self.m["record"]=deepcopy(self.state["record"])
        self.b["language"]="unknown"
        self.assertEqual(disposition(self.r(),self.m),("quarantined","lyric_span_unverified"))

    def test_missing_or_incompatible_feature_clock_not_paired(self):
        self.b["acoustic"]["frame_step_cs"]=3
        result=self.r()
        self.assertEqual(entry(result,self.m)["eligible_tasks"],["timing_only"])
        self.assertEqual(entry(result,self.m)["tasks"]["acoustic_timing"]["reason"],"feature_clock_incompatible")
        self.b["acoustic"]["frame_step_cs"]=2
        self.b["acoustic"]["clock"]["offset_cs"]=1
        self.assertEqual(entry(self.r(),self.m)["tasks"]["acoustic_timing"]["reason"],"acoustic_clock_mismatch")

    def test_bounded_feature_window_must_cover_target(self):
        feat=self.b["acoustic"]
        feat.update(frame_origin_cs=100,frames=60)
        self.assertEqual(entry(self.r(),self.m)["eligible_tasks"],["acoustic_timing","timing_only"])
        feat["frames"]=30
        self.assertEqual(entry(self.r(),self.m)["tasks"]["acoustic_timing"]["reason"],"feature_coverage_insufficient")
        feat.update(frame_origin_cs=101,frames=60)
        self.assertEqual(entry(self.r(),self.m)["tasks"]["acoustic_timing"]["reason"],"feature_clock_incompatible")
        feat.update(frame_origin_cs=100,frames=60)
        self.b["target_window_cs"]=[110,220]
        self.assertEqual(entry(self.r(),self.m)["tasks"]["acoustic_timing"]["reason"],"acoustic_target_window_unverified")

    def test_waveform_and_unauthorized_features_not_acoustic_evidence(self):
        self.b["acoustic"]["kind"]="waveform_preview"
        self.assertEqual(entry(self.r(),self.m)["tasks"]["acoustic_timing"]["reason"],"waveform_not_acoustic_evidence")
        self.b["acoustic"]["kind"]="features"
        self.b["acoustic"]["authorized"]=False
        self.assertEqual(entry(self.r(),self.m)["tasks"]["acoustic_timing"]["reason"],"acoustic_scope_or_receipt_missing")

    def test_feature_hash_scope_and_extractor(self):
        self.b["acoustic"]["receipt"]=sha(999)
        self.assertEqual(entry(self.r(),self.m)["tasks"]["acoustic_timing"]["reason"],"acoustic_scope_or_receipt_missing")
        self.b["acoustic"]["receipt"]=sha(501)
        self.b["acoustic"]["extractor_receipt"]=sha(888)
        self.assertEqual(entry(self.r(),self.m)["tasks"]["acoustic_timing"]["reason"],"feature_clock_incompatible")

    def test_feature_evidence_alone_without_f0_scope_cannot_admit(self):
        auth=context()
        m=bind(auth,record(1),acoustic="features")
        r=report([m],auth)
        self.assertEqual(entry(r,m)["tasks"]["acoustic_timing"]["reason"],"acoustic_scope_or_receipt_missing")

    def test_unpaired_local_mvp_and_missing_moderation(self):
        auth=context()
        r=record(1)
        r["provenance"].update(pairing="unpaired",recording_family=None,audio_track=None,
                               decoder_receipt=None,model_receipt=None,source_revision=None)
        r["relation_status"]="unpaired"
        m=bind(auth,r)
        self.assertEqual(disposition(report([m],auth),m),("quarantined","unpaired_or_ambiguous"))
        self.state["moderation"]={"decision":"pending","receipt":None}
        self.assertEqual(disposition(self.r(),self.m),("quarantined","moderation_required"))
        self.state["moderation"]={"decision":"rejected","receipt":sha(751)}
        self.assertEqual(disposition(self.r(),self.m),("excluded","moderator_rejected"))

    def test_absent_authority_record_and_malformed_input_reconcile(self):
        del self.auth["events"][self.m["record"]["event_id"]]
        result=report([self.m, None, {"source":"unknown"}, {"input_id":uid(3),"source":[]}],self.auth)
        self.assertEqual(result["report"]["inputs"],4)
        self.assertEqual(result["report"]["primary_dispositions"]["quarantined"],4)
        self.assertTrue(result["report"]["reconciles"])


class RevocationLineageTests(unittest.TestCase):
    def lineage(self):
        auth=context()
        parent=bind(auth,record(1))
        child_r=record(2)
        child_r["parent_event_ids"]=[parent["record"]["event_id"]]
        child_r["supersedes_event_id"]=parent["record"]["event_id"]
        child_r["payload"]["timing"]["after"]=timing(False,220)
        child=bind(auth,child_r)
        p=auth["events"][parent["record"]["event_id"]]
        p.update(active=False,superseded_by=child["record"]["event_id"])
        return auth,parent,child

    def test_explicit_supersession_and_ancestor_withdrawal(self):
        auth,parent,child=self.lineage()
        r=report([parent,child],auth)
        self.assertEqual(disposition(r,parent),("excluded","superseded"))
        self.assertEqual(disposition(r,child),("admitted","synthetic_task_eligible"))
        withdraw(auth,parent)
        new=report([parent,child],auth)
        self.assertEqual(disposition(new,child),("excluded","ancestor_revoked"))
        self.assertIsNone(entry(new,parent)["body_receipt"])
        self.assertIsNone(entry(new,child)["body_receipt"])

    def test_supersession_not_authorized_by_claimed_parent_alone(self):
        auth,parent,child=self.lineage()
        p=auth["events"][parent["record"]["event_id"]]
        p.update(active=True,superseded_by=None)
        r=report([parent,child],auth)
        self.assertEqual(disposition(r,child),("quarantined","supersession_unverified"))

    def test_lineage_missing_and_immutable_provenance_mismatch(self):
        auth,parent,child=self.lineage()
        del auth["events"][parent["record"]["event_id"]]
        self.assertEqual(disposition(report([child],auth),child),("quarantined","lifecycle_unavailable"))
        auth,parent,child=self.lineage()
        state=auth["events"][parent["record"]["event_id"]]
        state["record"]["provenance"]["source_revision"]=sha(888)
        state["body_receipt"]=canonical_digest(state["record"])
        self.assertEqual(disposition(report([child],auth),child),("quarantined","lineage_provenance"))

    def test_lineage_cycle_rejected(self):
        auth=context()
        first,second=record(1),record(2)
        first["parent_event_ids"]=[second["event_id"]]
        second["parent_event_ids"]=[first["event_id"]]
        m=bind(auth,first)
        i=bind(auth,second)
        r=report([m,i],auth)
        self.assertEqual(disposition(r,m),("quarantined","lineage_cycle"))
        self.assertEqual(disposition(r,i),("quarantined","lineage_cycle"))

    def test_recheck_determinism_then_withdrawal_invalidates_manifest(self):
        auth=context()
        m=bind(auth,record(1,acoustic="features"),acoustic="features")
        old=report([m],auth)
        check=a.recheck_before_use(old,[m],auth)
        self.assertFalse(check["manifest_stale"])
        self.assertFalse(check["use_authorized"])
        withdraw(auth,m)
        check=a.recheck_before_use(old,[m],auth)
        self.assertTrue(check["manifest_stale"])
        self.assertEqual(check["removed_task_targets"],2)
        self.assertEqual(check["added_task_targets"],0)
        self.assertEqual(check["affected_tasks"],{"acoustic_timing":1,"timing_only":1})
        self.assertFalse(check["training_allowed"])

    def test_tombstone_only_input_does_not_require_retained_body(self):
        auth=context()
        m=bind(auth,record(1))
        old=report([m],auth)
        withdraw(auth,m)
        redacted=deepcopy(m); redacted["record"]=None
        result=report([redacted],auth)
        self.assertEqual(disposition(result,redacted),("excluded","withdrawn"))
        self.assertIsNone(entry(result,redacted)["body_receipt"])
        self.assertEqual(a.recheck_before_use(old,[redacted],auth)["removed_task_targets"],1)

    def test_moderator_resolves_conflict_but_cannot_override_revocation(self):
        auth=context()
        m=bind(auth,record(1))
        other=record(2,job=2)
        other["payload"]["timing"]["after"]=timing(False,220)
        i=bind(auth,other,source="imported_replacement")
        old=report([m,i],auth)
        auth["events"][i["record"]["event_id"]]["moderation"]={"decision":"rejected","receipt":sha(751)}
        check=a.recheck_before_use(old,[m,i],auth)
        self.assertTrue(check["manifest_stale"])
        self.assertEqual(check["added_task_targets"],1)
        withdraw(auth,m)
        self.assertEqual(report([m,i],auth)["report"]["primary_dispositions"]["admitted"],0)

    def test_recheck_rejects_tampered_manifest(self):
        auth=context()
        m=bind(auth,record(1))
        old=report([m],auth)
        old["manifest"]["entries"][0]["eligible_tasks"]=[]
        with self.assertRaisesRegex(a.AdmissionError,"manifest_receipt_mismatch"):
            a.recheck_before_use(old,[m],auth)

    def test_duplicate_replacement_after_revocation_is_new_target_receipt(self):
        auth=context()
        m=bind(auth,record(1))
        i=bind(auth,record(2,job=2),source="imported_replacement")
        old=report([m,i],auth)
        withdraw(auth,m)
        check=a.recheck_before_use(old,[m,i],auth)
        self.assertTrue(check["manifest_stale"])
        self.assertEqual((check["removed_task_targets"],check["added_task_targets"]),(1,1))
        self.assertEqual(check["affected_tasks"],{"timing_only":2})

    def test_changed_body_or_evidence_receipts_affect_downstream_even_same_span(self):
        auth=context()
        m=bind(auth,record(1))
        old=report([m],auth)
        auth["events"][m["record"]["event_id"]]["binding"]["unit_alignment_receipt"]=sha(999)
        check=a.recheck_before_use(old,[m],auth)
        self.assertTrue(check["manifest_stale"])
        self.assertEqual((check["removed_task_targets"],check["added_task_targets"]),(1,1))


if __name__=="__main__":
    unittest.main()
