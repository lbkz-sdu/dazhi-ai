"""网页 STS 入口的插件客户端。只在当前进程复用同一服务、会话、项目及用途的临时密钥。"""
import datetime
import hashlib
import hmac
import re
import secrets
import time

PATH = "/v1/getTempKeys"
IMAGES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/gif": "gif"}
_cache = {}


def expiration(value):
    """兼容 STS 的带时区时间和秒、毫秒时间戳。"""
    if str(value).isdigit():
        stamp = int(value)
        return stamp / 1000 if stamp > 10**12 else stamp
    moment = datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return moment.timestamp() if moment.tzinfo else 0


def prepare(meta, base, session, fetch):
    """只将项目和用途传给 Open。临时密钥不进入返回值、异常文本或凭证文件。"""
    project = meta["project_id"]
    purpose = meta.get("purpose", "image")
    digest = meta["sha256"]
    mime = meta.get("mime")
    if purpose == "image":
        ext = IMAGES.get(mime)
    elif purpose in ("prompt-1", "prompt-2"):
        ext, mime = "zip", "application/zip"
    elif purpose in ("script", "smartclip", "reset"):
        ext, mime = "txt", "text/plain; charset=utf-8"
    else:
        ext = None
    if not ext or not re.fullmatch("[0-9a-f]{64}", digest):
        return {"code": 400, "message": "上传用途、文件类型或摘要无效"}
    identity = hashlib.sha256(session["open_token"].encode()).hexdigest()[:32]
    prefix = f"cli/{project}/{purpose}/{identity}/"
    key = (base, prefix)
    expires, data = _cache.get(key, (0, None))
    if expires <= time.time() + 60:
        reply = fetch({"project_id": project, "purpose": purpose})
        if reply["code"] != 200:
            return {"code": reply["code"], "message": "未能获取 TOS 临时凭证，请检查 Open 版本、项目权限和 STS 配置"}
        data = reply.get("data")
        try:
            expires = expiration(data["expiredTime"])
            valid = (expires > time.time() + 60 and data["prefix"] == prefix
                     and re.fullmatch("[a-z0-9-]+", data["bucket"])
                     and re.fullmatch("[a-z0-9-]+", data["region"])
                     and all(re.fullmatch(r"[!-~]+", data[k]) for k in ("accessKeyId", "accessKeySecret", "stsToken")))
        except (KeyError, ValueError, TypeError, OverflowError):
            valid = False
        if not valid:
            return {"code": 502, "message": "TOS 临时凭证无效、已过期或目录不匹配"}
        _cache[key] = expires, data
    identifier = secrets.token_hex(16)
    obj = f"{prefix}{digest}/{identifier}.{ext}"
    host = f"{data['bucket']}.tos-{data['region']}.volces.com"
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    headers = {"Host": host, "Content-Type": mime, "x-tos-date": stamp, "x-tos-content-sha256": digest,
               "x-tos-security-token": data["stsToken"], "x-tos-forbid-overwrite": "true"}
    if "size" in meta:
        headers["Content-Length"] = str(meta["size"])
    headers["Authorization"] = authorization(data, obj, headers)
    return {"code": 200, "data": {"method": "PUT", "url": f"https://{host}/{obj}",
                                  "object_key": obj, "headers": headers, "upload_id": identifier}}


def authorization(data, obj, headers):
    """沿用 Open 的 TOS4 单对象签名格式，绑定内容摘要、会话令牌及禁止覆盖请求头。"""
    stamp = headers["x-tos-date"]
    names = sorted(headers, key=str.lower)
    canonical = "".join(f"{name.lower()}:{headers[name]}\n" for name in names)
    signed = ";".join(name.lower() for name in names)
    request = f"PUT\n/{obj}\n\n{canonical}\n{signed}\n{headers['x-tos-content-sha256']}"
    parts = [stamp[:8], data["region"], "tos", "request"]
    scope = "/".join(parts)
    message = f"TOS4-HMAC-SHA256\n{stamp}\n{scope}\n{hashlib.sha256(request.encode()).hexdigest()}"
    key = data["accessKeySecret"].encode()
    for part in parts:
        key = hmac.digest(key, part.encode(), "sha256")
    signature = hmac.digest(key, message.encode(), "sha256").hex()
    return (f"TOS4-HMAC-SHA256 Credential={data['accessKeyId']}/{scope}, "
            f"SignedHeaders={signed}, Signature={signature}")
