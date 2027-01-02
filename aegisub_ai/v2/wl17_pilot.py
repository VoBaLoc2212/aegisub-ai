"""WL17 offline, pure owner-pilot contract; no collection or admission."""
from collections import Counter
from hashlib import sha256
import json

ARMS=("manual","ass_replace")
SCOPES={"timing","text","statistics"}
OPERATIONS={"line_boundary","unit_boundary","rest","split","merge","text"}
DECISIONS={"corrected","style","unchanged","uncertain","skipped"}
MODES={"review","edit","navigation","waiting","idle"}
RULES={"version":"wl17-pilot-v1","families":4,"trial_limit_ms":480000,
       "retention_days_max":7,"arms":ARMS,"default_capture":False,
       "local_only":True,"fit":False,"network":False,
       "pairing_required_for_reference":True}

def require(ok,reason):
    if not ok:
        raise ValueError(reason)

def digest(value):
    return sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode()).hexdigest()

def plan(families):
    """Opaque independently verified family IDs only; caller verifies real eligibility."""
    require(len(families)==4 and len(set(families))==4 and all(isinstance(x,str) and x for x in families),"population")
    # Order supplied by predeclared reproducible registration, never performance.
    return {f:list(ARMS if i%2==0 else reversed(ARMS)) for i,f in enumerate(families)}

def summarize(families,trials,scope):
    """Audit supplied ephemeral trial summaries, not operational consent."""
    registered=plan(families)
    require(scope.get("explicit") is True and scope.get("local_only") is True and scope.get("owner_only") is True
            and scope.get("network") is False and scope.get("fit") is False
            and type(scope.get("retention_days")) is int and 1<=scope["retention_days"]<=7
            and set(scope.get("scopes",[]))<=SCOPES and bool(scope.get("scopes"))
            and scope.get("capture_drafts") is False and scope.get("capture_activity") is False,"scope")
    rows={}
    for t in trials:
        key=(t["family"],t["arm"])
        require(t["family"] in registered and t["arm"] in ARMS and key not in rows,"trial")
        require(t["order"]==registered[t["family"]].index(t["arm"]),"order")
        require(t["original_preserved"] is True,"original")
        rows[key]=t
    for f in families:
        a,b=(rows.get((f,arm)) for arm in ARMS)
        if a is not None and b is not None:
            require(set(a.get("expected_targets",[]))==set(b.get("expected_targets",[])),"mismatched_review_scope")
    result={}
    for arm in ARMS:
        counts=Counter(); operations=Counter(); judgments=Counter()
        for f in families:
            t=rows.get((f,arm))
            if t is None:
                counts["missing_trials"]+=1
                continue
            state=t["status"]
            require(state in ("complete","cancelled","failed","withdrawn"),"status")
            counts[state+"_trials"]+=1
            elapsed=t.get("elapsed_ms")
            intervals=t.get("intervals",[])
            require(type(elapsed) is int and 0<=elapsed<=RULES["trial_limit_ms"],"time_budget")
            pos=0
            for start,end,mode in intervals:
                require(type(start) is int and type(end) is int and pos==start and start<end<=elapsed and mode in MODES,"interval")
                pos=end
            require(pos==elapsed,"time_coverage")
            # A failed, revoked or partial session cannot establish paired effort.
            if state!="complete" or scope.get("revoked") is not False or t.get("pairing_verified") is not True:
                continue
            counts["eligible_effort_trials"]+=1
            expected=t.get("expected_targets")
            require(isinstance(expected,list) and len(set(expected))==len(expected) and all(isinstance(x,str) and x for x in expected),"registered_targets")
            counts["active_ms"]+=sum(e-s for s,e,m in intervals if m in {"review","edit"})
            counts["navigation_ms"]+=sum(e-s for s,e,m in intervals if m=="navigation")
            counts["idle_wait_ms"]+=sum(e-s for s,e,m in intervals if m in {"idle","waiting"})
            seen={}
            for op in t.get("operations",[]):
                require(op["kind"] in OPERATIONS and isinstance(op["id"],str),"operation")
                if op.get("committed") is not True or op.get("confirmed") is not True:
                    counts["excluded_operations"]+=1;continue
                fingerprint=(op["kind"],op.get("revision"),op.get("target"))
                require(all(isinstance(v,str) and v for v in fingerprint),"operation_identity")
                if op["id"] in seen:
                    require(seen[op["id"]]==fingerprint,"conflicting_duplicate")
                if fingerprint in seen.values():
                    counts["duplicate_operations"]+=1;continue
                seen[op["id"]]=fingerprint
                operations[op["kind"]]+=1
            seen_j={}
            for j in t.get("judgments",[]):
                require(j["decision"] in DECISIONS and isinstance(j["target"],str)
                        and isinstance(j["revision"],str),"judgment")
                require(j["target"] in expected,"unexpected_judgment")
                k=(j["revision"],j["target"])
                if k in seen_j:
                    require(seen_j[k]==j,"conflicting_judgment")
                    counts["duplicate_judgments"]+=1;continue
                require(not any(old[1]==j["target"] for old in seen_j),"superseded_judgment")
                seen_j[k]=j
                if j["decision"] in {"uncertain","skipped"}:
                    judgments[j["decision"]]+=1;continue
                if j.get("explicit") is not True or j.get("revoked") is not False:
                    judgments["unknown"]+=1;continue
                scopes=set(j.get("scopes",[]))
                if not scopes or not scopes<=set(scope["scopes"]) or (j["decision"]=="corrected" and j.get("kind") not in OPERATIONS):
                    judgments["unknown"]+=1;continue
                need="text" if j.get("kind") in {"split","merge","text"} else "timing"
                if j["decision"]=="corrected" and need not in scopes:
                    judgments["unknown"]+=1;continue
                judgments[j["decision"]]+=1
                # Pairing and exact snapshot receipts are independent of review consent.
                if (j["decision"]=="corrected" and j.get("pairing_verified") is True
                    and j.get("snapshot_verified") is True and j.get("batch_confirmed") is True):
                    counts["wl18_reviewable_targets"]+=1
            counts["judgment_support"]+=len(seen_j)
            counts["missing_judgments"]+=len(expected)-len(seen_j)
        result[arm]={"counts":dict(counts),"operation_counts":dict(operations),"judgment_counts":dict(judgments)}
    paired=sum(all(rows.get((f,a),{}).get("status")=="complete" and rows.get((f,a),{}).get("pairing_verified") is True for a in ARMS)
               for f in families) if scope.get("revoked") is False else 0
    return {"rules_digest":digest(RULES),"registered_trials":8,"registered_families":4,
            "paired_complete_families":paired,"arms":result,
            "actual_training_labels":0,"actual_fits":0,"community_claim":False}

