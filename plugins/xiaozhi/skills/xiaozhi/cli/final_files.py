"""Local files never travel through the CLI gateway. Sign, PUT, then register."""

import base64
import hashlib
import re
import secrets
import struct
import sys
import wave
from collections import Counter, defaultdict
from http.client import HTTPException
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request
from zipfile import BadZipFile, ZipFile

from final_catalog import FOLDERS, Catalog, ids, order, ready
from http_transport import build_opener
from smartclip_download import save_file


def digest(path, md5=None):
    sha = hashlib.sha256()
    with path.open("rb") as src:
        for block in iter(lambda: src.read(1024 * 1024), b""):
            sha.update(block)
            if md5 is not None:
                md5.update(block)
    return sha.hexdigest()


def upload_plan(app, key, p):
    if key == "watermark-upload":
        path = Path(p.get("file", "")).expanduser()
        if path.is_symlink() or not path.is_file() or path.suffix.lower() != ".png":
            raise ValueError("请用 --file 指定 PNG 水印")
        size = path.stat().st_size
        with path.open("rb") as stream:
            header = stream.read(24)
        if not 57 <= size <= 16 * 1024**2 or header[:16] != bytes.fromhex("89504e470d0a1a0a0000000d49484452"):
            raise ValueError("PNG 格式无效或超过 16 MiB")
        w, h = struct.unpack(">II", header[16:])
        if not (0 < w <= 8192 and 0 < h <= 8192 and w * h <= 16777216):
            raise ValueError("水印单边最多 8192 像素，总像素不能超过 16777216")
        return {
            "items": [
                dict(
                    file=path.name,
                    size=size,
                    notes=[f"{w} × {h}", "公共水印目录，所有项目可见"],
                    body=dict(path=str(path.resolve()), sha256=digest(path), watermark=True),
                )
            ]
        }
    audio = key == "audio-upload"
    if bool(p.get("file")) == bool(p.get("dir")):
        raise ValueError("请选择单文件 --file 或文件夹 --dir")
    if audio and not p.get("video_id"):
        raise ValueError("音频需要 --video-id 指定归属")
    if p.get("dir") and "episode" in p:
        raise ValueError("文件夹按文件名匹配集数")
    if "dir" in p:
        files = sorted(
            f for f in Path(p["dir"]).expanduser().iterdir() if f.is_file() and not f.name.startswith(".")
        )
    else:
        files = [Path(p["file"]).expanduser()]
    episodes = defaultdict(list)
    versioned = key == "upload"
    if versioned:
        version, folder, existing = Catalog(app, False).directory(p)
    if not audio:
        for episode in app.pages("episodes"):
            episodes[int(episode["curtain_order"] or 0)].append(int(episode["id"]))

    def episode_number(path):
        if "episode" in p:
            return p["episode"]
        if ("dir" in p or p.get("auto_episode")) and re.fullmatch("[1-9][0-9]{0,3}", path.stem):
            return int(path.stem)
        return None

    numbers = [episode_number(f) for f in files]
    counts = Counter(numbers)
    items = []
    for path, n in zip(files, numbers):
        row = {"file": path.name, "curtain_order": n}
        items.append(row)
        if (
            path.is_symlink()
            or not path.is_file()
            or path.suffix.lower() not in ((".wav", ".mp3") if audio else (".mp4", ".mov"))
        ):
            row["error"] = "文件不存在或格式不支持"
        elif not 0 < path.stat().st_size <= (90 if audio else 1024) * 1024**2:
            row["error"] = "空文件或超过大小限制"
        elif ("dir" in p or p.get("auto_episode")) and not n:
            row["error"] = "文件名应为正整数集数"
        elif n and (counts[n] > 1 or len(episodes[n]) > 1):
            row["error"] = "集数重复"
        elif n and not episodes[n] and not p.get("auto_episode") and not versioned:
            row["error"] = "分集不存在，可用 --auto-episode 创建"
        else:
            row["size"] = path.stat().st_size
            row["body"] = {
                "path": str(path.resolve()),
                "sha256": digest(path),
                "episode": n,
                "create_episode": bool(n and not episodes[n] and p.get("auto_episode")),
                "video_id": p.get("video_id"),
                "curtain_id": episodes[n][0] if n and episodes[n] else None,
            }
            if versioned:
                old = existing.get(n)
                if not n or old and not p.get("replace"):
                    row.pop("body")
                    row["error"] = "请指定 --episode" if not n else "本集已存在，替换需 --replace"
                    continue
                row.update(
                    version=version,
                    folder_name=folder,
                    notes=["替换本集原片" if old else "新增项目原片", "登记后项目可能进入后期"],
                )
                row["body"]["target"] = dict(
                    version=version,
                    episode=n,
                    folder_name=folder,
                    expected_ref=old["source_ref"] if old else "",
                )
            elif not audio:
                row["notes"] = ["独立编辑素材，不进入项目上传目录"]
    used = [n for n in counts if n]
    missing = sorted(set(range(1, max(used) + 1)) - set(used)) if used and "dir" in p else []
    return {"items": items, "missing": missing}


