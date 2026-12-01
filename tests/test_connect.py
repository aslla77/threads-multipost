import http.client
import http.server
import importlib
import os
import re
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from unittest import mock

from threads_cli import api, config, connect, i18n, profile

ME = {"id": "1", "username": "u"}


class ConnectBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        p = mock.patch.dict(os.environ, {"THREADS_MULTIPOST_HOME": self.tmp})
        p.start()
        self.addCleanup(p.stop)
        importlib.reload(config)
        self.addCleanup(importlib.reload, config)
        config.save({"active": None, "accounts": {"old": {"username": "o", "token": "OT", "source": True}}})


class SaveTokenTest(ConnectBase):
    def save(self, *a, **kw):
        with mock.patch.object(api, "call", return_value=ME):
            return connect.save_token(*a, **kw)

    def test_no_default_app_id(self):
        self.assertFalse(hasattr(connect, "DEFAULT_APP_ID"))
        for bad in ("", "  ", "12ab"):
            with self.assertRaises(ValueError):
                self.save("en", bad, "T")
        self.assertNotIn("en", config.load()["accounts"])

    def test_save_with_profile(self):
        self.save("jp", "123", "T", lang="ja", country="JP", tz="Asia/Tokyo", source=True)
        accts = config.load()["accounts"]
        self.assertEqual((accts["jp"]["lang"], accts["jp"]["country"], accts["jp"]["timezone"]),
                         ("ja", "JP", "Asia/Tokyo"))
        self.assertTrue(accts["jp"]["source"])
        self.assertFalse(accts["old"]["source"])

    def test_bad_profile_not_saved(self):
        with mock.patch.object(api, "call", return_value=ME) as call:
            with self.assertRaises(profile.ProfileError):
                connect.save_token("jp", "123", "T", lang="ja", country="Japan", tz="Asia/Tokyo")
            call.assert_not_called()
        self.assertNotIn("jp", config.load()["accounts"])

    def test_partial_profile_not_saved(self):
        with self.assertRaises(ValueError):
            self.save("jp", "123", "T", lang="ja")
        self.assertNotIn("jp", config.load()["accounts"])

    def test_resave_with_blank_profile_keeps_profile(self):
        self.save("kr", "123", "T", lang="ko", country="KR", tz="Asia/Seoul", source=True)
        self.save("kr", "123", "NEWTOKEN")
        acct = config.load()["accounts"]["kr"]
        self.assertEqual((acct["lang"], acct["country"], acct["timezone"], acct["source"]),
                         ("ko", "KR", "Asia/Seoul", True))
        self.assertEqual(acct["token"], "NEWTOKEN")

    def test_unchecked_source_with_profile_keeps_mark(self):
        self.save("old", "123", "T", lang="ko", country="KR", tz="Asia/Seoul")
        self.assertTrue(config.load()["accounts"]["old"]["source"])

    def test_checked_source_without_profile_errors(self):
        with mock.patch.object(api, "call", return_value=ME) as call:
            with self.assertRaises(ValueError) as cm:
                connect.save_token("jp", "123", "T", source=True)
            call.assert_not_called()
        self.assertIn("source", str(cm.exception))
        self.assertNotIn("jp", config.load()["accounts"])
        self.assertTrue(config.load()["accounts"]["old"]["source"])

    def test_alias_validated(self):
        with mock.patch.object(api, "call", return_value=ME) as call:
            for bad in ("", "a b", "x;rm", "-x", "_x", "a" * 33, "k\u00f6", "k\nr"):
                with self.assertRaises(ValueError):
                    connect.save_token(bad, "123", "T")
            call.assert_not_called()
        self.assertEqual(list(config.load()["accounts"]), ["old"])
        self.save("A1_b-2", "123", "T")
        self.save("a" * 32, "123", "T")
        self.assertIn("A1_b-2", config.load()["accounts"])

    def test_non_ascii_digits_rejected(self):
        with self.assertRaises(ValueError):
            self.save("en", "\u0661\u0662", "T")

    def test_no_profile_saves_token_only(self):
        self.save("jp", "123", "T")
        self.assertNotIn("lang", config.load()["accounts"]["jp"])


