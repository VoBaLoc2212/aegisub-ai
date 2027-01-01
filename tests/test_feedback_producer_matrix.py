"""Final #105 producer seam integration: fixed synthetic fixtures only.

No real producer adapter, no source discovery or manifest writes. Actual
local events stay unpaired/local-review. Separately labelled fixture
authority exercises the already implemented F5 decision table.
"""
from copy import deepcopy
from functools import lru_cache
import json
from pathlib import Path
import subprocess
import unittest

from aegisub_ai.feedback import admission as a, acoustic_evidence as acoustic
from aegisub_ai.feedback.contract import canonical_digest, validate_record
from aegisub_ai.feedback.alignment_fixtures import pair
from aegisub_ai.feedback.reference_pairing import verify_pair
from aegisub_ai.feedback.reference_alignment import review_reference, project_group
from aegisub_ai.feedback.pairing_fixtures import uid

ROOT=Path(__file__).resolve().parents[1]
SYNTHETIC_AT="2027-01-01T00:00:02.000Z"


@lru_cache(maxsize=4)
def _node(job=None):
    args=["node",str(ROOT/"tests/f5_producer_fixture.cjs")]
    if job:
        args.append(job)
    cp=subprocess.run(args,cwd=ROOT,capture_output=True,text=True,timeout=20,check=True)
    return json.loads(cp.stdout)


def producer(job=None):
    return deepcopy(_node(job))


def _review(data, reference=None, history=None):
    source=data["source"]
    reference=reference or data["corrected"]
    req,auth,receipt,ledger=pair(source,reference)
    if history is not None:
        ledger=history
    assert verify_pair(req,auth)["status"]=="verified"
    assert receipt["job_id"]==data["job"]["id"]
    assert receipt["source_revision"]==data["localEvents"][0]["provenance"]["source_revision"]
    result=review_reference(source,reference,req,auth,receipt,ledger)
    if result["status"]!="reviewable":
        raise AssertionError("Synthetic CL07 unexpectedly blocked: "+result["reason"])
    return reference,req,auth,receipt,ledger,result


def _project(data, fixture, *, confirmed=True, selection=("timing","text")):
    ref,req,auth,receipt,ledger,review=fixture
    choices=[]
    for rel in review["relations"]:
        if rel["source_indices"]==[0] and "timing" in selection:
            choices.append({"id":rel["id"],"scopes":["timing"],"decision":"corrected_timing"})
        if rel["source_indices"]==[1] and "text" in selection:
            choices.append({"id":rel["id"],"scopes":["text"],"decision":"corrected_text"})
    ids={x["id"] for x in choices}
    approval={"schema":"cl07-approval-v1","review_receipt":review["review_receipt"],
              "confirmed":confirmed,"selections":choices,
              "exceptions":[r["id"] for r in review["relations"] if r["id"] not in ids]}
    return project_group(data["source"],ref,req,auth,receipt,ledger,approval)


def _fixture_authority(receipt):
    # Independent invented registry. These digests are fixture labels, not
    # installation attestation or authority derived from an actual browser.
    return {"schema":"f5-authority-v1","mode":"synthetic","research_authorized":True,
            "personal_authorized":True,"producers":{
                source:canonical_digest({"fixture":"cl09-final-v1","source":source})
                for source in a.SOURCES},
            "family_splits":{receipt["recording_family"]:"train"},"extractors":{},"events":{}}


def _submit(n,source,record,producer_receipt):
    return {"input_id":uid(5000+n),"event_id":record["event_id"],"source":source,"kind":"event",
            "producer_receipt":producer_receipt,"record":deepcopy(record)}


def _observe(n,source,kind):
    return {"input_id":uid(5000+n),"event_id":None,"source":source,"kind":kind,
            "producer_receipt":None,"record":None}


def _actual_local(authority,n,source,record):
    # Preserve the actual event body and consent. No invented pairing
    # binding for a real producer; it must fail closed.
    r=validate_record(record)
    authority["events"][r["event_id"]]={
        "record":r,"body_receipt":canonical_digest(r),"state":"confirmed-local","active":True,
        "superseded_by":None,"moderation":None,"binding":None}
    return _submit(n,source,r,authority["producers"][source])


