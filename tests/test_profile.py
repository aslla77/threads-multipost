import io
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from threads_cli import cli, config, profile


class ProfileTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        p = mock.patch.object(config, "CONF_DIR", self.root)
        p.start()
        self.addCleanup(p.stop)
        config.save({"active": "kr", "accounts": {
            "kr": {"token": "t1"}, "zh": {"token": "t2"}, "en": {"token": "t3"}}})

    def raw(self):
        with open(config.accounts_path(), "rb") as f:
            return f.read()

    def test_set_and_read_profile(self):
        profile.set_profile("kr", "ko", "KR", "Asia/Seoul", source=True)
        a = config.load()["accounts"]["kr"]
        self.assertEqual((a["lang"], a["country"], a["timezone"], a["source"]),
                         ("ko", "KR", "Asia/Seoul", True))
        self.assertEqual(a["token"], "t1")
        self.assertEqual(profile.missing(a), [])
        self.assertEqual(profile.missing({}), ["lang", "country", "timezone"])

    def test_invalid_profile_rejected(self):
        before = self.raw()
        for lang, country, tz in [("ko", "KR", "Asia/Seol"), ("korean", "KR", "Asia/Seoul"),
                                  ("ko", "kr", "Asia/Seoul"), ("ko", "KR", "../etc/passwd"),
                                  ("ko", "KR", "Asia/../Asia/Seoul"), ("ko\n", "KR", "Asia/Seoul"),
                                  ("ko", "KR\n", "Asia/Seoul")]:
            with self.assertRaises(profile.ProfileError):
                profile.set_profile("kr", lang, country, tz)
        self.assertEqual(self.raw(), before)

    def test_unknown_alias(self):
        before = self.raw()
        with self.assertRaises(profile.ProfileError):
            profile.set_profile("xx", "ko", "KR", "Asia/Seoul")
        self.assertEqual(self.raw(), before)

    def test_single_source(self):
        profile.set_profile("kr", "ko", "KR", "Asia/Seoul", source=True)
        profile.set_profile("zh", "zh-Hant", "TW", "Asia/Taipei", source=True)
        accts = config.load()["accounts"]
        self.assertFalse(accts["kr"]["source"])
        self.assertTrue(accts["zh"]["source"])

    def test_account_set_keeps_source_unless_flag(self):
        profile.set_profile("kr", "ko", "KR", "Asia/Seoul", source=True)
        profile.set_targets(["en", "kr"])
        profile.set_profile("kr", "ko", "KR", "Asia/Tokyo")
        self.assertTrue(config.load()["accounts"]["kr"]["source"])
        profile.set_profile("en", "en", "US", "America/New_York", source=True)
        data = config.load()
        self.assertFalse(data["accounts"]["kr"]["source"])
        self.assertEqual(data["default_targets"], ["en", "kr"])
        profile.set_profile("kr", "ko", "KR", "Asia/Seoul", source=True)
        self.assertEqual(config.load()["default_targets"], ["kr", "en"])
        profile.set_profile("kr", "ko", "KR", "Asia/Seoul", source=False)
        data = config.load()
        self.assertFalse(data["accounts"]["kr"]["source"])
        self.assertEqual(data["default_targets"], ["kr", "en"])

    def test_cli_source_flags(self):
        with redirect_stdout(io.StringIO()):
            base = ["account", "set", "kr", "--lang", "ko", "--country", "KR", "--tz", "Asia/Seoul"]
            self.assertEqual(cli.main(base + ["--source"]), 0)
            self.assertEqual(cli.main(base), 0)
            self.assertTrue(config.load()["accounts"]["kr"]["source"])
            self.assertEqual(cli.main(base + ["--no-source"]), 0)
            self.assertFalse(config.load()["accounts"]["kr"]["source"])
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                cli.main(base + ["--source", "--no-source"])

    def test_cli_ui_lang(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(cli.main(["ui-lang", "show"]), 0)
            self.assertEqual(cli.main(["ui-lang", "set", "ja"]), 0)
            self.assertEqual(cli.main(["ui-lang", "show"]), 0)
        self.assertEqual(config.load()["ui_lang"], "ja")
        lines = out.getvalue().splitlines()
        self.assertEqual(lines[0], "auto (en)")
        self.assertEqual(lines[-1], "ja")
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            cli.main(["ui-lang", "set", "fr"])
        self.assertEqual(config.load()["ui_lang"], "ja")

    def test_targets_order_and_unknown(self):
        profile.set_profile("kr", "ko", "KR", "Asia/Seoul", source=True)
        profile.set_targets(["en", "kr"])
        self.assertEqual(config.load()["default_targets"], ["kr", "en"])
        before = self.raw()
        with self.assertRaises(profile.ProfileError):
            profile.set_targets(["en", "nope"])
        self.assertEqual(self.raw(), before)

    def test_cli_commands(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(cli.main(["account", "set", "kr", "--lang", "ko", "--country", "KR",
                                       "--tz", "Asia/Seoul", "--source"]), 0)
            self.assertEqual(cli.main(["targets", "show"]), 0)
            self.assertEqual(cli.main(["targets", "set", "en", "kr"]), 0)
            self.assertEqual(cli.main(["targets", "show"]), 0)
            self.assertEqual(cli.main(["account", "set", "kr", "--lang", "x", "--country", "KR",
                                       "--tz", "Asia/Seoul"]), 1)
        lines = out.getvalue().splitlines()
        self.assertIn("(none)", lines)
        self.assertIn("kr en", lines)
        self.assertTrue(lines[-1].startswith("Invalid"))
