"""WL09 prospective automatic inbox measurement extension; pure local accounting."""
from collections import Counter
from .ka09_protocol import digest
from .wl09_workload import rules as original_rules

KINDS=("generate","save_edit","save_ass_import","retry","regeneration","export")
MANUAL=("boundary_move","rest_insert","rest_remove","split","merge")
CAPTURE=("off","complete","incomplete","truncated","unknown")
JUDGMENT=("complete","missing","incomplete","truncated","noncomparable")
CHANGE=("changed","empty","unknown")
ARMS=("baseline","candidate")


def rules():
    return {"schema":"wl09-inbox-effort-v2","prior_rules_digest":digest(original_rules()),
            "activity":"distinct observed event ids by action and outcome; no inferred effort or delivery",
            "effort":"distinct independently adjudicated executed manual operation ids; repeated saves do not duplicate; confirmed manual reversal counts even when net empty",
            "bulk":"whole ASS replacement separate, text edits separate; not sequence of manual timing edits",
            "coverage":"eligible tasks, reviewed pairs, missing/incomplete/truncated/noncomparable judgments, capture availability; missing never zero",
            "comparison":"explicit frozen task registry includes missing both arms; same eligible reviewed task and family independently adjudicated complete in both arms, no whole replacement; all eligible accounted, no cherry-pick",
            "benefit":"(baseline manual operations-candidate manual operations)/baseline; >=15% exact rational; zero baseline or missing pairs unavailable",
            "time":"independent measured session elapsed editing time only, never inferred from activity timestamps",
            "invariance":"inbox capture on/off does not change objective timing inputs, outputs, scorer or denominators",
            "scope":"synthetic protocol; no live collection, passive consent, fitting, or release"}


def _unique(rows):
    result={}
    for row in rows:
        k=row["id"]
        if not isinstance(k,str) or not k:raise ValueError("invalid_id")
        if k in result and result[k]!=row:raise ValueError("conflicting_duplicate")
        result[k]=row
    return list(result.values())


def _ratio(n,d):
    return {"numerator":n,"denominator":d,"value":n/d if d else None}


def _session(s):
    if s["arm"] not in ARMS or s["capture"] not in CAPTURE or s["judgment"] not in JUDGMENT or s["change"] not in CHANGE:
        raise ValueError("invalid_session")
    if not all(isinstance(s[k],str) and s[k] for k in ("task","family","scope")):raise ValueError("invalid_binding")
    if any(type(s[k]) is not bool for k in ("eligible","reviewed")):raise ValueError("invalid_session_flags")
    if s["judgment"]=="complete" and (not s["eligible"] or not s["reviewed"] or s["change"]=="unknown"):
        raise ValueError("unreviewed_complete")
    if s["capture"]=="off" and s["activity"]:raise ValueError("capture_off_activity")
    a=Counter();fail=Counter()
    for e in _unique(s["activity"]):
        if e["kind"] not in KINDS or e["outcome"] not in ("success","failed","unknown"):raise ValueError("invalid_activity")
        a[e["kind"]]+=1
        if e["outcome"]!="success":fail[e["outcome"]]+=1
    operations=Counter()
    for e in _unique(s["operations"]):
        if e["kind"] not in MANUAL+("whole_ass_replacement","text_edit") or e["adjudication"] not in ("confirmed","rejected","unknown"):
            raise ValueError("invalid_operation")
        if e["adjudication"]=="confirmed":operations[e["kind"]]+=1
        if e["adjudication"]=="unknown" and s["judgment"]=="complete":raise ValueError("unknown_operation_complete")
    duration=s.get("measured_edit_ms")
    if duration is not None and (type(duration) is not int or duration<0 or s.get("time_source")!="independent"):
        raise ValueError("invalid_time")
    # Independent adjudication may exist with capture off, but only if explicit.
    valid=s["eligible"] and s["reviewed"] and s["judgment"]=="complete"
    return {"activity":a,"failures":fail,"operations":operations,
            "manual":sum(operations[k] for k in MANUAL) if valid else None,
            "bulk":operations["whole_ass_replacement"] if valid else None,
            "text_edits":operations["text_edit"] if valid else None,
            "time_ms":duration if valid else None}