def _research_fixture(authority,n,source,data,receipt,fragment,span,*,personal=False,parents=()):
    """Separate simulated explicit research/personal approval, not an
    upgrade to the actual local F2 receipt. Only fixed test fixtures call."""
    old=data["localEvents"][0]["provenance"]
    assert old["source_revision"]==receipt["source_revision"]
    assert old["audio_track"]==receipt["audio_track"]
    assert receipt["training_allowed"] is False and receipt["consent_granted"] is False
    p={**old,"pairing":"paired","recording_family":receipt["recording_family"],
       "decoder_receipt":receipt["source_clock"]["decoder_receipt"],"edited_revision":receipt["edited_revision"]}
    r=validate_record({
        "schema_version":1,"event_id":uid(1000+n),"idempotency_key":uid(2000+n),
        "created_at":SYNTHETIC_AT,"parent_event_ids":list(parents),
        "supersedes_event_id":parents[-1] if parents else None,"provenance":p,
        "event_kind":fragment["event_kind"],"operation":fragment["operation"],"decision":fragment["decision"],
        "relation_status":"certain","consent":{
            "version":1,"destination":"local_only","scopes":sorted(fragment["payload"]),
            "purposes":["local_review" if personal else "model_research"],
            "granted_at":SYNTHETIC_AT,"withdrawn_at":None,"rights_confirmed":not personal},
        "payload":deepcopy(fragment["payload"])})
    # Independent normalized range annotations are fixed by the two-line
    # invented source: line 0 two syllables [0,2), line 1 one text unit [2,3).
    # This mapping is not inferred from row number for any real recording.
    assert span in ((0,2),(2,3))
    family_map=[{"text":row["text"],"units":[u["text"] for u in row["units"]]} for row in data["source"]["lines"]]
    invariant=fragment["decision"] in ("corrected_timing","intentional_style")
    binding={"source":source,"producer_receipt":authority["producers"][source],"provenance":deepcopy(p),
             "family_lyric_receipt":canonical_digest(family_map),"span_start":span[0],"span_end":span[1],
             "language":"romaji","normalization_receipt":canonical_digest({"fixture":"exact-invented-source-v1","map":family_map}),
             "unit_alignment_receipt":canonical_digest({"fixture":"manual-synthetic-annotation-v1","span":list(span),"source":receipt["source_revision"]}),
             "text_invariant":invariant,"source_clock":deepcopy(receipt["source_clock"]),
             "reference_clock":deepcopy(receipt["reference_clock"]),
             "target_window_cs":[100,230] if span==(0,2) else [300,400],
             "acoustic":None,"preference_candidates":None}
    authority["events"][r["event_id"]]={
        "record":deepcopy(r),"body_receipt":canonical_digest(r),"state":"confirmed-local","active":True,
        "superseded_by":None,"moderation":{"decision":"approved","receipt":canonical_digest({"fixture":"independent-moderation","event":n})},
        "binding":binding}
    return _submit(n,source,r,authority["producers"][source])


def _withdraw(authority,submission):
    authority["events"][submission["event_id"]].update(
        state="withdrawn",active=False,superseded_by=None,record=None,body_receipt=None)
    submission["record"]=None


@lru_cache(maxsize=1)
def _matrix():
    data=producer()
    fixture=_review(data)
    receipt=fixture[3]
    projection=_project(data,fixture)
    assert projection["status"]=="review_only"
    assert not projection["consent_granted"] and not projection["training_allowed"]
    frags=[f["fragment"] for f in projection["fragments"]]
    timing=next(f for f in frags if f["decision"]=="corrected_timing")
    text=next(f for f in frags if f["decision"]=="corrected_text")
    assert timing["payload"]==data["timing"]["payload"]
    assert text["payload"]==data["text"]["payload"]
    auth=_fixture_authority(receipt)
    rows={
        "manual_draft":_observe(1,"manual_save","draft"),
        "import_draft":_observe(2,"imported_replacement","draft"),
        "activity":_observe(3,"generate_history","activity"),
        "ai_original":_observe(4,"generate_history","ai_original"),
        "review_only_fragment":_observe(5,"imported_replacement","draft"),
        "actual_manual":_actual_local(auth,6,"manual_save",data["localEvents"][0]),
        "actual_import":_submit(7,"imported_replacement",validate_record(data["localEvents"][1]),auth["producers"]["imported_replacement"]),
        "actual_text":_actual_local(auth,8,"manual_save",data["localEvents"][2]),
        "actual_personal":_actual_local(auth,9,"manual_save",data["localEvents"][3]),
        "history_pretender":_submit(10,"generate_history",data["localEvents"][0],None),
        "simulated_manual":_research_fixture(auth,11,"manual_save",data,receipt,data["timing"],(0,2)),
        "simulated_import":_research_fixture(auth,12,"imported_replacement",data,receipt,timing,(0,2)),
        "simulated_text":_research_fixture(auth,13,"imported_replacement",data,receipt,text,(2,3)),
        "simulated_personal":_research_fixture(auth,14,"manual_save",data,receipt,data["personal"],(0,2),personal=True),
        "missing_producer":_research_fixture(auth,15,"imported_replacement",data,receipt,timing,(0,2)),
    }
    rows["missing_producer"]["producer_receipt"]=None
    return data,fixture,rows,auth