# Prospective extension of v1. Never recompute old registrations with these rules.
EVENT_KINDS=("generate","save","ass_import","retry","regeneration","export")
V2_RULES={"version":"wl17-consent-only-v2","parent_digest":digest(RULES),
          "dependencies":["#209","#211","#212"],"capture_choices":1,
          "legacy_configuration":False,"per_save_prompt":False,
          "network":False,"fit":False,"local_only":True,
          "scope":"timing-only-local-v1"}
SCREEN_DISPOSITIONS={"excluded","activity-only","duplicate","superseded",
                     "quarantined","candidate-for-review"}

def synthetic_consent_audit(off,on,actions,screened,preflight):
    """Reconcile preconstructed synthetic receipts; never read Studio or infer consent.

    Off/on are independent scripted-run summaries, not a browser integration test.
    Action ids and target identities are invented in fixtures; no private tracing.
    Screened rows are independent #211-style review decisions, not admission.
    """
    require(all(preflight.get(k) is True for k in ("adapter_209","rules_211","preflight_212")),
            "preflight")
    require(off.get("script_digest")==on.get("script_digest") and
            isinstance(off.get("script_digest"),str) and bool(off["script_digest"]),"script_mismatch")
    for key in ("timeline_digest","ass_digest"):
        require(isinstance(off.get(key),str) and bool(off[key]) and off[key]==on.get(key),
                "output_mismatch")
    require(off.get("capture_choices")==0 and on.get("capture_choices")==1 and
            off.get("captured_records")==0 and off.get("declined_capture_records")==0 and
            off.get("closed_dialog_capture_records")==0 and
            off.get("contribution_requests")==on.get("contribution_requests")==0 and
            off.get("legacy_prompts")==on.get("legacy_prompts")==0 and
            off.get("save_prompts")==on.get("save_prompts")==0 and
            on.get("retroactive_records")==0 and on.get("withdrawn_records_remaining")==0 and
            on.get("stale_reconsent_records")==0 and on.get("project_preserved") is True,
            "consent_workflow")
    observed=Counter(); ledger=Counter(); comparable=Counter()
    indexed={}; retained={}
    for a in actions:
        aid=a["id"];kind=a["kind"]; outcome=a["outcome"]
        require(isinstance(aid,str) and aid and aid not in indexed and kind in EVENT_KINDS and
                outcome in {"success","failed","abandoned","incompatible"},"action_identity")
        indexed[aid]=a
        observed[kind]+=1
        state=a["capture"]
        require(state in {"retained","duplicate","dropped","off","withdrawn","stale","not_applicable"},
                "capture_status")
        ledger[state]+=1
        require(outcome=="success" or state in {"off","not_applicable"},"failed_capture")
        if state!="retained":
            require(a.get("comparison") is None and a.get("change_count") is None,"nonretained_evidence")
            continue
        require(a.get("current_consent") is True and a.get("prospective") is True and
                a.get("epoch")==on.get("current_epoch") and
                isinstance(on.get("current_epoch"),str) and bool(on["current_epoch"]),"stale_consent")
        retained[aid]=a
        evidence=a.get("comparison")
        require(evidence in {"comparable","missing","truncated","not_applicable"},"comparison")
        if evidence=="comparable":
            n=a.get("change_count")
            require(kind in {"save","ass_import"} and type(n) is int and 0<=n<=64,"change_count")
            comparable["events"]+=1
            comparable["changes"]+=n
            if n==0:comparable["empty"]+=1
        else:
            require(a.get("change_count") is None,"missing_not_zero")
            comparable[evidence]+=1
    require(set(observed)==set(EVENT_KINDS) and all(any(a["kind"]==k and a["outcome"]=="success" for a in actions)
            for k in EVENT_KINDS),"six_event_coverage")
    require(any(a["outcome"]=="abandoned" for a in actions) and any(a["outcome"]=="incompatible" for a in actions),
            "negative_coverage")
    require(on.get("captured_records")==len(retained),"retained_count")
    dispositions=Counter(); confirmed=set(); groups=set(); seen=set()
    for s in screened:
        aid=s["event_id"]
        require(aid in retained and aid not in seen and s["disposition"] in SCREEN_DISPOSITIONS,"screen_binding")
        seen.add(aid);dispositions[s["disposition"]]+=1
        if s["disposition"]!="candidate-for-review":
            continue
        # The only positive is a distinct current correction confirmed in a batch;
        # capture alone and personal style never supply a human judgment.
        require(retained[aid]["kind"] in {"save","ass_import"} and
                retained[aid].get("comparison")=="comparable" and retained[aid]["change_count"]>0,
                "candidate_without_comparison")
        if not all(s.get(k) is True for k in ("batch_confirmed","pairing_verified",
                "snapshot_verified","independent_family_verified","current_consent")) or s.get("revoked") is not False:
            continue
        if s.get("decision")!="corrected":
            continue
        targets=s.get("targets")
        require(isinstance(targets,list) and 0<len(targets)<=retained[aid]["change_count"],"target_count")
        for target in targets:
            identity=tuple(target.get(k) for k in ("family","track","source_revision","span","target_digest"))
            require(all(isinstance(x,str) and x for x in identity),"target_identity")
            confirmed.add(identity)
            groups.add(identity[0])
    require(seen==set(retained),"screen_reconciliation")
    return {"rules_digest":digest(V2_RULES),"observed_activity":dict(observed),
            "capture_ledger":dict(ledger),"comparable_timing":dict(comparable),
            "screen_dispositions":dict(dispositions),"distinct_confirmed_targets":len(confirmed),
            "eligible_for_handoff_families":len(groups),"actual_admitted_labels":0,
            "actual_fits":0,"real_pilot":"BLOCKED_SEPARATE_OWNER_SCOPE"}
