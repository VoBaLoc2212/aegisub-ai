import hashlib
import tempfile
from copy import deepcopy
from pathlib import Path
import unittest

from aegisub_ai.lyrics import v43_protocol as protocol


def h(value):
    return hashlib.sha256(str(value).encode()).hexdigest()


def row(i,group,split="train",scope="timing_and_recognition"):
    return dict(id=str(i),group=group,split=split,scope=scope,
                audio=h(f"audio{i}"),labels=h(f"labels{i}"))


def fixtures():
    return [row(1,"familyA"),row(2,"familyA"),row(3,"familyB"),
            row(4,"familyC"),row(5,"familyD"),row(6,"familyE","train","recognition_only"),
            row(7,"familyV","validation"),row(8,"familyT","test")]


class ProtocolTests(unittest.TestCase):
    def test_grouped_fold_deterministic_and_weak_excluded(self):
        rows=fixtures()
        a=protocol.grouped_manifest(rows)
        b=protocol.grouped_manifest(list(reversed(rows)))
        self.assertEqual(a,b)
        self.assertEqual(a["train_pairs"],6)
        self.assertEqual(a["train_groups"],5)
        self.assertEqual(sum(v["timing_pairs"] for v in a["folds"]),5)
        self.assertEqual(sum(v["recognition_only_pairs"] for v in a["folds"]),1)
        groups=[g for v in a["folds"] for g in v["groups"]]
        self.assertEqual(len({g["group"] for g in groups}),5)
        self.assertEqual(len(next(g for g in groups if g["group"]=="familyA")["pairs"]),2)
        self.assertTrue(all(g["group"] not in ("familyV","familyT") for g in groups))
        self.assertTrue(protocol.validate_folds(a,rows))

    def test_cross_split_group_and_duplicate_audio_rejected(self):
        rows=fixtures()
        for bad in ([*rows,row(9,"familyA","test")],
                    [*rows,row(9,"familyV","train")],
                    [*rows,row(1,"familyNew")],
                    [*rows,dict(row(9,"familyNew"),audio=rows[0]["audio"])],
                    [*rows,row(9,"familyNew","validation","recognition_only")]):
            with self.assertRaises(ValueError):
                protocol.grouped_manifest(bad)

    def test_changed_fold_membership_rejected(self):
        rows=fixtures()
        got=protocol.grouped_manifest(rows)
        altered=deepcopy(got)
        altered["folds"][0]["groups"].append(deepcopy(altered["folds"][1]["groups"][0]))
        with self.assertRaises(ValueError):
            protocol.validate_folds(altered,rows)

    def test_stale_receipt_hash_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"metadata.json"
            p.write_bytes(b"{}")
            pins={"fake":hashlib.sha256(b"{}").hexdigest()}
            protocol.verify_pins(pins,lambda _:p)
            p.write_bytes(b'{"changed":true}')
            with self.assertRaises(ValueError):
                protocol.verify_pins(pins,lambda _:p)

    def test_external_protocol_digest_and_definition_immutable(self):
        folds=protocol.grouped_manifest(fixtures())
        pins={"synthetic":h("pinned")}
        obj=dict(input_receipts=pins,fold_manifest_sha256=protocol.digest(folds),
                 decision_protocol=protocol.protocol_definition())
        def receipt(p,f):
            return dict(schema_version=1,protocol_sha256=protocol.digest(p),fold_manifest_sha256=protocol.digest(f))
        original=receipt(obj,folds)
        expected=protocol.digest(obj)
        self.assertTrue(protocol.verify_bundle(obj,folds,original,expected,current_pins=pins))
        changed=deepcopy(obj)
        changed["decision_protocol"]["policies"]["end_guards"]["EP-B5"]["max_abs_delta_cs"]=20
        with self.assertRaises(ValueError):
            protocol.verify_bundle(changed,folds,receipt(changed,folds),expected,current_pins=pins)
        with self.assertRaises(ValueError):
            protocol.verify_bundle(changed,folds,receipt(changed,folds),protocol.digest(changed),current_pins=pins)
        with self.assertRaises(ValueError):
            protocol.verify_bundle(obj,folds,original,expected,current_pins={"synthetic":h("stale")})

    def test_matrix_has_finite_budget_and_no_test(self):
        d=protocol.protocol_definition()
        self.assertEqual(d["max_validation_replay_stages"],7)
        self.assertEqual(d["max_validation_total_attempts"],14)
        self.assertEqual(d["max_registered_replay_rows"],28)
        self.assertEqual(d["policies"]["search"]["returned_n"],3)
        self.assertEqual(d["policies"]["end_guards"]["EP-B5"]["max_abs_delta_cs"],16)
        self.assertEqual(d["policies"]["end_guards"]["EP-B4"]["threshold"],".05")
        self.assertTrue(all("test" not in k for k in d["stage_matrix"]))
        for value in protocol.MODEL_RECEIPTS.values():
            protocol.require_sha(value)

    def test_append_only_attempt_and_failure_only_retry(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);s="68-endpoint";v=h("protocol");src=h("source");inp=h("input")
            a=protocol.begin_attempt(p,s,v,src,inp,"initial")
            self.assertEqual(a["attempt"],1)
            with self.assertRaises(ValueError):
                protocol.begin_attempt(p,s,v,src,inp,"unresolved")
            protocol.finish_attempt(p,s,1,v,"technical_failure",False,None,"preflight")
            with self.assertRaises(FileExistsError):
                protocol.finish_attempt(p,s,1,v,"complete",True,h("fake"),"overwrite")
            with self.assertRaises(ValueError):
                protocol.begin_attempt(p,s,v,src,h("changed"),"not immutable")
            a=protocol.begin_attempt(p,s,v,h("technical_fix"),inp,"bounded retry")
            self.assertEqual(a["attempt"],2)
            self.assertIsNotNone(a["previous_attempt_result_sha256"])
            protocol.finish_attempt(p,s,2,v,"complete",True,h("aggregate"),"measured")
            with self.assertRaises(ValueError):
                protocol.begin_attempt(p,s,v,src,inp,"third")

    def test_score_or_any_usable_outcome_forbids_retry(self):
        for status,accessed in (("complete",True),("technical_failure",True),("blocked",False)):
            with tempfile.TemporaryDirectory() as d:
                p=Path(d);s="67-control";v=h("protocol");src=h("source");inp=h("input")
                protocol.begin_attempt(p,s,v,src,inp,"initial")
                protocol.finish_attempt(p,s,1,v,status,accessed,h("aggregate"),"result")
                with self.assertRaises(ValueError):
                    protocol.begin_attempt(p,s,v,src,inp,"retry forbidden")

    def test_offline_stage_no_retry_and_explicit_defer(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);v=h("protocol");src=h("source");inp=h("input")
            protocol.defer_stage(p,"71-EP-B4",v,"deferred","no supporting evidence")
            with self.assertRaises(ValueError):
                protocol.begin_attempt(p,"71-EP-B4",v,src,inp,"not allowed")
            protocol.begin_attempt(p,"65-coverage",v,src,inp,"offline")
            protocol.finish_attempt(p,"65-coverage",1,v,"technical_failure",False,None,"missing artifact")
            with self.assertRaises(ValueError):
                protocol.begin_attempt(p,"65-coverage",v,src,inp,"retry")


if __name__=="__main__":
    unittest.main()
