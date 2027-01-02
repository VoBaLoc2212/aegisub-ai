import copy
import json
from pathlib import Path
import shutil
import subprocess
import unittest

from aegisub_ai.feedback import wl23_screening as s


def h(x):
    return s._digest(x)


NOW = 1710000000
BASE = [[0, 40, 0], [40, 80, 0], [80, 100, 1]]
EDIT = [[0, 45, 0], [45, 82, 0], [82, 100, 1]]
TASKS = s.TASKS


def event(kind="save", *, lines=1, changes=None, status="complete", skipped=0, truncated=0):
    if changes is None:
        changes = [[100, 0, 100, BASE, EDIT]]
    if status == "not-compared":
        changes, compared, unchanged = [], 0, 0
    else:
        compared = max(0, lines - skipped)
        unchanged = compared - len(changes) - truncated
    return {"schema": "karaoke-activity-v1", "kind": kind, "lines": lines, "checks": 0,
            "evidence": {"status": status, "compared": compared, "unchanged": unchanged,
                         "skipped": skipped, "truncated": truncated, "changes": copy.deepcopy(changes)}}


def fixture(name, *, family=None, kind="save", change=None, patch=None, evt=None):
    if evt is None:
        evt = event(kind, changes=[change] if change is not None else None)
    oid = h(name)
    b = {"event_receipt": h(evt), "change": 0, "family": h(family or name),
         "track": h("track"), "source_revision": h(["root", family or name]), "span": [1, 4],
         "revision": h(["edit", family or name]), "parent": h(["root", family or name]),
         "source_start": 100, "allowed_start":0, "allowed_end":s.MAX_CS,"anchors": True, "recording": True, "clock": True,
         "acoustic_evidence": h("acoustic-evidence"), "source_available": True, "family_split": "train", "scope": "timing-only-local-v1",
         "consent": "active", "consent_at": NOW-10, "expires_at": NOW+10,
         "observed_at": NOW-5, "personal": False}
    if patch:
        b.update(patch)
    graph = None
    if evt["evidence"]["changes"]:
        old, offset, new, before, after = evt["evidence"]["changes"][0]
        graph = {"root": b["source_revision"], "head": b["revision"], "consent":"active", "revisions": [
            {"revision": b["source_revision"], "parent": None,
             "target": s.target_receipt(b["source_start"], old, before)},
            {"revision": b["revision"], "parent": b["parent"],
             "target": s.target_receipt(b["source_start"]+offset, new, after)}]}
    return {"observation": oid, "event": evt}, b, graph


def batch(fixtures):
    auth = {"schema": s.SCHEMA, "mode": "synthetic", "now": NOW, "bindings": {}, "scopes": {}}
    obs = []
    for o,b,g in fixtures:
        obs.append(o)
        if b:
            auth["bindings"][o["observation"]] = b
            if g:
                auth["scopes"][s.scope_receipt(b)] = g
    return obs, auth


