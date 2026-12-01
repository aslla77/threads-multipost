import functools
import http.server
import os
import re
import secrets
import shutil
import signal
import subprocess
import threading
import time
from typing import Dict, List, Tuple

from threads_cli import localpage

UA = "facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)"
TUNNEL_URL = re.compile(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com")


class MediaError(Exception):
    pass


def _content_type(path: str) -> str:
    low = path.lower()
    if low.endswith(".mp4"):
        return "video/mp4"
    if low.endswith(".mov"):
        return "video/quicktime"
    if low.endswith((".jpg", ".jpeg")):
        return "image/jpeg"
    return "image/png"


class _OneFile(localpage.QuietHandler):
    def __init__(self, files, *a, **k):
        self.files = files
        super().__init__(*a, **k)

    def _serve(self, body: bool):
        path = self.files.get(self.path)
        if not path:
            self.send_error(404)
            return
        size = os.path.getsize(path)
        start, end = 0, size - 1
        rng = self.headers.get("Range")
        if rng:
            m = re.match(r"bytes=(\d*)-(\d*)", rng)
            if m and (m.group(1) or m.group(2)):
                if m.group(1):
                    start = int(m.group(1))
                    if m.group(2):
                        end = min(int(m.group(2)), size - 1)
                else:
                    start = max(size - int(m.group(2)), 0)
            if start > end:
                self.send_error(416)
                return
            self.send_response(206)
            self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
        else:
            self.send_response(200)
        self.send_header("Content-Type", _content_type(path))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        if not body:
            return
        with open(path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = f.read(min(65536, left))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)

    def do_GET(self):
        self._serve(True)

    def do_HEAD(self):
        self._serve(False)


def start_file_server(paths: List[str]) -> Tuple[http.server.ThreadingHTTPServer, Dict[str, str]]:
    # serve the resolved file so a symlink swapped after the checks cannot redirect the tunnel
    files = {
        "/%s/m%d%s" % (secrets.token_urlsafe(18), i, os.path.splitext(p)[1].lower()): os.path.realpath(p)
        for i, p in enumerate(paths)
    }
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_OneFile, files))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, files


def collector_check(url: str, wait: float = 8, tries: int = 20) -> str:
    # a new hostname takes time to propagate, so wait and resolve via DoH
    time.sleep(wait)
    last = ""
    for _ in range(tries):
        try:
            r = subprocess.run(
                ["curl", "-s", "--globoff", "--proto", "=https", "-o", "/dev/null", "--doh-url", "https://1.1.1.1/dns-query", "-A", UA, "-r", "0-1023",
                 "-w", "%{http_code} %{content_type}", "--max-time", "20", url],
                capture_output=True, text=True)
        except OSError as e:
            raise MediaError("Cannot run curl to check the collector: %s" % e)
        last = r.stdout.strip() or r.stderr.strip()
        if r.stdout.startswith(("200", "206")):
            return last
        time.sleep(3)
    raise MediaError("Fetch with the collector UA failed: %s" % last)


class MediaTunnel:
    def __init__(self, paths: List[str], start_timeout: float = 40):
        self.paths = paths
        self.start_timeout = start_timeout
        self.urls = {}  # type: Dict[str, str]
        self._srv = None
        self._proc = None
        self._old_handlers = {}  # type: Dict[int, object]

    def _set_handlers(self, handler, sigs) -> None:
        if threading.current_thread() is not threading.main_thread():
            return
        for sig in sigs:
            old = signal.signal(sig, handler)
            self._old_handlers.setdefault(sig, old)

    def _install_signal_handlers(self):
        # SIGTERM/SIGHUP would otherwise kill Python without running __exit__ and leave cloudflared behind
        self._set_handlers(_raise_exit, (signal.SIGTERM, signal.SIGHUP))

    def _restore_signal_handlers(self):
        for sig, old in self._old_handlers.items():
            signal.signal(sig, old)
        self._old_handlers = {}

    def __enter__(self):
        self._install_signal_handlers()
        try:
            self._open()
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def _open(self):
        exe = shutil.which("cloudflared")
        if not exe:
            raise MediaError("Could not open the tunnel: cloudflared not found")
        self._srv, files = start_file_server(self.paths)
        keys = list(files)
        try:
            self._proc = subprocess.Popen(
                [exe, "tunnel", "--no-autoupdate", "--url", "http://127.0.0.1:%d" % self._srv.server_port],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        except OSError as e:
            raise MediaError("Could not open the tunnel: %s" % e)
        base = self._read_base()
        if not base:
            raise MediaError("Could not open the tunnel: no address within %d seconds" % self.start_timeout)
        threading.Thread(target=self._drain, daemon=True).start()
        self.urls = {p: base + keys[i] for i, p in enumerate(self.paths)}

    def _read_base(self):
        found = []

        def reader():
            for line in self._proc.stdout:
                m = TUNNEL_URL.search(line)
                if m:
                    found.append(m.group(0))
                    return

        t = threading.Thread(target=reader, daemon=True)
        t.start()
        t.join(self.start_timeout)
        return found[0] if found else None

    def _drain(self):
        for _ in self._proc.stdout:
            pass

    def _stop_proc(self):
        proc, self._proc = self._proc, None
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stdout.close()

    def __exit__(self, exc_type, exc, tb):
        # a second signal during cleanup must not skip killing cloudflared
        self._set_handlers(signal.SIG_IGN, (signal.SIGTERM, signal.SIGHUP, signal.SIGINT))
        try:
            try:
                if self._proc:
                    self._stop_proc()
            finally:
                if self._srv:
                    self._srv.shutdown()
                    self._srv.server_close()
                    self._srv = None
        finally:
            self._restore_signal_handlers()
        return False


def _raise_exit(signum, frame):
    raise SystemExit(128 + signum)