def upload(app, body):
    path = Path(body["path"])
    md5 = hashlib.md5()
    if digest(path, md5) != body["sha256"]:
        raise ValueError("文件内容已改变，需重新预览")
    payload = {"kind": "audio" if body.get("video_id") else "video"}
    if body.get("watermark"):
        payload = {"kind": "watermark"}
    elif body["video_id"]:
        payload["ai_project_final_video_id"] = body["video_id"]
    elif body["episode"]:
        n = body["episode"]
        if body["create_episode"]:
            body["curtain_id"] = app.api("episode-create", curtain_order=n)["id"]
            body["create_episode"] = False
        payload["curtain_id"] = body["curtain_id"]
    if "target" in body:
        payload = body["target"]
    info = None if body.get("watermark") else metadata(path)
    signed = app.api(
        "source-sign" if "target" in body else "sign",
        **payload,
        **({"media_info": info} if info else {}),
        filename=path.name,
        size=path.stat().st_size,
        sha256=body["sha256"],
        content_md5=base64.b64encode(md5.digest()).decode("ascii"),
    )
    url = urlsplit(signed["url"])
    if (
        url.scheme != "https"
        or not url.hostname
        or url.username
        or url.password
        or url.port not in (None, 443)
        or not url.hostname.endswith(".myqcloud.com")
    ):
        raise ValueError("上传地址无效")
    try:
        with path.open("rb") as stream:
            req = Request(signed["url"], data=Progress(stream, path), headers=signed["headers"], method="PUT")
            with build_opener().open(req, timeout=300) as response:
                if response.status not in (200, 201, 204):
                    raise ValueError("文件上传失败")
    except (OSError, HTTPException) as e:
        raise ValueError("文件直传失败，未登记") from e
    if body.get("watermark"):
        return {"watermark_url": signed["url"]}
    body["_registering"] = True
    if "target" in body:
        return app.api("source-save", **payload, upload_token=signed["upload_token"], confirm=True)
    return app.api("create", **payload, upload_token=signed["upload_token"], storyboard_alias=path.stem)


class Progress:
    def __init__(self, stream, path):
        self.stream, self.path = stream, path
        self.size, self.last = path.stat().st_size, -1

    def read(self, size):
        block = self.stream.read(size)
        step = self.stream.tell() * 10 // self.size
        if self.last != step:
            self.last = step
            print(f"{self.path.name} {step * 10}%", file=sys.stderr, flush=True)
        return block


def atoms(f, start, end):
    for _ in range(2048):
        if start + 8 > end:
            return
        f.seek(start)
        size, name = struct.unpack(">I4s", f.read(8))
        if size == 1:
            size = struct.unpack(">Q", f.read(8))[0]
        if not size or start + size > end or start + size < f.tell():
            return
        yield name, f.tell(), start + size
        start += size


def metadata(path):
    """Read bounded container headers. Unsupported layouts use the server header reader."""
    try:
        if path.suffix.lower() == ".wav":
            with wave.open(str(path), "rb") as audio:
                ms = round(audio.getnframes() * 1000 / audio.getframerate())
                return {"duration_ms": ms} if ms > 0 else None
        if path.suffix.lower() not in (".mp4", ".mov"):
            return None
        with path.open("rb") as f:
            for name, pos, end in atoms(f, 0, path.stat().st_size):
                if name != b"moov":
                    continue
                ms = w = h = 0
                for key, a, b in atoms(f, pos, end):
                    if key == b"mvhd":
                        f.seek(a)
                        long = f.read(1) == b"\1"
                        f.seek(a + (20 if long else 12))
                        scale, ticks = struct.unpack(">IQ" if long else ">II", f.read(12 if long else 8))
                        ms = round(1000 * ticks / scale)
                    if key == b"trak":
                        for tag, off, stop in atoms(f, a, b):
                            if tag == b"tkhd" and stop - off >= 84:
                                f.seek(stop - 8)
                                x, y = struct.unpack(">II", f.read(8))
                                if x and y:
                                    w, h = x >> 16, y >> 16
                if 0 < ms < 2**31 and w and h:
                    return dict(duration_ms=ms, width=w, height=h)
    except (EOFError, OSError, wave.Error, ZeroDivisionError, struct.error, ValueError):
        return None


