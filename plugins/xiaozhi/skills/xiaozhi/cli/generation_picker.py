"""Loopback browser dialog for selecting generation settings (Python standard library)."""
import json
import os
import secrets
import sys
import tempfile
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


def write_chat_picker(directory, preview, kind, batch_summary=None):
    """Write a self-contained selection form for the current conversation."""
    params = preview["parameters"]
    media = "图片" if kind == 1 else "视频"
    models = preview["image_models" if kind == 1 else "video_models"]
    target = next((label + " #" + str(params[key]) for key, label in
                   (("draft_id", "草稿"), ("asset_id", "资产"), ("curtain_id", "分集")) if key in params), "")
    context = f"项目 #{params['project_id']} · {target}"
    heading = media + "生成"
    if kind == 1 and "draft_id" in params and params.get("library_type") == 1:
        heading = "角色造型图" if params.get("target") == "appearance" else "角色定妆照"
    if batch_summary:
        heading = "批量生成资产图片"
        context = f"项目 #{params['project_id']} · {batch_summary}"
    config = {
        "heading": heading,
        "context": context,
        "target": f"{context} · {media}",
        "models": [[str(row["id"]), label] for row, label in zip(models, preview["questions"][0]["options"])],
        "sizes": preview["resolutions_by_model"],
        "ratios": preview["aspect_ratio_examples"],
        "defaults": {k: params[k] for k in ("model_id", "resolution", "aspect_ratio") if k in params},
    }
    # JSON is embedded in a script element. Escape markup even in catalog labels.
    payload = json.dumps(config, ensure_ascii=True).replace("<", "\\u003c")
    template = Path(__file__).with_name("generation_chat_picker.html").read_text(encoding="utf-8")
    css = Path(__file__).with_name("picker_actions.css").read_text(encoding="utf-8")
    template = template.replace("__ACTION_CSS__", css)
    directory.mkdir(parents=True, exist_ok=True)
    fd, filename = tempfile.mkstemp(prefix="generation-", suffix=".html", dir=directory.resolve())
    path = Path(filename)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(template.replace("__PICKER_ID__", path.stem).replace("__CONFIG__", payload))
    return {"code": 200, "message": "等待选择生成参数", "data": {
        "status": "needs_confirmation", "submitted": False, "path": str(path), "picker_id": path.stem,
        "agent_instruction": "用一句话说明生成对象，通过 visualize 在最终回复中嵌入 path。卡片已展示的参数、ID 和操作说明无需在正文重复。"
                             "收到对应 picker_id 的用户确认后，用原目标与选定的三项参数加 --confirm 提交一次。"
    }}


def choose_settings(kind, params, models, resolutions):
    """Wait for one explicit selection, e.g. choose_settings(1, params, models, load_sizes)."""
    model_options = {int(row["id"]): " ".join(str(row[k]) for k in ("model_name", "model_version")
                                              if row.get(k)) for row in models}
    page = Path(__file__).with_name("generation_picker.html").read_bytes()
    prefix = "/" + secrets.token_urlsafe(32) + "/"
    data = {"kind": kind, "models": model_options, "project": params["project_id"],
            "target": params.get("prompt") or ("草稿 #" + str(params.get("draft_id", ""))),
            "defaults": {k: params[k] for k in ("model_id", "resolution", "aspect_ratio") if k in params}}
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
            if route == "config":
                return self.reply(data)
            if route.startswith("sizes/") and route[6:] in {str(mid) for mid in model_options}:
                try:
                    sizes = resolutions(int(route[6:]))
                except Exception as exc:
                    return self.reply({"message": str(exc)}, 502)
                return self.reply({"sizes": sizes})
            self.reply({}, 404)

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
                if not 0 < length <= 2048:
                    raise ValueError()
                item = json.loads(self.rfile.read(length))
                if (not isinstance(item, dict) or set(item) != {"model_id", "resolution", "aspect_ratio"}
                        or type(item["model_id"]) is not int or item["model_id"] not in model_options
                        or any(not isinstance(item[k], str) or not 0 < len(item[k].strip()) <= 64
                               for k in ("resolution", "aspect_ratio"))):
                    raise ValueError()
            except (ValueError, TypeError):
                return self.reply({"message": "请选择模型并填写完整规格"}, 400)
            selection = item
            finished = True
            self.reply({"confirmed": True})

    with HTTPServer(("127.0.0.1", 0), Dialog) as server:
        host = "127.0.0.1:" + str(server.server_port)
        url = "http://" + host + prefix
        print("请在浏览器选择生成参数（10 分钟内有效） " + url, file=sys.stderr, flush=True)
        try:
            webbrowser.open(url, new=2)
        except (OSError, webbrowser.Error):
            pass  # The printed URL can still be opened manually.
        deadline = time.monotonic() + 600
        server.timeout = 1
        while not finished and time.monotonic() < deadline:
            server.handle_request()
    return selection
