import http.client
import os
import signal
import tempfile
import unittest
import urllib.error
import urllib.request
from unittest import mock

from threads_cli import media


class MediaServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.files = []
        for name, body in (("a.mp4", b"0123456789abcdef"), ("b.JPG", b"jpegbody")):
            p = os.path.join(self.tmp.name, name)
            with open(p, "wb") as f:
                f.write(body)
            self.files.append(p)
        self.srv, self.mapping = media.start_file_server(self.files)
        self.addCleanup(self._stop)
        self.base = "http://127.0.0.1:%d" % self.srv.server_port

    def _stop(self):
        self.srv.shutdown()
        self.srv.server_close()

    def get(self, path, headers=None):
        req = urllib.request.Request(self.base + path, headers=headers or {})
        return urllib.request.urlopen(req, timeout=5)

    def test_serves_only_mapped_paths(self):
        paths = list(self.mapping)
        self.assertEqual(len(paths), 2)
        for path, local in self.mapping.items():
            with self.get(path) as r:
                self.assertEqual(r.status, 200)
                with open(local, "rb") as f:
                    self.assertEqual(r.read(), f.read())
        for bad in ("/", "/nope", "/../etc/passwd", "/%2e%2e/etc/passwd", paths[0] + "/x"):
            with self.assertRaises(urllib.error.HTTPError) as cm:
                self.get(bad)
            self.assertEqual(cm.exception.code, 404)
            cm.exception.close()

    def test_binds_loopback_and_content_types(self):
        self.assertEqual(self.srv.server_address[0], "127.0.0.1")
        types = {}
        for path in self.mapping:
            with self.get(path) as r:
                types[path.rsplit(".", 1)[1]] = r.headers["Content-Type"]
        self.assertEqual(types, {"mp4": "video/mp4", "jpg": "image/jpeg"})

    def test_range_request_206(self):
        path = next(p for p in self.mapping if p.endswith(".mp4"))
        with self.get(path, {"Range": "bytes=0-3"}) as r:
            self.assertEqual(r.status, 206)
            self.assertEqual(r.read(), b"0123")
            self.assertEqual(r.headers["Content-Range"], "bytes 0-3/16")
            self.assertEqual(r.headers["Content-Length"], "4")

    def test_head_has_no_body(self):
        path = next(iter(self.mapping))
        req = urllib.request.Request(self.base + path, method="HEAD")
        with urllib.request.urlopen(req, timeout=5) as r:
            self.assertEqual(r.status, 200)
            self.assertEqual(r.read(), b"")


    def test_no_python_version_and_empty_error_body(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.srv.server_port, timeout=5)
        conn.request("GET", "/nope")
        r = conn.getresponse()
        body = r.read()
        conn.close()
        self.assertEqual(r.status, 404)
        self.assertEqual(body, b"")
        self.assertNotIn("Python", r.getheader("Server", ""))
        self.assertNotIn("BaseHTTP", r.getheader("Server", ""))
        with self.get(next(iter(self.mapping))) as ok:
            self.assertNotIn("Python", ok.headers.get("Server", ""))

    def test_serves_resolved_path(self):
        link = os.path.join(self.tmp.name, "link.mp4")
        os.symlink(self.files[0], link)
        srv, mapping = media.start_file_server([link])
        srv.shutdown()
        srv.server_close()
        self.assertEqual(list(mapping.values()), [os.path.realpath(self.files[0])])


class FakeProc:
    wait_error = None

    def __init__(self, *a, **k):
        self.stdout = iter(["INF |  https://abc-def.trycloudflare.com  |\n"])
        self.terminated = False
        self.killed = False
        self.handlers_at_terminate = None
        FakeProc.last = self

    def terminate(self):
        self.terminated = True
        self.handlers_at_terminate = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)}

    def wait(self, timeout=None):
        if FakeProc.wait_error and not self.killed:
            raise FakeProc.wait_error
        return 0

    def poll(self):
        return None if FakeProc.wait_error and not self.killed else 0

    def kill(self):
        self.killed = True