def audio_files(rows, p):
    allowed = set(ids(p["audio_ids"])) if "audio_ids" in p else None
    result = []
    for r in rows:
        if allowed and int(r["id"]) not in allowed:
            continue
        tracks = r.get("audios") or []
        for t in tracks:
            if "media_id" in p and int(t["media_id"]) != p["media_id"]:
                continue
            result.append(dict(r, media_url=t.get("audio_url"), media_id=t["media_id"]))
        if not tracks:
            result.append(
                dict(id=r["id"], folder="audio", curtain_order=order(r), error="该组暂无可下载音轨")
            )
    for rid in (allowed or set()) - {int(r["id"]) for r in result}:
        result.append(dict(id=rid, folder="audio", error="指定音频或音轨不存在"))
    if not result:
        raise ValueError("没有匹配的音轨")
    return result


def export_files(rows, p):
    root = Path(p["output_dir"]).expanduser().resolve()
    items, paths, names = [], [], set()
    for row in rows:
        item = {
            k: row[k]
            for k in (
                "id",
                "version",
                "folder_name",
                "project_video_id",
                "folder",
                "language",
                "notes",
                "fallback",
                "error",
                "media_id",
            )
            if k in row
        }
        item["curtain_order"] = order(row)
        items.append(item)
        if "error" in item:
            continue
        if not ready(row):
            item["error"] = "素材不可用"
            continue
        folder = row["folder"]
        title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", row.get("storyboard_alias") or "素材")[:44]
        category = FOLDERS[folder]
        if row.get("version"):
            category = f"第{row['version']}版-{category}"
        if row.get("language"):
            category += "-" + re.sub("[^a-zA-Z0-9-]", "_", row["language"])
        ext = Path(urlsplit(row["media_url"]).path).suffix.lower()
        if ext not in (
            (".mp3", ".wav")
            if folder == "audio"
            else (
                ".mp4",
                ".mov",
                ".m4v",
                ".mkv",
                ".webm",
                ".avi",
                ".wmv",
                ".flv",
                ".mpg",
                ".mpeg",
                ".ts",
                ".3gp",
            )
        ):
            item["error"] = "不支持的下载格式"
            continue
        identity = str(row["id"])
        if folder == "source":
            identity = "原片" + str(row["project_video_id"]) + "-" + row["source_ref"][:12]
        if folder == "audio":
            identity += "-" + str(row["media_id"])
        name = f"{order(row):04d}-{title}-{identity}{ext}"
        path = root / category / name
        item["file"] = str(path)
        if path in names:
            item["error"] = "重复文件"
        names.add(path)
    if not p.get("preview"):
        for row, item in zip(rows, items):
            if item.get("error"):
                continue
            path = Path(item["file"])
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                if path.parent.is_symlink() or path.is_symlink():
                    raise ValueError("目标包含符号链接")
                if path.exists():
                    if not path.is_file() or not path.stat().st_size:
                        raise ValueError("目标文件无效")
                    item["skip"] = "已存在"
                else:
                    save_file(row["media_url"], path)
                paths.append(path)
            except (ValueError, OSError, HTTPException) as e:
                item["error"] = str(e)
    data = {"items": items, "metrics": {"计划文件": len(rows), "已核对": len(paths)}}
    for folder, field, attr in [
        ("source", "retry_source_ids", "project_video_id"),
        ("audio", "retry_audio_ids", "id"),
        ("video", "retry_ids", "id"),
    ]:
        data[field] = sorted(
            {
                i[attr]
                for i in items
                if i.get("error")
                and i.get(attr)
                and (
                    i.get("folder") not in ("audio", "source")
                    if folder == "video"
                    else i.get("folder") == folder
                )
            }
        )
    if p.get("zip") and paths:
        target = root / ("项目成片-" + secrets.token_hex(6) + ".zip")
        try:
            with ZipFile(target, "x") as archive:
                for path in paths:
                    archive.write(path, path.relative_to(root))
            with ZipFile(target) as archive:
                if archive.testzip() or archive.namelist() != [str(x.relative_to(root)) for x in paths]:
                    raise ValueError("ZIP 完整性校验失败")
            data["zip"] = str(target)
        except (OSError, ValueError, BadZipFile) as e:
            items.append({"error": "打包失败 " + str(e)})
    if any(i.get("error") for i in items):
        data["warning"] = "交付不完整，请核对失败项及缺失集数"
    return data
