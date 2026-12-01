import http.server
import secrets
import webbrowser
from typing import Callable

MAX_BODY = 64 * 1024
CSP = "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'"


class QuietHandler(http.server.BaseHTTPRequestHandler):
    server_version = "threads-multipost"
    sys_version = ""

    def version_string(self) -> str:
        return self.server_version

    def log_message(self, *args):
        pass

    def send_error(self, code, message=None, explain=None):
        self.send_response(code)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", "0")
        self.end_headers()


class LocalHandler(QuietHandler):
    def _origins(self):
        port = self.server.server_port
        return {"127.0.0.1:%d" % port, "localhost:%d" % port}

    def _request_problem(self):
        host = self.headers.get("Host", "")
        if host not in self._origins():
            return 403
        if self.command != "POST":
            return None
        origin = self.headers.get("Origin")
        if origin is not None and origin != "http://" + host:
            return 403
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            return 400
        if length < 0:
            return 400
        if length > MAX_BODY:
            return 413
        return None

    def parse_request(self) -> bool:
        if not super().parse_request():
            return False
        problem = self._request_problem()
        if problem:
            self.close_connection = True
            self.send_error(problem)
            return False
        return True

    def send_html(self, body: str) -> None:
        data = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", CSP)
        # no-referrer would make browsers send "Origin: null" on the page's own form POST
        self.send_header("Referrer-Policy", "same-origin")
        self.end_headers()
        self.wfile.write(data)


def serve(make_handler: Callable[[str], type], label: str, open_browser: bool = True) -> None:
    session = secrets.token_urlsafe(16)
    srv = http.server.HTTPServer(("127.0.0.1", 0), make_handler(session))
    url = "http://127.0.0.1:%d/%s" % (srv.server_port, session)
    print("%s: %s" % (label, url), flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
