"""Open a private loopback form and delegate authentication to the bundled CLI."""
import html
import json
import os
import secrets
import subprocess
import sys
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from string import Template
from urllib.parse import parse_qs

DEFAULT_BASE_URL = "https://ai-api.haokanju.cn"
CLI = Path(__file__).resolve().parent / "bin" / "lbkz-ai"


def login(base, username, password):
    if not base or not username or not password or any(c in password for c in "\r\n"):
        return False, "请填写服务地址、账号和单行密码。"
    try:
        result = subprocess.run(
            [sys.executable, str(CLI), "login", "--username", username, "--password-stdin"],
            input=password + "\n", capture_output=True, text=True, encoding="utf-8", timeout=45,
            env={**os.environ, "LBKZ_AI_BASE_URL": base, "PYTHONIOENCODING": "utf-8"},
        )
        reply = json.loads(result.stdout)
        if result.returncode == 0 and (reply.get("data") or {}).get("logged_in") is True:
            return True, "登录成功，会话已保存。可以关闭此窗口。"
        return False, "登录失败，请检查账号、密码和服务地址后重试。（状态码 %s）" % reply.get("code", "未知")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return False, "登录未完成，请核对服务连接后重试。"


def run():
    route = "/" + secrets.token_urlsafe(32)
    configured = os.environ.get("LBKZ_AI_BASE_URL", "").strip()
    template = Template(Path(__file__).with_name("login.html").read_text(encoding="utf-8"))
    state = None

    class Form(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # Credentials and private form URLs must stay out of access logs.

        def setup(self):
            super().setup()
            self.connection.settimeout(5)

        def valid(self):
            return self.path == route and self.headers.get("Host") == host

        def page(self, message="", base=DEFAULT_BASE_URL, username="", finished=False):
            address = configured or base
            nonce = secrets.token_urlsafe(18)
            body = template.substitute(
                state="finished" if finished else "",
                message=html.escape(message),
                username=html.escape(username),
                host=html.escape(address.removeprefix("https://").removeprefix("http://")),
                base=html.escape(address),
                readonly="readonly" if configured else "",
                nonce=nonce,
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Security-Policy", f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "same-origin")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if not self.valid():
                return self.send_error(404)
            self.page()

        def do_POST(self):
            nonlocal state
            if not self.valid() or self.headers.get("Origin") != origin:
                return self.send_error(403)
            if self.headers.get_content_type() != "application/x-www-form-urlencoded":
                return self.send_error(415)
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 16384:
                    return self.send_error(413)
                fields = parse_qs(self.rfile.read(length).decode(), max_num_fields=5)
            except ValueError:
                return self.send_error(400)
            if "cancel" in fields:
                state = "已取消登录"
                return self.page(state, finished=True)
            base = configured or fields.get("base", [""])[0].strip()
            username = fields.get("username", [""])[0].strip()
            ok, message = login(base, username, fields.get("password", [""])[0])
            if ok:
                state = "登录成功"
            self.page(message, base, username, finished=ok)

    with HTTPServer(("127.0.0.1", 0), Form) as server:
        host = "127.0.0.1:%d" % server.server_port
        origin = "http://" + host
        url = origin + route
        print("本机登录窗口：" + url, flush=True)
        webbrowser.open(url, new=1)
        deadline = time.monotonic() + 600
        server.timeout = 1
        while state is None and time.monotonic() < deadline:
            server.handle_request()
    print(state or "登录窗口已超时", flush=True)
    return 0 if state == "登录成功" else 1


if __name__ == "__main__":
    sys.exit(run())
