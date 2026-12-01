import os
import shutil
import tempfile
import unittest
import urllib.error
from unittest import mock

from threads_cli import api, config, doctor


class DoctorTest(unittest.TestCase):
    def setUp(self):
        self.root = os.path.join(tempfile.mkdtemp(), "home")
        self.addCleanup(shutil.rmtree, os.path.dirname(self.root), True)
        p = mock.patch.object(config, "CONF_DIR", self.root)
        p.start()
        self.addCleanup(p.stop)
        w = mock.patch.object(doctor, "_which", lambda n: "/bin/" + n)
        w.start()
        self.addCleanup(w.stop)
        self.lines = []

    def run_doctor(self):
        return doctor.run(self.lines.append)

    def connect(self, targets=("kr",), profile=True):
        acct = {"token": "tok", "username": "kruser", "expires_at": 4102444800}
        if profile:
            acct.update({"lang": "ko", "country": "KR", "timezone": "Asia/Seoul"})
        config.save({"active": "kr", "accounts": {"kr": acct}, "default_targets": list(targets)})

    def test_doctor_empty_home(self):
        self.assertEqual(self.run_doctor(), 1)
        self.assertTrue(any("Run: guide" in l for l in self.lines))
        self.assertIn("[ok] created rules.md", self.lines)
        with open(os.path.join(self.root, "rules.md")) as f:
            text = f.read()
        self.assertIn("## Writing rules", text)
        self.assertIn("| Name per country | Apple ID | Play package |", text)
        self.assertEqual(oct(os.stat(os.path.join(self.root, "rules.md")).st_mode & 0o777), "0o600")

    def test_doctor_all_ok(self):
        self.connect()
        with mock.patch.object(api, "call", return_value={"id": "1", "username": "kruser"}):
            self.assertEqual(self.run_doctor(), 0)
        self.assertFalse(any(l.startswith("[fix]") for l in self.lines))
        self.assertTrue(any("@kruser token" in l and "days left" in l for l in self.lines))

    def test_doctor_old_python_is_a_note_not_a_fix(self):
        self.connect()
        for version, prefix in (((3, 8), "[note] Python 3.8 works"), ((3, 9), "[note] Python 3.9 works"),
                                ((3, 10), "[ok] Python 3.10"), ((3, 12), "[ok] Python 3.12")):
            self.lines.clear()
            with mock.patch.object(doctor, "_python_version", return_value=version), \
                    mock.patch.object(api, "call", return_value={"id": "1", "username": "kruser"}):
                self.assertEqual(self.run_doctor(), 0, version)
            self.assertTrue(any(l.startswith(prefix) for l in self.lines), (version, self.lines))
            self.assertFalse(any(l.startswith("[fix]") for l in self.lines))
        with mock.patch.object(doctor, "_python_version", return_value=(3, 7)), \
                mock.patch.object(api, "call", return_value={"id": "1", "username": "kruser"}):
            self.assertEqual(self.run_doctor(), 1)

    def test_doctor_api_error_suggests_connect(self):
        self.connect()
        with mock.patch.object(api, "call", side_effect=api.ApiError("bad tok")):
            self.assertEqual(self.run_doctor(), 1)
        self.assertTrue(any(l.startswith("[fix] kr: token rejected") and "reconnect: connect" in l for l in self.lines))
        self.assertNotIn("bad tok", "\n".join(self.lines))

    def test_doctor_network_failure(self):
        self.connect()
        with mock.patch.object(api, "urlopen", side_effect=urllib.error.URLError("down")):
            self.assertEqual(self.run_doctor(), 1)
        self.assertIn("[fix] kr: could not reach the Threads API — check your connection", self.lines)
        self.assertFalse(any("token rejected" in l for l in self.lines))

    def test_doctor_bad_permissions(self):
        self.connect()
        os.chmod(config.accounts_path(), 0o644)
        os.chmod(self.root, 0o755)
        with mock.patch.object(api, "call", return_value={"username": "kruser"}):
            self.assertEqual(self.run_doctor(), 1)
        self.assertTrue(any(l.startswith("[fix]") and "expected 600" in l and l.endswith("Run: chmod 600 %s" % config.accounts_path())
                            for l in self.lines))
        self.assertTrue(any(l.startswith("[fix]") and l.endswith("Run: chmod 700 %s" % self.root) for l in self.lines))

    def test_doctor_missing_profile_targets_and_cloudflared(self):
        self.connect(targets=(), profile=False)
        with mock.patch.object(doctor, "_which", lambda n: "/bin/brew" if n == "brew" else None), \
                mock.patch.object(api, "call", return_value={"username": "kruser"}):
            self.assertEqual(self.run_doctor(), 1)
        text = "\n".join(self.lines)
        self.assertIn("brew install cloudflared", text)
        self.assertIn("profile missing", text)
        self.assertIn("default targets are empty", text)


if __name__ == "__main__":
    unittest.main()
