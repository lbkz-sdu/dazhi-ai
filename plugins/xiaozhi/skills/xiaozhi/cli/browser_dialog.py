import json
import secrets
import sys
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer


def open_dialog(page, read_route, validate, title, invalid_message, max_bytes=2048):
    prefix = "/" + secrets.token_urlsafe(32) + "/"
    finished = False
    selection = None

    class Dialog(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # Keep stdout reserved for the CLI result.

        def reply(self, payload, status=200):
            body = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", ("text/html" if isinstance(payload, bytes) else "application/json") + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.headers.get("Host") != host or not self.path.startswith(prefix):
                return self.reply({}, 404)
            route = self.path[len(prefix):]
            if not route:
                return self.reply(page)
            try:
                payload = read_route(route)
            except Exception as exc:
                return self.reply({"message": str(exc)}, 502)
            if payload is None:
                return self.reply({}, 404)
            self.reply(payload)

        def do_POST(self):
            nonlocal finished, selection
            if self.headers.get("Host") != host or self.headers.get("Origin") != "http://" + host:
                return self.reply({}, 403)
            if self.path == prefix + "cancel":
                finished = True
                return self.reply({"cancelled": True})
            if self.path != prefix + "confirm" or self.headers.get_content_type() != "application/json":
                return self.reply({}, 400)
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= max_bytes:
                    raise ValueError()
                item = json.loads(self.rfile.read(length))
                validate(item)
            except (ValueError, TypeError):
                return self.reply({"message": invalid_message}, 400)
            selection = item
            finished = True
            self.reply({"confirmed": True})

    with HTTPServer(("127.0.0.1", 0), Dialog) as server:
        host = "127.0.0.1:" + str(server.server_port)
        url = "http://" + host + prefix
        print(title + "（10 分钟内有效） " + url, file=sys.stderr, flush=True)
        try:
            webbrowser.open(url, new=2)
        except (OSError, webbrowser.Error):
            pass  # The printed URL can still be opened manually.
        deadline = time.monotonic() + 600
        server.timeout = 1
        while not finished and time.monotonic() < deadline:
            server.handle_request()
    return selection
