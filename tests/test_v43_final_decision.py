"""Synthetic final-decision guard, receipt and tie-order regressions."""
import io
import unittest
from contextlib import redirect_stderr
from copy import deepcopy
from unittest.mock import Mock,patch

from aegisub_ai.lyrics import v43_final_decision as d
from aegisub_ai.lyrics import v43_scoring as s
from aegisub_ai.lyrics import v43_protocol as vp


BASE=dict(errors=1978,chars=11786,check=158,lines=507,hit100=4361,units=5920,
          severe_unchecked=18,unchecked=4431,unchecked_misses=877,reference_lines=363,
          review_units=1635,output_units=6066)


def work(counts,union=20000):
    return {**s.aggregate_workload(counts),"duration_cs":120000,
            "unique_flagged_duration_cs":union}


def candidate(ident,**changes):
    counts={**BASE,"errors":1900,**changes}
    score=s.score_counts(BASE,counts,base_workload=work(BASE),new_workload=work(counts,19000))
    return dict(row_id=ident,kind="actual_intervention",registered_candidate_stage=True,
                receipt_complete=True,required_branch_gates=["legal","harm"],
                branch_gates={"legal":True,"harm":True},score=score,
                scope_reason="registered synthetic intervention")


def writer_ledger():
    ledger={};index={}
    for stage,files in d.LEDGER.items():
        common=dict(schema_version=1,stage=stage,protocol_sha256=d.PROTOCOL_SHA)
        if "00-disposition.json" in files:
            rows={"00-disposition.json":dict(**common,status="deferred",planned_rows=vp.STAGES[stage]["rows"])}
            attempts=[]
        else:
            start=dict(**common,attempt=1,planned_rows=vp.STAGES[stage]["rows"],
                       previous_attempt_result_sha256=None,
                       source_receipt_sha256=d.PINS[d.S72] if stage=="72-audit" else "a"*64,
                       input_receipt_sha256=d.PINS[d.I72] if stage=="72-audit" else "b"*64)
            result=dict(**common,attempt=1,status=d.STATUS[stage],started_sha256=vp.digest(start),
                        artifact_sha256=d.PINS[d.ARTIFACT[stage]] if stage in d.ARTIFACT else None,
                        usable_outcome_accessed=stage in d.ARTIFACT)
            rows={"01-start.json":start,"01-result.json":result}
            attempts=[dict(attempt=1,status=d.STATUS[stage],
                source_receipt_sha256=start["source_receipt_sha256"],input_receipt_sha256=start["input_receipt_sha256"],
                artifact_sha256=result["artifact_sha256"],usable_outcome_accessed=result["usable_outcome_accessed"])]
        ledger[stage]=rows
        if stage!="72-audit":
            index[stage]=dict(status=d.STATUS[stage],attempts=attempts,
                              registered_rows=vp.STAGES[stage]["rows"],ledger_receipts=d.LEDGER[stage])
    return ledger,{"evidence_index":{"stages":index}}


