"""Validate an archived synthetic KA09 final disposition (no evaluation or I/O).

This validates consistency of reported aggregate receipts. It does not
attest GitHub, run any candidate, open a dataset/model, or grant release.
"""
from math import isfinite

from .ka09_protocol import BASE_COMMIT, ISSUES, digest, rules

SCHEMA = "ka09-final-disposition-v1"
RECEIPTS = {"protocol":145, "ka01":146, "ka02":149, "ka03":151,
            "ka04":152, "ka05":153, "ka06":157, "ka07":155, "ka08":158}
PHASES = {134:"ka03",133:"ka04",138:"ka05",136:"ka06",135:"ka07",137:"ka08"}
SUMMARY_FALSE = ("real_data_accessed","real_audio_measured","actual_fit_performed",
                 "frozen_test_scored","weights_published","production_changed",
                 "actual_release_authorized")


class DispositionError(ValueError):
    """Fixed receipt field error only."""


def _need(ok, code):
    if not ok:
        raise DispositionError(code)


def _count(value):
    return type(value) is int and value >= 0


def _counts(values):
    return all(_count(x) for x in values)


def _sha(value, length):
    return type(value) is str and len(value)==length and all(c in "0123456789abcdef" for c in value)


def _level(row):
    ref,pred,matched=(row[k] for k in ("reference","predicted","matched"))
    _need(_counts((ref,pred,matched)) and ref>0 and matched<=min(ref,pred),"level_denominator")
    _need(row["unmatched_reference"]==ref-matched and
          row["extra_predictions"]==pred-matched,"matching_conservation")
    previous=None
    for key in ("hits50","hits100"):
        hits=row[key]
        _need(type(hits) is list and len(hits)==3 and _counts(hits) and
              max(hits)<=matched and hits[2]<=min(hits[:2]),"hit_counts")
        if previous is not None:
            _need(all(a<=b for a,b in zip(previous,hits,strict=True)),"inclusive_threshold_order")
        previous=hits
    error=row["absolute_error_ms"]
    _need(error["support"]==matched,"quantile_support")
    for key in ("start_q50_q90","end_q50_q90"):
        q=error[key]
        _need(type(q) is list and len(q)==2,"quantile_fields")
        if q==[None,None]:
            continue  # not archived/unsupported, never assumed zero
        _need(matched>0 and all(type(x) in (int,float) and isfinite(x) and x>=0 for x in q)
              and q[0]<=q[1],"quantile_values")


def _arm(arm):
    lines,units,work,execution=(arm[k] for k in ("lines","units","workload","execution"))
    _level(lines);_level(units)
    fields=("check","predicted_lines","review_units","predicted_units","severe_unchecked",
            "unchecked_misses","unchecked")
    _need(_counts(work[k] for k in fields),"workload_counts")
    _need(work["predicted_lines"]==lines["predicted"] and
          work["predicted_units"]==units["predicted"],"workload_denominators")
    _need(work["check"]<=work["predicted_lines"] and
          work["review_units"]<=work["predicted_units"] and
          work["unchecked"]==work["predicted_units"]-work["review_units"] and
          work["unchecked_misses"]<=work["unchecked"] and
          work["severe_unchecked"]<=work["predicted_lines"]-work["check"],"workload_conservation")
    _need(work["flagged_cs"] is None or _count(work["flagged_cs"]),"flagged_duration")
    jobs=[execution[k] for k in ("attempted","valid","expected_rejected","invalid","missing")]
    if jobs != [None]*5:
        _need(_counts(jobs) and jobs[0]==sum(jobs[1:]),"job_conservation")
    _need(execution["real_acoustic_runtime_ms"] is None,"invented_actual_runtime")
    fallback=execution.get("fusion_fallback")
    if fallback is not None:
        _need(_counts((fallback["numerator"],fallback["denominator"])) and
              fallback["numerator"]<=fallback["denominator"],"fallback_counts")


def _integration(receipts):
    _need(type(receipts) is dict and set(receipts)==set(RECEIPTS),"receipt_coverage")
    pending=[]
    for key,expected_pr in RECEIPTS.items():
        r=receipts[key]
        _need(r["pr"]==expected_pr and _sha(r["head"],40) and
              _count(r["workflow_run"]) and r["workflow_run"]>0,"receipt_identity")
        jobs=r["ci_jobs"]
        _need(type(jobs) is dict and set(jobs)=={"windows","ubuntu","adr"},"ci_job_coverage")
        integration=r["integration"]
        if integration=="merged":
            _need(_sha(r["merge_commit"],40) and all(v=="success" for v in jobs.values()) and
                  r["local_integrated"]=="success" and _count(r["completion_comment"]) and
                  r["completion_comment"]>0,"merged_without_exact_checks")
        else:
            _need(key=="ka06" and integration=="pending" and
                  r["merge_commit"] is None and r["completion_comment"] is None and
                  r["local_integrated"] in ("pending","success") and
                  all(v in ("success","in_progress","pending","failure") for v in jobs.values()),
                  "unexpected_pending_receipt")
            pending.append(key)
        totals=r["local_totals"]
        if totals is not None:
            _need(type(totals) is dict and _counts(totals.values()) and
                  totals.get("python_skips",0)<=totals.get("python",0),"local_test_counts")
        _need(type(r["focused"]) is dict and _counts(r["focused"].values()),"focused_test_counts")
    return pending


