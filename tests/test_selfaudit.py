import io
import contextlib
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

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

    def test_phone_at_end_of_sentence_is_detected(self):
        findings = selfaudit.scan_text("Soita +358 40 123 4567.", Path("x.txt"))
        self.assertTrue(any(item.category == "phone" for item in findings), findings)


class IdentitySurfaceTests(unittest.TestCase):
    def test_profile_links_are_detected(self):
        samples = {
            "instagram": "https://www.instagram.com/matti_meikalainen",
            "tiktok": "https://www.tiktok.com/@mattimeik",
            "x": "https://x.com/mattimeik",
            "github": "https://github.com/mattimeik",
            "gitlab": "https://gitlab.com/mattimeik",
            "reddit": "https://www.reddit.com/user/mattimeik",
            "youtube": "https://www.youtube.com/@mattimeik",
            "twitch": "https://www.twitch.tv/mattimeik",
            "steam": "https://steamcommunity.com/id/mattimeik",
            "telegram": "https://t.me/mattimeik",
            "snapchat": "https://www.snapchat.com/add/mattimeik",
            "linkedin": "https://www.linkedin.com/in/matti-meikalainen",
            "discord": "https://discord.com/users/123456789012345678",
        }
        for key, url in samples.items():
            with self.subTest(site=key):
                findings = selfaudit.scan_text(f"profiili {url}", Path("x.txt"))
                self.assertTrue(
                    any(item.category == f"profile:{key}" and item.match == url for item in findings),
                    findings,
                )

    def test_handle_is_detected_but_email_is_not(self):
        findings = selfaudit.scan_text("mun käyttäjänimi on @mattimeik", Path("x.txt"))
        self.assertTrue(
            any(item.category == "handle" and item.match == "@mattimeik" for item in findings),
            findings,
        )
        findings = selfaudit.scan_text("maili matti@example.fi", Path("x.txt"))
        self.assertFalse(any(item.category == "handle" for item in findings), findings)

    def test_birthday_location_work_and_crypto(self):
        text = (
            "Syntymäpäivä 12.5.1995. Asun Helsingissä. Työskentelen Example Oy:ssä. "
            "BTC bc1qar0srrr7xfkvy5l643lydnw9re59gtzzwf5mdq "
            "ETH 0x52908400098527886E0F7030069857D2E4169EE7"
        )
        findings = selfaudit.scan_text(text, Path("x.txt"))
        categories = {item.category for item in findings}
        for expected in ("birthday", "location", "work", "crypto"):
            self.assertIn(expected, categories, findings)

    def test_name_is_detected(self):
        findings = selfaudit.scan_text(
            "Olen Matti Meikäläinen ja asun Helsingissä.", Path("x.txt")
        )
        self.assertTrue(
            any(item.category == "name" and item.match == "Matti Meikäläinen" for item in findings),
            findings,
        )
        findings = selfaudit.scan_text("nimeni on Matti", Path("x.txt"))
        self.assertTrue(
            any(item.category == "name" and item.match == "Matti" for item in findings),
            findings,
        )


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

    def test_zip_export_is_scanned(self):
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = Path(tmp) / "export.zip"
            with zipfile.ZipFile(zip_path, "w") as archive:
                archive.writestr("messages/messages.txt", "maili alice@example.com\n")
                archive.writestr("photo.jpg", b"\x00\x01\x02")

            findings, files = selfaudit.scan_path(zip_path, 1024 * 1024)

            self.assertEqual(files, 1)
            self.assertTrue(
                any(
                    item.category == "email" and item.match == "alice@example.com"
                    for item in findings
                ),
                findings,
            )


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

            code = selfaudit.main(["--data", str(data), "--outdir", str(out), "--own"])

            self.assertEqual(code, 0)
            self.assertEqual(len(list(out.glob("selfaudit_*.txt"))), 1)
            self.assertEqual(len(list(out.glob("selfaudit_*.html"))), 1)

    def test_no_html_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "messages.txt"
            data.write_text("alice@example.com\n", encoding="utf-8")
            out = Path(tmp) / "out"

            code = selfaudit.main(["--data", str(data), "--outdir", str(out), "--own", "--no-html"])

            self.assertEqual(code, 0)
            self.assertEqual(len(list(out.glob("selfaudit_*.txt"))), 1)
            self.assertEqual(list(out.glob("selfaudit_*.html")), [])

    def test_quick_scans_downloads_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            downloads = Path(tmp) / "Download"
            downloads.mkdir()
            (downloads / "messages.txt").write_text("alice@example.com\n", encoding="utf-8")
            out = Path(tmp) / "out"

            with mock.patch(
                "selfaudit.default_downloads_dir", return_value=downloads
            ), contextlib.redirect_stdout(io.StringIO()):
                code = selfaudit.main(["--quick", "--own", "--outdir", str(out)])

            self.assertEqual(code, 0)
            self.assertEqual(len(list(out.glob("selfaudit_*.txt"))), 1)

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