class FinalDecisionTests(unittest.TestCase):
    def test_exact_meaningful_threshold_equality(self):
        base={**BASE,"chars":1000,"errors":1}
        q=s._gate_result(base,{**base,"errors":0})
        self.assertTrue(q["meaningful_thresholds"]["cer"])
        self.assertTrue(q["legacy_conformance"])
        self.assertTrue(q["eligible"])

    def test_float_disagreement_blocks_actual_candidate(self):
        original=s.ev.eligibility
        def conflict(a,b):
            gates,_=original(a,b)
            return {**gates,"meaningful":False},False
        with patch.object(s.ev,"eligibility",side_effect=conflict):
            row=candidate("float")
            self.assertFalse(row["score"]["quality"]["legacy_conformance"])
            self.assertFalse(d.qualifying(row))
            self.assertEqual(d.choose([row])["status"],"retain-stable")

    def test_single_failed_safety_gate_and_failed_branch(self):
        r=candidate("check",check=159)
        self.assertFalse(r["score"]["quality"]["exact_gates"]["check_nonregression"])
        self.assertTrue(r["score"]["quality"]["exact_gates"]["meaningful"])
        self.assertFalse(d.qualifying(r))
        r=candidate("branch");r["branch_gates"]["harm"]=False
        self.assertFalse(d.qualifying(r))
        r=candidate("missing-branch");del r["branch_gates"]["harm"]
        self.assertFalse(d.qualifying(r))

    def test_changed_output_denominators_and_absolute_workload(self):
        counts={**BASE,"errors":1900,"lines":600,"check":160,
                "unchecked":4430,"unchecked_misses":870,"review_units":1636}
        q=s.score_counts(BASE,counts,fixed_windows=False,base_workload=work(BASE),new_workload=work(counts))
        self.assertEqual(q["metrics"]["check_pct"]["after"]["denominator"],600)
        self.assertEqual(q["metrics"]["unchecked_miss_pct"]["after"]["denominator"],4430)
        self.assertLess(q["metrics"]["check_pct"]["percentage_point_change"],0)
        self.assertEqual(q["metrics"]["check_pct"]["numerator_change"],2)
        self.assertFalse(q["workload"]["gates"]["check_nonregression"])

    def test_oracle_comparator_historical_cannot_false_positive(self):
        rows=[]
        for kind in ("oracle_only","shared_comparator","historical_actual","actual_attribution"):
            r=candidate(kind);self.assertTrue(d.qualifying(r));r["kind"]=kind
            rows.append(r)
            self.assertFalse(d.qualifying(r))
        choice=d.choose(rows)
        self.assertEqual(choice["status"],"retain-stable")
        self.assertIsNone(choice["selected"])
        self.assertEqual(choice["eligible_count"],0)

    def test_missing_receipt_and_workload_blocks(self):
        r=candidate("missing-receipt");r["receipt_complete"]=False
        self.assertFalse(d.qualifying(r))
        r=candidate("missing-workload")
        r["score"]=s.score_counts(BASE,{**BASE,"errors":1900})
        self.assertIsNone(r["score"]["workload"]["gates"]["flagged_duration_cs_nonregression"])
        self.assertFalse(d.qualifying(r))
        r=candidate("tampered-gates");r["score"]["new_counts"]["errors"]=2100
        self.assertFalse(d.qualifying(r))

    def test_prespecified_deterministic_tie_order(self):
        pairs=[
            (candidate("error-a",errors=1899),candidate("error-b",errors=1900,check=150)),
            (candidate("check-a",check=157),candidate("check-b",check=158,hit100=4400)),
            (candidate("joint-a",hit100=4370),candidate("joint-b",hit100=4369,severe_unchecked=16)),
            (candidate("severe-a",severe_unchecked=16),candidate("severe-b",severe_unchecked=17,unchecked_misses=800)),
            (candidate("ratio-a",unchecked_misses=870),candidate("ratio-b",unchecked_misses=871)),
            (candidate("a"),candidate("b")),
        ]
        for first,second in pairs:
            self.assertTrue(d.qualifying(first));self.assertTrue(d.qualifying(second))
            for rows in ([first,second],[second,first]):
                r=d.choose(rows)
                self.assertEqual(r["selected"],first["row_id"])
                self.assertEqual(r["status"],"separate-review-only")
                self.assertTrue(r["separate_owner_review_required"])
                self.assertFalse(r["automatic_regression"])

    def test_missing_allowlisted_receipt_no_private_path_access(self):
        with patch.object(d,"inside",side_effect=AssertionError("read private")):
            with self.assertRaisesRegex(ValueError,"allowlist"):
                d.verify_pin("outputs/private/model.pt")
            with self.assertRaisesRegex(ValueError,"approved"):
                d.read_pin(d.R47)
        missing=Mock();missing.is_file.return_value=False
        with patch.object(d,"inside",return_value=missing),patch.object(d,"sha256",side_effect=AssertionError("hashed absent")):
            with self.assertRaisesRegex(ValueError,"Missing required"):
                d.verify_pin(d.A72)

    def test_wrong_receipt_hash_fails_closed(self):
        path=Mock();path.is_file.return_value=True
        with patch.object(d,"inside",return_value=path),patch.object(d,"sha256",return_value="0"*64):
            with self.assertRaisesRegex(ValueError,"digest mismatch"):
                d.verify_pin(d.A68)

    def test_writer_shaped_prerequisite_ledger_and_missing_stage(self):
        ledger,audit=writer_ledger()
        self.assertTrue(d.verify_ledger(ledger,audit))
        incomplete=deepcopy(ledger);del incomplete["65-coverage"]
        with self.assertRaisesRegex(ValueError,"prerequisite stage"):
            d.verify_ledger(incomplete,audit)
        bad=deepcopy(ledger);bad["68-endpoint"]["01-result.json"]["started_sha256"]="1"*64
        with self.assertRaisesRegex(ValueError,"attempt chain"):
            d.verify_ledger(bad,audit)
        bad=deepcopy(ledger);bad["65-coverage"]["01-result.json"]["artifact_sha256"]="2"*64
        with self.assertRaisesRegex(ValueError,"Unexpected candidate artifact"):
            d.verify_ledger(bad,audit)

    def test_aggregate_receipt_lineage_mismatch(self):
        ledger,_=writer_ledger()
        start=ledger["64-control"]["01-start.json"]
        good=dict(split="validation",protocol_sha256=d.PROTOCOL_SHA,
                  source_receipt_sha256=start["source_receipt_sha256"],input_receipt_sha256=start["input_receipt_sha256"])
        d.stage_aggregate("64-control",good,ledger)
        with self.assertRaisesRegex(ValueError,"receipt mismatch"):
            d.stage_aggregate("64-control",{**good,"split":"test"},ledger)

    def test_event_f1_exact_and_undefined(self):
        self.assertEqual(d.event_f1(dict(tp=39,fp=61,fn=61)),d.Fraction(39,100))
        self.assertIsNone(d.event_f1(dict(tp=0,fp=0,fn=0)))

    def test_cli_refuses_frozen_split_before_action(self):
        with patch.object(d,"run",side_effect=AssertionError("ran")),redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
            d.main(["run","--protocol-sha256",d.PROTOCOL_SHA,"--split","test"])


if __name__=="__main__":
    unittest.main()
