import unittest
from aegisub_ai.v2.wl17_pilot import plan,summarize

F=["a","b","c","d"]
S=dict(explicit=True,local_only=True,owner_only=True,network=False,fit=False,
       retention_days=7,scopes=["timing"],capture_drafts=False,capture_activity=False,revoked=False)

def trial(f="a",arm="manual",**kw):
    x=dict(family=f,arm=arm,order=plan(F)[f].index(arm),original_preserved=True,
           status="complete",elapsed_ms=100,intervals=[(0,40,"review"),(40,70,"edit"),(70,90,"navigation"),(90,100,"waiting")],
           operations=[],judgments=[],pairing_verified=True,expected_targets=["t","u","v","w","z"])
    x.update(kw);return x

class PilotTests(unittest.TestCase):
    def test_plan_balanced_and_missing(self):
        self.assertEqual(sum(v[0]=="manual" for v in plan(F).values()),2)
        self.assertEqual(summarize(F,[],S)["paired_complete_families"],0)
        self.assertEqual(summarize(F,[],S)["arms"]["manual"]["counts"]["missing_trials"],4)
    def test_effort_and_duplicates(self):
        op=dict(id="x",kind="rest",revision="r",target="t",committed=True,confirmed=True)
        t=trial(operations=[op,op,dict(op,confirmed=False)])
        r=summarize(F,[t,trial(arm="ass_replace")],S)
        m=r["arms"]["manual"]
        self.assertEqual(r["paired_complete_families"],1)
        self.assertEqual(m["counts"]["active_ms"],70)
        self.assertEqual(m["counts"]["navigation_ms"],20)
        self.assertEqual(m["operation_counts"],{"rest":1})
        self.assertEqual(m["counts"]["duplicate_operations"],1)
    def test_explicit_batch_pairing_scope(self):
        j=dict(target="t",revision="r",decision="corrected",kind="rest",explicit=True,revoked=False,
               scopes=["timing"],pairing_verified=True,snapshot_verified=True,batch_confirmed=True)
        r=summarize(F,[trial(judgments=[j,j,dict(j,target="u",pairing_verified=False),
                    dict(j,target="v",kind="text"),dict(j,target="w",decision="uncertain")])],S)["arms"]["manual"]
        self.assertEqual(r["counts"]["wl18_reviewable_targets"],1)
        self.assertEqual(r["judgment_counts"],{"corrected":2,"unknown":1,"uncertain":1})
        self.assertEqual(r["counts"]["duplicate_judgments"],1)
        self.assertEqual(r["counts"]["missing_judgments"],1)
    def test_withdraw_cancel_and_reopen(self):
        r=summarize(F,[trial(status="cancelled"),trial(arm="ass_replace")],S)
        self.assertEqual(r["paired_complete_families"],0)
        self.assertNotIn("active_ms",r["arms"]["manual"]["counts"])
        r=summarize(F,[trial(),trial(arm="ass_replace")],dict(S,revoked=True))
        self.assertEqual(r["paired_complete_families"],0)
        self.assertNotIn("eligible_effort_trials",r["arms"]["manual"]["counts"])
    def test_unverified_pairing_and_deleted_scope(self):
        r=summarize(F,[trial(pairing_verified=False),trial(arm="ass_replace")],S)
        self.assertEqual(r["paired_complete_families"],0)
        self.assertNotIn("eligible_effort_trials",r["arms"]["manual"]["counts"])
        j=dict(target="t",revision="r",decision="corrected",kind="rest",explicit=True,revoked=True,scopes=["timing"],pairing_verified=True,snapshot_verified=True,batch_confirmed=True)
        r=summarize(F,[trial(judgments=[j])],S)["arms"]["manual"]
        self.assertEqual(r["judgment_counts"],{"unknown":1})
        self.assertNotIn("wl18_reviewable_targets",r["counts"])
    def test_fail_closed(self):
        for bad in (dict(S,explicit=False),dict(S,capture_drafts=True),dict(S,network=True),
                    dict(S,retention_days=8)):
            with self.assertRaises(ValueError):summarize(F,[],bad)
        for t in (trial(order=1),trial(original_preserved=False),trial(intervals=[(0,50,"review")])):
            with self.assertRaises(ValueError):summarize(F,[t],S)
        with self.assertRaises(ValueError):summarize(F,[trial(),trial()],S)
        with self.assertRaises(ValueError):summarize(F,[trial(),trial(arm="ass_replace",expected_targets=["different"])],S)


from aegisub_ai.v2.wl17_pilot import synthetic_consent_audit, EVENT_KINDS


