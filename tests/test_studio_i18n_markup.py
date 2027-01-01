"""Static Studio UI locale bindings and invariant media/timing direction."""
import json
from html.parser import HTMLParser
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
VOID = {"meta", "link", "input", "br", "img", "hr", "source", "area",
        "base", "col", "embed", "param", "track", "wbr"}
# Logos, icons, fixed technical tokens and numeric/dynamic defaults.
FIXED = {"A", "✦", "＋", "↻", "◉", "API / Swagger", "↗", "Tiếng Việt",
         "01", "02", "03", "↑", "MP4 · MKV · WAV · MP3 · FLAC…", "♫",
         "⚙", "CPU", "NVIDIA CUDA", "▶", "CHECK", "≡", "⌕", "#", "•"}
DYNAMIC = {"lyricsCount", "retryApply", "durationBadge", "playheadTime",
           "progressText", "lineCount", "unitCount", "checkCount", "recoveredCount", "transportCurrent", "transportDuration", "primaryAss", "secondaryAss"}


class Markup(HTMLParser):
    def __init__(self, keys):
        super().__init__()
        self.keys = keys
        self.stack = []
        self.ids = {}
        self.unbound = []
        self.bad = []
        self.bindings = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            if attrs["id"] in self.ids:
                self.bad.append(("duplicate id", attrs["id"]))
            self.ids[attrs["id"]] = (tag, attrs)
        if self.stack and self.stack[-1][1].get("data-i18n"):
            self.bad.append(("nonleaf text binding", self.stack[-1]))
        for attr, value in attrs.items():
            if attr.startswith("data-i18n"):
                self.bindings += 1
                if value not in self.keys:
                    self.bad.append(("unknown key", value))
            if attr in {"title", "aria-label", "placeholder"}:
                if f"data-i18n-{attr}" not in attrs:
                    self.bad.append(("unbound attribute", tag, attr, value))
        if tag not in VOID:
            self.stack.append((tag, attrs))

    def handle_endtag(self, tag):
        if tag not in VOID:
            if not self.stack or self.stack[-1][0] != tag:
                self.bad.append(("mismatched tag", tag))
            else:
                self.stack.pop()

    def handle_data(self, value):
        value = value.strip()
        if not value or not self.stack:
            return
        if any(tag == "script" or "data-i18n" in attrs for tag, attrs in self.stack):
            return
        tag, attrs = self.stack[-1]
        if value not in FIXED | {"↶5", "5↷", "/", "◖))", "⛶"} and attrs.get("id") not in DYNAMIC:
            self.unbound.append((tag, attrs.get("id"), value))


class StudioI18nMarkupTests(unittest.TestCase):
    def test_static_bindings_cover_all_ui_text(self):
        keys = json.loads((ROOT / "frontend/locales/en.json").read_text(encoding="utf8"))
        html = (ROOT / "frontend/index.html").read_text(encoding="utf8")
        parser = Markup(set(keys))
        parser.feed(html)
        self.assertEqual(parser.stack, [])
        self.assertEqual(parser.bad, [])
        self.assertEqual(parser.unbound, [])
        self.assertGreaterEqual(parser.bindings, 150)
        self.assertLess(html.index("/studio/assets/i18n.js"), html.index("/studio/assets/studio.js"))
        self.assertEqual(parser.ids["languageSelect"][1]["data-i18n-aria-label"], "settings.language")
        for ident in ("timeline", "playheadTime", "durationBadge", "track", "playerStage", "mediaTransport", "transportCurrent", "transportDuration", "primaryAss", "secondaryAss"):
            self.assertEqual(parser.ids[ident][1]["dir"], "ltr")
        # User-supplied text is never a static translation target.
        for ident in ("lyrics", "fileName", "caption", "lineRows"):
            self.assertNotIn("data-i18n", parser.ids[ident][1])

    def test_rtl_keeps_timing_axis_and_timecodes_ltr(self):
        css = (ROOT / "frontend/studio.css").read_text(encoding="utf8")
        self.assertIn("#timeline,.timeline-heading .mono,#durationBadge,#progressText", css)
        self.assertIn("direction:ltr;unicode-bidi:isolate", css)
        self.assertIn("[dir=rtl] .sidebar{border-right:0;border-left:", css)
        self.assertIn("[dir=rtl] #lineRows td:nth-child(2)", css)


if __name__ == "__main__":
    unittest.main()