def matrix():
    return deepcopy(_matrix())


def _entry(result,submission):
    return next(x for x in result["manifest"]["entries"] if x["input_id"]==submission["input_id"])


def _result(rows,authority):
    return a.build_manifest(list(rows.values()),authority)


def _eligible(result):
    return {k:v["eligible_examples"] for k,v in result["report"]["tasks"].items()}


def summary():
    data,fixture,rows,auth=matrix()
    result=_result(rows,auth)
    return {
        "schema":"cl09-final-synthetic-aggregate-v1","actual_real_examples":0,
        "actual_training_allowed":False,"producer_observations":{
            "manual_draft":data["manualDraft"],"import_draft":data["importDraft"],"activity":data["activity"],
            "local_review_envelopes":len(data["localEvents"]),"local_queue_accepted":3,
            "local_queue_duplicate_rejected":1,"cl07_review_fragments":2,
            "verified_synthetic_pair":1,"acoustic_admitted":0},
        "manifest_receipt":result["manifest_receipt"],"report":result["report"]}


class ProducerMatrixTests(unittest.TestCase):
    def test_public_aggregate_and_unavailable_producer_fail_closed(self):
        expected=json.loads((ROOT/"examples/feedback/cl09-producer-aggregate.json").read_text(encoding="utf-8"))
        self.assertEqual(summary(),expected)
        self.assertFalse(expected["actual_training_allowed"])
        self.assertEqual(expected["actual_real_examples"],0)
        _,_,rows,auth=matrix()
        for source in ("manual_save","imported_replacement"):
            auth["producers"][source]=None
        result=_result(rows,auth)
        self.assertEqual(sum(_eligible(result).values()),0)
        self.assertEqual(result["report"]["primary_dispositions"]["admitted"],0)
        self.assertFalse(result["report"]["training_allowed"])

    def test_actual_producers_local_only_and_unpaired(self):
        data,fixture,rows,auth=matrix()
        self.assertEqual(data["manualDraft"],{"origin":"editor","relations":1,"repeats":10,"count":1})
        self.assertEqual(data["importDraft"],{"origin":"imported","relations":1,"repeats":10,"count":1})
        self.assertEqual(data["activity"]["counts"],{"export":1,"retry":1,"regeneration":1,"edited_save":1})
        self.assertEqual(data["activity"]["duplicateActivity"],10)
        result=_result(rows,auth)
        for name in ("actual_manual","actual_import","actual_text","actual_personal"):
            r=rows[name]["record"]
            self.assertEqual(r["provenance"]["pairing"],"unpaired")
            self.assertEqual(r["consent"]["purposes"],["local_review"])
            self.assertFalse(r["consent"]["rights_confirmed"])
            self.assertEqual(_entry(result,rows[name])["reason"],
                             "lifecycle_unavailable" if name=="actual_import" else "provenance_binding_unavailable")
        for name in ("manual_draft","import_draft","activity","ai_original","review_only_fragment","history_pretender"):
            self.assertEqual(_entry(result,rows[name])["primary"],"excluded")
            self.assertEqual(_entry(result,rows[name])["eligible_tasks"],[])

    def test_exact_manifest_counts_group_and_dedup(self):
        data,fixture,rows,auth=matrix()
        result=_result(rows,auth)
        report=result["report"]
        self.assertEqual(report["inputs"],15)
        self.assertTrue(report["reconciles"])
        self.assertEqual(report["primary_dispositions"],{"admitted":3,"duplicate":1,"quarantined":5,"excluded":6,"ai_only":0})
        self.assertEqual(_eligible(result),{"timing_only":1,"text_only":1,"acoustic_timing":0,"acoustic_text":0,"human_preference":0,"personal_style":1})
        self.assertEqual(report["tasks"]["timing_only"]["agreement_groups"],1)
        self.assertEqual(report["tasks"]["timing_only"]["eligible_recording_groups"],1)
        self.assertEqual(_entry(result,rows["simulated_import"])["primary"],"duplicate")
        self.assertEqual(_entry(result,rows["missing_producer"])["reason"],"producer_unverified")
        self.assertEqual(result,a.build_manifest(list(reversed(list(rows.values()))),auth))
        self.assertFalse(a.recheck_before_use(result,list(rows.values()),auth)["use_authorized"])

    def test_scope_independence_no_actual_acoustic(self):
        data,fixture,rows,auth=matrix()
        self.assertEqual(set(rows["simulated_text"]["record"]["payload"]),{"text"})
        self.assertEqual(set(rows["simulated_manual"]["record"]["payload"]),{"timing"})
        result=_result(rows,auth)
        for name,task in (("simulated_manual","acoustic_timing"),("simulated_text","acoustic_text")):
            self.assertEqual(_entry(result,rows[name])["tasks"][task]["reason"],"acoustic_evidence_missing")
        self.assertEqual(_entry(result,rows["simulated_personal"])["eligible_tasks"],["personal_style"])
        auth["personal_authorized"]=False
        result=_result(rows,auth)
        self.assertEqual(_eligible(result)["personal_style"],0)
        self.assertEqual(_eligible(result)["timing_only"],1)
        auth["research_authorized"]=False
        self.assertEqual(sum(_eligible(_result(rows,auth)).values()),0)

    def test_actual_f3_local_queue_duplicate_and_withdrawal(self):
        # Actual #100 local queue, isolated store and actual UI-produced F0
        # envelope. Different synthetic job ID; not part of public digest.
        from tempfile import TemporaryDirectory
        from aegisub_ai.backend.store import Store
        from aegisub_ai.backend.feedback_queue import FeedbackQueue, FeedbackConflict
        from aegisub_ai.feedback.ingestion import prepare_submission, IngestionInvalid
        with TemporaryDirectory() as td:
            store=Store(Path(td).resolve()/"service")
            job,path=store.allocate()
            data=producer(job)
            store.enqueue(job,"subtitles",{"mode":"align_romaji","track":1})
            with store.connect() as con:
                con.execute("UPDATE jobs SET status='succeeded' WHERE id=?",(job,))
            (path/"artifacts"/"result.json").write_text(json.dumps(data["original"]),encoding="utf-8")
            (path/"result_manifest.json").write_text(json.dumps({"artifacts":[{"name":"result.json"}]}),encoding="utf-8")
            queue=FeedbackQueue(store)
            manual,imported,text,personal=data["localEvents"]
            receipt,created=queue.submit(job,manual)
            self.assertTrue(created)
            self.assertEqual(receipt["state"],"confirmed-local")
            self.assertFalse(queue.submit(job,manual)[1])
            # Same corrected timing relation through import cannot make
            # another local active receipt, even with a distinct event ID.
            with self.assertRaises(FeedbackConflict):
                queue.submit(job,imported)
            self.assertTrue(queue.submit(job,text)[1])
            self.assertTrue(queue.submit(job,personal)[1])
            self.assertEqual(len(queue.list(job)["items"]),3)
            with self.assertRaises(IngestionInvalid):
                prepare_submission(manual)
            withdrawn=queue.withdraw(job,manual["event_id"])
            self.assertEqual(withdrawn["state"],"withdrawn")
            self.assertFalse(withdrawn["active"])
            self.assertEqual(withdrawn["scopes"],[])
            self.assertEqual(len(queue.list(job)["items"]),3)
            self.assertTrue((path/"artifacts"/"result.json").exists())

    def test_incompatible_acoustic_scope_and_clock_fail_closed(self):
        _,fixture,rows,auth=matrix()
        row=rows["simulated_manual"]
        # Hypothetical descriptor only. A waveform, unapproved feature or
        # compatible-looking receipt is not evidence from the CL08 prototype.
        event=auth["events"][row["event_id"]]
        b=event["binding"];clock=b["source_clock"]
        receipt=canonical_digest({"fixture":"hypothetical-unavailable-feature"})
        extractor=canonical_digest({"fixture":"synthetic-extractor"})
        def desc(**kwargs):
            return {"kind":"features","receipt":receipt,"authorized":True,"clock":deepcopy(clock),
                    "extractor_receipt":extractor,"frame_origin_cs":0,"frame_step_cs":2,
                    "frames":100,**kwargs}
        auth["extractors"][extractor]={"frame_step_cs":2}
        b["acoustic"]=desc(kind="waveform_preview")
        result=_result(rows,auth)
        self.assertEqual(_entry(result,row)["tasks"]["acoustic_timing"]["reason"],"waveform_not_acoustic_evidence")
        b["acoustic"]=desc()
        self.assertEqual(_entry(_result(rows,auth),row)["tasks"]["acoustic_timing"]["reason"],"acoustic_scope_or_receipt_missing")
        # Independently simulated scope still cannot excuse incompatible
        # clock or missing coverage; no descriptor from actual CL08 is minted.
        row["record"]["consent"]["scopes"].append("features")
        row["record"]["payload"]["features"]={"sha256":receipt}
        validate_record(row["record"])
        event.update(record=deepcopy(row["record"]),body_receipt=canonical_digest(row["record"]))
        b["acoustic"]=desc(clock={**clock,"audio_track":0})
        self.assertEqual(_entry(_result(rows,auth),row)["tasks"]["acoustic_timing"]["reason"],"acoustic_clock_mismatch")
        b["acoustic"]=desc(frame_step_cs=3)
        self.assertEqual(_entry(_result(rows,auth),row)["tasks"]["acoustic_timing"]["reason"],"feature_clock_incompatible")
        b["acoustic"]=desc()
        result=_result(rows,auth)
        self.assertEqual(_entry(result,row)["tasks"]["acoustic_timing"]["reason"],"feature_coverage_insufficient")
        self.assertEqual(_eligible(result)["acoustic_timing"],0)

    def test_actual_cl06_cl07_reverify_and_dedup_before_admission(self):
        data,fixture,rows,auth=matrix()
        ref,req,pa,receipt,ledger,review=fixture
        self.assertFalse(receipt["consent_granted"])
        self.assertEqual(receipt["source_clock"],receipt["reference_clock"])
        self.assertEqual(receipt["audio_track"],1)
        self.assertEqual(_project(data,fixture,confirmed=False)["reason"],"approval_missing_or_stale")
        bad=deepcopy(pa);bad["media"][req["media_evidence_id"]]["observed_track"]=0
        self.assertNotEqual(verify_pair(req,bad)["status"],"verified")
        self.assertEqual(review_reference(data["source"],ref,req,bad,receipt,ledger)["status"],"blocked")
        # CL07 producer boundary independently rejects overlap with manual
        # reservation before F5; F5 also defensively deduplicates simultaneous
        # approved fixture events (the baseline matrix).
        led=deepcopy(ledger)
        led["entries"].append({"workflow":"manual_save","recording_family":receipt["recording_family"],
            "source_revision":receipt["source_revision"],"audio_track":receipt["audio_track"],
            "source_indices":[0],"event_receipt":canonical_digest(data["localEvents"][0])})
        review2=review_reference(data["source"],ref,req,pa,receipt,led)
        rel=next(r for r in review2["relations"] if r["source_indices"]==[0])
        self.assertFalse(rel["approval_available"])
        result=_project(data,(ref,req,pa,receipt,led,review2),selection=("timing",))
        self.assertEqual(result["status"],"blocked")
        self.assertEqual(result["fragments"],[])

    def test_actual_cl08_no_go_even_with_toy_capture(self):
        result=acoustic.experiment()
        self.assertEqual(result["off"]["stored_bytes"],0)
        self.assertEqual(result["on-demand"]["stored_bytes"],0)
        self.assertFalse(result["bounded"]["support_pass"])
        self.assertEqual(result["bounded"]["matched"],7)
        # Opt into the isolated nonmusical toy only. It may support its own
        # transient detector, not this fixture's independently paired stream.
        store=acoustic.SyntheticStore()
        project=uid(17)
        token=store.opt_in(project,"transients",1,explicit=True,rights=True,scope=acoustic.SCOPE,
                           purpose=acoustic.PURPOSE,destination="local_only")
        key=store.capture(project,"transients",acoustic.WINDOWS,token=token,start=2,now=3)["artifact"]
        self.assertIsNotNone(store.read(key,project,"transients",3))
        self.assertIsNone(store.dependent(key,project,"transients",3,pairing_verified=False))
        self.assertTrue(store.withdraw(token,project))
        self.assertEqual(store.usage()["bytes"],0)
        _,_,rows,auth=matrix()
        self.assertEqual(_eligible(_result(rows,auth))["acoustic_timing"],0)

    def test_conflicting_import_targets_quarantine_and_withdrawal_rebuild(self):
        data,fixture,rows,auth=matrix()
        first=_result(rows,auth)
        # Alternate imported target produced by actual CL07 with fresh receipt.
        ref=deepcopy(data["corrected"]);ref["lines"][0]["end_cs"]+=5;ref["lines"][0]["units"][-1]["end_cs"]+=5
        alt=_review(data,ref)
        fragment=_project(data,alt,selection=("timing",))["fragments"][0]["fragment"]
        rows["simulated_import"]=_research_fixture(auth,12,"imported_replacement",data,alt[3],fragment,(0,2))
        result=_result(rows,auth)
        self.assertEqual(_eligible(result)["timing_only"],0)
        self.assertEqual(result["report"]["tasks"]["timing_only"]["conflict_groups"],1)
        self.assertEqual(_entry(result,rows["simulated_manual"])["primary"],"quarantined")
        self.assertEqual(_entry(result,rows["simulated_import"])["primary"],"quarantined")
        self.assertTrue(a.recheck_before_use(first,list(rows.values()),auth)["manifest_stale"])
        _withdraw(auth,rows["simulated_import"])
        self.assertEqual(_eligible(_result(rows,auth))["timing_only"],1)

    def test_withdraw_duplicate_and_supersession_no_stale_use(self):
        data,fixture,rows,auth=matrix()
        first=_result(rows,auth)
        _withdraw(auth,rows["simulated_manual"])
        replacement=_result(rows,auth)
        self.assertEqual(_entry(replacement,rows["simulated_import"])["eligible_tasks"],["timing_only"])
        check=a.recheck_before_use(first,list(rows.values()),auth)
        self.assertTrue(check["manifest_stale"])
        self.assertEqual((check["removed_task_targets"],check["added_task_targets"]),(1,1))
        self.assertFalse(check["use_authorized"])
        # Explicit supersession with exact same source lineage and new revision.
        data,fixture,rows,auth=matrix()
        first=_result(rows,auth)
        _withdraw(auth,rows["simulated_import"])
        ref=deepcopy(data["corrected"]);ref["lines"][0]["end_cs"]+=5;ref["lines"][0]["units"][-1]["end_cs"]+=5
        alt=_review(data,ref)
        fragment=_project(data,alt,selection=("timing",))["fragments"][0]["fragment"]
        old=rows["simulated_manual"]["event_id"]
        rows["superseded_child"]=_research_fixture(auth,16,"manual_save",data,alt[3],fragment,(0,2),parents=(old,))
        auth["events"][old].update(active=False,superseded_by=rows["superseded_child"]["event_id"])
        final=_result(rows,auth)
        self.assertEqual(_entry(final,rows["simulated_manual"])["reason"],"superseded")
        self.assertEqual(_entry(final,rows["superseded_child"])["eligible_tasks"],["timing_only"])
        self.assertTrue(a.recheck_before_use(first,list(rows.values()),auth)["manifest_stale"])
        _withdraw(auth,rows["simulated_manual"])
        final=_result(rows,auth)
        self.assertEqual(_entry(final,rows["superseded_child"])["reason"],"ancestor_revoked")
        self.assertEqual(_eligible(final)["timing_only"],0)


if __name__=="__main__":
    print(json.dumps(summary(),sort_keys=True))
