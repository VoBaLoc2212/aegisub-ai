"""Synthetic HTTP regression coverage for desktop export and training input."""
import copy
import io
import json
import re
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import app
from aegisub_ai import desktop_inputs as contracts
from aegisub_ai.ass import references
from aegisub_ai.subtitle_export import render_ass


PRIVATE = "INVENTED-PRIVATE-INPUT"
WORD_DATA = {
    "format": "aegisub-words-1", "duration": 100,
    "words": [{"start": 10, "end": 20, "text": "fixture", "plain": False,
               "prob": .9, "dip": .1, "segment": 0}],
}


def timed_line():
    return {
        "start": 100, "end": 160, "text": "ka na", "review": True,
        "words": [
            {"start": 105, "end": 120, "text": "ka", "plain": False, "prob": .9},
            {"start": 125, "end": 125, "text": " ", "plain": False},
            {"start": 125, "end": 150, "text": "na", "plain": False},
        ],
        "review_reasons": ["fixture"], "label": "fixture",
    }


def pair(stem="fixture", *, words=None, ass=b"synthetic ASS"):
    if words is None:
        words = json.dumps(WORD_DATA).encode()
    return [("files", (stem + ".words.json", words)),
            ("files", (stem + ".ass", ass))]


class DesktopInputTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app.app, base_url="http://127.0.0.1")
        self.addCleanup(self.client.close)
        self.headers = {"X-Aegisub": app.TOKEN}

    def assert_safe(self, response, status):
        self.assertEqual(response.status_code, status, response.text)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        self.assertNotIn(PRIVATE, response.text)
        self.assertNotIn(app.TOKEN, response.text)
        self.assertNotIn("Traceback", response.text)

    def post_render(self, line, **config):
        return self.client.post("/render/ass", headers=self.headers,
                                json={"lines": [line], **config})

    def test_valid_plain_and_karaoke_match_shared_export(self):
        line = timed_line()
        for karaoke, tag in ((False, "kf"), (True, "k"), (True, "kf")):
            with self.subTest(karaoke=karaoke, tag=tag):
                response = self.post_render(line, karaoke=karaoke, tag=tag)
                self.assertEqual(response.status_code, 200, response.text)
                exported = response.json()["ass"]
                self.assertEqual(exported, render_ass([line], karaoke=karaoke, tag=tag))
                self.assertEqual(references(exported), [(100, 160)])
                if karaoke:
                    self.assertEqual(sum(map(int, re.findall(r"\\kf?(\d+)", exported))), 60)
                else:
                    self.assertNotIn("\\k", exported)
        del line["words"]
        response = self.post_render(line)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn(",,ka na", response.json()["ass"])
        # Independent dialogue rows may overlap (e.g. distinct subtitle layers).
        response = self.client.post("/render/ass", headers=self.headers,
                                    json={"lines": [line, line]})
        self.assertEqual(response.status_code, 200, response.text)

    def test_strict_timed_fields_and_intervals_before_render(self):
        invalid = []
        for key in ("start", "end", "text", "review"):
            line = timed_line()
            del line[key]
            invalid.append(line)
        for key, value in (
            ("start", -1), ("start", True), ("start", "100"), ("start", 100.0),
            ("end", 100), ("end", 99), ("end", contracts.MAX_TIMESTAMP_CS + 1),
            ("text", [PRIVATE]), ("review", 1), ("words", None), ("words", [PRIVATE]),
        ):
            line = timed_line()
            line[key] = value
            invalid.append(line)
        for key, value in (
            ("start", 99), ("start", 121), ("end", 161), ("end", 104),
            ("start", False), ("end", "120"), ("text", PRIVATE.split("-")),
            ("plain", 0),
        ):
            line = timed_line()
            line["words"][0][key] = value
            invalid.append(line)
        line = timed_line()
        line["words"][1]["start"] = 119
        invalid.append(line)
        line = timed_line()
        del line["words"][0]["plain"]
        invalid.append(line)
        with patch("aegisub_ai.subtitle_export.render_ass") as render:
            for line in invalid:
                with self.subTest(line=line):
                    self.assert_safe(self.post_render(line, karaoke=True), 422)
            line = timed_line()
            line["words"] = []
            self.assert_safe(self.post_render(line, karaoke=True), 422)
            self.assert_safe(self.post_render(timed_line(), karaoke="true"), 422)
            self.assert_safe(self.post_render(timed_line(), tag=PRIVATE), 422)
            # Escaped lone surrogate parses as JSON but cannot render to UTF-8.
            self.assert_safe(self.client.post(
                "/render/ass", headers={**self.headers, "Content-Type": "application/json"},
                content=json.dumps({"lines": [{"start": 0, "end": 10,
                                                "text": "\ud800", "review": False}]}),
            ), 422)
            render.assert_not_called()

    def test_valid_train_pairs_preserve_content_and_casefold(self):
        files = pair("FiXtUrE", words=b"\xef\xbb\xbf" + json.dumps(WORD_DATA).encode(),
                     ass=b"\xef\xbb\xbfsynthetic ASS")
        files.reverse()
        with patch.object(app, "train", return_value={"profile": "fixture"}) as train:
            response = self.client.post("/train", headers=self.headers, files=files)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json(), {"profile": "fixture"})
            train.assert_called_once_with([("fixture.words.json", WORD_DATA, "synthetic ASS")])

    def test_invalid_recognition_payloads_are_safe_4xx(self):
        invalid = [None, [], {}, {"format": "invalid", "words": [PRIVATE]}]
        for key, value in (("prob", float("nan")), ("dip", 1.1),
                           ("segment", PRIVATE), ("plain", "false"), ("text", " "),
                           ("start", True), ("end", 101), ("start", 20)):
            data = copy.deepcopy(WORD_DATA)
            data["words"][0][key] = value
            invalid.append(data)
        data = copy.deepcopy(WORD_DATA)
        del data["words"][0]["end"]
        invalid.append(data)
        with patch.object(app, "train") as train:
            for data in invalid:
                with self.subTest(data=data):
                    response = self.client.post("/train", headers=self.headers,
                                                files=pair(PRIVATE, words=json.dumps(data).encode()))
                    self.assert_safe(response, 400)
            train.assert_not_called()

    def test_count_and_byte_boundaries(self):
        raw = json.dumps(WORD_DATA).encode()
        per_file = 512
        padded = raw + b" " * (per_file - len(raw))
        at_limit = pair(words=padded, ass=b"x" * per_file)
        with patch.multiple(contracts, TRAIN_MAX_FILES=2, TRAIN_MAX_FILE_BYTES=per_file,
                            TRAIN_MAX_TOTAL_BYTES=per_file * 2, TRAIN_CHUNK_BYTES=17), \
             patch.object(app, "TRAIN_MAX_TOTAL_BYTES", per_file * 2), \
             patch.object(app, "train", return_value={"ok": True}) as train:
            response = self.client.post("/train", headers=self.headers, files=at_limit)
            self.assertEqual(response.status_code, 200, response.text)
            train.assert_called_once()
            train.reset_mock()
            for oversized in (
                pair(words=padded + b" ", ass=b"x"),
                at_limit + [("files", (PRIVATE + ".ass", b"x"))],
            ):
                self.assert_safe(self.client.post("/train", headers=self.headers, files=oversized), 413)
            train.assert_not_called()
        with patch.multiple(contracts, TRAIN_MAX_FILE_BYTES=per_file, TRAIN_MAX_TOTAL_BYTES=1023,
                            TRAIN_CHUNK_BYTES=17), patch.object(app, "train") as train:
            self.assert_safe(self.client.post("/train", headers=self.headers, files=at_limit), 413)
            train.assert_not_called()

    def test_malformed_multipart_and_stream_limits_close_spools(self):
        # Send actual streamed bytes with a false length header; parser measures
        # the body and file bytes, not the client-supplied Content-Length.
        boundary = b"fixture-boundary"
        prefix = (b"--" + boundary + b"\r\nContent-Disposition: form-data; name=\"files\"; "
                  b"filename=\"" + PRIVATE.encode() + b".ass\"\r\n\r\n")
        suffix = b"\r\n--" + boundary + b"--\r\n"
        headers = {**self.headers, "Content-Type": "multipart/form-data; boundary=fixture-boundary",
                   "Content-Length": "1"}
        real_spool = tempfile.SpooledTemporaryFile
        opened = []

        def tracked_spool(**kwargs):
            file = real_spool(max_size=8)
            opened.append(file)
            return file

        with patch("starlette.formparsers.SpooledTemporaryFile", side_effect=tracked_spool), \
             patch.object(app, "train") as train, \
             patch.multiple(contracts, TRAIN_CHUNK_BYTES=7, TRAIN_MAX_FILE_BYTES=32,
                            TRAIN_MAX_TOTAL_BYTES=64, TRAIN_MAX_OVERHEAD_BYTES=512):
            # Complete multipart but oversized file.
            response = self.client.post("/train", headers=headers,
                                        content=iter([prefix, b"x" * 20, b"y" * 20, suffix]))
            self.assert_safe(response, 413)
            self.assertTrue(opened)
            self.assertTrue(all(file.closed for file in opened))
            # A truncated body must not silently train on completed earlier parts.
            response = self.client.post("/train", headers=headers, content=iter([prefix, b"x" * 20]))
            self.assert_safe(response, 400)
            self.assertTrue(all(file.closed for file in opened))
            # Oversized metadata/body is also bounded before parsing continues.
            response = self.client.post("/train", headers=headers, content=iter([prefix, b"x" * 600]))
            self.assert_safe(response, 413)
            self.assertTrue(all(file.closed for file in opened))
            train.assert_not_called()

    def test_invalid_content_type_and_multipart_shape(self):
        with patch.object(app, "train") as train:
            for content_type, body, status in (
                ("text/plain", PRIVATE, 422),
                ("multipart/form-data", PRIVATE, 400),
                ("multipart/form-data; boundary=fixture", PRIVATE, 400),
            ):
                response = self.client.post("/train", headers={**self.headers,
                                            "Content-Type": content_type}, content=body)
                self.assert_safe(response, status)
            response = self.client.post("/train", headers=self.headers,
                                        files={"unexpected": (PRIVATE, b"data")})
            self.assert_safe(response, 422)
            train.assert_not_called()

    def test_header_limit_and_unexpected_io_are_distinct(self):
        real_spool = tempfile.SpooledTemporaryFile
        opened = []

        def failing_spool(**kwargs):
            file = real_spool(max_size=8)
            opened.append(file)
            def fail_write(_data):
                raise OSError(PRIVATE)

            file.write = fail_write
            return file

        with patch.object(app, "train") as train, \
             patch.multiple(contracts, TRAIN_MAX_HEADER_BYTES=48, TRAIN_CHUNK_BYTES=11):
            self.assert_safe(self.client.post("/train", headers=self.headers, files=pair(PRIVATE)), 413)
            train.assert_not_called()
        with patch.object(app, "train") as train, \
             patch("starlette.formparsers.SpooledTemporaryFile", side_effect=failing_spool):
            self.assert_safe(self.client.post("/train", headers=self.headers, files=pair()), 500)
            self.assertTrue(opened)
            self.assertTrue(all(file.closed for file in opened))
            train.assert_not_called()

    def test_defensive_spool_reader_checks_actual_bytes(self):
        with patch.multiple(contracts, TRAIN_MAX_FILE_BYTES=4, TRAIN_CHUNK_BYTES=2):
            self.assertEqual(contracts.read_training_text(io.BytesIO(b"abcd"), 4), ("abcd", 4))
            for value, remaining in ((b"abcde", 10), (b"abcd", 3)):
                with self.assertRaises(contracts.HTTPException) as caught:
                    contracts.read_training_text(io.BytesIO(value), remaining)
                self.assertEqual(caught.exception.status_code, 413)


if __name__ == "__main__":
    unittest.main()