def validate_disposition(record):
    """Consistency-check the final no-promotion evidence index, never rerun scores."""
    try:
        _need(type(record) is dict and record["schema"]==SCHEMA and
              record["evidence_scope"]=="synthetic_only","synthetic_scope")
        _need(_sha(record["review_base"],40),"review_base")
        protocol=record["protocol"];summary=record["summary"]
        _need(protocol["issue"]==131 and protocol["receipt"]=="protocol" and
              protocol["rules_digest"]==digest(rules()) and protocol["entry_commit"]==BASE_COMMIT and
              protocol["comparison_budget"]=="one_isolated_variant_per_issue","locked_protocol_mismatch")
        _need(protocol["actual_comparator_status"]=="blocked" and
              protocol["full_actual_benchmark_authorized"] is False,"actual_comparator_unavailable")
        baseline=record["baseline"]
        _need(baseline["issue"]==130 and baseline["receipt"]=="ka01" and
              baseline["status"]=="blocked" and baseline["actual_comparator_available"] is False and
              baseline["real_old_skill_receipts"] is False and baseline["learned_weights_measured"] is False,
              "baseline_disposition")
        _need(baseline["asr_calls"]==0 and baseline["invalid"]>0 and
              baseline["attempted"]==baseline["valid"]+baseline["invalid"]+
              baseline["missing"]+baseline["expected_rejected"],"baseline_audit")
        _need(set(baseline["paths"])=={"default","fusion_disabled","enhancement_unavailable"},
              "baseline_paths")
        for arm in baseline["paths"].values():
            _arm(arm)
            _need(arm["all_predicted_lines"]>=arm["lines"]["predicted"] and
                  arm["all_predicted_units"]>=arm["units"]["predicted"],"baseline_output_audit")
        for field in ("attempted","valid","invalid","missing","expected_rejected"):
            _need(sum(a["execution"][field] for a in baseline["paths"].values())==baseline[field],
                  "baseline_path_conservation")
        dataset=record["ka02"]
        _need(dataset["issue"]==132 and dataset["receipt"]=="ka02" and
              _sha(dataset["manifest_receipt"],64) and dataset["actual_training_authorized"] is False,
              "dataset_disposition")
        _need(_counts(dataset[k] for k in ("inputs","mapped_lines","mapped_units","mapped_families","unattributed")) and
              dataset["mapped_lines"]+dataset["unattributed"]==dataset["inputs"],"dataset_conservation")
        _need(set(dataset["task_examples_families"])=={"alignment","duration","sustain","pause","segmentation"} and
              all(type(v) is list and len(v)==2 and _counts(v) and v[1]<=v[0]
                  for v in dataset["task_examples_families"].values()),"dataset_task_support")
        candidates=record["candidates"]
        _need(type(candidates) is list and len(candidates)==len(ISSUES) and
              {c["issue"] for c in candidates}==set(ISSUES),"candidate_coverage")
        blocked=deferred=0
        for candidate in candidates:
            issue=candidate["issue"]
            _need(candidate["phase"]==PHASES[issue] and candidate["receipt"]==PHASES[issue],
                  "candidate_receipt")
            _need(all(candidate[key] is False for key in
                      ("promotion_eligible","actual_fit_authorized","actual_comparator_available","real_old_skill_receipts")),
                  "candidate_not_authorized")
            decision=candidate["decision"]
            _need(decision in ("blocked","deferred"),"candidate_promoted")
            blocked+=decision=="blocked";deferred+=decision=="deferred"
            _need("actual_acoustic_comparator_unavailable" in candidate["mandatory_blocks"],"missing_actual_gate")
            _need(_count(candidate["families"]) and candidate["families"]>0,"family_support")
            arms=candidate["arms"]
            _need(type(arms) is dict and len(arms)>=2 and "candidate" in arms,"arm_coverage")
            for arm in arms.values():
                _arm(arm)
            _need(all(len({a[level]["reference"] for a in arms.values()})==1 for level in ("lines","units")),
                  "changed_reference_denominator")
            paired=candidate["paired_unit_joint100"]
            if paired is not None:
                counts=[paired[k] for k in ("better","same","worse")]
                _need(_counts(counts) and sum(counts)==candidate["families"],"paired_family_conservation")
        pending=_integration(record["receipts"])
        integration="conditional_pending_ka06" if pending else "complete"
        _need(summary["candidates"]==len(candidates) and summary["blocked"]==blocked and
              summary["deferred"]==deferred and summary["promotion_eligible"]==0 and
              summary["integration_status"]==integration and summary["issue_close_ready"] is (not pending),
              "summary_conservation")
        _need(summary["research_decision"]=="retain_stable" and
              all(summary[k] is False for k in SUMMARY_FALSE),"release_not_authorized")
        _need(record["handoff"]["113"]=="synthetic_receipts_and_no_promotion_only" and
              record["handoff"]["114"]=="record_separate_product_and_learning_decisions","handoff_scope")
    except (KeyError, TypeError, ValueError, AttributeError, IndexError) as exc:
        if isinstance(exc,DispositionError):
            raise
        raise DispositionError("malformed_disposition") from None
    return {"schema":SCHEMA,"receipt_digest":digest(record),"candidates":len(candidates),
            "decision":"retain_stable","blocked":blocked,"deferred":deferred,
            "promotion_eligible":0,"integration_status":integration,
            "issue_close_ready":not pending,"actual_release_authorized":False,
            "actual_fit_authorized":False}
