"""Resolve the reference images belonging to each shot, and render an inline inventory."""
import hashlib
import json
from html import escape
from pathlib import Path
from card_delivery import open_card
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


def selected_refs(review, review_id):
    shot = next((s for s in review["shots"] if s["review_id"] == review_id), None)
    if shot is None:
        raise ValueError("所选镜头或素材已变化，请重新展示本集参考图")
    if shot["note"] or shot["missing"]:
        raise ValueError("镜头 " + shot["name"] + " 待补充：" + "、".join(filter(None, [shot["note"], *shot["missing"]])))
    return [{k: a[k] for k in ("library_type", "asset_id", "media_id")} for a in shot["assets"]]


def write_card(directory, review):
    parts = [f'<section class="shot-review"><h3>第 {review["episode_number"]} 集 · 分镜参考图</h3>']
    for kind, label in KINDS.items():
        names = dict.fromkeys(a["name"] for shot in review["shots"] for a in shot["assets"] if a["library_type"] == kind)
        parts.append(f'<p><b>{label}</b>　{escape("、".join(names)) or "无引用"}</p>')
    if not review["shots"]:
        parts.append("<p>本集尚无分镜，请先核对分镜构建进度。</p>")
    for shot in review["shots"]:
        parts.append(f'<article><h4>{escape(shot["name"])}</h4>')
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
                if asset["missing"]:
                    visual = f'<span class="gap">{escape(asset["missing"])}</span>'
                else:
                    visual = "有图"
                parts.append(f'<figure>{visual}<figcaption>{name}</figcaption></figure>')
            parts.append('</div></div>')
        parts.append('</article>')
    parts.append('</section>')
    with open_card(directory, "shot-assets") as out:
        out.write("<style>" + Path(__file__).with_suffix(".css").read_text(encoding="utf-8") + "</style>")
        out.write("".join(parts))
        return out.name
