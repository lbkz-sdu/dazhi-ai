"""Resolve the reference images belonging to each shot, and render an inline inventory."""
import hashlib
import json
import re
import sqlite3
from html import escape
from pathlib import Path
from urllib.parse import urlsplit
from asset_review import local_previews
from card_delivery import card_script, card_css, card_delivery, open_card
from image_download import download_images
from image_preview import media_url, preview_urls


KINDS = {1: "角色", 2: "场景", 3: "道具"}


def read_review(fetch, query, base):
    data = fetch(query)
    if data.get("project_id") != query["project_id"] or not data.get("ai_auto_batch_key"):
        raise ValueError("分镜清单与当前项目不匹配")
    if "episode_number" in query and data["episode_number"] != query["episode_number"]:
        raise ValueError("分镜清单与指定集数不匹配")
    if not isinstance(data["shots"], list) or type(data["episode_number"]) is not int:
        raise ValueError("分镜列表不完整")
    if "shot_name" in query:
        matches = [row for row in data["shots"] if row["name"].strip() == query["shot_name"]]
        if len(matches) != 1:
            raise ValueError("未找到指定镜号" if not matches else "镜号重复，请核对分集及镜号")
        data["shots"] = matches
    seen = set()
    for shot in data["shots"]:
        if type(shot["id"]) is not int or shot["id"] <= 0 or shot["id"] in seen or not isinstance(shot["assets"], list):
            raise ValueError("分镜编号或素材列表异常")
        seen.add(shot["id"])
        missing = []
        for asset in shot["assets"]:
            kind = "上传" if asset["library_type"] == 4 else KINDS[asset["library_type"]]
            asset["image_url"] = media_url(asset["image_url"])
            asset.update(preview_urls(asset["image_url"], base, thumbnail=asset.get("thumbnail_url")))
            if not asset["missing"] and not (asset["image_url"] and (asset["library_type"] == 4 or (asset["asset_id"] and asset["media_id"]))):
                asset["missing"] = "缺少可用的图片"
            if asset["missing"]:
                missing.append(f'{kind} · {asset["name"]}（{asset["missing"]}）')
        shot["missing"] = missing
        # Signed image URLs may expire while the same media remains selected.
        refs = [[a[k] for k in ("library_type", "asset_id", "media_id", "name", "missing")] for a in shot["assets"]]
        for identity_fields, asset in zip(refs, shot["assets"]):
            if asset["library_type"] == 4 and not asset["media_id"]:
                identity_fields.extend([asset.get("file_key"), urlsplit(asset["image_url"]).path])
        identity = [data["project_id"], data["ai_auto_batch_key"], data["episode_number"], shot["id"],
                    shot["name"], shot["prompt"], refs, shot["note"], shot["has_uploads"]]
        shot["review_id"] = hashlib.sha256(json.dumps(identity, ensure_ascii=False).encode()).hexdigest()
    return data


def named_mentions(prompt, names):
    """Keep explicit tokens and email addresses intact. Prefer the longest known @name."""
    if "@" not in prompt:
        return prompt
    choices = sorted((re.escape(n) for n in names if n), key=len, reverse=True)
    pattern = r"\{\{[^{}]+\}\}|@\{([^{}\n]+)\}"
    if choices:
        pattern += r"|(?<![a-zA-Z0-9_.+-])@(" + "|".join(choices) + r")"

    def mark(match):
        return "{{" + match[match.lastindex] + "}}" if match.lastindex else match[0]

    result = re.sub(pattern, mark, prompt)
    outside = re.sub(r"\{\{[^{}]+\}\}", "", result)
    if re.search(r"(?<![a-zA-Z0-9_.+-])@", outside):
        raise ValueError("无法匹配 @ 引用，请从分镜卡选择图片或使用 {{素材名}}")
    return result


def image_label(number):
    if not 1 <= number <= 30:
        raise ValueError("参考图编号超出范围")
    digits = "零一二三四五六七八九"
    tens, ones = divmod(number, 10)
    prefix = (digits[tens] if tens > 1 else "") + ("十" if tens else "")
    return "图片" + prefix + (digits[ones] if ones else "")


