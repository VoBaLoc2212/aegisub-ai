"""KA01 synthetic entry-point and source integrity checks."""
import copy
import json
from pathlib import Path
import unittest

from aegisub_ai.v2.with_lyrics_baseline import CASES, PATHS, inspect_result, run_baseline, source_mapping


class WithLyricsBaselineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = run_baseline()
        cls.cases = {(r["recording_id"],r["path"]):r for r in cls.receipt["cases"]}

    def test_every_path_and_rejected_input_are_counted(self):
        self.assertEqual(self.receipt["schema"],"with-lyrics-baseline-v1")
        self.assertEqual(self.receipt["evidence"],"synthetic_only")
        self.assertFalse(self.receipt["comparator"]["acoustic_measurement"])
        self.assertEqual(len(self.cases),36)
        for path in PATHS:
            counts=self.receipt["aggregate"][path]
            self.assertEqual({k:v for k,v in counts.items() if k!="fusion_status"},
                             dict(jobs=12,valid=7,invalid=1,missing=0,rejected=4,lines=10,
                                  units=25,check_lines=1,asr_calls=0))
            self.assertEqual(counts["fusion_status"],{"not_run":4,
                 {"default":"applied","fusion_disabled":"off","enhancement_unavailable":"unavailable"}[path]:8})

    def test_locked_golden_output(self):
        golden=json.loads((Path(__file__).with_name("fixtures")/"with_lyrics_baseline_expected.json").read_text(encoding="utf8"))
        projected={"schema":"with-lyrics-baseline-golden-v1","aggregate":self.receipt["aggregate"],
                   "cases":[{k:c[k] for k in ("path","recording_id","status","errors","counts","reference")}|
                            {"prediction_lines":c["prediction"]["lines"] if c["prediction"] else None}
                            for c in self.receipt["cases"]]}
        self.assertEqual(projected,golden)

    def test_binding_dispatch_and_fallback_are_real_not_relabelled(self):
        declared=self.receipt["comparator"]
        self.assertEqual(declared["source_revision"],"01be1810951e774a4e21bc06721c6ce9edd9d231")
        self.assertEqual(declared["fusion_config"],[.75,1.6,4.,0.])
        for c in CASES:
            if c.get("error") or c.get("mapping_error"):
                continue
            d,o,f=(self.cases[(c["id"],p)] for p in PATHS)
            self.assertEqual(d["fusion"]["status"],"applied")
            self.assertEqual(d["fusion"]["config"],declared["fusion_config"])
            self.assertEqual(d["synthetic_encoder_calls"],1)
            self.assertEqual(o["fusion_calls"],0)
            self.assertEqual(f["fusion"],{"status":"unavailable","reason":"required_local_assets_missing"})
            self.assertEqual(f["fusion_calls"],1)
            self.assertEqual(f["synthetic_encoder_calls"],0)
            self.assertEqual(o["prediction"]["lines"],f["prediction"]["lines"])
            self.assertEqual(o["model_fixture_sha256"],d["model_fixture_sha256"])
            self.assertNotEqual(d["model_fixture_sha256"],declared["declared_model_bindings"]["timing"])
            for result in (d,o,f):
                self.assertEqual(result["asr_calls"],0)
                self.assertEqual(result["decode_calls"],1)
                self.assertEqual(result["timing_predict_calls"],1)
                self.assertEqual(result["track"],c["track"])
                self.assertTrue(result["export"]["reopened"])
                self.assertTrue(all(result["export"][tag] for tag in ("plain","k","kf")))

    def test_optional_encoder_cold_cache_offline_falls_back_without_network(self):
        # Isolate the actual optional loader's error path. The Hub transport is
        # deliberately mocked; this is not a real cold-cache inference run.
        import os
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        import numpy as np
        from aegisub_ai.checkpoints import sha256
        from aegisub_ai.v2 import manual_fusion
        from aegisub_ai.lyrics import encoder

        root = Path(__file__).resolve().parents[1] / "outputs"
        root.mkdir(exist_ok=True)
        with TemporaryDirectory(prefix=".ka01-offline-", dir=root) as tmp:
            base = Path(tmp)
            timing, duration, onset = (base / n for n in ("timing.bin", "duration.json", "onset.bin"))
            timing.write_bytes(b"synthetic timing fixture")
            duration.write_text("{}", encoding="utf8")
            onset.write_bytes(b"synthetic onset fixture")
            bindings = {k: sha256(p) for k, p in zip(("timing", "duration", "onset"), (timing, duration, onset))}
            with patch.dict(os.environ, {"HF_HUB_OFFLINE": "1"}), \
                 patch("aegisub_ai.v2.manual_fusion.BINDINGS", new=bindings), \
                 patch("aegisub_ai.v2.onset.load_detector", return_value=(object(), {"duration_sha256": bindings["duration"]})), \
                 patch("aegisub_ai.lyrics.encoder.Front", return_value=object()), \
                 patch("huggingface_hub.hf_hub_download", side_effect=[OSError("synthetic cache miss"), OSError("synthetic offline miss")]) as hub, \
                 patch("socket.socket.connect", side_effect=AssertionError("network forbidden")) as network, \
                 patch("aegisub_ai.lyrics.encoder.features", side_effect=AssertionError("no encoder output")) as features:
                result, receipt = manual_fusion.apply_installed(
                    np.zeros((1, 1)), np.zeros((1, 1)), np.zeros(160), [],
                    1, "k", timing, duration_path=duration, onset_path=onset)
            self.assertIsNone(result)
            self.assertEqual(receipt, {"status": "fallback", "reason": "OSError"})
            self.assertEqual(hub.call_count, 2)
            first, second = [call.kwargs for call in hub.call_args_list]
            self.assertTrue(first["local_files_only"])
            self.assertNotIn("local_files_only", second)
            self.assertEqual(first["revision"], encoder.REVISION)
            self.assertEqual(second["revision"], encoder.REVISION)
            network.assert_not_called()
            features.assert_not_called()

    def test_exact_units_source_spans_and_repeated_line_ids(self):
        p=self.cases[("pipe","default")]
        self.assertEqual(p["source"]["source_text"],"  Ka|ra o|ke!  ")
        row=p["source"]["rows"][0]
        self.assertTrue(row["explicit_boundaries"])
        self.assertEqual([x["text"] for x in row["units"]],["Ka","ra o","ke!"])
        for u in row["units"]:
            a,b=u["source_span"]
            self.assertEqual(row["source_line"][a:b],u["text"])
        r=self.cases[("repeated","default")]["source"]["rows"]
        self.assertEqual([row["source_row"] for row in r],[1,3])
        self.assertEqual([row["id"] for row in r],["l1","l2"])
        self.assertEqual([u["id"] for row in r for u in row["units"]],
                         ["l1:u1","l1:u2","l2:u1","l2:u2"])
        for result in self.cases.values():
            if result["status"]!="valid":
                continue
            for reference,actual in zip(result["reference"]["lines"],result["prediction"]["lines"],strict=True):
                self.assertEqual(reference["id"],actual["id"])
                self.assertEqual(reference["text"],actual["text"])
                self.assertEqual([(u["id"],u["text"]) for u in reference["units"]],
                                 [(u["id"],u["text"]) for u in actual["units"]])
            self.assertEqual(result["prediction"]["duration_cs"],result["reference"]["duration_cs"])
            self.assertGreater(result["prediction"]["runtime_ms"],0)

    def test_anchors_gaps_and_centisecond_export(self):
        for path in PATHS:
            row=self.cases[("anchored_gap",path)]["prediction"]["lines"][0]
            self.assertEqual((row["start_cs"],row["end_cs"]),(3,155))
            self.assertGreater(row["units"][1]["start_cs"],row["units"][0]["end_cs"])
            self.assertEqual([u["text"] for u in row["units"]],["ka","na"])

    def test_reading_is_separate_from_text_loss_and_checks(self):
        for path in PATHS:
            jp=self.cases[("japanese",path)]
            self.assertEqual(jp["source"]["source_text"],"\u30ab\u30ca")
            row=jp["source"]["rows"][0]
            self.assertEqual(row["mapping_kind"],"reading-row")
            self.assertEqual(row["normalized_text"],"kana")
            self.assertTrue(all(u["source_span"] is None for u in row["units"]))
            uncertain=self.cases[("japanese_uncertain",path)]
            self.assertTrue(uncertain["source"]["rows"][0]["uncertain_reading"])
            self.assertEqual(uncertain["counts"]["check_lines"],1)
            invalid=self.cases[("japanese_pipe_unsupported",path)]
            self.assertEqual(invalid["status"],"invalid")
            self.assertEqual(invalid["errors"],["japanese_explicit_boundary"])
            self.assertFalse(invalid["score_eligible"])
            self.assertIsNone(invalid["prediction"])

    def test_missing_lyrics_and_unsupported_syntax_never_predict(self):
        for path in PATHS:
            empty=self.cases[("empty",path)]
            self.assertEqual(empty["http_status"],422)
            for ident in ("empty","explicit_rest_unsupported","mixed_anchor_unsupported"):
                r=self.cases[(ident,path)]
                self.assertEqual(r["status"],"rejected")
                self.assertIsNone(r["prediction"])
                self.assertEqual(r["decode_calls"],0)
                self.assertEqual(r["timing_predict_calls"],0)
            small=self.cases[("too_short",path)]
            self.assertEqual(small["status"],"rejected")
            self.assertEqual(small["errors"],["insufficient_audio"])
            self.assertIsNone(small["prediction"])

    def test_schema_declared_fields_and_scope_match_receipt(self):
        schema=json.loads((Path(__file__).resolve().parents[1]/"docs"/"with-lyrics-baseline-v1.schema.json").read_text(encoding="utf8"))
        self.assertTrue(set(schema["required"]) <= self.receipt.keys())
        self.assertEqual(schema["properties"]["evidence"]["const"],"synthetic_only")
        fields=set(schema["$defs"]["case"]["required"])
        for row in self.receipt["cases"]:
            self.assertTrue(fields <= row.keys())
            self.assertIn(row["status"],schema["$defs"]["case"]["properties"]["status"]["enum"])
            self.assertIn(row["path"],schema["$defs"]["path"]["enum"])
            if row["prediction"] is not None:
                self.assertTrue(set(schema["$defs"]["record"]["required"]) <= row["prediction"].keys())

    def test_saved_legacy_jobs_reopen_and_export_without_alignment(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from fastapi.testclient import TestClient
        from aegisub_ai.backend.api import create_app
        from aegisub_ai.backend.store import atomic_json
        from aegisub_ai.backend.worker import write_subtitles
        root=Path(__file__).resolve().parents[1]/"outputs"
        root.mkdir(exist_ok=True)
        key="ka01-legacy-fixture-key-not-production"
        with TemporaryDirectory(prefix=".ka01-legacy-",dir=root) as tmp:
            base=Path(tmp).resolve(); timing=base/"dummy-timing.bin"; timing.write_bytes(b"synthetic, not a weight file")
            with patch.dict("aegisub_ai.backend.catalog.BUILTIN_MODELS",{"timing-default":("timing_v2",timing)},clear=True), \
                 patch("aegisub_ai.v2.automatic.run_auto",side_effect=AssertionError("recognition forbidden")) as auto, \
                 patch("aegisub_ai.recognize.recognize",side_effect=AssertionError("recognition forbidden")) as multilingual, \
                 patch("aegisub_ai.v2.align.run",side_effect=AssertionError("alignment forbidden")) as align:
                app=create_app(base/"service",key,start_worker=False)
                headers={"X-Aegisub-Key":key}
                with TestClient(app,base_url="http://localhost") as client:
                    for mode in ("auto_romaji","multilingual"):
                        # Simulate an already finished historical result, not a
                        # real recognition execution.
                        r=client.post("/api/v1/subtitles/jobs",headers=headers,
                                      files={"media":("fixture.wav",b"synthetic")},
                                      data={"mode":mode,"karaoke":"false","refine":"false"})
                        self.assertEqual(r.status_code,202)
                        job=r.json(); job_dir=app.state.store.directory(job["id"])
                        app.state.store.claim()
                        line={"text":"kana","start":20,"end":100,"review":False,"words":[
                            {"text":"ka","start":20,"end":60,"plain":False},
                            {"text":"na","start":60,"end":100,"plain":False}]}
                        data={"format":"aegisub-words-1","duration":110,"words":line["words"],"source":mode}
                        summary=write_subtitles(job_dir,job["params"],{"lines":[line],"duration":110},data,{})
                        atomic_json(job_dir/"result_manifest.json",summary)
                        app.state.store.finish(job["id"],"succeeded")
                        reopened=client.get(f"/api/v1/jobs/{job['id']}",headers=headers)
                        self.assertEqual(reopened.json()["params"]["mode"],mode)
                        self.assertEqual(reopened.json()["status"],"succeeded")
                        for karaoke, expected in (("false","kana"),("true",r"{\kf40}ka{\kf40}na")):
                            export=client.get(f"/api/v1/jobs/{job['id']}/render?karaoke={karaoke}&tag=kf",headers=headers)
                            self.assertEqual(export.status_code,200)
                            self.assertIn(expected,export.content.decode("utf-8-sig"))
                auto.assert_not_called(); multilingual.assert_not_called(); align.assert_not_called()

    def test_bad_predictions_never_receive_source_ids(self):
        src=source_mapping(next(c for c in CASES if c["id"]=="anchored_gap"))
        good={"lines":[{"start":3,"end":155,"text":"kana","review":False,"words":[
            {"text":"ka","start":24,"end":60,"plain":False},
            {"text":"na","start":98,"end":134,"plain":False}]}]}
        self.assertEqual(inspect_result(good,src,200)[0],"valid")
        for missing in ({},{"lines":[]}):
            status, reasons, mapped, counts = inspect_result(missing,src,200)
            self.assertEqual(status,"missing")
            self.assertIsNone(mapped)
            self.assertEqual(counts["lines"],0)
        variants=[]
        for mutate in (
                lambda a:a["lines"].append(copy.deepcopy(a["lines"][0])),
                lambda a:a["lines"][0].update(start=4),
                lambda a:a["lines"][0].update(text="ka"),
                lambda a:a["lines"][0]["words"].pop(),
                lambda a:a["lines"][0]["words"][1].update(text="ta"),
                lambda a:a["lines"][0]["words"][1].update(start=50),
                lambda a:a["lines"][0].update(words=None),
                lambda a:a["lines"][0].update(review="CHECK")):
            value=copy.deepcopy(good); mutate(value); variants.append(value)
        for value in variants:
            status, reasons, mapped, _=inspect_result(value,src,200)
            self.assertEqual(status,"invalid")
            self.assertTrue(reasons)
            self.assertIsNone(mapped)


if __name__ == "__main__":
    unittest.main()
