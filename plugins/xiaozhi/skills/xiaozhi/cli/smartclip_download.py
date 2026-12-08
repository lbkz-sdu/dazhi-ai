"""Download selected SmartClip outputs without sending the CLI session to media hosts."""
from http.client import HTTPException
import os
from pathlib import Path
import shutil
import tempfile
from urllib.parse import urlsplit
from urllib.request import Request

from http_transport import build_opener


def save_file(url, target, headers=None):
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("结果文件缺少有效的下载地址")
    if target.exists():
        raise FileExistsError(f"文件已存在：{target}")
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        with build_opener().open(Request(url, headers=headers or {}), timeout=60) as response, temporary.open("wb") as stream:
            shutil.copyfileobj(response, stream)
            length = response.headers.get("Content-Length")
            if not stream.tell() or (length is not None and stream.tell() != int(length)):
                raise ValueError("下载文件不完整")
        os.link(temporary, target)
        return response.headers
    finally:
        temporary.unlink(missing_ok=True)


def download_clips(ids, directory, detail):
    directory = directory.resolve()
    directory.mkdir(parents=True, exist_ok=True)
    files = []
    errors = []
    for clip_id in dict.fromkeys(ids):
        reply = detail(clip_id)
        record = reply.get("data") or {}
        if reply["code"] != 200 or record.get("status") != "success":
            errors.append({"id": clip_id, "message": record.get("message") or reply["message"]})
            continue
        for field, extension in (("clip_url", "mp4"), ("zip_url", "zip")):
            url = record.get(field)
            if not url and field == "zip_url":
                continue
            target = directory / f"smartclip-{clip_id}.{extension}"
            try:
                save_file(url or "", target)
                files.append(str(target))
            except (ValueError, OSError, HTTPException) as error:
                errors.append({"id": clip_id, "file": target.name, "message": str(error)})
    return {"code": 409 if errors else 200, "message": "部分或全部下载未完成" if errors else "下载完成",
            "data": {"files": files, "errors": errors}}