def corpus():
    # Hand-written expected candidate tasks, not generated from rules.
    rows = []
    def add(expect, f):
        rows.append((f, frozenset(expect)))
    add(("unit-timing", "acoustic-timing"), fixture("valid"))
    add(("line-timing", "unit-timing", "acoustic-timing"), fixture("valid-line", change=[100, 0, 110, BASE, [[0,40,0],[40,80,0],[80,110,1]]]))
    add(("segmentation-rest", "acoustic-timing"), fixture("split", change=[100,0,100,BASE,[[0,20,0],[20,40,0],[40,80,0],[80,100,1]]]))
    add(("personal-offset",), fixture("personal", change=[100,5,100,BASE,BASE], patch={"personal":True,"scope":"personal-only-local-v1"}))
    add(("unit-timing",), fixture("no-clock", patch={"clock":False}))
    add(("unit-timing",), fixture("no-acoustic-evidence", patch={"acoustic_evidence":None}))
    add(("unit-timing", "acoustic-timing"), fixture("valid-import", kind="import"))
    add((), fixture("mismatched-import", kind="import", patch={"recording":False}))
    for name, patch in [
        ("same-title-alternate-cut", {"recording":False}),
        ("shifted-ass", {"anchors":False}),
        ("unknown-family", {"family_split":"unknown"}),
        ("frozen-metadata", {"family_split":"frozen_test"}),
        ("validation-metadata", {"family_split":"validation"}),
        ("family-collision", {"family_split":"collision"}),
        ("withdrawal", {"consent":"withdrawn"}),
        ("preconsent", {"consent_at":NOW-1}),
        ("expired", {"expires_at":NOW}),
        ("missing-source", {"source_available":False}),
        ("unapproved", {"consent":"pending"}),
        ("stale", {"revision":h("stale")}),
    ]:
        fx = fixture(name, patch=patch)
        if name == "stale":
            fx[2]["head"] = fx[2]["root"]
            fx[2]["revisions"].pop()
        add((), fx)
    add((), fixture("truncated", evt=event(lines=2,status="incomplete",truncated=1)))
    add((), fixture("85-to-80", evt=event(lines=80,status="incomplete",skipped=85,changes=[])))
    add((), fixture("lost-rest", change=[100,0,100,BASE,[[0,40,0],[40,100,0]]]))
    add((), fixture("lost-karaoke", change=[100,0,100,BASE,[]]))
    add((), fixture("overlap", change=[100,0,100,BASE,[[0,45,0],[40,80,0],[80,100,1]]]))
    add((), fixture("gap", change=[100,0,100,BASE,[[0,40,0],[41,80,0],[80,100,1]]]))
    add((), fixture("start-before-zero", change=[100,-101,100,BASE,EDIT]))
    add((), fixture("neighbor-overlap", change=[100,5,100,BASE,EDIT], patch={"allowed_end":200}))
    add((), fixture("unchecked-save", evt=event(changes=[])))
    for k in ("export", "generate", "retry", "regeneration"):
        add((), fixture(k, evt=event(k,status="not-compared")))
    malicious = fixture("malicious")
    malicious[0]["event"]["lyrics"] = "not permitted"
    add((), malicious)
    missing = fixture("no-independent-binding")
    add((), (missing[0], None, None))
    race = fixture("cross-tab-race")
    race[2]["revisions"].append({"revision":h("other-tab"),"parent":race[1]["parent"],"target":h("other-target")})
    add((),race)
    return rows


