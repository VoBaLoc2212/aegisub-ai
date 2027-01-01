"""Writer-shaped synthetic tests for #72; never load real outcomes."""
import io
from contextlib import redirect_stderr
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch

from aegisub_ai.lyrics import v43_evidence_audit as a
from aegisub_ai.lyrics import v43_scoring as sc
from aegisub_ai.lyrics import v43_protocol as vp
from aegisub_ai.lyrics.v43_fixed_tails import paired_summary

SHA="a"*64
BASE=deepcopy(vp.BASELINE)
ENDPOINT={**BASE,"errors":1934,"check":161,"hit100":4355,"hit50":3883,
          "severe_unchecked":17,"unchecked":4393,"unchecked_misses":865,"review_units":1656,"output_units":6049}
SPLIT={**BASE,"errors":1944,"check":184,"lines":588,"hit100":4354,
       "severe_unchecked":19,"unchecked":4350,"unchecked_misses":841,"review_units":1704,"output_units":6054}


def ledger_pair(stage="68-endpoint", n=1, previous=None,status="complete",usable=True):
    s=dict(schema_version=1,stage=stage,attempt=n,protocol_sha256=a.PROTOCOL_SHA,
           source_receipt_sha256=SHA,input_receipt_sha256=SHA,planned_rows=vp.STAGES[stage]["rows"],
           reason="synthetic",previous_attempt_result_sha256=vp.digest(previous) if previous else None)
    r=dict(schema_version=1,stage=stage,attempt=n,protocol_sha256=a.PROTOCOL_SHA,status=status,
           usable_outcome_accessed=usable,artifact_sha256=SHA if status=="complete" else None,
           reason="synthetic",started_sha256=vp.digest(s))
    return {f"{n:02}-start.json":s,f"{n:02}-result.json":r}


def historical():
    # Exercise #63 writer, 52 actual of 11 distinct vectors + 12 oracle.
    # These are synthetic structural copies, not measured outcomes.
    counts=[BASE,ENDPOINT,SPLIT]+[{**BASE,"errors":1980+i} for i in range(8)]
    rows=[]
    for i in range(52):
        n=counts[i%11];variant="split_merge" if i%11==2 else "endpoint" if i%11==1 else "synthetic"
        issue=43 if i%11 in (1,2) else 40
        ident="boundary:"+variant if i in (1,2) else f"row-{i}"
        q=sc.score_counts(BASE,n,fixed_windows=not(issue==43 and variant=="split_merge"),stage_admissible=False)
        rows.append(dict(id=ident,issue=issue,kind="actual_full_validation",arm="synthetic",
                         variant=variant,mode="none",counts=n,stage_admissible=False,
                         gates=q["quality"]["exact_gates"],legacy_gates=q["quality"]["legacy_gates"],
                         quality_eligible=q["quality"]["eligible"],metrics=sc.ev.metrics(n),regression_candidate=False))
    rows.extend(dict(id=f"oracle-{i}",issue=41,kind="oracle_only",regression_candidate=False) for i in range(12))
    h=dict(schema_version=1,split="validation",validation_songs=12,test_scored=False,production_changed=False,
           reference_denominators=sc.REFERENCE_DENOMINATORS,baseline_counts=BASE,rows=rows,
           decision=dict(eligible_count=0,status="retain_stable"))
    b=dict(schema_version=1,split="validation",validation_songs=12,test_scored=False,production_changed=False,
           e0_parity=True,variants=dict(baseline=dict(counts=BASE)))
    for name,idx in (("endpoint",1),("split_merge",2)):
        b["variants"][name]=dict(counts=counts[idx],decision=dict(quality_gates=rows[idx]["legacy_gates"],eligible=False))
    return h,b,sc.historical_reproduction(h,b)


def workload(c):
    return {**sc.aggregate_workload(c),"duration_cs":150000,"unique_flagged_duration_cs":c["check"]*10}


def paired_stub(score):
    # Match writer shape. Statistical tests below exercise the real scorer.
    metrics={}
    for key in sc.ALL_SPECS:
        full=(score["metrics"] if key in sc.METRIC_SPECS else score["workload"]["metrics"])[key]
        summary=dict(pairs_total=12,pairs_defined=12,undefined=0,better=0,same=12,worse=0,
                     mean_improvement=0.,mean_improvement_exact="0")
        metrics[key]=dict(full_comparison=full,macro_song=summary,bootstrap=dict(replicates=2000,
            defined_replicates=2000,percentile_95_improvement=[0.,0.]),
            leave_one_group_out={**summary,"groups":12,"minimum":0.,"maximum":0.})
    return dict(available=True,songs=12,groups=12,seed=931,bootstrap_replicates=2000,metrics=metrics)


