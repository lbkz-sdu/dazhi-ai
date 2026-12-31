"""剧本和提示词样本直传 TOS。登录头只用于 Open，存储签名只用于本次 PUT。"""
import hashlib
import io
import re
import urllib.parse
import urllib.request
import zipfile
from http.client import HTTPException

URL_FIELDS = {"script": "base_text_url", "reset": "base_text_url", "smartclip": "script_url", "prompt": "skill_url"}
TEXT_FIELDS = {"script": "base_text", "reset": "base_text", "smartclip": "script_content"}
TEXT_LIMIT = 512000
ZIP_LIMIT = 20 * 1024 * 1024


def register(commands):
    """上传地址仅由直传结果提供。对话命令保持原文件、文本参数，不开放任意对象 URL。"""
    for name, spec in commands.items():
        purpose = spec.get("document")
        if not purpose:
            continue
        spec["sources"] = [name, "upload sign"]
        spec["required"] = [key for key in spec["required"] if key not in (URL_FIELDS[purpose], "filename")]
        spec["args"].pop(URL_FIELDS[purpose])
        spec["args"].pop("filename", None)
        if purpose == "reset":
            # 参数由只读预览补全。上传地址和确认标记只允许在消费本机确认卡后生成。
            spec["sources"].extend(["script preview", "script skills"])
            spec["required"] = ["project_id"]
            del spec["args"]["confirm"]
            spec["card_actions"] = ["--chat-picker DIR", "--text-file TXT", "--confirm-card ID", "--cancel-card ID"]
            spec["summary"] += " 默认沿用原文和模板，可用 --text-file 更换 TXT。先预览，再用 --confirm-card 或 --cancel-card 回传。"
            continue
        if purpose == "prompt":
            spec["file_field"] = "file"
        else:
            field = TEXT_FIELDS[purpose]
            spec["args"][field] = "string"
            spec["required"].append(field)


def public_features(features, commands):
    """缺少直传权限时隐藏提交操作，仍可查询原项目、模板和批次。"""
    if not all(isinstance(f, dict) and isinstance(f.get("commands"), list) for f in features):
        return
    allowed = {name for f in features for name in f["commands"]}
    for feature in features:
        feature["commands"] = [
            name for name in feature["commands"]
            if not commands.get(name, {}).get("document") or set(commands[name]["sources"]) <= allowed
        ]
        if feature.get("key") == "script" and "script reset" in allowed and "script reset" not in feature["commands"]:
            feature["description"] = "按批次查询进度，按集预览剧本、资产和分镜。"
    features[:] = [feature for feature in features if feature["commands"]]


def read_text(path):
    """文件输入有界读取，保留原换行。兼容带 BOM 的 UTF-8 文本。"""
    with path.expanduser().open("rb") as stream:
        data = stream.read(TEXT_LIMIT * 4 + 4)
    if len(data) > TEXT_LIMIT * 4 + 3:
        raise ValueError("剧本超过 512000 字符")
    return data.decode("utf-8-sig")


def prompt_zip(path):
    """上传前检查文件类型、大小、目录和 SKILL.md，服务端还会按对象内容复核。"""
    if (not re.fullmatch(r"[ -~]+\.zip", path.name, re.I | re.ASCII)
            or len(path.name) > 255 or "\\" in path.name):
        raise ValueError("请选择文件名为 ASCII 字符的 ZIP 文件")
    with path.expanduser().open("rb") as stream:
        data = stream.read(ZIP_LIMIT + 1)
    if not 0 < len(data) <= ZIP_LIMIT:
        raise ValueError("ZIP 文件为空或超过 20 MiB")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for item in z.infolist():
                name = item.filename.replace("\\", "/")
                if name.startswith("__MACOSX/") or not re.fullmatch(r"(?:[^/]+/)?SKILL\.md", name):
                    continue
                if item.flag_bits & 1 or item.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                    raise ValueError("SKILL.md 请使用普通 ZIP 压缩且不加密")
                if not 0 < item.file_size <= ZIP_LIMIT:
                    raise ValueError("SKILL.md 为空或过大")
                return data
    except zipfile.BadZipFile as error:
        raise ValueError("无法打开模板 ZIP") from error
    raise ValueError("模板 ZIP 根目录或一级子目录中缺少 SKILL.md")


def put_document(spec, params, path, sign, opener):
    """取得签名后直接 PUT。只有成功时才返回可提交给 Open 的业务字段。"""
    purpose = spec["document"]
    fields = params.copy()
    meta = {"project_id": fields["project_id"]}
    if purpose == "prompt":
        data = prompt_zip(path)
        meta["filename"] = path.name
        purpose = "prompt-" + str(fields["type"])
    else:
        text = fields.pop(TEXT_FIELDS[purpose])
        if not text.strip() or len(text) > TEXT_LIMIT:
            raise ValueError("剧本不能为空或超过 512000 字符")
        data = text.encode("utf-8")
    digest = hashlib.sha256(data).hexdigest()
    reply = sign(dict(meta, purpose=purpose, size=len(data), sha256=digest))
    if reply.get("code") != 200:
        return {"code": reply.get("code", 502), "message": reply.get("message") or "申请 TOS 凭证失败", "data": None}
    ticket = reply.get("data") or {}
    headers = ticket.get("headers") or {}
    url = urllib.parse.urlsplit(ticket.get("url", ""))
    # 签名仅用于本次 PUT 的指定桶内对象，不能把业务令牌或文件转交给重定向地址。
    if (ticket.get("method") != "PUT" or url.scheme != "https" or url.query or url.fragment
            or not re.fullmatch(r"[a-z0-9-]+\.tos-[a-z0-9-]+\.volces\.com", url.netloc)
            or url.netloc != headers.get("Host") or url.path != "/" + ticket.get("object_key", "")
            or not re.fullmatch(r"[0-9a-f]{32}", ticket.get("upload_id", ""))
            or str(headers.get("Content-Length")) != str(len(data))
            or headers.get("x-tos-content-sha256") != digest
            or not headers.get("Authorization", "").startswith("TOS4-HMAC-SHA256 ")):
        raise ValueError("TOS 上传凭证与当前文件不匹配")
    signed = {k: headers[k] for k in ("Host", "Content-Type", "Content-Length", "x-tos-date",
                                      "x-tos-content-sha256", "Authorization")}
    for name in ("x-tos-security-token", "x-tos-forbid-overwrite"):
        signed[name] = headers[name]
    req = urllib.request.Request(ticket["url"], data=data, headers=signed, method="PUT")
    try:
        with opener.open(req, timeout=120) as response:
            if not 200 <= response.getcode() < 300:
                raise ValueError("TOS 上传未成功，未提交业务请求")
    except (OSError, HTTPException) as error:
        return {"code": 502, "message": "TOS 未确认上传成功，未提交业务请求",
                "data": {"http_status": getattr(error, "code", None)}}
    fields[URL_FIELDS[spec["document"]]] = ticket["url"]
    if spec["document"] == "prompt":
        fields["filename"] = meta["filename"]
    return {"code": 200, "data": fields}