class ScreeningTest(unittest.TestCase):
    def test_hand_labeled_corpus(self):
        rows = corpus()
        obs, auth = batch([f for f,_ in rows])
        expected = {f[0]["observation"]: positives for f, positives in rows}
        result = s.screen(obs, auth)
        metrics = {}
        for task in TASKS:
            ledger = [r for r in result["private_decisions"] if r["task"] == task]
            self.assertEqual(len(ledger), len(obs))
            tp=fp=tn=fn=abstained=0
            by_source={k: [0,0,0,0,0] for k in (*s.KINDS,"invalid")}
            for r in ledger:
                positive = task in expected[r["observation"]]
                review = r["disposition"] == "candidate-for-review"
                tp += positive and review
                fp += not positive and review
                fn += positive and not review
                tn += not positive and not review
                abstained += r["disposition"] == "quarantined"
                counts = by_source.setdefault(r["source"], [0,0,0,0,0])
                counts[0] += positive
                counts[1] += not positive
                counts[2] += not positive and review
                counts[3] += positive and not review
                counts[4] += r["disposition"] == "quarantined"
            self.assertEqual(fp, 0)
            self.assertEqual(fn, 0)
            self.assertGreater(tp, 0)
            self.assertEqual(sum(result["aggregate"][task]["dispositions"].values()),len(obs))
            metrics[task]={"known_positive":tp+fn,"known_negative":tn+fp,
                           "false_accept":fp,"false_reject":fn,"quarantined":abstained,
                           "sources":{k: {"known_positive":c[0], "known_negative":c[1], "false_accept":c[2], "false_reject":c[3], "quarantined":c[4], "false_accept_rate":c[2]/c[1] if c[1] else None, "false_reject_rate":c[3]/c[0] if c[0] else None} for k,c in sorted(by_source.items())}}
        self.assertEqual(result["confirmed_labels"],0)
        self.assertFalse(result["training_eligible"])
        self.assertTrue(all(c["judgment"] == "missing" and c["admission"] == "not-evaluated" for c in result["private_review_candidates"]))
        self.assertEqual(result,s.screen(list(reversed(obs)),auth))
        print("WL23 primary disposition aggregate:", {t:result["aggregate"][t]["dispositions"] for t in TASKS})
        print("WL23 synthetic hand-label aggregate:", metrics)
        print("WL23 rules/decision digests:", result["rules_digest"], result["decision_digest"])

    @unittest.skipUnless(shutil.which("node"), "Node unavailable")
    def test_exact_wl22_adapter_output_is_not_authority(self):
        # Use only the committed adapter and invented rows, no DOM/storage/media.
        root = Path(__file__).resolve().parents[1]
        adapter = root / "frontend" / "learning_status.js"
        script = r'''
const a=require(process.argv[1]);
const row=(dur)=>({start:100,end:100+dur,text:"za",review:false,words:[{start:100,end:100+dur,rest:false}]});
const old=row(70), edit=row(65);
const pack=(kind,before,after)=>a.activityEvent(kind,{lines:after},a.timingEvidence(before,after));
const repeated=(n, r)=>Array.from({length:n},()=>r);
const gap={...edit,words:[{start:105,end:165,rest:false}]};
const output=[
  pack("save",[old],[edit]),
  pack("import",repeated(85,old),repeated(80,edit)),
  pack("save",repeated(65,old),repeated(65,edit)),
  pack("save",[old],[gap]),
  pack("save",[edit],[edit]),
  a.activityEvent("export",{lines:[edit]}),
  a.activityEvent("save",{lines:[edit]})
];
console.log(JSON.stringify(output));
'''
        raw = subprocess.check_output([shutil.which("node"), "-e", script, str(adapter)],
                                      cwd=root, text=True, timeout=15)
        events = json.loads(raw)
        self.assertEqual(events[0], {"schema":"karaoke-activity-v1","kind":"save","lines":1,"checks":0,
            "evidence":{"status":"complete","compared":1,"unchanged":0,"skipped":0,"truncated":0,
                        "changes":[[70,0,65,[[0,70,0]],[[0,65,0]]]]}})
        self.assertEqual(events[1]["evidence"], {"status":"incomplete","compared":0,"unchanged":0,
                                                  "skipped":85,"truncated":0,"changes":[]})
        self.assertEqual(events[2]["evidence"]["truncated"],1)
        self.assertEqual(len(events[2]["evidence"]["changes"]),64)
        self.assertTrue(all(s._event(e) for e in events))
        reasons = ["binding_missing_or_invalid", "incomplete_comparison", "incomplete_comparison",
                   "binding_missing_or_invalid", "unchanged_save_or_import", "passive_workflow",
                   "comparison_unavailable"]
        obs = [{"observation": h(["adapter",i]),"event":e} for i,e in enumerate(events)]
        auth = {"schema":s.SCHEMA,"mode":"synthetic","now":NOW,"bindings":{},"scopes":{}}
        screened = s.screen(obs,auth)
        for identifier, reason in zip(obs,reasons):
            self.assertEqual({x["reason"] for x in screened["private_decisions"]
                              if x["observation"]==identifier["observation"]}, {reason})
        self.assertEqual(screened["private_review_candidates"],[])
        # Independent synthetic binding may reach review; a gap accepted for
        # observation is not a complete budget and stays quarantined.
        fixtures=[fixture("adapter-valid",evt=events[0]),fixture("adapter-gap",evt=events[3])]
        rows, auth = batch(fixtures)
        result=s.screen(rows,auth)
        self.assertEqual(result["aggregate"]["line-timing"]["dispositions"]["candidate-for-review"],1)
        self.assertEqual(result["aggregate"]["line-timing"]["reasons"]["noncontiguous_unit_budget"],1)
        self.assertEqual(result["confirmed_labels"],0)
        self.assertFalse(result["training_eligible"])

    def test_incomplete_counter_and_payload_limits(self):
        e=event(lines=80,status="incomplete",skipped=85,changes=[])
        self.assertTrue(s._event(e))
        e["evidence"]["skipped"]=79
        self.assertFalse(s._event(e))
        e=event(lines=1,status="incomplete")
        self.assertFalse(s._event(e))
        # Numeric payload cap matches the adapter even for finite valid units.
        units=[[i*60000,(i+1)*60000,0] for i in range(128)]
        changes=[[7680000,0,7680000,units,units] for _ in range(64)]
        e=event(lines=64,changes=changes)
        self.assertFalse(s._event(e))

    def test_duplicate_manual_import_valid_not_displaced(self):
        first = fixture("manual", family="verified")
        second = fixture("import", family="verified",kind="import")
        third = fixture("no-binding", family="verified")
        obs,auth=batch([first,second,(third[0],None,None)])
        r=s.screen(obs,auth)
        self.assertEqual(r["aggregate"]["unit-timing"]["dispositions"]["candidate-for-review"],1)
        self.assertEqual(r["aggregate"]["unit-timing"]["dispositions"]["duplicate"],1)
        self.assertEqual(r["aggregate"]["unit-timing"]["distinct_review_families"],1)
        self.assertEqual(r["aggregate"]["unit-timing"]["dispositions"]["quarantined"],1)
        self.assertEqual(r,s.screen(list(reversed(obs)),auth))

    def test_same_family_different_tracks_not_extra_family_votes(self):
        first=fixture("same-family-track-one",family="one-family")
        second=fixture("same-family-track-two",family="one-family",patch={"track":h("other-track")})
        obs,auth=batch([first,second])
        a=s.screen(obs,auth)["aggregate"]["unit-timing"]
        self.assertEqual(a["dispositions"]["candidate-for-review"],2)
        self.assertEqual(a["distinct_review_families"],1)

    def test_revision_supersession_revert(self):
        first=fixture("old",family="family")
        second=fixture("current",family="family",change=[100,0,100,EDIT,BASE],
                       patch={"parent":first[1]["revision"],"revision":h("revert")})
        graph=first[2]
        graph["head"]=second[1]["revision"]
        graph["revisions"].append(second[2]["revisions"][-1])
        obs,auth=batch([first,(second[0],second[1],graph)])
        r=s.screen(obs,auth)["aggregate"]["unit-timing"]
        self.assertEqual(r["reasons"],{"reverted_to_source":1,"superseded_revision":1})
        self.assertEqual(r["dispositions"]["candidate-for-review"],0)

    def test_current_scope_withdrawal_invalidates_previous_revision(self):
        o,b,g=fixture("withdrawn-scope")
        obs,auth=batch([(o,b,g)])
        g["consent"]="withdrawn"
        self.assertEqual(s.screen(obs,auth)["aggregate"]["unit-timing"]["reasons"],{"terminal_consent":1})

    def test_exact_types_and_private_output(self):
        o,b,g=fixture("x")
        obs,auth=batch([(o,b,g)])
        for invalid in [float("nan"),float("inf"),100.0,True,-1]:
            malformed=copy.deepcopy(o)
            malformed["event"]["evidence"]["changes"][0][0]=invalid
            r=s.screen([malformed],auth)
            self.assertEqual(r["aggregate"]["unit-timing"]["reasons"],{"malformed_observation":1})
            self.assertNotIn(o["observation"],str(r["aggregate"]))
        self.assertEqual(s.screen([o,o],auth)["aggregate"]["unit-timing"]["reasons"],{"repeated_observation_id":2})
        with self.assertRaises(ValueError):
            s.screen(obs,dict(auth,mode="real"))
        with self.assertRaises(ValueError):
            s.screen(obs,dict(auth,unexpected=True))

    def test_conflicting_revision_target_binding_receipt(self):
        o,b,g=fixture("x")
        obs,auth=batch([(o,b,g)])
        g["revisions"][1]["target"]=h("mismatch")
        self.assertEqual(s.screen(obs,auth)["aggregate"]["unit-timing"]["reasons"],{"revision_target_mismatch":1})
        b["event_receipt"]=h("mismatch")
        self.assertEqual(s.screen(obs,auth)["aggregate"]["unit-timing"]["reasons"],{"event_receipt_mismatch":1})


if __name__ == "__main__":
    unittest.main()