def endpoint_fixture():
    rows={}
    for name,counts in (("B0",BASE),("B1",{**BASE,"errors":1940}),("B2",BASE),("B3",ENDPOINT)):
        work=workload(counts)
        row=dict(counts=counts,workload=work,stage_ratio=1.,operations={})
        if name!="B0":
            row["shared_score"]=sc.score_counts(BASE,counts,fixed_windows=True,base_workload=workload(BASE),
                                                new_workload=work,stage_admissible=False)
            row["paired_uncertainty"]=paired_stub(row["shared_score"])
        rows[name]=row
    return dict(schema_version=1,split="validation",validation_songs=12,B0_B3_parity=True,
                variants=rows,paired_integer_effects={},test_scored=False,production_changed=False,model_retrained=False)


def tails_fixture():
    row=dict(old=10,new=10,delta_abs=0,delta_signed=0,final_displacement_cs=0,
             crossed_matched_annotation=0,reached_matched_annotation=0,left_matched_annotation=0,
             crossed_foreign=0,touched_foreign_after_move=0,crossed_foreign_events=0)
    fixed=paired_summary([row]*349,349)
    return dict(schema_version=1,split="validation",validation_songs=12,reference_total=363,
        fixed_baseline_pairs=349,paired_evidence_complete=True,test_scored=False,production_changed=False,
        new_inference=False,historical_B0_B3_rematched_parity=True,independent_B0_B3_event_parity=True,
        independent_all_variant_rematched_parity=True,end_only_risk_strata={},
        guard_risk_support={g:dict(supported=False,reason="synthetic") for g in ("EP-B4","EP-B5")},
        variants={m:dict(fixed={"start":fixed,"end":fixed},rematched={},rematch_churn={},endpoint_events={}) for m in a.MODELS})


def rewrite_fixture(arm):
    e=vp.protocol_definition()["expected_diagnostic_counts"][arm]
    c=dict(phrases=507,matches=131,reference_chars=3773,incumbent_edits=482,erroneous_incumbents=92,
           survivors=e["survivors"],surviving_edits=e["surviving_oracle"],structural_edits_upper_bound=1)
    legal=dict(sparse=e["survivors"]-e["sparse_failures"],union=e["legal_union"],aligned=1)
    live={m:dict(legal=n,rejected=c["survivors"]-n) for m,n in legal.items()}
    m={name:dict(legal_edits=475,eligible_edits=482,legal_exact=e["exact_legal"],
                 mapping_loss=475-c["surviving_edits"]) for name in legal}
    return dict(arm=arm,split="validation",historical_parity=True,trained=False,production_changed=False,
                test_scored=False,counts=c,matched=m,live=live,baseline_counts=BASE,
                opportunity={k:{"synthetic":r["mapping_loss"]} for k,r in m.items()})


