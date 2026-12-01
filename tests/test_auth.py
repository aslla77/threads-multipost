import importlib
import os
import tempfile
import unittest
from unittest import mock

from threads_cli import api, auth, config

NOW = 1_000_000_000.0
DAY = 86400


class AuthTest(unittest.TestCase):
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

    def _save(self, issued_at, expires_at):
        acct = {"username": "u", "user_id": "1", "app_id": "a", "app_secret": "S",
                "token": "OLD", "issued_at": issued_at, "expires_at": expires_at}
        config.save({"active": "kr", "accounts": {"kr": acct}})

    def test_no_refresh_within_24h(self):
        self._save(NOW - 3600, NOW + 59 * DAY)
        with mock.patch("threads_cli.api.call") as call:
            acct, warn = auth.ensure_fresh("kr", now=NOW)
        call.assert_not_called()
        self.assertEqual(acct["token"], "OLD")
        self.assertIsNone(warn)

    def test_refresh_after_24h_saves(self):
        self._save(NOW - 2 * DAY, NOW + 58 * DAY)
        resp = {"access_token": "NEW", "expires_in": 5184000}
        with mock.patch("threads_cli.api.call", return_value=resp) as call:
            acct, warn = auth.ensure_fresh("kr", now=NOW)
        self.assertEqual(call.call_args[0][:2], ("GET", "/refresh_access_token"))
        self.assertFalse(call.call_args[1]["versioned"])
        self.assertEqual(config.load()["accounts"]["kr"]["token"], "NEW")
        self.assertEqual(acct["issued_at"], NOW)
        self.assertAlmostEqual(auth.days_left(acct, now=NOW), 60, delta=0.01)
        self.assertIsNone(warn)
        self.assertIn("NEW", config._SECRETS)

    def test_refresh_failure_warns(self):
        self._save(NOW - 2 * DAY, NOW + 58 * DAY)
        with mock.patch("threads_cli.api.call", side_effect=api.ApiError("boom")):
            acct, warn = auth.ensure_fresh("kr", now=NOW)
        self.assertEqual(acct["token"], "OLD")
        self.assertIn("Token refresh failed", warn)
        self.assertEqual(config.load()["accounts"]["kr"]["token"], "OLD")

    def test_refresh_bad_response_or_save_error_warns(self):
        for resp, save_err in (({"access_token": "N", "expires_in": None}, None),
                               ({"access_token": "N", "expires_in": 100}, OSError("read-only"))):
            self._save(NOW - 2 * DAY, NOW + 58 * DAY)
            with mock.patch("threads_cli.api.call", return_value=resp), \
                    mock.patch("threads_cli.config.save", side_effect=save_err):
                _, warn = auth.ensure_fresh("kr", now=NOW)
            self.assertIn("Token refresh failed", warn)

    def test_expired_warns(self):
        self._save(NOW - 61 * DAY, NOW - DAY)
        with mock.patch("threads_cli.api.call") as call:
            acct, warn = auth.ensure_fresh("kr", now=NOW)
        call.assert_not_called()
        self.assertIn("Token expired", warn)

    def test_low_days_warns(self):
        self._save(NOW - 3600, NOW + 3 * DAY)
        with mock.patch("threads_cli.api.call"):
            _, warn = auth.ensure_fresh("kr", now=NOW)
        self.assertEqual(warn, "Token expires in 3 days")

    def test_days_left_none_without_expiry(self):
        self.assertIsNone(auth.days_left({}, now=NOW))


if __name__ == "__main__":
    unittest.main()
