"""Resolve the reference images belonging to each shot, and render an inline inventory."""
import hashlib
import json
import re
import sqlite3
from html import escape
from pathlib import Path
from asset_review import local_previews
from card_delivery import card_delivery, open_card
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
    seen = set()
    for shot in data["shots"]:
        if type(shot["id"]) is not int or shot["id"] <= 0 or shot["id"] in seen or not isinstance(shot["assets"], list):
            raise ValueError("分镜编号或素材列表异常")
        seen.add(shot["id"])
        missing = []
        for asset in shot["assets"]:
            kind = KINDS[asset["library_type"]]
            asset["image_url"] = media_url(asset["image_url"])
            asset.update(preview_urls(asset["image_url"], base, thumbnail=asset.get("thumbnail_url")))
            if not asset["missing"] and not (asset["asset_id"] and asset["media_id"] and asset["image_url"]):
                asset["missing"] = "缺少可用的图片"
            if asset["missing"]:
                missing.append(f'{kind} · {asset["name"]}（{asset["missing"]}）')
        shot["missing"] = missing
        # Signed image URLs may expire while the same media remains selected.
        refs = [[a[k] for k in ("library_type", "asset_id", "media_id", "name", "missing")] for a in shot["assets"]]
        identity = [data["project_id"], data["ai_auto_batch_key"], data["episode_number"], shot["id"],
                    shot["name"], shot["prompt"], refs, shot["note"], shot["has_uploads"]]
        shot["review_id"] = hashlib.sha256(json.dumps(identity, ensure_ascii=False).encode()).hexdigest()
    return data


def selected_video_inputs(review, review_id, prompt):
    shot = next((s for s in review["shots"] if s["review_id"] == review_id), None)
    if shot is None:
        raise ValueError("所选镜头或素材已变化，请重新展示本集参考图")
    if shot["note"] or shot["missing"]:
        raise ValueError("镜头 " + shot["name"] + " 待补充：" + "、".join(filter(None, [shot["note"], *shot["missing"]])))
    # prepareVideoReferences writes these references first, in this exact order.
    references = []
    positions = {}
    for number, asset in enumerate(shot["assets"], start=1):
        references.append({key: asset[key] for key in ("library_type", "asset_id", "media_id")})
        positions.setdefault(asset["name"], []).append(number)

    def image_mention(match):
        alias = match.group(1).strip()
        numbers = positions.get(alias, [])
        if len(numbers) != 1:
            problem = "找不到对应图片" if not numbers else "对应多张图片"
            raise ValueError(f"镜头 {shot['name']} 的参考标记 {{{{{alias}}}}} {problem}")
        return f" 图片{numbers[0]}\u00a0"

    if "{{" in prompt:
        # The web editor renders draft line breaks as <br>, omitted by its text serializer.
        if prompt == shot["prompt"]:
            prompt = prompt.replace("\r", "").replace("\n", "")
        prompt = re.sub(r"\{\{([^{}]*)\}\}", image_mention, prompt)
    return references, prompt


def present_review(review, directory):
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
    parts = [f'<h3>第 {review["episode_number"]} 集 · 分镜参考图 · 共 {len(review["shots"])} 镜</h3>']
    for url, (src, original) in previews.items():
        parts.append(f'<template data-image="{numbers[url]}"><a href="{escape(original, quote=True)}" '
                     f'target="_blank" rel="noopener noreferrer"><img src="{src}" loading="lazy" '
                     'alt="查看本地参考图"></a></template>')
    if review["shots"]:
        parts.append('<form class="shot-navigation" data-shot-jump><label>选择分镜 <select data-shot-select></select></label>'
                     '<span class="shot-jump-fields"><label>输入镜号 <input name="shot" placeholder="例如 1-1-1" '
                     'autocomplete="off" required></label><button type="submit">跳转</button></span></form>'
                     '<p role="status" data-feedback></p>')
    parts.append('<div class="shots">')
    if not review["shots"]:
        parts.append("<p>本集尚无分镜，请先核对分镜构建进度。</p>")
    for index, shot in enumerate(review["shots"]):
        hidden = " hidden" if index else ""
        parts.append(f'<article{hidden}><h4>{escape(shot["name"])}</h4>')
        if shot["prompt"]:
            parts.append(f'<details><summary>情节内容</summary><p>{escape(shot["prompt"])}</p></details>')
        if shot["note"]:
            parts.append(f'<p class="gap">{escape(shot["note"])}</p>')
        if shot["has_uploads"]:
            parts.append('<p>本镜另含本地上传素材，提交前请核对。</p>')
        if shot["missing"]:
            parts.append(f'<p class="gap">待补充 {len(shot["missing"])} 项：{escape("、".join(shot["missing"]))}</p>')
        for kind, label in KINDS.items():
            assets = [a for a in shot["assets"] if a["library_type"] == kind]
            parts.append(f'<div class="asset-row"><b>{label}</b><div class="tiles">')
            if not assets:
                parts.append('<span>本镜未引用</span>')
            for asset in assets:
                name = escape(asset["name"])
                url = asset["image_url"] or asset["thumbnail_url"]
                visual = f'<span data-preview="{numbers[url]}"></span>' if url in previews else ""
                if asset["missing"]:
                    visual += f'<span class="gap">{escape(asset["missing"])}</span>'
                elif not visual:
                    visual = '<span class="gap">本机图片预览不可用</span>'
                parts.append(f'<figure>{visual}<figcaption>{name}</figcaption></figure>')
            parts.append('</div></div>')
        parts.append('</article>')
    parts.append('</div>')
    with open_card(directory, "shot-assets") as out:
        out.write("<style>" + Path(__file__).with_suffix(".css").read_text(encoding="utf-8") + "</style>")
        root = Path(out.name).stem
        out.write(f'<section class="shot-review" id="{root}">' + "".join(parts) + "</section>")
        pager = Path(__file__).with_name("list_pager.js").read_text(encoding="utf-8")
        script = Path(__file__).with_suffix(".js").read_text(encoding="utf-8")
        out.write("<script>(() => {" + pager + f"const root = document.getElementById('{root}');" + script
                  + "})();</script>")
        return out.name
