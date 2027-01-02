import unittest
from aegisub_ai.v2.wl09_inbox_effort import measurement, rules, digest
from aegisub_ai.v2.wl09_workload import rules as old_rules
from aegisub_ai.v2.wl07_scoring import score_recording


def event(i,kind="save_edit",outcome="success"):
    return dict(id=str(i),kind=kind,outcome=outcome)


def op(i,kind="boundary_move",adjudication="confirmed"):
    return dict(id=str(i),kind=kind,adjudication=adjudication)


def session(arm,activity=(),operations=(),**kw):
    s=dict(task="t",family="f",scope="same",arm=arm,eligible=True,reviewed=True,
           capture="complete",judgment="complete",change="changed",activity=list(activity),operations=list(operations))
    s.update(kw);return s


def measure(rows,extra=()):
    return measurement(rows,expected=[dict(task="t",family="f",scope="same",eligible=True),*extra])


class InboxEffortTests(unittest.TestCase):
    def test_one_save_multiple_edits_and_ten_repeated_saves(self):
        ops=[op(1),op(2,"rest_insert"),op(3,"split")]
        b=session("baseline",[event(1)],ops)
        c=session("candidate",[event(i) for i in range(10)],ops+ops)
        r=measure([b,c])
        self.assertEqual(r["activity"]["observed_by_kind"]["save_edit"],11)
        self.assertEqual(r["paired"]["manual_operations"],{"baseline":3,"candidate":3})
        self.assertEqual(r["relative_manual_reduction"]["numerator"],0)
        self.assertFalse(r["meets_15pct_manual_target"])
        # Conversely fewer saves alone is not benefit.
        r=measure([session("baseline",[event(i) for i in range(10)],ops),session("candidate",[event(1)],ops)])
        self.assertFalse(r["meets_15pct_manual_target"])

    def test_revert_and_export_no_correction(self):
        r=measure([session("baseline",[event(1),event(2),event(3,"export")],[op(1),op(2)],change="empty"),
                   session("candidate",[event(1,"export")],change="empty")])
        self.assertEqual(r["paired"]["manual_operations"],{"baseline":2,"candidate":0})
        self.assertEqual(r["arms"]["baseline"]["empty_changes"],1)
        self.assertEqual(r["activity"]["observed_by_kind"]["export"],2)
        self.assertTrue(r["meets_15pct_manual_target"])

    def test_bulk_and_unknown_never_manual_benefit(self):
        b=session("baseline",[event(1)],[op(1)])
        c=session("candidate",[event(1,"save_ass_import")],[op(2,"whole_ass_replacement")])
        r=measure([b,c])
        self.assertEqual(r["arms"]["candidate"]["verified_bulk_replacements"],1)
        self.assertIsNone(r["relative_manual_reduction"])
        for j in ("missing","incomplete","truncated","noncomparable"):
            r=measure([b,session("candidate",[event(1)],judgment=j,change="unknown")])
            self.assertIsNone(r["relative_manual_reduction"])
            self.assertNotIn("verified_manual_operations",r["arms"]["candidate"])

    def test_missing_registry_zero_baseline_activity_failures(self):
        x=session("baseline",[event(1,"generate","failed")],change="empty")
        r=measure([x,session("candidate",[event(1,"export")],change="empty")])
        self.assertIsNone(r["meets_15pct_manual_target"])
        self.assertEqual(r["activity"]["non_success"],{"failed":1})
        extra=dict(task="absent",family="g",scope="same",eligible=True)
        r=measure([x],extra=[extra])
        self.assertEqual(r["coverage"]["missing_pair"],2)
        self.assertIsNone(r["relative_manual_reduction"])

    def test_capture_on_off_objective_invariance(self):
        l=dict(text="a",start_cs=0,end_cs=20,units=[dict(text="a",start_cs=0,end_cs=20,rest=False)])
        ref=dict(id="r",duration_cs=30,lines=[l])
        pred=dict(id="r",duration_cs=30,lines=[l])
        before=score_recording(ref,pred)
        on=measure([session("baseline",[event(1,"generate")],[op(1)]),session("candidate",[event(1)],[op(1)])])
        off=measure([session("baseline",capture="off",operations=[op(1)]),session("candidate",capture="off",operations=[op(1)])])
        self.assertEqual(on["paired"],off["paired"])
        self.assertEqual(before,score_recording(ref,pred))
        self.assertNotEqual(on["activity"],off["activity"])
        self.assertEqual(rules()["prior_rules_digest"],digest(old_rules()))

    def test_independent_time_and_exact_target(self):
        b=session("baseline",operations=[op(i) for i in range(20)],measured_edit_ms=1000,time_source="independent")
        c=session("candidate",operations=[op(i) for i in range(17)],measured_edit_ms=800,time_source="independent")
        r=measure([b,c]);self.assertTrue(r["meets_15pct_manual_target"])
        self.assertEqual(r["paired"]["independent_edit_ms"],{"baseline":1000,"candidate":800})
        c["operations"].append(op(99));self.assertFalse(measure([b,c])["meets_15pct_manual_target"])
        with self.assertRaises(ValueError):measure([dict(b,time_source="activity"),c])
        with self.assertRaises(ValueError):measure([dict(b,activity=[event(1),event(1,"retry")]),c])
