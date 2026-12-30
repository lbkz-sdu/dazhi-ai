"""Build the in-chat asset review from every page of the three draft catalogs."""
import base64
import hashlib
import hmac
import json
import mimetypes
import subprocess
import tempfile
from html import escape
from pathlib import Path
from card_delivery import card_script, card_css, card_delivery, list_text, open_card
from string import Template
from image_preview import media_url, write_thumbnail
from media_results import media_view


CATEGORIES = ("角色", "场景", "道具")
HEADERS = (
    ("角色名", "年龄", "服装套数", "服装状态/伤妆", "服装风格", "服装描述（剧本描述）", "服装出现场景", "服装出现集数", "预览"),
    ("一级场景", "二级场景", "三级场景", "氛围", "特殊要求", "出场集数", "预览"),
    ("道具名称", "道具描述", "出现场景", "出场集数", "预览"),
)


class CatalogUnavailable(Exception):
    """An older Open service has no CLI route for getProjectAssetList."""


def catalog(fetch, project, batch, kind, legacy=False, filters=None):
    by_id = {}
    total = None
    page = 1
    while True:
        field = "library_type" if legacy else "asset_type"
        data = fetch("asset draft-list" if legacy else "script asset-list",
                     {field: kind, "project_id": project, "page": page, "page_size": 100, **(filters or {})})
        batch = batch or data.get("ai_auto_batch_key")
        if not batch or data.get("ai_auto_batch_key") != batch or data.get(field) != kind:
            raise ValueError("资产类别或批次已变化，请重新查看清单")
        if type(data.get("total")) is not int or data["total"] < 0 or (total is not None and total != data["total"]):
            raise ValueError("资产清单总数不一致，请重新查询")
        total = data["total"]
        rows = data["list"]
        if not isinstance(rows, list):
            raise ValueError("资产清单格式异常")
        if kind == 2:
            rows = [dict(leaf, location_l1=outer["location_l1"], location_l2=inner["location_l2"])
                    for outer in rows for inner in outer["children"] for leaf in inner["children"]]
        for row in rows:
            key = row["id"]
            if type(key) is not int or key <= 0 or key in by_id:
                raise ValueError("资产草稿编号无效或重复，请重新查询")
            if kind == 1 and (not isinstance(row["appearances"], list) or
                              len(row["appearances"]) != row.get("appearance_count", len(row["appearances"]))):
                raise ValueError("角色服装造型清单不完整")
            by_id[key] = row
        if len(by_id) == total:
            return batch, [by_id[k] for k in sorted(by_id)]
        if kind == 2 or not rows or len(by_id) > total:
            raise ValueError("未能读取全部资产，请重新查询")
        page += 1


def text(value):
    if isinstance(value, list):
        return "、".join(str(v) for v in value) or "—"
    return str(value) if value not in (None, "") else "—"


def tags(value):
    if isinstance(value, list):
        return value
    return [v.strip() for v in (value or "").split(",") if v.strip()]


def preview_value(entry, asset, legacy):
    if legacy and asset.get("asset_id") and entry:
        return "预览待核实"
    return entry.get("preview_url")


def table_rows(groups, legacy=False):
    characters, scenes, props = [], [], []
    for row in groups[0]:
        for idx, ap in enumerate(row["appearances"] or [{}], 1):
            number = ap.get("outfit_number") or idx
            characters.append([row.get("name") or row.get("alias"), row.get("age"),
                               f"第 {number} 套" if ap else "无造型", ap.get("label"),
                               ap.get("style_summary"), ap.get("script_description"),
                               tags(ap.get("scene_refs")), tags(ap.get("scene_numbers")), preview_value(ap, row, legacy)])
    for row in groups[1]:
        scenes.append([row["location_l1"], row["location_l2"], row["location_l3"], row.get("atmosphere"),
                       row.get("special_requirements"), tags(row.get("scene_numbers")), preview_value(row, row, legacy)])
    for row in groups[2]:
        props.append([row.get("name") or row.get("alias"), row.get("description"),
                      tags(row.get("scene_refs")), tags(row.get("scene_numbers")), preview_value(row, row, legacy)])
    return [characters, scenes, props]


def local_previews(images, files):
    paths = {item["image_number"]: Path(item["local_path"]) for item in files}
    previews = {}
    by_path = {}
    with tempfile.TemporaryDirectory() as work:
        thumb = Path(work) / "thumbnail.png"
        for image in images:
            path = paths.get(image["image_number"])
            if path is None:
                continue
            if path not in by_path:
                try:
                    write_thumbnail(path, thumb)
                    preview_file, mime = thumb, "image/png"
                except (ImportError, OSError, ValueError, subprocess.SubprocessError):
                    # Inline the downloaded original when a local resize codec is unavailable.
                    preview_file, mime = path, mimetypes.guess_type(path.name)[0] or "image/avif"
                try:
                    payload = base64.b64encode(preview_file.read_bytes()).decode("ascii")
                except OSError:
                    continue
                src = f"data:{mime};base64,{payload}"
                by_path[path] = (src, path.as_uri())
            previews[image["url"]] = by_path[path]
    return previews


def cell_html(cell, header, previews):
    if header == "预览":
        url = media_url(cell)
        if url in previews:
            src, original = previews[url]
            return (f'<a href="{escape(original, quote=True)}" target="_blank" rel="noopener noreferrer">'
                    f'<img src="{escape(src, quote=True)}" loading="lazy" alt="资产预览"></a>')
        status = "预览待核实" if cell == "预览待核实" else "暂无预览"
        if url:
            status = "图片下载失败"
        return f'<span class="no-preview">{status}</span>'
    if isinstance(cell, list):
        return " ".join(f'<span class="ref-number">{escape(str(v))}</span>' for v in cell) or "—"
    return list_text(text(cell))