class EvidenceAuditTests(unittest.TestCase):
    def test_ledger_attempt_and_defer(self):
        stage="68-endpoint";r=ledger_pair(stage)
        self.assertEqual(a.validate_stage(stage,r,a.PROTOCOL_SHA)["status"],"complete")
        stage="67-control";d=dict(schema_version=1,stage=stage,protocol_sha256=a.PROTOCOL_SHA,
            status="deferred",reason="prerequisite blocked",planned_rows=vp.STAGES[stage]["rows"])
        self.assertEqual(a.validate_stage(stage,{"00-disposition.json":d},a.PROTOCOL_SHA)["attempts"],[])
        for mutation in ("planned_rows","protocol_sha256","previous_attempt_result_sha256"):
            bad=deepcopy(r);bad["01-start.json"][mutation]="wrong"
            with self.assertRaises(ValueError):a.validate_stage("68-endpoint",bad,a.PROTOCOL_SHA)

    def test_technical_retry_chain_and_budget(self):
        p=ledger_pair(status="technical_failure",usable=False)
        p.update(ledger_pair(n=2,previous=p["01-result.json"]))
        self.assertEqual(len(a.validate_stage("68-endpoint",p,a.PROTOCOL_SHA)["attempts"]),2)
        bad=deepcopy(p);bad["01-result.json"]["usable_outcome_accessed"]=True
        with self.assertRaises(ValueError):a.validate_stage("68-endpoint",bad,a.PROTOCOL_SHA)
        p=ledger_pair("65-coverage",status="technical_failure",usable=False)
        p.update(ledger_pair("65-coverage",n=2,previous=p["01-result.json"]))
        with self.assertRaises(ValueError):a.validate_stage("65-coverage",p,a.PROTOCOL_SHA)

    def test_source_exact_vs_normalized(self):
        self.assertEqual(a._source_evidence(b"a\r\n",a._sha_bytes(b"a\r\n")),"exact")
        self.assertEqual(a._source_evidence(b"a\n",a._sha_bytes(b"a\r\n")),"normalized_reconstruction")
        self.assertIsNone(a._source_evidence(b"b\n",a._sha_bytes(b"a\r\n")))
        with self.assertRaises(ValueError):a.relative("../outside")
        with self.assertRaises(ValueError):a.receipt_map([dict(path="f",sha256=SHA)]*2)

    def test_input_manifest_never_hashes_opaque_data(self):
        obj={"stage":"63-scorer","files":[dict(path="outputs/private.pt",sha256=SHA),
            dict(path=a.AGG_HIST.as_posix(),sha256=sc.HISTORICAL_SHA)]}
        with patch.object(a,"verify_file") as spy:
            got=a.verify_inputs("63-scorer",obj,{}, {}, {})
            spy.assert_called_once_with(a.AGG_HIST.as_posix(),sc.HISTORICAL_SHA)
        self.assertEqual(got["counts"]["other_input_receipt_only"],1)
        obj["files"][1]["sha256"]=SHA
        with self.assertRaises(ValueError):a.verify_inputs("63-scorer",obj,{},{},{})
        with self.assertRaises(ValueError):a.verify_inputs("63-scorer",{**obj,"split":"test"},{},{},{})

    def test_coverage_receipt_shape_label_guard(self):
        identity={"x":dict(id="001",split="validation",labels=SHA)}
        p={"holdout_snapshot_sha256":{"validation":SHA}}
        obj=dict(stage="65-coverage",split="validation",validation_identity_sha256=SHA,
            labels={"001":dict(path="outputs/validation/001.labels.jsonl",sha256=SHA,expected_sha256=SHA)},
            historical={"control":{},"expanded":{}})
        with patch.object(a,"verify_file",side_effect=AssertionError("opaque bytes")):
            self.assertEqual(a.verify_inputs("65-coverage",obj,p,identity,{})["counts"]["label_metadata_identity_only"],1)
        obj["labels"]["001"]["sha256"]="b"*64
        with self.assertRaises(ValueError):a.verify_inputs("65-coverage",obj,p,identity,{})

    def test_zero_denominator_duplicate_exact_vectors(self):
        empty={**BASE,"lines":0,"check":0,"unchecked":0,"unchecked_misses":0,"severe_unchecked":0,
               "review_units":0,"output_units":0}
        result=a.vector_census([dict(row="a",counts=empty),dict(row="b",counts=empty)])
        self.assertEqual((result["rows"],result["duplicates"],result["distinct_vectors"]),(2,1,1))
        self.assertIsNone(result["groups"][0]["vector"][1])
        self.assertIsNone(result["groups"][0]["vector"][4])

    def test_unequal_song_lengths_and_single_group_dominance(self):
        old=[dict(song_id="x",group_id="g1",numerator=40,denominator=1000),
             dict(song_id="y",group_id="g2",numerator=1,denominator=10)]
        new=[{**old[0],"numerator":20},{**old[1],"numerator":2}]
        r=sc.paired_ratio_uncertainty(old,new)["metrics"]["ratio"]
        self.assertGreater(r["full_comparison"]["improvement"],0)
        self.assertLess(r["macro_song"]["mean_improvement"],0)
        self.assertLess(r["leave_one_group_out"]["minimum"],0)
        self.assertGreater(r["leave_one_group_out"]["maximum"],0)
        self.assertFalse(sc.paired_ratio_uncertainty(None,None)["available"])

    def test_writer_shaped_actual_and_tail_analysis(self):
        hist,boundary,prev=historical();endpoint=endpoint_fixture();tail=tails_fixture()
        result=a.actual_analysis(hist,prev,boundary,endpoint,tail,dict(validation_groups=12))
        self.assertEqual(result["combined_actual_vectors"]["rows"],56)
        self.assertEqual(result["historical"]["census"]["distinct_vectors"],11)
        self.assertFalse(result["endpoints"]["B3"]["score"]["candidate_eligible"])
        self.assertEqual(result["endpoints"]["B2"]["paired"]["verification"].split(":")[0],"Existing approved #68 aggregate")
        bad=deepcopy(endpoint);bad["variants"]["B1"]["paired_uncertainty"]["metrics"]["cer"]["full_comparison"]["improvement"]=777
        with self.assertRaises(ValueError):a.actual_analysis(hist,prev,boundary,bad,tail,dict(validation_groups=12))
        bad=deepcopy(tail);bad["variants"]["B2"]["fixed"]["end"]["measured_pairs"]-=1
        with self.assertRaises(ValueError):a.actual_analysis(hist,prev,boundary,endpoint,bad,dict(validation_groups=12))

    def test_writer_shaped_rewrite_diagnostics(self):
        for arm in ("control","expanded"):
            obj=rewrite_fixture(arm)
            report=a.rewrite_analysis(obj,arm)
            self.assertTrue(report["target_not_reached_even_optimistically"])
            self.assertEqual(report["optimistic_legal_edits"],474)
            obj["matched"]["sparse"]["legal_edits"]=474
            with self.assertRaises(ValueError):a.rewrite_analysis(obj,arm)

    def test_no_outcome_before_open_ledger(self):
        with patch.object(a.vp,"load_canonical",side_effect=FileNotFoundError("no ledger")), \
             patch.object(a,"read_verified",side_effect=AssertionError("outcome read")):
            with self.assertRaises(FileNotFoundError):a.run(a.PROTOCOL_SHA)
        with patch.object(a,"run",side_effect=AssertionError("test accepted")),redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):a.main(["run","--protocol-sha256",a.PROTOCOL_SHA,"--split","test"])


if __name__=="__main__":
    unittest.main()