class _Closable(list):
    def close(self):
        pass


class MediaTunnelTest(unittest.TestCase):
    def test_tunnel_url_ignores_api_host(self):
        self.assertIsNone(media.TUNNEL_URL.search("POST https://api.trycloudflare.com/tunnel"))
        line = "INF |  https://abc-def-1.trycloudflare.com  |"
        self.assertEqual(media.TUNNEL_URL.search(line).group(0), "https://abc-def-1.trycloudflare.com")

    def test_collector_check_without_curl_raises_media_error(self):
        with mock.patch("threads_cli.media.subprocess.run", side_effect=FileNotFoundError("curl")):
            with self.assertRaises(media.MediaError):
                media.collector_check("https://x.trycloudflare.com/a", wait=0)

    def test_collector_check_disables_globbing_and_non_https(self):
        seen = []

        def fake_run(args, **kw):
            seen.append(args)
            return mock.Mock(stdout="200 image/png", stderr="")

        with mock.patch("threads_cli.media.subprocess.run", side_effect=fake_run), \
                mock.patch("threads_cli.media.time.sleep"):
            media.collector_check("https://x.trycloudflare.com/a[1]{2}", wait=0)
        args = seen[0]
        self.assertIn("--globoff", args)
        self.assertEqual(args[args.index("--proto") + 1], "=https")
        self.assertEqual(args[-1], "https://x.trycloudflare.com/a[1]{2}")

    def tunnel(self, tmp):
        path = os.path.join(tmp, "a.png")
        with open(path, "wb") as f:
            f.write(b"x")

        def popen(*a, **k):
            proc = FakeProc()
            proc.stdout = _Closable(proc.stdout)
            return proc

        patches = [mock.patch("threads_cli.media.shutil.which", return_value="/bin/cloudflared"),
                   mock.patch("threads_cli.media.subprocess.Popen", side_effect=popen)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        return media.MediaTunnel([path], start_timeout=5), path

    def test_sigterm_stops_cloudflared_and_restores_handlers(self):
        with tempfile.TemporaryDirectory() as tmp:
            before = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGHUP)}
            tunnel, path = self.tunnel(tmp)
            with self.assertRaises(SystemExit) as cm:
                with tunnel as t:
                    self.assertTrue(t.urls[path].startswith("https://abc-def.trycloudflare.com/"))
                    handler = signal.getsignal(signal.SIGTERM)
                    self.assertIsNot(handler, before[signal.SIGTERM])
                    handler(signal.SIGTERM, None)
            self.assertEqual(cm.exception.code, 128 + signal.SIGTERM)
            self.assertTrue(FakeProc.last.terminated)
            self.assertEqual({s: signal.getsignal(s) for s in before}, before)

    def test_cleanup_ignores_signals_and_always_kills(self):
        with tempfile.TemporaryDirectory() as tmp:
            before = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)}
            tunnel, _ = self.tunnel(tmp)
            FakeProc.wait_error = RuntimeError("interrupted while waiting")
            self.addCleanup(setattr, FakeProc, "wait_error", None)
            with self.assertRaises(RuntimeError):
                with tunnel:
                    pass
            proc = FakeProc.last
            self.assertEqual(set(proc.handlers_at_terminate.values()), {signal.SIG_IGN})
            self.assertTrue(proc.killed)
            self.assertIsNone(tunnel._srv)
            self.assertEqual({s: signal.getsignal(s) for s in before}, before)

    def test_keyboard_interrupt_stops_cloudflared(self):
        with tempfile.TemporaryDirectory() as tmp:
            tunnel, _ = self.tunnel(tmp)
            with self.assertRaises(KeyboardInterrupt):
                with tunnel:
                    raise KeyboardInterrupt
            self.assertTrue(FakeProc.last.terminated)

    def test_missing_cloudflared_raises(self):
        with mock.patch("threads_cli.media.shutil.which", return_value=None):
            with self.assertRaises(media.MediaError) as cm:
                media.MediaTunnel(["/nonexistent.mp4"]).__enter__()
        self.assertIn("Could not open the tunnel", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