def video_prompt(prompt, positions, count):
    prompt = named_mentions(prompt, positions)

    # Legacy shot-assets responses already numbered HTML mentions using Arabic numerals.
    def replace(match):
        if match[1] is not None:
            name = match[1].strip()
            numbers = positions.get(name, [])
            if len(numbers) != 1:
                problem = "找不到对应图片" if not numbers else "对应多张图片"
                raise ValueError(f"参考标记 {match[0]} {problem}")
            number = numbers[0]
        else:
            number = int(match[2])
            if not 1 <= number <= count:
                raise ValueError(f"参考图编号超出范围：{match[0]}")
        left = prompt[match.start()-1:match.start()]
        right = prompt[match.end():match.end()+1]
        return (" " if left.isalnum() or left == "}" else "") + image_label(number) + (" " if right.isalnum() else "")

    result = re.sub(r"\{\{([^{}]*)\}\}|图片[ \t]*([0-9]+)", replace, prompt)
    if any(marker in result for marker in ("{{", "}}", "@{")):
        raise ValueError("参考图标记不完整，请重新选择图片")
    return result


def ordered_video_assets(assets):
    """提交参数、提示词编号和详情卡统一使用先库图、后上传图的顺序。"""
    return [a for a in assets if a["library_type"] != 4], [a for a in assets if a["library_type"] == 4]


def selected_video_inputs(review, review_id, prompt, image_infos=None):
    shot = next((s for s in review["shots"] if s["review_id"] == review_id), None)
    if shot is None:
        raise ValueError("所选镜头或素材已变化，请重新展示本集参考图")
    if shot["note"] or shot["missing"]:
        raise ValueError("镜头 " + shot["name"] + " 待补充：" + "、".join(filter(None, [shot["note"], *shot["missing"]])))
    # prepareVideoReferences writes these references first, in this exact order.
    references = []
    positions = {}
    library, uploads = ordered_video_assets(shot["assets"])
    for asset in library:
        references.append({key: asset[key] for key in ("library_type", "asset_id", "media_id")})
    for number, asset in enumerate(library + uploads, start=1):
        positions.setdefault(asset["name"], []).append(number)
    if uploads and image_infos is None:
        raise ValueError("请一并提交分镜引用的上传图片")
    if "{{" in prompt and prompt == shot["prompt"]:
        # The web editor renders draft line breaks as <br>, omitted by its text serializer.
        prompt = prompt.replace("\r", "").replace("\n", "")
    text = video_prompt(prompt, positions, len(library) + len(uploads) + len(image_infos or []))
    if uploads:
        image_infos[:0] = [{"ImageUrl": a["image_url"]} for a in uploads]
    return references, text


def download_review(review):
    images = []
    numbers = {}
    for shot in review["shots"]:
        for asset in shot["assets"]:
            url = asset["image_url"] or asset["thumbnail_url"]
            if not url:
                continue
            if url not in numbers:
                numbers[url] = len(images) + 1
                images.append({"url": url, "image_number": numbers[url], "media_id": asset["media_id"],
                               "name": asset["name"]})
            asset["image_number"] = numbers[url]

    # Existing references already have originals. Only fetch previews for other project choices.
    for asset in review.get("library", []):
        url = asset["image_url"]
        if url not in numbers:
            url = asset["thumbnail_url"] or url
        if url not in numbers:
            numbers[url] = len(images) + 1
            images.append({"url": url, "image_number": numbers[url], "media_id": asset["media_id"],
                           "name": asset["name"]})
        asset["image_number"] = numbers[url]

    result = {"code": 200, "message": "分镜参考图清单", "data": review, "media_view": {"images": images}}
    try:
        download = download_images(result)["data"]
    except (OSError, ValueError, sqlite3.Error) as error:
        download = {"files": [], "errors": [{"message": str(error)}]}
    result["image_download"] = download
    paths = {item["image_number"]: item["local_path"] for item in download["files"]}
    for shot in review["shots"]:
        for asset in shot["assets"]:
            asset["local_path"] = paths.get(asset.get("image_number"), "")
    for asset in review.get("library", []):
        asset["local_path"] = paths.get(asset["image_number"], "")
    return result, numbers


