"""SEC07 regressions against the actual legacy ASGI entry point.

All fault payloads are invented; model, decoder, and trainer are replaced
with stubs. No media, real project data, weights or reference datasets.
"""

import sys
import unittest
from types import ModuleType
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient

import app as legacy


SENTINEL = "SEC07-SYNTHETIC-PRIVATE"
FAKE_PATH = r"C:\INVENTED\private\SEC07-SYNTHETIC-PRIVATE\model.bin"


class LegacyErrorBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(legacy.app, base_url="http://127.0.0.1")
        self.addCleanup(self.client.close)
        self.headers = {"X-Aegisub": legacy.TOKEN}

    def assert_safe(self, response, status):
        self.assertEqual(response.status_code, status, response.text)
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertNotIn(SENTINEL.casefold(), response.text.casefold())
        self.assertNotIn(SENTINEL.casefold(), str(response.headers).casefold())
        self.assertNotIn(FAKE_PATH, response.text)
        self.assertNotIn(legacy.TOKEN, response.text)
        self.assertNotIn("Traceback", response.text)

    def export_fault(self, exc):
        with patch.object(legacy, "export_project", side_effect=exc):
            return self.client.post("/export", json={"data": {}}, headers=self.headers)

    def test_expected_export_error_and_success(self):
        response = self.client.post("/export", json={"data": {}}, headers=self.headers)
        self.assert_safe(response, 400)
        self.assertEqual(response.json()["error"], "Cần tệp .words.json gốc do ứng dụng tạo.")
        with patch.object(legacy, "export_project", return_value={"lines": []}) as backend:
            response = self.client.post("/export", json={"data": {}}, headers=self.headers)
        self.assert_safe(response, 200)
        self.assertEqual(response.json(), {"lines": []})
        backend.assert_called_once()

    def test_arbitrary_exceptions_and_subclass_never_stringified_or_logged(self):
        class PrivateFailure(RuntimeError):
            def __str__(self):
                raise AssertionError("Exception text must not be rendered")

        class PrivateValueError(ValueError):
            pass

        expected = "Track đang im lặng. Hãy chọn track khác."
        errors = (
            RuntimeError(f"{SENTINEL} at {FAKE_PATH}"),
            OSError(5, SENTINEL, FAKE_PATH),
            ValueError(SENTINEL),
            ValueError(expected + SENTINEL),
            PrivateValueError(expected),
            PrivateFailure(),
            KeyError(SENTINEL),
            RuntimeError(legacy.TOKEN),
        )
        with self.assertLogs("app", level="WARNING") as captured:
            for exc in errors:
                with self.subTest(kind=type(exc).__name__):
                    response = self.export_fault(exc)
                    self.assert_safe(response, 500)
                    self.assertEqual(response.json(), {
                        "error": "Không thể hoàn thành yêu cầu. Vui lòng thử lại."
                    })
                    self.assertNotIn(type(exc).__name__, response.text)
        self.assertEqual(len(captured.records), len(errors))
        for record in captured.records:
            self.assertEqual(record.getMessage(), "Unexpected legacy desktop request failure.")
            self.assertIsNone(record.exc_info)
            self.assertIsNone(record.stack_info)
            self.assertNotIn(SENTINEL, record.getMessage())
            self.assertNotIn(legacy.TOKEN, record.getMessage())

    def test_read_expected_safe_category_omits_appended_ffmpeg_diagnostics(self):
        faults = (
            (ValueError("Track đang im lặng. Hãy chọn track khác."),
             "Track đang im lặng. Hãy chọn track khác."),
            (ValueError("Không đọc được audio. Hãy kiểm tra định dạng và track. "
                        + FAKE_PATH),
             "Không đọc được audio. Hãy kiểm tra định dạng và track."),
            (ValueError(f"Tệp {FAKE_PATH} sai phiên bản hoặc tải dở. Kiểm tra và tải lại."),
             "Mô hình tách giọng sai phiên bản hoặc tải dở. Kiểm tra và tải lại."),
        )
        for exc, expected in faults:
            with self.subTest(expected=expected):
                with patch.object(legacy, "resolve_model", return_value="synthetic"), \
                     patch.object(legacy, "recognize", side_effect=exc) as backend:
                    response = self.client.post(
                        "/read", data={"track": "0"},
                        files={"media": ("invented.wav", b"placeholder")},
                        headers=self.headers,
                    )
                self.assert_safe(response, 400)
                self.assertEqual(response.json(), {"error": expected})
                backend.assert_called_once()
                self.assertFalse(backend.call_args.args[0].exists())

    def test_v2_expected_validation_and_unexpected_failure(self):
        fake_auto = ModuleType("aegisub_ai.v2.automatic")
        fake_align = ModuleType("aegisub_ai.v2.align")

        def fail_auto(*args, **kwargs):
            raise RuntimeError(FAKE_PATH)

        def fail_align(*args, **kwargs):
            raise ValueError("Mốc ASS không hợp lệ: " + SENTINEL)

        fake_auto.run_auto = fail_auto
        fake_align.run = fail_align
        with patch.dict(sys.modules, {"aegisub_ai.v2.automatic": fake_auto,
                                      "aegisub_ai.v2.align": fake_align}):
            for path, status, expected in (
                ("/v2/auto", 500, "Không thể hoàn thành yêu cầu. Vui lòng thử lại."),
                ("/v2/align", 400, "Mốc ASS không hợp lệ. Hãy kiểm tra định dạng thời gian."),
            ):
                with self.subTest(path=path):
                    response = self.client.post(
                        path, data={"lyrics": "fixture"},
                        files={"media": ("invented.wav", b"placeholder")},
                        headers=self.headers,
                    )
                    self.assert_safe(response, status)
                    self.assertEqual(response.json(), {"error": expected})

    def test_render_ass_expected_and_unexpected_failure(self):
        for exc, status, expected in (
            (ValueError("No timed subtitle lines to export"), 400,
             "No timed subtitle lines to export"),
            (RuntimeError(FAKE_PATH), 500,
             "Không thể hoàn thành yêu cầu. Vui lòng thử lại."),
        ):
            with self.subTest(status=status):
                with patch("aegisub_ai.subtitle_export.render_ass", side_effect=exc) as render:
                    response = self.client.post(
                        "/render/ass", json={"lines": [
                            {"start": 0, "end": 10, "text": "fixture", "review": False}
                        ]}, headers=self.headers,
                    )
                self.assert_safe(response, status)
                self.assertEqual(response.json(), {"error": expected})
                render.assert_called_once()

    def test_train_input_validation_does_not_echo_names_or_json(self):
        # These multipart requests fail before the actual train call.
        base = SENTINEL
        cases = (
            ([("files", (base + ".words.json", b"{}"))], "Thiếu cặp tệp."),
            ([("files", (base + ".ass", b"fixture"))], "Thiếu cặp tệp."),
            ([("files", (base + ".ass", b"fixture")),
              ("files", (base.upper() + ".ASS", b"fixture"))], "Trùng tên tệp."),
            ([("files", (base + ".ass", b"\xff"))], "UTF-8"),
            ([("files", (base + ".words.json", SENTINEL.encode())),
              ("files", (base + ".ass", b"fixture"))], "không phải JSON hợp lệ"),
        )
        with patch.object(legacy, "train", side_effect=AssertionError("no fit")) as backend:
            for files, expected in cases:
                with self.subTest(expected=expected):
                    response = self.client.post("/train", files=files, headers=self.headers)
                    self.assert_safe(response, 400)
                    self.assertIn(expected, response.json()["error"])
            backend.assert_not_called()

    def test_known_wrapped_train_cause_is_safe_but_unknown_cause_is_not_public(self):
        data = b'{"format":"aegisub-words-1","duration":100,"words":[{"start":0,"end":10,"text":"fixture","plain":false,"prob":0.9,"dip":0.1,"segment":0}]}'
        files = [("files", (SENTINEL + ".words.json", data)),
                 ("files", (SENTINEL + ".ass", b"fixture"))]

        def known(*args):
            # Reproduce the existing learn.train filename/cause wrapper only.
            try:
                raise ValueError("Cần tệp .words.json gốc do ứng dụng tạo.")
            except ValueError as exc:
                raise ValueError(SENTINEL + ": " + str(exc)) from exc

        def unknown(*args):
            try:
                raise ValueError(FAKE_PATH)
            except ValueError as exc:
                raise ValueError(SENTINEL) from exc

        def invalid_ass_time(*args):
            try:
                raise ValueError("Mốc ASS không hợp lệ: " + SENTINEL)
            except ValueError as exc:
                raise ValueError(FAKE_PATH) from exc

        for backend, status, expected in (
            (known, 400, "Cần tệp .words.json gốc do ứng dụng tạo."),
            (unknown, 500, "Không thể hoàn thành yêu cầu. Vui lòng thử lại."),
            (invalid_ass_time, 400, "Mốc ASS không hợp lệ. Hãy kiểm tra định dạng thời gian."),
        ):
            with self.subTest(status=status):
                with patch.object(legacy, "train", side_effect=backend) as stub:
                    response = self.client.post("/train", files=files, headers=self.headers)
                self.assert_safe(response, status)
                self.assertEqual(response.json(), {"error": expected})
                stub.assert_called_once()

    def test_framework_validation_does_not_echo_input_or_context(self):
        with patch.object(legacy, "recognize") as recognize, \
             patch.object(legacy, "export_project") as export:
            response = self.client.post(
                "/read", files={"media": ("invented.wav", b"placeholder")},
                data={"track": SENTINEL}, headers=self.headers,
            )
            self.assert_safe(response, 422)
            self.assertIn("Track", response.json()["error"])
            response = self.client.post(
                "/export", json={"data": SENTINEL}, headers=self.headers,
            )
            self.assert_safe(response, 422)
            recognize.assert_not_called()
            export.assert_not_called()
        # A validator can carry raw input and arbitrary exception ctx.
        fault = RequestValidationError([{
            "loc": ("body", "track"), "type": "value_error",
            "msg": SENTINEL, "input": FAKE_PATH, "ctx": {"error": ValueError(SENTINEL)},
        }])
        response = self.export_fault(fault)
        self.assert_safe(response, 422)
        self.assertIn("Track", response.json()["error"])
        self.assertEqual(set(response.json()["detail"][0]), {"loc", "msg", "type"})

    def test_http_exceptions_cannot_bypass_boundary(self):
        for code, expected in (
            (400, "Dữ liệu yêu cầu không hợp lệ. Kiểm tra các trường và giới hạn."),
            (500, "Không thể hoàn thành yêu cầu. Vui lòng thử lại."),
        ):
            with self.subTest(code=code):
                response = self.export_fault(
                    HTTPException(code, detail={"internal": FAKE_PATH},
                                  headers={"X-Internal": SENTINEL})
                )
                self.assert_safe(response, code)
                self.assertEqual(response.json(), {"error": expected})
                self.assertNotIn("X-Internal", response.headers)

    def test_untrusted_http_method_headers_are_not_reflected(self):
        response = self.export_fault(
            HTTPException(405, detail=SENTINEL, headers={"Allow": "POST, " + SENTINEL})
        )
        self.assert_safe(response, 405)
        self.assertEqual(response.json(), {"detail": "Method Not Allowed"})
        self.assertNotIn("Allow", response.headers)

    def test_local_page_intentionally_delivers_token_and_never_caches(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(legacy.TOKEN, response.text)
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        blocked = self.client.get("/", headers={"Host": "external.invalid"})
        self.assert_safe(blocked, 403)

    def test_host_token_and_routing_still_fail_before_backend(self):
        with patch.object(legacy, "export_project") as backend:
            response = self.client.post("/export", json={"data": {}}, headers={
                "Host": "external.invalid", **self.headers,
            })
            self.assert_safe(response, 403)
            self.assertEqual(response.json()["error"], "Host không hợp lệ")
            for headers in ({}, {"X-Aegisub": SENTINEL}):
                response = self.client.post("/export", json={"data": {}}, headers=headers)
                self.assert_safe(response, 403)
                self.assertEqual(response.json()["error"], "Tải lại trang để kết nối.")
            backend.assert_not_called()
        response = self.client.get("/missing")
        self.assert_safe(response, 404)
        self.assertEqual(response.json(), {"detail": "Not Found"})
        response = self.client.get("/export")
        self.assert_safe(response, 405)
        self.assertEqual(response.json(), {"detail": "Method Not Allowed"})
        self.assertEqual(response.headers["Allow"], "POST")


if __name__ == "__main__":
    unittest.main()