class PageTest(ConnectBase):
    def serve(self):
        srv = http.server.HTTPServer(("127.0.0.1", 0), connect._make_handler("sess"))
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        self.addCleanup(t.join, 2)
        self.addCleanup(srv.shutdown)
        self.addCleanup(srv.server_close)
        return "http://127.0.0.1:%d/sess" % srv.server_port

    def get(self, url):
        with urllib.request.urlopen(url) as r:
            return r.status, r.headers, r.read().decode()

    def post(self, url, fields):
        req = urllib.request.Request(url, urllib.parse.urlencode(fields).encode())
        with urllib.request.urlopen(req) as r:
            return r.headers, r.read().decode()

    def test_get_200_no_store_and_no_default_id(self):
        status, headers, body = self.get(self.serve())
        self.assertEqual(status, 200)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertRegex(body, r'name="app_id"[^>]*required')
        self.assertNotRegex(body, r'name="app_id"[^>]*value=')
        self.assertIn("Threads app ID", body)
        self.assertIn('list="tzs"', body)

    def test_unknown_path_404_no_store(self):
        base = self.serve()
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self.get(base + "x")
        self.assertEqual(cm.exception.code, 404)
        self.assertEqual(cm.exception.headers["Cache-Control"], "no-store")

    def test_page_language_follows_ui_lang(self):
        base = self.serve()
        for lang in i18n.LANGS:
            data = config.load()
            data["ui_lang"] = lang
            config.save(data)
            body = self.get(base)[2]
            self.assertIn('<html lang="%s">' % lang, body)
            self.assertIn(i18n.t("c_title", lang), body)

    def test_post_saves_and_shows_next_steps_without_token(self):
        base = self.serve()
        with mock.patch.object(api, "call", return_value=ME), mock.patch("builtins.print"):
            headers, body = self.post(base, {"alias": "en", "app_id": "123", "token": "SECRETTOK",
                                             "lang": "en", "lang_other": "", "country": "US",
                                             "timezone": "America/New_York"})
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertIn("@u", body)
        self.assertIn("Add another account", body)
        self.assertIn("Run doctor", body)
        self.assertNotIn("SECRETTOK", body)
        self.assertEqual(config.load()["accounts"]["en"]["country"], "US")

    def test_post_other_language_and_blank_profile(self):
        base = self.serve()
        with mock.patch.object(api, "call", return_value=ME), mock.patch("builtins.print"):
            self.post(base, {"alias": "fr", "app_id": "1", "token": "T", "lang": "other",
                             "lang_other": "fr", "country": "FR", "timezone": "Europe/Paris"})
            self.post(base, {"alias": "np", "app_id": "1", "token": "T", "lang": "", "lang_other": "",
                             "country": "", "timezone": ""})
        accts = config.load()["accounts"]
        self.assertEqual(accts["fr"]["lang"], "fr")
        self.assertNotIn("lang", accts["np"])

    def test_post_bad_profile_shows_error_saves_nothing(self):
        base = self.serve()
        with mock.patch.object(api, "call", return_value=ME), mock.patch("builtins.print"):
            _, body = self.post(base, {"alias": "en", "app_id": "1", "token": "TOK", "lang": "en",
                                       "lang_other": "", "country": "XXX", "timezone": "Asia/Tokyo"})
        self.assertIn("Invalid country code", body)
        self.assertNotIn("TOK<", body)
        self.assertNotIn("en", config.load()["accounts"])

    def test_xss_escaped(self):
        base = self.serve()
        evil = {"id": "1", "username": "<b>x</b>"}
        with mock.patch.object(api, "call", return_value=evil), mock.patch("builtins.print"):
            _, body = self.post(base, {"alias": "en", "app_id": "1", "token": "T", "lang": "en",
                                       "lang_other": "", "country": "<script>x</script>", "timezone": "Asia/Tokyo"})
            self.assertNotIn("<SCRIPT", body.upper())
            self.assertIn("&lt;SCRIPT&gt;", body)
            _, body = self.post(base, {"alias": "ok", "app_id": "1", "token": "T"})
        self.assertNotIn("<b>x</b>", body)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", body)

    def test_doctor_hint_uses_entry_path(self):
        base = self.serve()
        with mock.patch.object(api, "call", return_value=ME), mock.patch("builtins.print"):
            _, body = self.post(base, {"alias": "ok", "app_id": "1", "token": "T"})
        self.assertIn("threads_multipost.py doctor", body)

    def raw(self, url, method="GET", headers=None, body=b""):
        parsed = urllib.parse.urlsplit(url)
        conn = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=5)
        conn.putrequest(method, parsed.path, skip_host=True, skip_accept_encoding=True)
        for k, v in (headers or {}).items():
            conn.putheader(k, v)
        conn.endheaders(body)
        r = conn.getresponse()
        data = r.read()
        conn.close()
        return r, data

    def form(self, extra=None):
        body = urllib.parse.urlencode({"alias": "en", "app_id": "1", "token": "T"}).encode()
        headers = {"Content-Type": "application/x-www-form-urlencoded", "Content-Length": str(len(body))}
        headers.update(extra or {})
        return headers, body

    def test_rejects_foreign_host(self):
        url = self.serve()
        port = urllib.parse.urlsplit(url).port
        for host in ("evil.example", "evil.example:%d" % port, "127.0.0.1:1", None):
            headers = {"Host": host} if host else {}
            r, data = self.raw(url, headers=headers)
            self.assertEqual(r.status, 403, host)
            self.assertEqual(data, b"")
        for host in ("127.0.0.1:%d" % port, "localhost:%d" % port):
            self.assertEqual(self.raw(url, headers={"Host": host})[0].status, 200, host)

    def test_rejects_cross_origin_post(self):
        url = self.serve()
        port = urllib.parse.urlsplit(url).port
        with mock.patch.object(api, "call", return_value=ME) as call, mock.patch("builtins.print"):
            for origin in ("https://evil.example", "null", "http://127.0.0.1:1", "http://localhost:%d" % port,
                           "http://localhost", "https://127.0.0.1:%d" % port):
                headers, body = self.form({"Host": "127.0.0.1:%d" % port, "Origin": origin})
                self.assertEqual(self.raw(url, "POST", headers, body)[0].status, 403, origin)
            call.assert_not_called()
            self.assertNotIn("en", config.load()["accounts"])
            headers, body = self.form({"Host": "localhost:%d" % port, "Origin": "http://localhost:%d" % port})
            self.assertEqual(self.raw(url, "POST", headers, body)[0].status, 200)
        self.assertIn("en", config.load()["accounts"])

    @staticmethod
    def browser_post_origin(policy, page_origin, target_origin):
        # Fetch Standard 3.1 "append a request Origin header" for a POST form submission
        if policy == "no-referrer":
            return "null"
        if policy == "same-origin" and page_origin != target_origin:
            return "null"
        return page_origin

    def test_browser_form_post_with_real_headers_is_accepted(self):
        url = self.serve()
        port = urllib.parse.urlsplit(url).port
        page_origin = "http://127.0.0.1:%d" % port
        status, headers, body = self.get(url)
        self.assertEqual(status, 200)
        policy = headers["Referrer-Policy"]
        self.assertEqual(policy, "same-origin")
        action = re.search(r'<form method="post" action="([^"]+)"', body).group(1)
        self.assertEqual(action, urllib.parse.urlsplit(url).path)
        origin = self.browser_post_origin(policy, page_origin, page_origin)
        self.assertEqual(origin, page_origin)
        self.assertEqual(self.browser_post_origin("no-referrer", page_origin, page_origin), "null")
        with mock.patch.object(api, "call", return_value=ME), mock.patch("builtins.print"):
            for bad in ("null", "https://evil.example"):
                headers, data = self.form({"Host": "127.0.0.1:%d" % port, "Origin": bad})
                self.assertEqual(self.raw(url, "POST", headers, data)[0].status, 403, bad)
            self.assertNotIn("en", config.load()["accounts"])
            headers, data = self.form({"Host": "127.0.0.1:%d" % port, "Origin": origin})
            r, page = self.raw(url, "POST", headers, data)
        self.assertEqual(r.status, 200)
        self.assertIn("@u", page.decode())
        self.assertIn("en", config.load()["accounts"])

    def test_body_size_capped(self):
        url = self.serve()
        host = {"Host": "127.0.0.1:%d" % urllib.parse.urlsplit(url).port}
        with mock.patch.object(api, "call", return_value=ME) as call, mock.patch("builtins.print"):
            r, _ = self.raw(url, "POST", dict(host, **{"Content-Length": str(64 * 1024 + 1)}))
            self.assertEqual(r.status, 413)
            r, _ = self.raw(url, "POST", dict(host, **{"Content-Length": "abc"}))
            self.assertEqual(r.status, 400)
            r, _ = self.raw(url, "POST", dict(host, **{"Content-Length": "-1"}))
            self.assertEqual(r.status, 400)
            call.assert_not_called()

    def test_security_headers_and_no_python_version(self):
        status, headers, _ = self.get(self.serve())
        self.assertEqual(status, 200)
        self.assertEqual(headers["X-Frame-Options"], "DENY")
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertIn("form-action 'self'", headers["Content-Security-Policy"])
        self.assertEqual(headers["Referrer-Policy"], "same-origin")
        self.assertNotIn("Python", headers["Server"])

    def test_post_empty_app_id_error(self):
        base = self.serve()
        with mock.patch("builtins.print"):
            _, body = self.post(base, {"alias": "en", "app_id": "", "token": "T", "lang": "",
                                       "lang_other": "", "country": "", "timezone": ""})
        self.assertIn("App ID", body)
        self.assertNotIn("en", config.load()["accounts"])


if __name__ == "__main__":
    unittest.main()
