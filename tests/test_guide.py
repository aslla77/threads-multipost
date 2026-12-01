import http.server
import importlib
import os
import re
import shlex
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

from threads_cli import cli, config, connect, guide, i18n

PERMISSIONS = ("threads_basic", "threads_content_publish", "threads_manage_replies")


class GuideBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        p = mock.patch.dict(os.environ, {"THREADS_MULTIPOST_HOME": self.tmp})
        p.start()
        self.addCleanup(p.stop)
        importlib.reload(config)
        self.addCleanup(importlib.reload, config)


class RenderTest(GuideBase):
    def test_guide_has_all_steps(self):
        for lang in i18n.LANGS:
            body = guide.render(lang)
            self.assertIn('<html lang="%s">' % lang, body)
            for word in PERMISSIONS + ("1349245", "connect", "doctor", "Threads Tester", "User Token Generator",
                                       "Access the Threads API", "Website permissions", "developers.facebook.com"):
                self.assertIn(word, body, (lang, word))
            self.assertIn("python3 %s connect" % shlex.quote(connect.ENTRY_PATH), body)
            self.assertIn("python3 %s doctor" % shlex.quote(connect.ENTRY_PATH), body)
            self.assertRegex(body, r"<b>[^<]*1349245")

    def test_no_remote_resources(self):
        for lang in i18n.LANGS:
            body = guide.render(lang)
            self.assertNotRegex(body, r"<(script|img|link|iframe)\b")
            self.assertNotRegex(body, r"(src|href)=\"(?!https://developers\.facebook\.com)https?:")
            self.assertNotIn("url(", body)

    def test_ten_top_level_steps_in_order(self):
        keywords = ("developers.facebook.com", "Create app", "Access the Threads API", "threads_basic", "Threads Tester",
                    "Website permissions", "1349245", "User Token Generator", " connect</code>", " doctor</code>")
        for lang in i18n.LANGS:
            body = guide.render(lang)
            ol = body[body.index("<ol"):body.index("</ol>")]
            items = re.split(r"<li(?: class=\"warn\")?>", ol)[1:]
            top = [i for i in items if not i.startswith("<code>")]
            self.assertEqual(len(top), 10, lang)
            if lang == "en":
                for item, word in zip(top, keywords[:3] + ("Add these permissions",) + keywords[4:8]):
                    self.assertIn(word, item.replace("&quot;", '"'), word)
            pos = [ol.index(w) for w in keywords if w in ol]
            self.assertEqual(pos, sorted(pos), lang)


class ServeTest(GuideBase):
    def run_server(self, **kw):
        self.printed = []
        holder = {}
        real = http.server.HTTPServer

        def capture(addr, handler):
            holder["srv"] = real(addr, handler)
            return holder["srv"]

        patches = (mock.patch.object(http.server, "HTTPServer", side_effect=capture), mock.patch("builtins.print", side_effect=lambda *a, **k: self.printed.append(" ".join(map(str, a)))))
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        t = threading.Thread(target=guide.serve, kwargs=dict(open_browser=False, **kw), daemon=True)
        t.start()
        for _ in range(100):
            if "srv" in holder:
                break
            threading.Event().wait(0.02)
        srv = holder["srv"]
        self.addCleanup(t.join, 2)
        self.addCleanup(srv.shutdown)
        return srv

    def test_guide_bind_loopback(self):
        srv = self.run_server()
        self.assertEqual(srv.server_address[0], "127.0.0.1")
        base = "http://127.0.0.1:%d" % srv.server_port
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(base + "/nope")
        self.assertEqual(cm.exception.code, 404)
        self.assertEqual(cm.exception.headers["Cache-Control"], "no-store")

    def test_session_path_serves_page_in_requested_lang(self):
        srv = self.run_server(lang="ko")
        base = "http://127.0.0.1:%d" % srv.server_port
        session = re.search(r"/([\w-]{20,})$", " ".join(self.printed))
        self.assertIsNotNone(session)
        with urllib.request.urlopen(base + "/" + session.group(1)) as r:
            self.assertEqual(r.headers["Cache-Control"], "no-store")
            self.assertIn('<html lang="ko">', r.read().decode())

    def test_default_lang_follows_config(self):
        data = config.load()
        data["ui_lang"] = "ja"
        config.save(data)
        with mock.patch.object(guide.localpage, "serve") as serve, mock.patch.object(guide, "_make_handler") as mh:
            guide.serve(open_browser=False)
            serve.call_args[0][0]("sess")
        mh.assert_called_once_with("sess", "ja")


class CliTest(GuideBase):
    def test_guide_command_passes_lang(self):
        with mock.patch.object(guide, "serve") as serve:
            self.assertEqual(cli.main(["guide", "--lang", "zh-Hant", "--no-open"]), 0)
        serve.assert_called_once_with(open_browser=False, lang="zh-Hant")

    def test_guide_rejects_unknown_lang(self):
        with self.assertRaises(SystemExit), mock.patch("sys.stderr"):
            cli.main(["guide", "--lang", "fr"])


if __name__ == "__main__":
    unittest.main()
