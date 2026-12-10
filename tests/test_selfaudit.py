import io
import contextlib
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import selfaudit


SAMPLE_LINKS = {
    "instagram": "https://www.instagram.com/p/ABC123/?igsh=xyz",
    "tiktok": "https://vm.tiktok.com/ZMabc123/",
    "facebook": "https://www.facebook.com/share/abc/?mibextid=abc",
    "chatgpt": "https://chatgpt.com/share/123e4567-e89b-12d3-a456-426614174000",
    "claude": "https://claude.ai/share/123e4567-e89b-12d3-a456-426614174000",
    "pinterest": "https://pin.it/AbC123",
    "suno": "https://suno.com/s/AbC123",
    "telegram": "https://t.me/joinchat/AbCdEf123",
    "sharepoint": "https://contoso.sharepoint.com/:x:/g/personal/user_contoso_com/abc",
    "substack": "https://example.substack.com/@user/note/abc?r=123",
    "notion": "https://foo.notion.site/abc123",
    "gdoc": "https://docs.google.com/document/d/abc123/edit",
    "github": "https://github.com/owner/repo/commit/abcdef1234567890",
    "gitlab": "https://gitlab.com/owner/repo/-/commit/abcdef1234567890",
    "linkedin": "https://www.linkedin.com/in/john-doe",
    "huggingface": "https://huggingface.co/someuser",
}


class LinkTests(unittest.TestCase):
    def test_every_identity_link_is_detected(self):
        for key, url in SAMPLE_LINKS.items():
            with self.subTest(site=key):
                findings = selfaudit.scan_text(f"katso {url} kiitos", Path("x.txt"))
                self.assertTrue(
                    any(item.category == f"link:{key}" and item.match == url for item in findings),
                    findings,
                )

    def test_plain_text_has_no_link_findings(self):
        findings = selfaudit.scan_text("ei linkkejä tässä", Path("x.txt"))
        self.assertEqual(findings, [])


class PiiTests(unittest.TestCase):
    def test_email_phone_and_ip_are_detected(self):
        text = "maili alice@example.com, ip 192.168.1.10, puh +358 40 123 4567"
        findings = selfaudit.scan_text(text, Path("x.txt"))
        categories = {item.category for item in findings}
        self.assertIn("email", categories)
        self.assertIn("ipv4", categories)
        self.assertIn("phone", categories)

    def test_dates_versions_and_snowflakes_are_not_phones(self):
        for text in (
            "2026-12-09",
            "09.12.2026",
            "192.168.1.1",
            "1234567890123456789",
            "2026-12-09T17:58:44.000000+00:00",
        ):
            with self.subTest(text=text):
                findings = selfaudit.scan_text(text, Path("x.txt"))
                self.assertFalse(
                    any(item.category == "phone" for item in findings),
                    (text, findings),
                )

    def test_address_hint_is_detected(self):
        findings = selfaudit.scan_text("Osoite: Testikatu 5, 00100 Helsinki", Path("x.txt"))
        self.assertTrue(any(item.category == "address" for item in findings), findings)


class ScanPathTests(unittest.TestCase):
    def test_directory_scan_counts_files_and_dedupes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "export"
            root.mkdir()
            (root / "messages.txt").write_text(
                "alice@example.com ja alice@example.com\nhttps://pin.it/AbC123\n",
                encoding="utf-8",
            )
            (root / "notes.json").write_text('{"mail": "bob@example.com"}\n', encoding="utf-8")
            (root / "binary.bin").write_bytes(b"\x00\x01\x02")
            findings, files = selfaudit.scan_path(root, 1024 * 1024)

            self.assertEqual(files, 2)
            emails = [item for item in findings if item.category == "email"]
            self.assertEqual(len(emails), 2)
            self.assertEqual({item.match for item in emails}, {"alice@example.com", "bob@example.com"})


class ReportTests(unittest.TestCase):
    def test_text_and_html_reports_are_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            findings = [selfaudit.Finding("email", "Sähköposti", "a@b.fi", Path("x.txt"), 3, "ctx")]
            txt = base / "report.txt"
            html = base / "report.html"
            selfaudit.write_text_report(txt, base, 1, findings)
            selfaudit.write_html_report(html, base, 1, findings)

            text = txt.read_text(encoding="utf-8")
            self.assertIn("a@b.fi", text)
            self.assertIn("Sähköposti", text)
            self.assertIn("selfaudit", text)

            page = html.read_text(encoding="utf-8")
            self.assertIn("a@b.fi", page)
            self.assertIn("<!doctype html>", page)

    def test_html_report_escapes_matches(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.html"
            findings = [
                selfaudit.Finding("email", "Sähköposti", "<script>@x.fi", Path("x.txt"), 1, "")
            ]
            selfaudit.write_html_report(path, Path("."), 1, findings)
            page = path.read_text(encoding="utf-8")
            self.assertIn("&lt;script&gt;@x.fi", page)
            self.assertNotIn("<script>@x.fi", page)

    def test_empty_report_says_no_findings(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.txt"
            selfaudit.write_text_report(path, Path("."), 0, [])
            self.assertIn("Ei löydöksiä", path.read_text(encoding="utf-8"))


class MainTests(unittest.TestCase):
    def test_main_writes_reports_to_outdir(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "messages.txt"
            data.write_text("alice@example.com\n", encoding="utf-8")
            out = Path(tmp) / "out"

            code = selfaudit.main(["--data", str(data), "--outdir", str(out)])

            self.assertEqual(code, 0)
            self.assertEqual(len(list(out.glob("selfaudit_*.txt"))), 1)
            self.assertEqual(len(list(out.glob("selfaudit_*.html"))), 1)

    def test_no_html_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "messages.txt"
            data.write_text("alice@example.com\n", encoding="utf-8")
            out = Path(tmp) / "out"

            code = selfaudit.main(["--data", str(data), "--outdir", str(out), "--no-html"])

            self.assertEqual(code, 0)
            self.assertEqual(len(list(out.glob("selfaudit_*.txt"))), 1)
            self.assertEqual(list(out.glob("selfaudit_*.html")), [])

    def test_missing_path_returns_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = selfaudit.main(["--data", str(Path(tmp) / "missing"), "--outdir", tmp])
            self.assertEqual(code, 2)

    def test_guide_lists_official_services(self):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            selfaudit.print_guide()
        text = buffer.getvalue()
        for needle in ("haveibeenpwned.com", "takeout.google.com", "Request your data"):
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