def present_review(review, directory):
    result, numbers = download_review(review)
    images = result["media_view"]["images"]
    download = result["image_download"]
    directory = directory or Path.home() / ".local/share/lbkz-ai/image-previews"
    try:
        previews = local_previews(images, download["files"])
        delivery = card_delivery(write_card(directory, review, previews, numbers))
        review.update(delivery)
        result["media_view"].update(path=delivery["browser_path"], markdown=delivery["card_markdown"],
                                    card_markdown=delivery["card_markdown"], browser_path=delivery["browser_path"])
    except OSError as error:
        result["preview_error"] = f"未能写入分镜参考图卡片：{error}"
    return result


def write_card(directory, review, previews, numbers):
    parts = [f'<div class="shell"><header class="topbar"><h3>分镜参考图</h3><span class="context">{escape(review.get("project_name") or "当前项目")} · 第 {review["episode_number"]} 集 · 共 {len(review["shots"])} 镜</span></header><div class="panel">']
    for url, (src, original) in previews.items():
        parts.append(f'<template data-image="{numbers[url]}"><a href="{escape(original, quote=True)}" '
                     f'target="_blank" rel="noopener noreferrer"><img src="{src}" loading="lazy" '
                     'alt="查看本地参考图"></a></template>')
    if review["shots"]:
        parts.append('<form class="shot-navigation" data-shot-jump><label>选择分镜 <select data-shot-select></select></label>'
                     '<span class="shot-jump-fields"><label>输入镜号 <input name="shot" placeholder="例如 1-1-1" '
                     'autocomplete="off" required></label><button class="btn primary" type="submit">跳转</button></span></form>'
                     '<p role="status" data-feedback></p>')
    parts.append('<div class="shots xz-scroll">')
    if not review["shots"]:
        parts.append("<p>本集尚无分镜，请先核对分镜构建进度。</p>")
    for index, shot in enumerate(review["shots"]):
        hidden = " hidden" if index else ""
        parts.append(f'<article{hidden}><h4>{escape(shot["name"])}</h4>')
        if shot["prompt"]:
            parts.append(f'<details open><summary>分镜提示词</summary><p>{escape(shot["prompt"])}</p></details>')
        if shot["note"]:
            parts.append(f'<p class="pill draft">{escape(shot["note"])}</p>')
        if shot["has_uploads"]:
            parts.append('<p>本镜另含本地上传素材，提交前请核对。</p>')
        if shot["missing"]:
            parts.append(f'<p class="pill draft">待补充 {len(shot["missing"])} 项：{escape("、".join(shot["missing"]))}</p>')
        for kind, label in {**KINDS, 4: "上传"}.items():
            if kind == 4 and not any(a["library_type"] == kind for a in shot["assets"]):
                continue
            assets = [a for a in shot["assets"] if a["library_type"] == kind]
            parts.append(f'<div class="asset-row"><b class="list-heading">{label}</b><div class="tiles">')
            if not assets:
                parts.append('<span class="list-row">本镜未引用</span>')
            for asset in assets:
                name = escape(asset["name"])
                url = asset["image_url"] or asset["thumbnail_url"]
                visual = f'<span data-preview="{numbers[url]}"></span>' if url in previews else ""
                if asset["missing"]:
                    visual += f'<span class="pill draft">{escape(asset["missing"])}</span>'
                elif not visual:
                    visual = '<span class="pill draft">本机图片预览不可用</span>'
                parts.append(f'<figure class="list-row">{visual}<figcaption>{name}</figcaption></figure>')
            parts.append('</div></div>')
        parts.append('</article>')
    parts.append('</div>')
    with open_card(directory, "shot-assets") as out:
        out.write("<style>" + card_css() + Path(__file__).with_suffix(".css").read_text(encoding="utf-8") + "</style>")
        root = Path(out.name).stem
        out.write(f'<section class="shot-review xz-card" lang="zh-CN" id="{root}">' + "".join(parts) + "</div></div></section>")
        pager = Path(__file__).with_name("list_pager.js").read_text(encoding="utf-8")
        script = Path(__file__).with_name("storyboard_mentions.js").read_text(encoding="utf-8")
        script += Path(__file__).with_suffix(".js").read_text(encoding="utf-8")
        out.write("<script>" + card_script() + "(() => {" + pager + f"const root = document.getElementById('{root}');" + script
                  + "})();</script>")
        return out.name
