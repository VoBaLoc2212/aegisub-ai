import copy
import unittest

import numpy as np

from aegisub_ai.v2 import ka04_duration as d
from aegisub_ai.v2 import ka04_experiment as ka04
from aegisub_ai.v2 import ka05_experiment as experiment
from aegisub_ai.v2 import ka05_sustain as sustain


COMMIT="64ec9f25f72c9c7a6d390b7efaeddc00d8366402"


def scenario(name):
    return next(c for c in experiment.cases() if c["name"]==name)


def run(c,enabled=True,**overrides):
    source=c["source"]
    args=dict(duration_cs=source["duration_cs"],track=c["track"],score_track=c["track"],enabled=enabled)
    args.update(overrides)
    return sustain.refine_line(source["lines"][0],experiment.scores(c),**args)


class SustainTest(unittest.TestCase):
    def test_off_is_exact_current(self):
        for c in experiment.cases():
            line=c["source"]["lines"][0]
            self.assertEqual(run(c,False)["line"],d.allocate_line(line,mode="current")["line"])

    def test_held_release_moves_only_end(self):
        for name,delta in (("steady",14),("decay",18),("overlong",-16),("final",14)):
            c=scenario(name)
            before=copy.deepcopy(c)
            result=run(c)
            self.assertEqual(result["units"][0]["classification"],"held")
            self.assertEqual(result["units"][0]["delta_cs"],delta)
            self.assertEqual(c,before)
            self.assertEqual(result["line"]["units"][0]["start_cs"],c["source"]["lines"][0]["units"][0]["start_cs"])

    def test_ambiguity_retains_control(self):
        for name,reason in [("repeated","secondary_attack"),("breath","breath_conflict"),
                            ("accompaniment","release_not_resolved"),("uncertain","release_not_resolved"),
                            ("clipped_budget","release_not_resolved")]:
            c=scenario(name)
            result=run(c)
            self.assertEqual(result["units"][0]["classification"],"uncertain")
            self.assertEqual(result["units"][0]["reason"],reason)
            self.assertEqual(result["line"],c["source"]["lines"][0])

    def test_short_clean_vowel_not_held(self):
        scores=np.zeros((200,4),np.float32)
        scores[10:22,:2]=.9
        line=ka04._line(["a"],(20,160),[(20,80)])
        result=sustain.refine_line(line,scores,duration_cs=400,track=0,score_track=0,enabled=True)
        self.assertEqual(result["units"][0]["classification"],"not_held")
        self.assertEqual(result["line"],line)

    def test_locked_release_rest_anchors_and_export(self):
        self.assertEqual(run(scenario("locked"))["units"][0]["reason"],"locked_release")
        for c in experiment.cases():
            original=c["source"]["lines"][0]
            row=run(c)["line"]
            self.assertEqual({k:v for k,v in row.items() if k!="units"},
                             {k:v for k,v in original.items() if k!="units"})
            self.assertEqual(d._rest_spans(row),d._rest_spans(original))
            for u,v in zip(original["units"],row["units"],strict=True):
                self.assertEqual({k:x for k,x in u.items() if k!="end_cs"},
                                 {k:x for k,x in v.items() if k!="end_cs"})
                self.assertLessEqual(abs(u["end_cs"]-v["end_cs"]),20)
            self.assertEqual(ka04._check_export(row),2)
        guard=run(scenario("rest_guard"))["line"]
        self.assertEqual((guard["units"][1]["start_cs"],guard["units"][1]["end_cs"]),(100,118))
        self.assertEqual(guard["units"][2]["start_cs"],120)

    def test_fail_closed_bad_clock_track_and_scores(self):
        c=scenario("steady")
        self.assertEqual(run(c,score_track=100)["reason"],"track_mismatch")
        self.assertEqual(run(c,duration_cs=401)["reason"],"invalid_clock_or_scores")
        z=experiment.scores(c); z[0,0]=np.nan
        row=c["source"]["lines"][0]
        r=sustain.refine_line(row,z,duration_cs=c["source"]["duration_cs"],track=0,score_track=0,enabled=True)
        self.assertEqual(r["reason"],"invalid_clock_or_scores")
        self.assertEqual(row,r["line"])

    def test_target_and_label_not_predictor_inputs(self):
        for c in experiment.cases():
            changed=copy.deepcopy(c)
            changed["label"]="held" if c["label"]!="held" else "uncertain"
            changed["reference"]={}
            np.testing.assert_array_equal(experiment.scores(c),experiment.scores(changed))
            self.assertEqual(run(c),run(changed))

    def test_actual_ka02_sustain_view(self):
        audit=experiment.ka02_audit()
        self.assertEqual(audit["admitted_annotations"],3)
        self.assertEqual(audit["labels"],{"held":1,"repeated":1,"silence":1})
        self.assertEqual(audit["scored"],0)

    def test_full_comparison_retains_adversarial_harm(self):
        a=experiment.run_experiment(COMMIT)
        self.assertEqual(a,experiment.run_experiment(COMMIT))
        self.assertEqual(a["release"],"retain_stable")
        before,after=a["arms"]["current"],a["arms"]["sustain"]
        self.assertEqual((before["scorer"]["units"]["joint50"],after["scorer"]["units"]["joint50"]),(16,21))
        self.assertEqual((before["scorer"]["units"]["joint100"],after["scorer"]["units"]["joint100"]),(18,22))
        self.assertEqual((after["held"]["support"],after["nonheld"]["support"],after["uncertain"]["support"]),(7,4,1))
        self.assertEqual(after["held"]["early_cuts"],0)
        self.assertEqual(after["nonheld"]["false_sustain_calls"],1)
        mimic=next(r for r in after["focus_cases"] if r["scenario"]=="mimic_tail")
        self.assertEqual(mimic["signed_release_error_ms"],300)
        self.assertEqual(after["next_onset_max_abs_drift_ms"],0)
        self.assertEqual(after["focus_abstentions"],5)
        self.assertEqual(after["export_checks"],24)
        self.assertFalse(a["ka09_toy_comparison"]["gates"]["units_paired_family_joint100"])
        self.assertFalse(a["ka09_toy_comparison"]["protocol_pass"])


if __name__=="__main__":
    unittest.main()