class OwnConfirmationTests(unittest.TestCase):
    def _data(self, tmp):
        data = Path(tmp) / "messages.txt"
        data.write_text("alice@example.com\n", encoding="utf-8")
        return data

    def test_wrong_answer_does_not_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = self._data(tmp)
            out = Path(tmp) / "out"
            with mock.patch("builtins.input", return_value="NO"), contextlib.redirect_stdout(
                io.StringIO()
            ):
                code = selfaudit.main(["--data", str(data), "--outdir", str(out)])
            self.assertEqual(code, 2)
            self.assertFalse(out.exists())

    def test_own_answer_scans(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = self._data(tmp)
            out = Path(tmp) / "out"
            with mock.patch("builtins.input", return_value="OWN"), contextlib.redirect_stdout(
                io.StringIO()
            ):
                code = selfaudit.main(["--data", str(data), "--outdir", str(out)])
            self.assertEqual(code, 0)
            self.assertEqual(len(list(out.glob("selfaudit_*.txt"))), 1)

    def test_demo_prints_stay_safe(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = selfaudit.main(["--demo", "--outdir", str(out)])
            self.assertEqual(code, 0)
            self.assertIn("Pysy turvassa", buffer.getvalue())
            self.assertTrue(list(out.glob("selfaudit_*.txt")))

    def test_text_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            with contextlib.redirect_stdout(io.StringIO()):
                code = selfaudit.main(["--text", "maili matti@example.fi", "--outdir", str(out)])
            self.assertEqual(code, 0)
            self.assertTrue(list(out.glob("selfaudit_*.txt")))


class GroupSummaryTests(unittest.TestCase):
    def test_groups(self):
        findings = [
            selfaudit.Finding("email", "Sähköposti", "a@b.fi", Path("x"), 1, ""),
            selfaudit.Finding("profile:github", "GitHub-profiili", "u", Path("x"), 1, ""),
            selfaudit.Finding("handle", "Käyttäjänimi", "@u", Path("x"), 1, ""),
            selfaudit.Finding("ipv4", "IPv4-osoite", "1.2.3.4", Path("x"), 1, ""),
            selfaudit.Finding("link:instagram", "Instagram", "u", Path("x"), 1, ""),
        ]
        groups = dict(selfaudit.summarize_groups(findings))
        self.assertEqual(groups["Yhteystiedot"], 1)
        self.assertEqual(groups["Tilit ja käyttäjänimet"], 2)
        self.assertEqual(groups["Tekniset tunnisteet"], 1)
        self.assertEqual(groups["Jakolinkit"], 1)


class UsernameChecklistTests(unittest.TestCase):
    def test_build_rows(self):
        rows = selfaudit.build_username_rows("mattimeik")
        urls = {url for _, url, _ in rows}
        self.assertIn("https://github.com/mattimeik", urls)
        self.assertIn("https://www.instagram.com/mattimeik/", urls)
        self.assertEqual(len(rows), len(selfaudit.USERNAME_PLATFORMS))

    def test_invalid_username(self):
        with tempfile.TemporaryDirectory() as tmp:
            with contextlib.redirect_stderr(io.StringIO()):
                code = selfaudit.main(["--username", "bad name!", "--outdir", tmp])
            self.assertEqual(code, 2)

    def test_username_mode_writes_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = selfaudit.main(["--username", "@mattimeik", "--outdir", str(out)])
            self.assertEqual(code, 0)
            self.assertIn("Pysy turvassa", buffer.getvalue())
            text_files = list(out.glob("selfaudit_username_*.txt"))
            self.assertEqual(len(text_files), 1)
            self.assertIn(
                "https://github.com/mattimeik",
                text_files[0].read_text(encoding="utf-8"),
            )
            self.assertEqual(len(list(out.glob("selfaudit_username_*.html"))), 1)


class PriorityTests(unittest.TestCase):
    def test_levels(self):
        findings = [
            selfaudit.Finding("email", "Sähköposti", "a@b.fi", Path("x"), 1, ""),
            selfaudit.Finding("phone", "Puhelin", "040", Path("x"), 1, ""),
            selfaudit.Finding("profile:github", "GitHub", "u", Path("x"), 1, ""),
            selfaudit.Finding("link:instagram", "Instagram", "u", Path("x"), 1, ""),
        ]
        levels = dict(selfaudit.summarize_levels(findings))
        self.assertEqual(levels["Korkea"], 2)
        self.assertEqual(levels["Keskitaso"], 1)
        self.assertEqual(levels["Matala"], 1)

    def test_report_has_priority_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.txt"
            findings = [selfaudit.Finding("email", "Sähköposti", "a@b.fi", Path("x"), 1, "")]
            selfaudit.write_text_report(path, Path("."), 1, findings)
            self.assertIn("Prioriteetti", path.read_text(encoding="utf-8"))


class OpenReportTests(unittest.TestCase):
    def test_open_report_uses_available_opener(self):
        with mock.patch("selfaudit.shutil.which", return_value="/usr/bin/termux-open"), mock.patch(
            "selfaudit.subprocess.run"
        ) as run:
            selfaudit.open_report(Path("report.html"))
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0][0], "termux-open")

    def test_open_report_falls_back_to_message(self):
        with mock.patch("selfaudit.shutil.which", return_value=None):
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                selfaudit.open_report(Path("report.html"))
            self.assertIn("Avaa raportti selaimessa", buffer.getvalue())

    def test_open_flag_with_username_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            with mock.patch("selfaudit.open_report") as opener, contextlib.redirect_stdout(
                io.StringIO()
            ):
                code = selfaudit.main(
                    ["--username", "mattimeik", "--outdir", str(out), "--open"]
                )
            self.assertEqual(code, 0)
            opener.assert_called_once()


if __name__ == "__main__":
    unittest.main()
