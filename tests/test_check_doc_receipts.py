"""Synthetic Markdown receipt fixtures; no private artifact access."""
import io
import unittest
from contextlib import redirect_stdout,redirect_stderr
from pathlib import Path
from unittest.mock import Mock,patch

from scripts import check_doc_receipts as check


GOOD="a1"*32
INVALID="g"*64
TRUNCATED=GOOD[:-1]


class DocumentationReceiptTests(unittest.TestCase):
    def test_lf_crlf_tab_bom_and_valid_fields(self):
        content=(f"Manifest SHA-256:\n\t`{GOOD}`.\n"
                 f"SHA256: {GOOD.upper()}\n"
                 f"parent SHA-256 `{GOOD}`; seed 931.\n"
                 f"## Execution receipt\nAggregate SHA-256 {GOOD}. "
                 f"Original generated report SHA-256 {GOOD}. "
                 f"Measured source SHA-256 {GOOD}; note.\n")
        for data in (content.encode(),content.replace("\n","\r\n").encode(),
                     b"\xef\xbb\xbf"+content.encode()):
            self.assertEqual(check.check_bytes(data),[])

    def test_backspace_control_line_and_no_sensitive_value(self):
        data=f"## Execution receipt\r\nOriginal generated report SHA-256 \bc{GOOD[2:]}.\r\n".encode()
        got=check.check_bytes(data)
        self.assertIn(check.Violation(2,"unexpected ASCII control byte 0x08"),got)
        self.assertTrue(all(v.line==2 for v in got))
        self.assertNotIn(GOOD,str(got))

    def test_all_disallowed_ascii_control_examples(self):
        data=b"normal\n"+bytes([0,1,7,11,12,14,27,31,127])+b"\n"
        got=check.check_bytes(data)
        self.assertEqual(len(got),9)
        self.assertTrue(all(v.line==2 and "ASCII control byte" in v.reason for v in got))

    def test_invalid_hex_and_truncated_explicit_fields(self):
        data=(f"Aggregate SHA-256: `{INVALID}`\n"
              f"Digest SHA-256:\n  `{TRUNCATED}`.\n"
              f"SHA256 = {INVALID}\n"
              f"SHA-256: {TRUNCATED}\n").encode()
        got=check.check_bytes(data)
        self.assertEqual([v.line for v in got],[1,3,4,5])
        self.assertTrue(all("64 hexadecimal" in v.reason for v in got))

    def test_bare_inline_original_receipt_and_multiple_fields(self):
        data=(f"## Execution receipt\nAggregate SHA-256 {GOOD}. "
              f"Original generated report SHA-256 {TRUNCATED}. "
              f"Measured source SHA-256 {GOOD}; note.\n"
              f"Original generated report SHA-256 oops.\n").encode()
        self.assertEqual([v.line for v in check.check_bytes(data)],[2,3])

    def test_invalid_hex_code_literal_and_unclosed_backtick(self):
        data=(f"SHA-256 `{INVALID}`.\n"
              f"SHA-256: `{GOOD}\n"
              "SHA-256: ``\n").encode()
        self.assertEqual([v.line for v in check.check_bytes(data)],[1,2,3])

    def test_explicit_receipt_list_and_nested_sibling(self):
        good=(f"- Aggregate JSON SHA-256 (private file; only hash published):\n"
              f"  - Control: `{GOOD}`\n"
              f"  - Expanded `{GOOD}`\n"
              "- Sources and protocol: a link.\n"
              "Aggregate receipts (SHA-256):\n\n"
              f"- `path:example.json`: `{GOOD}`\n\n"
              "- Unrelated list item.\n")
        self.assertEqual(check.check_bytes(good.encode()),[])
        bad=good.replace(f"Expanded `{GOOD}`",f"Expanded `{TRUNCATED}`")
        self.assertEqual([v.line for v in check.check_bytes(bad.encode())],[3])

    def test_plain_explanatory_prose_not_digest_fields(self):
        prose=("SHA-256 digests are verified before scoring.\n"
               "The SHA-256 hashes remain private.\n"
               "A SHA-256 mismatch is a provenance error.\n"
               "Verify each archive by SHA-256/size and revision.\n"
               "SHA-256: a cryptographic hash function.\n"
               "The SHA-256 `checksum` field records metadata.\n"
               "About SHA-256:\n- it is a hash function\n"
               "Examples, not receipts:\n```powershell\n"
               "Get-FileHash -Algorithm SHA256\n"
               "SHA-256: illustrative-not-a-digest\n```\n"
               "~~~text\nSHA-256: fake\n~~~\n")
        self.assertEqual(check.check_bytes(prose.encode()),[])

    def test_invalid_utf8_has_line_only(self):
        got=check.check_bytes(b"header\n\xff")
        self.assertEqual(got,[check.Violation(2,"invalid UTF-8 Markdown")])

    def test_scope_excludes_private_and_non_markdown(self):
        names=b"README.md\0docs/a.md\0outputs/private.md\0models/x.md\0docs/large.json\0"
        with patch.object(check.subprocess,"check_output",return_value=names) as call:
            result=[rel.as_posix() for rel,_ in check.tracked_public_markdown()]
        self.assertEqual(result,["README.md","docs/a.md"])
        self.assertEqual(call.call_args.args[0],["git","ls-files","-z","--","README.md","docs"])

    def test_cli_only_reports_location_and_reason(self):
        fake=Mock();fake.read_bytes.return_value=b"Original text not for output\nSHA-256: secret-invalid\n"
        with patch.object(check,"tracked_public_markdown",return_value=[(Path("docs/mock.md"),fake)]):
            stdout,stderr=io.StringIO(),io.StringIO()
            with redirect_stdout(stdout),redirect_stderr(stderr):
                self.assertEqual(check.main(),1)
        self.assertIn("docs/mock.md:2:",stderr.getvalue())
        self.assertNotIn("secret-invalid",stderr.getvalue())
        self.assertNotIn("Original text",stderr.getvalue())
        self.assertEqual(stdout.getvalue(),"")


if __name__=="__main__":
    unittest.main()
