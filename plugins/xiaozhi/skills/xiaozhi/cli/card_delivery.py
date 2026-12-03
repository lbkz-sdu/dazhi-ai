"""Deliver a Codex card and a browser view of the same form."""
import argparse
import hashlib
import json
import os
import re
import secrets
import tempfile
from pathlib import Path
from urllib.parse import quote


SLUG = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')


def open_card(directory, prefix):
    if not SLUG.fullmatch(prefix):
        raise ValueError("无效的聊天卡片文件名前缀")
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{prefix}-{secrets.token_hex(12)}.html"
    return open(path, "x", encoding="utf-8", opener=lambda name, flags: os.open(name, flags, 0o600))


def publish(path, content):
    # A resend can race the original reply. Expose only the complete UTF-8 file.
    stream = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with stream:
            stream.write(content)
        os.replace(stream.name, path)
    finally:
        Path(stream.name).unlink(missing_ok=True)


def card_delivery(path):
    path = Path(path).resolve()
    if path.suffix != '.html':
        raise ValueError("请选择该聊天的 HTML 卡片")
    fragment = path.read_bytes()
    if not SLUG.fullmatch(path.stem):
        # Copy verbatim: the original picker/review ID inside the form must survive replay.
        digest = hashlib.sha256(fragment).hexdigest()[:24]
        path = path.with_name(f"card-replay-{digest}.html")
        publish(path, fragment)
    browser = path.with_name(path.stem + '-browser.html')
    page = ('<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>小吱 · 聊天卡片</title><style>body{font:16px/1.5 system-ui;max-width:64rem;'
            'margin:2rem auto;padding:0 1rem}select,input,button{font:inherit}'
            'select{max-width:100%}p[role=status]{overflow-wrap:anywhere;user-select:text}</style><body>')
    publish(browser, page.encode('utf-8') + fragment + b'</body></html>')
    reference = 'visualize' + json.dumps({"path": str(path)}, ensure_ascii=False) + ''
    link = '[在浏览器打开同一张卡片](' + quote(str(browser), safe='/:~-._') + ')'
    return {"path": str(path), "browser_path": str(browser), "card_markdown": reference + "\n\n" + link}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="重发已有聊天卡片，沿用原表单和确认编号")
    parser.add_argument('path', type=Path)
    print(json.dumps(card_delivery(parser.parse_args().path), ensure_ascii=False))
