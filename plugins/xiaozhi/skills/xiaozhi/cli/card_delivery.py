"""Deliver a Codex card and a browser view of the same form."""
import argparse
import hashlib
import json
import os
import re
import secrets
import tempfile
from html import escape
from pathlib import Path
from urllib.parse import quote


# 仅控制已加载记录的展示，接口取数和确认范围独立于卡片分页。
LIST_PAGE_SIZE = 6
IMAGE_PAGE_SIZE = LIST_PAGE_SIZE
SLUG = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')


def card_css():
    return Path(__file__).with_name("chat_card.css").read_text(encoding="utf-8")


def card_script():
    return Path(__file__).with_name("studio-core.js").read_text(encoding="utf-8")


def list_text(text):
    full = f'<p class="prompt">{escape(text)}</p>'
    preview = " ".join(text.split())
    if len(preview) > 56 or len(text.splitlines()) > 4:
        excerpt = preview[:56].rstrip() + ("…" if len(preview) > 56 else "")
        full = (f'<details class="prompt-detail"><summary><span class="excerpt">{escape(excerpt)}</span>'
                '<span class="expand">展开全文</span><span class="collapse">收起全文</span></summary>'
                + full + '</details>')
    return full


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


def card_delivery(path, inline_only=False):
    path = Path(path).resolve()
    if path.suffix != '.html':
        raise ValueError("请选择该聊天的 HTML 卡片")
    fragment = path.read_bytes()
    if not SLUG.fullmatch(path.stem):
        # Copy verbatim: the original picker/review ID inside the form must survive replay.
        digest = hashlib.sha256(fragment).hexdigest()[:24]
        path = path.with_name(f"card-replay-{digest}.html")
        publish(path, fragment)
    reference = 'visualize' + json.dumps({"path": str(path)}, ensure_ascii=False) + ''
    if inline_only:
        return {"path": str(path), "card_markdown": reference}
    browser = path.with_name(path.stem + '-browser.html')
    page = ('<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>小吱 · 聊天卡片</title><body class="xz-page">')
    publish(browser, page.encode('utf-8') + fragment + b'</body></html>')

    link = '[在浏览器打开同一张卡片](' + quote(str(browser), safe='/:~-._') + ')'
    return {"path": str(path), "browser_path": str(browser), "card_markdown": reference + "\n\n" + link}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="重发已有聊天卡片，沿用原表单和确认编号")
    parser.add_argument('path', type=Path)
    print(json.dumps(card_delivery(parser.parse_args().path), ensure_ascii=False))
