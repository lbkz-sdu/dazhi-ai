"""按镜头记录视频提交内容。参数选择、回执、进度和播放器共用同一只读详情。"""
import hashlib
import json
from html import escape
from urllib.parse import urlsplit

from card_delivery import publish
from image_preview import media_url, preview_urls
from shot_review import KINDS, image_label, ordered_video_assets


ASSET_TYPES = {str(key): name for key, name in {**KINDS, 4: "上传图"}.items()}


def public_url(url):
    """详情不保存签名链接、临时预览页或虚拟资产标识。"""
    url = media_url(url)
    parts = urlsplit(url)
    return '' if parts.query or parts.fragment else url


def selection(review, shot, original, params):
    """按 selected_video_inputs 的传图顺序取本镜资产。上传图已合并进 image_infos。"""
    refs = shot["assets"] if shot else params.get("asset_refs", [])
    library, uploads = ordered_video_assets(refs)
    assets = []
    for item in library + uploads:
        asset = {k: item[k] for k in ("library_type", "asset_id", "media_id", "name", "ai_media_second_type") if k in item}
        asset["image_url"] = public_url(item.get("image_url"))
        assets.append(asset)
    for item in params.get("image_infos", [])[len(uploads):]:
        assets.append({"library_type": 4, "image_url": public_url(item["ImageUrl"])})
    for key, name in (("image_url", "首帧"), ("last_image_url", "尾帧")):
        if params.get(key):
            assets.append({"name": name, "image_url": public_url(params[key])})
    return {"episode_number": review["episode_number"], "shot_name": shot["name"] if shot else "",
            "prompt": original, "submitted_prompt": params["prompt"],
            "negative_prompt": params.get("negative_prompt", ""), "assets": assets}


def batch_snapshot(directory, session, data, detail=None):
    """仅在提交成功或服务端已授权同一批次后使用。按环境和会话隔离，保留转换前的原文及别名。"""
    key = data.get("ai_batch_key")
    if not key or not all(session.get(k) for k in ("base_url", "open_token", "login_token")):
        return
    scope = [session["base_url"], session["open_token"], session["login_token"], key]
    path = directory / "video-details" / (hashlib.sha256(json.dumps(scope).encode()).hexdigest() + ".json")
    try:
        if detail is not None:
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            record = {"storyboard_id": data.get("storyboard_id"), "detail": detail}
            publish(path, json.dumps(record, ensure_ascii=False).encode())
        elif path.is_file() and not path.is_symlink():
            record = json.loads(path.read_bytes())
            if data.get("storyboard_id") and record.get("storyboard_id") != data["storyboard_id"]:
                return
            saved = record["detail"]
            if isinstance(saved, dict) and isinstance(saved.get("assets"), list):
                # 独立视频可只按资产 ID 提交，Open 回执中才有实际选中的图片版本。
                if not saved.get("shot_name") and isinstance(data.get("video_detail"), dict):
                    return
                data["video_detail"] = saved
    except (OSError, ValueError, TypeError, AttributeError, KeyError, RecursionError):
        # 文件问题不能吞掉已受理的批次，也不能导致二次提交。
        data["video_snapshot_unavailable"] = True


def text(value):
    return escape(str(value).strip()) if type(value) in (str, int) else ""


def asset_row(index, item):
    """图片编号与提交提示词一一对应。缺少预览时仍显示可核对的名称、分类和编号。"""
    category = text(item.get("library_type"))
    kind = ASSET_TYPES.get(category, "参考图")
    file_type = text(item.get("file_type")) or "image"
    kind = {"video": "视频", "audio": "音频"}.get(file_type, kind)
    label = image_label(index) if index <= 30 and file_type == "image" else f"素材 {index}"
    name, variant = text(item.get("name")), text(item.get("ai_media_second_type"))
    if variant and variant not in name:
        name = " · ".join(filter(None, (name, variant)))
    ids = " · ".join(title + " " + text(item[key]) for key, title in (("asset_id", "资产"), ("media_id", "素材"))
                     if item.get(key) and text(item[key]).isdigit())
    url = public_url(item.get("image_url")) if file_type == "image" else ""
    visual = f'<span class="vd-index">{index:02d}</span>'
    if url:
        src = preview_urls(url, "")["thumbnail_url"] or url
        visual = f'<img src="{escape(src)}" data-index="{index:02d}" loading="lazy" referrerpolicy="no-referrer" alt="{label}">'
    title = f"{label} · {kind}" if name else label
    return (f'<div class="vd-item">{visual}<div><small>{title}</small><strong>{name or kind}</strong>'
            + (f'<small>{ids}</small>' if ids else '') + '</div></div>')


def render_detail(detail, expanded=True, unavailable=False):
    """内容全部转义为文本，详情开合使用原生控件，不触发选片或生成。"""
    if unavailable:
        return '<p class="meta">分镜详情暂时无法读取，可稍后按原批次查询。</p>'
    detail = detail if isinstance(detail, dict) else {}
    shot = text(detail.get("shot_name"))
    episode = text(detail.get("episode_number"))
    subtitle = " · ".join(filter(None, (f"第 {episode} 集" if episode.isdigit() else "", shot)))
    prompt, submitted = text(detail.get("prompt")), text(detail.get("submitted_prompt"))
    negative = text(detail.get("negative_prompt"))
    assets = detail.get("assets")
    body = f'<h4>提示词</h4><p>{prompt or submitted or "该视频未保存提示词"}</p>'
    if submitted and prompt and submitted != prompt:
        body += f'<details class="vd-submitted"><summary>查看提交提示词</summary><p>{submitted}</p></details>'
    if negative:
        body += f'<h4>反向提示词</h4><p>{negative}</p>'
    if isinstance(assets, list) and assets:
        rows = "".join(asset_row(i, item) for i, item in enumerate(assets, 1) if isinstance(item, dict))
        body += f'<h4>参考资产 · {len(assets)}</h4><div class="vd-assets">{rows}</div>'
    else:
        body += '<h4>参考资产</h4><p>' + ('本镜未使用参考图' if assets == [] else '该视频未保存参考资产信息') + '</p>'
    return (f'<details class="video-detail"{" open" if expanded else ""}><summary>分镜详情'
            f'<span>{subtitle}</span></summary><div class="vd-body">{body}</div></details>')