def measurement(sessions, *, expected):
    """Input is a separately registered session ledger, never inferred from inbox alone.
    All counts are aggregate. Local task/family/scope/operation ids are not emitted.
    """
    registry={}
    for t in expected:
        if not all(isinstance(t[k],str) and t[k] for k in ("task","family","scope")) or t["task"] in registry or type(t["eligible"]) is not bool:
            raise ValueError("invalid_registry")
        registry[t["task"]]=t
    rows={};activity=Counter();failures=Counter();coverage=Counter();arms={a:Counter() for a in ARMS}
    for s in sessions:
        t=registry.get(s["task"])
        if t is None or any(s[k]!=t[k] for k in ("family","scope","eligible")):raise ValueError("unregistered_scope")
        k=(s["task"],s["arm"])
        if k in rows:raise ValueError("duplicate_task_arm")
        r=_session(s);rows[k]=(s,r)
        c=arms[s["arm"]]
        activity.update(r["activity"]);failures.update(r["failures"])
        c.update({"sessions":1,"eligible":int(s["eligible"]),"reviewed":int(s["reviewed"]),
                  "empty_changes":int(s["change"]=="empty"),"excluded":int(not s["eligible"])})
        c["capture_"+s["capture"]]+=1;c["judgment_"+s["judgment"]]+=1
        for n,v in r["activity"].items():c["activity_"+n]+=v
        for n,v in r["failures"].items():c["activity_"+n]+=v
        if r["manual"] is not None:
            c["verified_tasks"]+=1;c["verified_manual_operations"]+=r["manual"]
            c["verified_bulk_replacements"]+=r["bulk"];c["verified_text_edits"]+=r["text_edits"]
            for n in MANUAL:c["verified_"+n]+=r["operations"][n]
        if r["time_ms"] is not None:c["independently_timed_tasks"]+=1;c["independent_edit_ms"]+=r["time_ms"]
    paired_ops=Counter();paired_time=Counter();families=set()
    for task,t in sorted(registry.items()):
        pair=[rows.get((task,arm)) for arm in ARMS]
        if not t["eligible"]:continue
        coverage["eligible_tasks"]+=1
        if not all(pair):coverage["missing_pair"]+=1;continue
        (a,x),(b,y)=pair
        if a["family"]!=b["family"] or a["scope"]!=b["scope"] or not all(s["eligible"] for s in (a,b)):
            coverage["mismatched_pair"]+=1;continue
        if a["reviewed"] and b["reviewed"]:coverage["paired_reviewed_tasks"]+=1
        if x["manual"] is None or y["manual"] is None:
            coverage["unavailable_judgment_pair"]+=1;continue
        if x["bulk"] or y["bulk"]:
            coverage["bulk_pair"]+=1;continue
        coverage["comparable_pairs"]+=1;families.add(a["family"])
        paired_ops.update({"baseline":x["manual"],"candidate":y["manual"]})
        if x["time_ms"] is not None and y["time_ms"] is not None:
            coverage["paired_timed_tasks"]+=1
            paired_time.update({"baseline":x["time_ms"],"candidate":y["time_ms"]})
    reasons=[]
    if not coverage["eligible_tasks"] or coverage["comparable_pairs"]!=coverage["eligible_tasks"]:reasons.append("missing_paired_support")
    if not paired_ops["baseline"]:reasons.append("zero_or_unavailable_baseline")
    ratio=None if reasons else _ratio(paired_ops["baseline"]-paired_ops["candidate"],paired_ops["baseline"])
    target=None if ratio is None else ratio["numerator"]*100>=15*ratio["denominator"]
    return {"schema":"wl09-inbox-effort-v2","rules_digest":digest(rules()),
            "activity":{"observed_by_kind":{k:activity[k] for k in KINDS},"non_success":dict(failures)},
            "arms":{a:dict(c) for a,c in arms.items()},
            "coverage":{**{k:coverage[k] for k in ("eligible_tasks","paired_reviewed_tasks","missing_pair","mismatched_pair","unavailable_judgment_pair","bulk_pair","comparable_pairs","paired_timed_tasks")},"paired_families":len(families)},
            "paired":{"manual_operations":{a:paired_ops[a] for a in ARMS} if coverage["comparable_pairs"] else None,"independent_edit_ms":{a:paired_time[a] for a in ARMS} if coverage["paired_timed_tasks"] else None},
            "relative_manual_reduction":ratio,"meets_15pct_manual_target":target,"unavailable_reasons":reasons,
            "decision":"manual_effort_endpoint_only"}
