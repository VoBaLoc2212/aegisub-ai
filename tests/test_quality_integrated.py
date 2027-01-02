"""Cross-phase end-to-end regression using generated media and synthetic-only evidence."""
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import re
import struct
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import wave

from fastapi.testclient import TestClient

import app as desktop
from aegisub_ai import batch, recognize as recognition
from aegisub_ai.ass import read_time
from aegisub_ai.lyrics import v4_eval, v4_pipeline as v4
from aegisub_ai.subtitle_export import render_ass


ROOT = Path(__file__).resolve().parents[1]
PROFILE = {"format": "aegisub-break-1", "weights": [0.0] * 11,
           "head": -5, "tail": 5}


def pulse_wave():
    """Two seconds of non-musical alternating square pulses, mono PCM16."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setparams((1, 2, 16000, 0, "NONE", ""))
        out.writeframes(struct.pack("<32000h", *(
            3000 if (i // 17) % 2 else -3000 for i in range(32000)
        )))
    return buffer.getvalue()


def fake_transcriber():
    # Only the learned ASR stage is substituted. FFmpeg decoding, frame
    # energy, extraction, grouping, HTTP validation and export stay real.
    words = [
        SimpleNamespace(word=" ta", start=.25, end=.65, probability=.98),
        SimpleNamespace(word=" na", start=.85, end=1.20, probability=.98),
        SimpleNamespace(word=" po", start=1.30, end=1.65, probability=.98),
    ]
    segment = SimpleNamespace(words=words, text=" ta na po", start=.25, end=1.65)
    return Mock(transcribe=Mock(return_value=([segment], SimpleNamespace(language="en"))))


def events(ass):
    parsed = []
    for row in ass.splitlines():
        if row.startswith("Dialogue:"):
            fields = row.split(",", 9)
            start, end = map(read_time, fields[1:3])
            tags = re.findall(r"\{\\(kf?)(-?\d+)\}", fields[9])
            text = re.sub(r"\{\\kf?-?\d+\}", "", fields[9])
            parsed.append((start, end, text, [(tag, int(d)) for tag, d in tags]))
    return parsed


class QualityIntegratedTests(unittest.TestCase):
    def setUp(self):
        outputs = ROOT / "outputs"
        outputs.mkdir(exist_ok=True)
        tmp = TemporaryDirectory(prefix="phase5-synthetic-", dir=outputs)
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.wave = self.folder / "fixture.wav"
        self.wave.write_bytes(pulse_wave())
        self.client = TestClient(desktop.app, base_url="http://localhost")
        self.addCleanup(self.client.close)
        self.headers = {"X-Aegisub": desktop.TOKEN}

    def post(self, route, **kw):
        return self.client.post(route, headers=self.headers, **kw)

    def read_media(self, path):
        response = self.post("/read", files={
            "media": (path.name, path.read_bytes(), "application/octet-stream")},
            data={"language": "en", "track": "0", "device": "cpu"})
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data["format"], "aegisub-words-1")
        self.assertEqual(data["duration"], 200)
        self.assertEqual([(w["start"], w["end"], w["text"]) for w in data["words"]],
                         [(25, 65, " ta"), (85, 120, " na"), (130, 165, " po")])
        return data

    def assert_events(self, ass, tag, bounds_text, durations):
        parsed = events(ass)
        self.assertEqual([(a, b, t) for a, b, t, _ in parsed], bounds_text)
        self.assertEqual(len(parsed), len(durations))
        for (start, end, _, tags), expected in zip(parsed, durations):
            self.assertEqual(tags, expected)
            if tag != "off":
                self.assertTrue(all(d >= 0 for _, d in tags))
                self.assertEqual(sum(d for _, d in tags), end - start)
            self.assertLess(start, end)
            self.assertGreaterEqual(start, 0)
            self.assertLessEqual(end, 200)

    def test_media_upload_group_render_round_trip(self):
        # Mux the exact generated WAV into an MKV with a tiny black frame stream.
        # The pinned local executable is resolved by production code; all input
        # and output paths are test-owned inside the temporary workspace folder.
        clip = self.folder / "fixture.mkv"
        result = subprocess.run([
            recognition.ffmpeg_executable(), "-nostdin", "-v", "error",
            "-f", "lavfi", "-i", "color=c=black:s=32x32:r=10:d=2",
            "-i", str(self.wave), "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "ffv1", "-c:a", "pcm_s16le", str(clip)
        ], capture_output=True, check=False, shell=False, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        transcriber = fake_transcriber()
        with patch.object(recognition, "engine", return_value=transcriber) as engine:
            wav_data = self.read_media(self.wave)
            video_data = self.read_media(clip)
        self.assertEqual(wav_data, video_data)
        self.assertEqual(engine.call_count, 2)
        self.assertEqual(transcriber.transcribe.call_count, 2)
        for args, _ in transcriber.transcribe.call_args_list:
            self.assertEqual(args[0].size, 32000)
        # A synthetic timing profile intentionally widens the first/last bounds.
        # Ass text and timing must be the same on all export variants.
        lines = None
        for tag in ("off", "k", "kf"):
            response = self.post("/export", json={"data": wav_data, "model": PROFILE, "tag": tag})
            self.assertEqual(response.status_code, 200, response.text)
            data = response.json()
            self.assertEqual([(x["start"], x["end"], x["text"]) for x in data["lines"]],
                             [(20, 170, "ta na po")])
            if lines is None:
                lines = data["lines"]
            self.assertEqual(data["lines"], lines)
            expected = [] if tag == "off" else [
                ("k", 5), (tag, 40), ("k", 20), (tag, 35),
                ("k", 10), (tag, 35), ("k", 5)]
            self.assert_events(data["ass"], tag, [(20, 170, "ta na po")], [expected])
            rerender = self.post("/render/ass", json={
                "lines": lines, "karaoke": tag != "off", "tag": "kf" if tag == "off" else tag})
            self.assertEqual(rerender.status_code, 200, rerender.text)
            self.assertEqual(rerender.json()["ass"], data["ass"])
        # Editing can insert a zero duration rest (rounding); it is not a
        # reversed interval. Independent rows may overlap without changing order.
        edited = deepcopy(lines[0])
        edited["words"].insert(1, {"start": 65, "end": 65, "text": "", "plain": False})
        overlap = {"start": 150, "end": 180, "text": "zo", "review": False,
                   "words": [{"start": 155, "end": 175, "text": "zo", "plain": False}]}
        for tag in ("k", "kf"):
            response = self.post("/render/ass", json={
                "lines": [edited, overlap], "karaoke": True, "tag": tag})
            self.assertEqual(response.status_code, 200, response.text)
            self.assert_events(response.json()["ass"], tag,
                               [(20, 170, "ta na po"), (150, 180, "zo")],
                               [[("k", 5), (tag, 40), (tag, 0), ("k", 20),
                                 (tag, 35), ("k", 10), (tag, 35), ("k", 5)],
                                [("k", 5), (tag, 20), ("k", 5)]])
        plain = {k: v for k, v in overlap.items() if k != "words"}
        response = self.post("/render/ass", json={"lines": [plain]})
        self.assertEqual(response.status_code, 200)
        self.assert_events(response.json()["ass"], "off", [(150, 180, "zo")], [[]])
        invalid = deepcopy(edited)
        invalid["words"][2]["start"] = 52  # overlaps earlier unit, even within line
        response = self.post("/render/ass", json={"lines": [invalid], "karaoke": True})
        self.assertEqual(response.status_code, 422, response.text)

    def test_cache_recovery_to_paired_upload_and_render(self):
        cache = self.folder / "cache"
        cache.mkdir()
        config = {"language": "en"}
        digest = batch.media_digest(self.wave)
        key = hashlib.sha256(json.dumps([digest, config, "batch-1"], sort_keys=True).encode()).hexdigest()
        entry = cache / (key + ".words.json")
        entry.write_bytes(b'{"format":')
        transcriber = fake_transcriber()
        with patch.object(recognition, "engine", return_value=transcriber) as engine:
            data, cached = batch.prepare(self.wave, digest, config, cache)
            self.assertFalse(cached)
            same, cached = batch.prepare(self.wave, digest, config, cache)
            self.assertTrue(cached)
            self.assertEqual(data, same)
        engine.assert_called_once()
        transcriber.transcribe.assert_called_once()
        self.assertEqual(json.loads(entry.read_text("utf-8")), data)
        self.assertEqual(list(cache.iterdir()), [entry])
        export = self.post("/export", json={"data": data, "model": PROFILE, "tag": "off"})
        self.assertEqual(export.status_code, 200, export.text)
        ass = export.json()["ass"]
        paired = [("files", ("FoO.words.json", b"\xef\xbb\xbf" + entry.read_bytes())),
                  ("files", ("foo.ASS", b"\xef\xbb\xbf" + ass.encode("utf-8")))]
        with patch.object(desktop, "train", return_value=PROFILE) as train:
            response = self.post("/train", files=paired)
            self.assertEqual(response.status_code, 200, response.text)
            train.assert_called_once_with([("foo.words.json", data, ass)])
            profile = response.json()
        rerender = self.post("/export", json={"data": data, "model": profile, "tag": "kf"})
        self.assertEqual(rerender.status_code, 200, rerender.text)
        self.assert_events(rerender.json()["ass"], "kf", [(20, 170, "ta na po")],
                           [[("k", 5), ("kf", 40), ("k", 20), ("kf", 35),
                             ("k", 10), ("kf", 35), ("k", 5)]])
        with patch.object(desktop, "train", side_effect=AssertionError("must reject before dispatch")) as train:
            # One byte beyond the documented per-file limit, paired and valid name.
            too_big = [paired[0], ("files", ("foo.ass", b"x" * (8 * 1024 * 1024 + 1)))]
            response = self.post("/train", files=too_big)
            self.assertEqual(response.status_code, 413, response.text)
            self.assertNotIn("foo.ass", response.text)
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            train.assert_not_called()

    def test_v4_stale_release_evidence_after_valid_adoption(self):
        # No production dataset, lock, weights, evaluation or frozen split.
        run = self.folder / "candidate"
        run.mkdir()
        (run / "model.pt").write_bytes(b"invented checkpoint identity only")
        hashes = {"model": v4.sha256(run / "model.pt"), **{n: "a" * 64 for n in (
            "decode", "evaluator", "v4_model", "baseline_model", "baseline_lock",
            "baseline_validation", "singing", "lexicon", "manifest")}}
        selection = {"eligible": True, "config": {"mode": "none"}}
        calibrator = {"center": [0.0], "scale": [1.0], "weights": [0.0, 0.0]}
        v4.atomic_json(run / "validation.json", dict(
            split="validation", hashes=hashes, manifest=hashes["manifest"], selection=selection,
            eligible=True, diagnostic=False, calibrator=calibrator))
        lock = dict(schema=1, selected_on="validation", eligible=True, diagnostic=False,
                    selection=selection, model=calibrator, hashes=hashes,
                    validation=v4.sha256(run / "validation.json"))
        v4.atomic_json(run / "locked.json", lock)
        baseline = dict(errors=20, chars=100, check=30, lines=100, hit100=75, units=100,
                        unchecked_misses=10, unchecked=70, severe_unchecked=20)
        candidate = dict(baseline, errors=10, check=10, hit100=90,
                         unchecked_misses=2, unchecked=90, severe_unchecked=4)
        gates, relative = v4_eval.eligibility(baseline, candidate)
        goals = v4_eval.aspirations(candidate)
        v4.atomic_json(run / "test.json", dict(
            split="test", lock=v4.sha256(run / "locked.json"), validation_eligible=True,
            diagnostic_only=False, release_eligible=relative and all(goals.values()),
            relative_gate=relative, gates=gates, aspirations=goals,
            totals={"baseline": baseline, "v4": candidate},
            metrics={"baseline": v4_eval.metrics(baseline), "v4": v4_eval.metrics(candidate)}))
        args = SimpleNamespace(diagnostic_failed_validation=False)
        with (patch.object(v4, "ROOT", self.folder),
              patch.object(v4, "current_source_hashes", return_value=hashes, create=True),
              patch.object(v4, "call", side_effect=AssertionError("no real scoring")) as runner):
            v4.evaluate(run, args)
            self.assertIs(v4.read(v4.registry_path(run))["release_eligible"], True)
            lock["fixture_revision"] = "replaced"
            v4.atomic_json(run / "locked.json", lock)
            with self.assertRaises(ValueError):
                v4.evaluate(run, args)
            state = v4.read(v4.registry_path(run))
            self.assertIs(state["release_eligible"], False)
            self.assertEqual(state["stage"], "failed")
            runner.assert_not_called()


if __name__ == "__main__":
    unittest.main()
