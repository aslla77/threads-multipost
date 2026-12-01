import json
import importlib
import os
import stat
import tempfile
import unittest

from threads_cli import config


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._old = os.environ.get("THREADS_MULTIPOST_HOME")
        os.environ["THREADS_MULTIPOST_HOME"] = self._tmp.name
        self.addCleanup(self._restore_env)
        importlib.reload(config)

    def _restore_env(self):
        if self._old is None:
            os.environ.pop("THREADS_MULTIPOST_HOME", None)
        else:
            os.environ["THREADS_MULTIPOST_HOME"] = self._old
        importlib.reload(config)

    def _acct(self, token="TKN123456789"):
        return {"username": "u", "user_id": "1", "app_id": "a",
                "app_secret": "SECRET987654", "token": token,
                "issued_at": 1, "expires_at": 2}

    def test_load_missing_returns_empty(self):
        self.assertEqual(config.load(), {"active": None, "accounts": {}})

    def test_corrupt_accounts_raises_config_error(self):
        os.makedirs(config.CONF_DIR, exist_ok=True)
        for body in ("{nope", "[]", '{"accounts": []}', '{"accounts": {"kr": "x"}}'):
            with open(config.ACCOUNTS_PATH, "w", encoding="utf-8") as f:
                f.write(body)
            with self.assertRaises(config.ConfigError):
                config.load()

    def test_save_permissions(self):
        config.save({"active": None, "accounts": {}})
        self.assertEqual(stat.S_IMODE(os.stat(config.ACCOUNTS_PATH).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(config.CONF_DIR).st_mode), 0o700)

    def _write_legacy(self, data):
        os.makedirs(config.CONF_DIR, exist_ok=True)
        with open(config.ACCOUNTS_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def test_scrub_hides_loaded_tokens(self):
        self._write_legacy({"active": "zh", "accounts": {"zh": self._acct()}})
        importlib.reload(config)
        self.assertEqual(config.scrub("x TKN123456789 y"), "x TKN123456789 y")
        config.load()
        self.assertEqual(config.scrub("x TKN123456789 y"), "x *** y")
        self.assertEqual(config.scrub("SECRET987654"), "***")

    def test_legacy_app_secret_works_and_is_dropped_on_save(self):
        self._write_legacy({"active": "zh", "accounts": {"zh": self._acct(), "en": self._acct("T2")}})
        data = config.load()
        self.assertEqual(config.get_account("zh")[1]["token"], "TKN123456789")
        data["active"] = "en"
        config.save(data)
        with open(config.ACCOUNTS_PATH, encoding="utf-8") as f:
            text = f.read()
        self.assertNotIn("app_secret", text)
        self.assertNotIn("SECRET987654", text)
        self.assertEqual(config.load()["accounts"]["en"]["token"], "T2")

    def test_save_never_writes_app_secret(self):
        config.save({"active": "zh", "accounts": {"zh": self._acct()}})
        with open(config.ACCOUNTS_PATH, encoding="utf-8") as f:
            self.assertNotIn("SECRET987654", f.read())

    def test_empty_secret_not_registered(self):
        config.register_secret(None)
        config.register_secret("")
        self.assertEqual(config.scrub("abc"), "abc")

    def test_get_account_default_and_unknown(self):
        config.save({"active": "zh", "accounts": {"zh": self._acct()}})
        self.assertEqual(config.get_account(None)[0], "zh")
        with self.assertRaises(config.ConfigError):
            config.get_account("xx")

    def test_get_account_without_active_raises(self):
        with self.assertRaises(config.ConfigError):
            config.get_account(None)

    def test_set_active(self):
        config.save({"active": "zh", "accounts": {"zh": self._acct(), "en": self._acct("T2")}})
        config.set_active("en")
        self.assertEqual(config.load()["active"], "en")
        with self.assertRaises(config.ConfigError):
            config.set_active("nope")


if __name__ == "__main__":
    unittest.main()
