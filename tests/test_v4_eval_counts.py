"""Synthetic V4 operation-counter regression tests."""
import json
import tempfile
import unittest
from collections import Counter
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import numpy as np

from aegisub_ai.lyrics import v4_eval as ev
from aegisub_ai.lyrics.v4_decode import design, calibrate
from aegisub_ai.workspace_guard import PROJECT
from test_v4_decode import base, view


def fixture():
    original=base()
    original["skipped"]=0
    original["recognition_v2"]={"corrected_lines":0}
    ref=([dict(label="ka",start_cs=10,end_cs=38),
          dict(label="ma",start_cs=38,end_cs=70)],[10],[70])
    proposal=dict(units=["ka","ma"],spans=None,prob=.8,delta=.2,
                  min_delta=.1,edit=.25,ratio=1.,flag=True)
    cfg=dict(mode="sparse",radius=0,delta=.1,min_delta=.05,prob=.5,edit=.3,flag_only=True)
    return original,ref,proposal,cfg


def timing(line):
    return [(w["start"],w["end"]) for w in line["words"]]


class EvalCountTests(unittest.TestCase):
    def test_operation_counts_match_rewrite_rejection_and_timing_only(self):
        old,ref,p,cfg=fixture()
        for config,proposal,expected in [
                (cfg,p,(1,0)),
                (cfg,dict(p,prob=.1),(0,0)),
                (dict(cfg,mode="none",radius=3),p,(0,1)),
                (dict(cfg,mode="none"),p,(0,0)),
                (dict(cfg,radius=3),p,(1,1))]:
            got,_=design(old,view(),view(),[[proposal]],config,{"ma":10})
            count=ev.decode_counts(got)
            self.assertEqual(tuple(count.values()),expected)
            self.assertEqual(count["v4_corrected_lines"],
                             int(got["lines"][0]["text"]!=old["lines"][0]["text"]))
            if config["mode"]=="none":
                self.assertEqual(count["v4_moved_lines"],
                                 int(timing(got["lines"][0])!=timing(old["lines"][0])))
            self.assertEqual(ev.assessment(got,ref)["corrected"],0)
            for threshold in (.2,.8):
                calibrated=calibrate(got,[.4],threshold,old)
                self.assertEqual(ev.decode_counts(calibrated),count)

    def test_missing_metadata_is_not_zero(self):
        old,*_=fixture()
        absent=ev.decode_counts(old)
        zero=ev.decode_counts(dict(old,v4={"corrected_lines":0,"moved_lines":0}))
        self.assertEqual(absent,{"v4_corrected_lines":None,"v4_moved_lines":None})
        self.assertEqual(zero,{"v4_corrected_lines":0,"v4_moved_lines":0})
        totals,coverage=ev.summarize_decode_counts({"a":absent,"b":zero})
        self.assertEqual(totals,absent)
        self.assertEqual(coverage,{"v4_corrected_lines":1,"v4_moved_lines":1})
        with self.assertRaises(ValueError):
            ev.decode_counts(dict(old,v4={"corrected_lines":True}))

    def test_two_songs_thresholds_and_metrics(self):
        old,ref,p,cfg=fixture()
        records=[("001",old,ref,(view(),view(),[[p]])),
                 ("002",deepcopy(old),ref,(view(),view(),[[dict(p,prob=.1)]]))]
        configs=[cfg,dict(cfg,mode="none",radius=3),dict(cfg,mode="none")]
        thresholds=[.2,.8]
        baseline=Counter()
        for _,base_result,r,_ in records:
            baseline.update(ev.assessment(base_result,r))
        with patch.object(ev,"fit",return_value={}), \
                patch.object(ev,"risk",side_effect=lambda model,x:np.full(len(x),.4)), \
                patch.object(ev,"design",wraps=design) as decoder:
            candidates,_,diagnostics=ev.validation_candidates(records,{"ma":10},baseline,configs,thresholds)
            self.assertEqual(decoder.call_count,6)
        for idx,cfg in enumerate(configs):
            expected=Counter()
            for threshold in thresholds:
                expected.clear()
                for _,base_result,r,(a,b,props) in records:
                    got,_=design(base_result,a,b,props,cfg,{"ma":10})
                    calibrated=calibrate(got,[.4],threshold,base_result)
                    expected.update(ev.assessment(calibrated,r))
                # Legacy evaluator computed pre-calibration assessment plus
                # CHECK-specific counts. All legacy metric/gate semantics stay.
                row=next(c for c in candidates if c["config_index"]==idx and c["threshold"]==threshold)
                self.assertEqual(row["metrics"],ev.metrics(expected))
                self.assertEqual((row["gates"],row["eligible"]),ev.eligibility(baseline,expected))
                self.assertEqual(row["counts"]["corrected"],0)
                self.assertEqual({k:row["counts"][k] for k in ev.V4_COUNT_FIELDS},
                                 diagnostics[idx]["counts"])
        self.assertEqual(diagnostics[0]["counts"],{"v4_corrected_lines":1,"v4_moved_lines":0})
        self.assertEqual(diagnostics[1]["counts"],{"v4_corrected_lines":0,"v4_moved_lines":2})
        self.assertEqual(diagnostics[2]["counts"],{"v4_corrected_lines":0,"v4_moved_lines":0})
        self.assertEqual(diagnostics[0]["songs"]["002"]["v4_corrected_lines"],0)

    def test_validation_entry_writes_exclusive_sidecar(self):
        old,ref,p,cfg=fixture()
        folder=PROJECT/"outputs"
        folder.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder) as td:
            run=Path(td);baseline_dir=run/"baseline";baseline_dir.mkdir()
            counts=ev.assessment(old,ref)
            (baseline_dir/"locked.json").write_text(json.dumps({"selection":{"counts":counts}}))
            rows=[{"id":i} for i in range(1,13)]
            records=[(str(i).zfill(3),old,ref,(view(),view(),[[p]])) for i in range(1,13)]
            with patch.object(ev,"load",return_value=(None,{},{"ma":10})), \
                 patch.object(ev,"evaluation_context",return_value=(rows,{"manifest_sha256":"synthetic"},None)), \
                 patch.object(ev,"validation_cases",return_value=records), \
                 patch.object(ev,"source_hashes",return_value={"model":"synthetic"}), \
                 patch.object(ev,"CONFIGS",[cfg]),patch.object(ev,"THRESHOLDS",[.2,.8]), \
                 patch.object(ev,"fit",return_value={}), \
                 patch.object(ev,"risk",side_effect=lambda model,x:np.full(len(x),.4)), \
                 patch.object(ev,"V3",baseline_dir):
                result=ev.validate(run,"cuda")
                artifact=run/"validation-decode-counts.json"
                report=json.loads((run/"validation.json").read_text())
                sidecar=json.loads(artifact.read_text())
                self.assertEqual(sidecar["configs"][0]["counts"]["v4_corrected_lines"],12)
                self.assertEqual(report["decode_counts_artifact"]["sha256"],ev.sha256(artifact))
                self.assertEqual(result["selection"]["counts"]["corrected"],0)
                originals={name:(run/name).read_bytes() for name in
                           ("locked.json","validation.json",artifact.name)}
                with self.assertRaises(FileExistsError):
                    ev.validate(run,"cuda")
                self.assertEqual(originals,{name:(run/name).read_bytes() for name in originals})


if __name__=="__main__":
    unittest.main()
