import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import doxcord


SAMPLE_URLS = {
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


class RegexTests(unittest.TestCase):
    def test_every_platform_extracts_its_sample(self):
        for site, url in SAMPLE_URLS.items():
            with self.subTest(site=site):
                found = doxcord.SITES[site]["regex"].findall(f"see {url} thanks")
                self.assertEqual(found, [url])

    def test_plain_text_does_not_match(self):
        for site, meta in doxcord.SITES.items():
            with self.subTest(site=site):
                self.assertEqual(meta["regex"].findall("no links here"), [])


class ParseSitesTests(unittest.TestCase):
    def test_all(self):
        self.assertEqual(doxcord.parse_sites(None), list(doxcord.SITES))
        self.assertEqual(doxcord.parse_sites("all"), list(doxcord.SITES))

    def test_subset_and_dedupe(self):
        self.assertEqual(
            doxcord.parse_sites("tiktok, github tiktok"),
            ["tiktok", "github"],
        )

    def test_unknown_site_exits(self):
        with self.assertRaises(SystemExit):
            doxcord.parse_sites("myspace")


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "nested" / "scan_test.txt"

    def sample_results(self):
        return {
            "Server A": {
                "alice#0001": {
                    "instagram": {SAMPLE_URLS["instagram"]},
                    "github": set(),
                },
                "bob#0002": {"instagram": set(), "github": set()},
            },
            "Server B": {
                "carol#0003": {"github": {SAMPLE_URLS["github"]}},
            },
        }

    def test_report_structure(self):
        stats = doxcord.write_report(self.sample_results(), self.path)
        text = self.path.read_text(encoding="utf-8")

        self.assertIn("Server : Server A", text)
        self.assertIn("  User : alice#0001", text)
        self.assertIn("    Instagram:", text)
        self.assertIn(f"      {SAMPLE_URLS['instagram']}", text)
        self.assertNotIn("bob#0002", text)
        self.assertIn("Server : Server B", text)
        self.assertIn(f"      {SAMPLE_URLS['github']}", text)
        self.assertEqual(stats, (2, 2, {"instagram", "github"}))

    def test_flat_url_list_is_optional(self):
        doxcord.write_report(self.sample_results(), self.path, write_urls=False)
        self.assertFalse(self.path.with_name("scan_test.urls.txt").exists())

        doxcord.write_report(self.sample_results(), self.path, write_urls=True)
        urls = self.path.with_name("scan_test.urls.txt").read_text(encoding="utf-8").split()
        self.assertEqual(urls, sorted([SAMPLE_URLS["instagram"], SAMPLE_URLS["github"]]))


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.old_dir = doxcord.APP_DIR
        self.old_path = doxcord.CONFIG_PATH
        doxcord.APP_DIR = Path(self.tmp.name) / "doxcord"
        doxcord.CONFIG_PATH = doxcord.APP_DIR / "config.json"
        self.addCleanup(self.restore)

    def restore(self):
        doxcord.APP_DIR = self.old_dir
        doxcord.CONFIG_PATH = self.old_path

    def test_roundtrip_and_permissions(self):
        cfg = doxcord.default_config()
        cfg.update(token="secret", limit=42, delay=1.5, sites=["tiktok", "github"])
        doxcord.save_config(cfg)

        loaded = doxcord.load_config()
        self.assertEqual(loaded["token"], "secret")
        self.assertEqual(loaded["limit"], 42)
        self.assertEqual(loaded["delay"], 1.5)
        self.assertEqual(loaded["sites"], ["tiktok", "github"])
        mode = stat.S_IMODE(os.stat(doxcord.CONFIG_PATH).st_mode)
        self.assertEqual(mode, 0o600)

    def test_bad_json_falls_back_to_defaults(self):
        doxcord.APP_DIR.mkdir(parents=True)
        doxcord.CONFIG_PATH.write_text("{not json", encoding="utf-8")
        loaded = doxcord.load_config()
        self.assertEqual(loaded["limit"], doxcord.DEFAULT_LIMIT)
        self.assertEqual(loaded["sites"], list(doxcord.SITES))

    def test_unknown_sites_are_dropped(self):
        doxcord.save_config({"token": "", "limit": 5, "delay": 0, "sites": ["tiktok", "bogus"]})
        self.assertEqual(doxcord.load_config()["sites"], ["tiktok"])

    def test_mask_token(self):
        self.assertEqual(doxcord.mask_token(""), "(not set)")
        self.assertEqual(doxcord.mask_token("abcdefghijklmnop"), "abcdef...mnop")


class SettingsTests(unittest.TestCase):
    def test_cli_overrides_config(self):
        cfg = doxcord.default_config()
        cfg.update(limit=10, delay=2.0, sites=["instagram"], outdir="/tmp/out")
        args = SimpleNamespace(limit=99, delay=None, sites="tiktok,github", outfile="x.txt", urls=True)
        settings = doxcord.scan_settings(cfg, args)
        self.assertEqual(settings["limit"], 99)
        self.assertEqual(settings["delay"], 2.0)
        self.assertEqual(settings["sites"], ["tiktok", "github"])
        self.assertEqual(settings["outfile"], "x.txt")
        self.assertTrue(settings["urls"])

    def test_defaults_come_from_config(self):
        cfg = doxcord.default_config()
        cfg.update(limit=7, delay=0.5, sites=["suno"], outdir="/tmp/out")
        args = SimpleNamespace(limit=None, delay=None, sites=None, outfile=None, urls=False)
        settings = doxcord.scan_settings(cfg, args)
        self.assertEqual(settings["limit"], 7)
        self.assertEqual(settings["delay"], 0.5)
        self.assertEqual(settings["sites"], ["suno"])
        self.assertEqual(settings["outdir"], Path("/tmp/out"))


class FakeGuild:
    name = "Test Server"

    async def search(self, query, limit=25):
        yield SimpleNamespace(
            author="alice#0001",
            content=f"look {SAMPLE_URLS['tiktok']} and https://example.com",
        )


class ScanTests(unittest.IsolatedAsyncioTestCase):
    async def test_scan_groups_urls_by_user(self):
        results = await doxcord.scan_guilds(None, [FakeGuild()], ["tiktok"], 10, 0)
        self.assertEqual(
            results["Test Server"]["alice#0001"]["tiktok"],
            {SAMPLE_URLS["tiktok"]},
        )

    async def test_empty_guild_list(self):
        results = await doxcord.scan_guilds(None, [], ["tiktok"], 10, 0)
        self.assertEqual(results, {})


class HtmlReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name) / "scan_demo.txt"

    def test_html_report_is_escaped_and_readable(self):
        results = {
            "Server <A>": {
                "alice<script>": {
                    "instagram": {"https://www.instagram.com/p/X/?igsh=1&b=2"},
                    "github": set(),
                },
                "nobody": {"instagram": set(), "github": set()},
            }
        }
        path = doxcord.write_html_report(results, self.base)
        text = path.read_text(encoding="utf-8")

        self.assertEqual(path.suffix, ".html")
        self.assertIn("Server &lt;A&gt;", text)
        self.assertIn("alice&lt;script&gt;", text)
        self.assertIn("igsh=1&amp;b=2", text)
        self.assertIn("Instagram", text)
        self.assertIn("<details open>", text)
        self.assertNotIn("nobody", text)
        self.assertIn("1</b><span>user entries", text)
        self.assertIn("1</b><span>links", text)

    def test_platform_counts(self):
        results = {
            "S": {
                "u": {"instagram": {"a", "b"}, "github": {"c"}},
                "v": {"instagram": {"d"}},
            }
        }
        self.assertEqual(doxcord.platform_counts(results), {"instagram": 3, "github": 1})


class DoctorTests(unittest.TestCase):
    def test_doctor_reports_output_folder(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cfg = doxcord.default_config()
        cfg["outdir"] = str(Path(tmp.name) / "reports")
        cfg["token"] = "x" * 32
        code = doxcord.doctor(cfg)
        self.assertIn(code, (0, 1))
        self.assertTrue(Path(cfg["outdir"]).is_dir())


class MainTests(unittest.TestCase):
    def test_no_args_without_tty_prints_help(self):
        old = sys.stdin
        sys.stdin = SimpleNamespace(isatty=lambda: False)
        try:
            self.assertEqual(doxcord.main([]), 2)
        finally:
            sys.stdin = old


if __name__ == "__main__":
    unittest.main()