def write_card(directory, review, files):
    images = review.get("media_view", {}).get("images", [])
    previews = local_previews(images, files)
    tabs, panels = [], []
    for index, (name, table) in enumerate(review["tables"].items()):
        headers, rows = table["columns"], table["rows"]
        tabs.append(f'<button type="button">{name} {review["counts"][name]}</button>')
        head = "".join(f'<th scope="col">{col}</th>' for col in headers)
        body = "".join("<tr>" + "".join(f"<td>{cell_html(cell, header, previews)}</td>" for cell, header in zip(row, headers)) + "</tr>" for row in rows)
        content = f'<div class="table-scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>' if rows else f"<p>本批没有{name}。</p>"
        footer = f'共 {review["counts"][name]} 个{name}'
        if name == '角色':
            outfits = [row for row in rows if row[2] != "无造型"]
            footer += f' · {len(outfits)} 套服装 · {sum(media_url(row[-1]) not in previews for row in outfits)} 套暂无预览'
        panels.append(f'<div class="asset-panel" data-summary="{escape(footer)}" aria-label="{name}"{"" if index == 0 else " hidden"}>{content}</div>')
    with open_card(directory, "asset-review") as output:
        template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
        output.write(Template(template).substitute(
            pager=Path(__file__).with_name("list_pager.js").read_text(encoding="utf-8"),
            root=Path(output.name).stem, tabs="".join(tabs), panels="".join(panels),
            css=card_css(), studio=card_script(),
            button=('<button type="button" class="btn primary btn-primary" disabled>确认生成资产</button>'
                    if review.get("review_id") else ""),
            project=escape(review.get("project_name") or "当前项目"), batch=escape(review["ai_auto_batch_key"], quote=True), review=review.get("review_id", "")))
    return card_delivery(output.name)


def review_assets(fetch, project, expected_batch, session, directory, confirmed_id, preview=None, *,
                  read_only=False, filters=None):
    filters = dict(filters or {})
    kind = filters.pop("asset_type", None)
    if filters and not kind:
        raise ValueError("点名查询请指定 --asset-type 1（角色）、2（场景）或 3（道具）")
    if kind and (not read_only or confirmed_id is not None):
        raise ValueError("筛选后的清单仅供查看，确认资产必须核对完整清单")
    if kind:
        # 单项只查指定分类。由该列表校验批次，不再额外拉取整个剧本预览。
        preview = {"project_id": project, "ai_auto_batch_key": expected_batch}
    elif preview is None:
        preview = fetch("script preview", {"project_id": project})
    batch = preview.get("ai_auto_batch_key")
    if (not kind and not batch) or preview.get("project_id") != project or (expected_batch and batch != expected_batch):
        raise ValueError("项目当前资产批次与待核对批次不符，请重新查看")
    if not read_only and (preview.get("stats"), preview.get("auto_stats")) != (2, 4):
        raise ValueError("当前批次不处于资产待确认状态，请查看剧本进度")
    for legacy in (False, True):
        groups = [[], [], []]
        try:
            for category in ([kind] if kind else [1, 2, 3]):
                batch, groups[category - 1] = catalog(fetch, project, batch, category, legacy, filters)
            source = "asset draft-list" if legacy else "getProjectAssetList"
            break
        except CatalogUnavailable:
            if legacy or filters:
                raise ValueError("当前服务不支持指定资产查询，请更新 Open")
    if filters:
        matches = groups[kind - 1]
        if not matches:
            raise ValueError("未找到指定的资产草稿")
        if len(matches) > 1:
            raise ValueError("匹配多条草稿，请指定 --draft-id：" + "、".join(str(row["id"]) for row in matches))

    result = dict(project_id=project, ai_auto_batch_key=batch, submitted=False, source=source,
                  stats=preview.get("stats"), auto_stats=preview.get("auto_stats"),
                  counts={name: len(group) for name, group in zip(CATEGORIES, groups)
                          if not kind or name == CATEGORIES[kind - 1]})
    if not read_only:
        payload = json.dumps([session["base_url"], project, batch, groups], ensure_ascii=False, sort_keys=True)
        review_id = hmac.new(session["open_token"].encode(), payload.encode(), hashlib.sha256).hexdigest()
        if confirmed_id is not None:
            if confirmed_id != review_id:
                raise ValueError("资产清单或会话已变化，请展示最新完整清单并重新确认")
            return batch
        result["review_id"] = review_id
    tables = table_rows(groups, legacy=source == "asset draft-list")
    images = []
    for category, rows in zip(CATEGORIES, tables):
        for row in rows:
            url = media_url(row[-1])
            if not url:
                continue
            if category == '角色':
                labels = [row[0], row[2], row[3]]
            elif category == '场景':
                labels = row[:3]
            else:
                labels = row[:1]
            name = ' · '.join(str(v) for v in [category, *labels] if v)
            images.append((name, '', '图片', url, '', '可查看'))
    if images:
        result['media_view'] = media_view(images, directory)
    result["tables"] = {name: {"columns": headers, "rows": rows}
                        for name, headers, rows in zip(CATEGORIES, HEADERS, tables) if name in result["counts"]}
    return result