def consent_fixture():
    common=dict(script_digest="script",timeline_digest="timeline",ass_digest="ass",
                contribution_requests=0,legacy_prompts=0,save_prompts=0)
    off=dict(common,capture_choices=0,captured_records=0,declined_capture_records=0,closed_dialog_capture_records=0)
    on=dict(common,capture_choices=1,captured_records=6,retroactive_records=0,
            withdrawn_records_remaining=0,stale_reconsent_records=0,project_preserved=True,current_epoch="new")
    actions=[dict(id=k,kind=k,outcome="success",capture="retained",
                  current_consent=True,prospective=True,epoch="new",comparison="not_applicable")
             for k in EVENT_KINDS]
    actions[1].update(comparison="comparable",change_count=2)
    actions[2].update(comparison="comparable",change_count=1)
    actions.extend(dict(id="dup-"+str(i),kind="save",outcome="success",capture="duplicate") for i in range(10))
    actions.extend([dict(id="cancel",kind="save",outcome="abandoned",capture="not_applicable"),
                    dict(id="bad-import",kind="ass_import",outcome="incompatible",capture="not_applicable"),
                    dict(id="old",kind="save",outcome="success",capture="withdrawn"),
                    dict(id="old-tab",kind="save",outcome="success",capture="stale")])
    target=dict(family="f",track="t",source_revision="r",span="s",target_digest="z")
    screened=[dict(event_id=k,disposition="activity-only") for k in EVENT_KINDS]
    for i in (1,2):
        screened[i].update(disposition="candidate-for-review",batch_confirmed=True,pairing_verified=True,
                           snapshot_verified=True,independent_family_verified=True,current_consent=True,
                           revoked=False,decision="corrected",targets=[target])
    preflight=dict(adapter_209=True,rules_211=True,preflight_212=True)
    return off,on,actions,screened,preflight


class ConsentOnlyAuditTests(unittest.TestCase):
    def test_activity_is_not_label_and_deduplication(self):
        x=synthetic_consent_audit(*consent_fixture())
        self.assertEqual(sum(x["observed_activity"].values()),20)
        self.assertEqual(sum(x["capture_ledger"].values()),20)
        self.assertEqual(x["capture_ledger"]["duplicate"],10)
        self.assertEqual(x["comparable_timing"]["changes"],3)
        self.assertEqual(x["distinct_confirmed_targets"],1)
        self.assertEqual(x["eligible_for_handoff_families"],1)
        self.assertEqual(x["actual_admitted_labels"],0)
        self.assertEqual(x["actual_fits"],0)

    def test_unconfirmed_and_personal_style_are_not_labels(self):
        off,on,a,s,p=consent_fixture()
        s[1]["batch_confirmed"]=False
        s[2]["decision"]="style"
        self.assertEqual(synthetic_consent_audit(off,on,a,s,p)["distinct_confirmed_targets"],0)

    def test_missing_evidence_not_zero(self):
        off,on,a,s,p=consent_fixture()
        a[1]["comparison"]="truncated"
        a[1]["change_count"]=None
        s[1]["disposition"]="quarantined"
        x=synthetic_consent_audit(off,on,a,s,p)
        self.assertEqual(x["comparable_timing"]["truncated"],1)
        self.assertEqual(x["comparable_timing"]["changes"],1)
        with self.assertRaises(ValueError):
            a[1]["change_count"]=0
            synthetic_consent_audit(off,on,a,s,p)

    def test_withdrawal_reconsent_and_failed_preflight(self):
        for key in ("withdrawn_records_remaining","stale_reconsent_records","retroactive_records"):
            off,on,a,s,p=consent_fixture()
            on[key]=1
            with self.assertRaises(ValueError):synthetic_consent_audit(off,on,a,s,p)
        off,on,a,s,p=consent_fixture()
        a[1]["epoch"]="old"
        with self.assertRaises(ValueError):synthetic_consent_audit(off,on,a,s,p)
        off,on,a,s,p=consent_fixture()
        p["preflight_212"]=False
        with self.assertRaises(ValueError):synthetic_consent_audit(off,on,a,s,p)

    def test_off_on_limits_and_reconciliation(self):
        for key in ("script_digest","timeline_digest","ass_digest","legacy_prompts","save_prompts",
                    "capture_choices","contribution_requests","captured_records"):
            off,on,a,s,p=consent_fixture()
            on[key]="bad"
            with self.assertRaises(ValueError):synthetic_consent_audit(off,on,a,s,p)
        off,on,a,s,p=consent_fixture()
        off["declined_capture_records"]=1
        with self.assertRaises(ValueError):synthetic_consent_audit(off,on,a,s,p)
        off,on,a,s,p=consent_fixture()
        with self.assertRaises(ValueError):synthetic_consent_audit(off,on,a,s[:-1],p)


if __name__=="__main__":unittest.main()
