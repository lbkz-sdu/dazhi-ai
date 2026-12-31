"""生成成功、单镜查询和整集查询共用分镜视频卡，只有整集查询才跨页取数。"""
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import quote

from card_delivery import LIST_PAGE_SIZE, card_css, card_delivery, card_script, open_card
from image_preview import cell, media_url
from media_results import video_player
from video_detail import public_url, render_detail, text


# Open 每条记录另查素材和批次，沿用接口原有的单次查询量。
REQUEST_SIZE = 20
VIDEO_IDS = {"storyboard_id": "id", "media_id": "media_id", "storyboard_order": "storyboard_order"}


def targeted(params):
    """单镜查询不得走整集拉取，即便同时指定了分集。"""
    return "storyboard_name" in params or any(key in params for key in VIDEO_IDS)


def matches_video(item, params):
    """核对服务端结果，只按记录本身的编号、镜序及完整名称匹配。"""
    if not belongs_to_query(item, params):
        return False
    if any(number(item.get(field)) != params[key] for key, field in VIDEO_IDS.items() if key in params):
        return False
    name = item.get("storyboard_alias") or item.get("storyboard_name") or ""
    return "storyboard_name" not in params or str(name).strip() == params["storyboard_name"]


def number(value):
    """兼容旧服务返回的十进制字符串，区分零条记录与未知总数。"""
    raw = str(value)
    if raw.isascii() and raw.isdigit() and len(raw) <= 20:
        return int(raw)
    return None


def belongs_to_query(item, params):
    """按查询范围核对返回记录，兼容旧列表未返回项目或分集字段的情况。"""
    return all(number(item[key]) == params[key] for key in ("project_id", "curtain_id")
               if key in params and key in item)


def episode_sources(params, fetch):
    """按服务端顺序合并原分集，拒绝越界、重复或分页中途变动的清单。"""
    rows, seen = [], set()
    page, expected = 1, None
    changed = {"code": 409, "message": "分镜清单有变化或未取全，请重新查询该集。", "data": None}
    while True:
        reply = fetch(dict(params, page=page, page_size=REQUEST_SIZE))
        if reply.get("code") != 200:
            return reply
        items = reply.get("data")
        total = number(reply.get("total"))
        if (not isinstance(items, list) or len(items) > REQUEST_SIZE
                or (reply.get("total") is not None and total is None)
                or (page > 1 and total != expected)):
            return changed
        expected = total
        for item in items:
            if not isinstance(item, dict):
                return changed
            key = number(item.get("id"))
            if not key or key in seen or not belongs_to_query(item, params):
                return changed
            seen.add(key)
            rows.append(item)
        # 旧服务可能没有 total。仅满页时再读一页，避免重复页导致循环。
        if (total is None and len(items) < REQUEST_SIZE) or len(rows) == total:
            return dict(reply, data=rows, total=len(rows))
        if len(items) < REQUEST_SIZE or (total is not None and len(rows) > total):
            return changed
        page += 1


def playback(item, domain):
    """与工作室一致，正式视频优先，再尝试当前记录的临时结果。"""
    state = str(item.get("video_state", ""))
    if state in ("1", "", "None"):
        url = media_url(item.get("media_url"), domain) or media_url(item.get("video_url"), domain)
        if url:
            return url, "可播放", "ready"
    temporary = media_url(item.get("tmp_url"), domain)
    if temporary:
        return temporary, "可播放", "ready"
    if state in ("0", "-99"):
        return "", "生成中", "draft"
    if state == "-1":
        return "", "生成失败", "failed"
    return "", "暂无视频", ""


def episode_order(item):
    """优先使用分镜记录的集号，兼容仅在详情中返回集号的服务。"""
    detail = item.get("video_detail")
    return number(item.get("curtain_order")) or (number(detail.get("episode_number")) if isinstance(detail, dict) else None)


def video_row(item, directory, videos, episode):
    """一条分镜记录只占一行。封面、播放器与生成详情始终来自同一条记录。"""
    domain = item.get("domain") if isinstance(item.get("domain"), str) else ""
    detail = item.get("video_detail") if isinstance(item.get("video_detail"), dict) else {}
    unavailable = item.get("video_detail_unavailable") and not detail
    order = number(item.get("storyboard_order"))
    episode_no = episode_order(item)
    alias = item.get("storyboard_alias") or item.get("storyboard_name") or detail.get("shot_name")
    name = str(alias) if isinstance(alias, (str, int)) and alias else (f"分镜 {order}" if order else "未命名分镜")
    record = number(item.get("id"))
    media = number(item.get("media_id"))
    identifier = media or record or ""
    url, state, css = playback(item, domain)
    poster = next((u for k in ("video_cover_url", "poster_url", "thumbnail_url", "cover_url", "poster_end_url")
                   if (u := public_url(media_url(item.get(k), domain)))), "")
    if url:
        path = video_player(name, url, directory, render_detail(detail, unavailable=unavailable))
        videos.append({"name": name, "id": identifier, "storyboard_id": record, "path": path})
        link = f'[播放与分镜详情]({quote(path, safe="/")})'
        visual = (f'<video controls playsinline preload="none" aria-label="播放 {escape(name)}" '
                  f'data-src="{escape(url)}" data-poster="{escape(poster)}"></video>'
                  '<small class="vl-error" hidden>请点击下方‘在浏览器打开同一张卡片’</small>')
    else:
        link = "—"
        visual = f'<div class="vl-wait">{state}</div>'
    title = f'第 {episode_no} 集 · ' if not episode and episode_no else ""
    if order and name != f"分镜 {order}":
        title += f"分镜 {order} · "
    duration = number(item.get("duration")) or item.get("duration")
    meta = " · ".join(filter(None, [
        f"{duration:g} 秒" if type(duration) in (int, float) and duration > 0 else "",
        f"记录 {record}" if record else "", f"素材 {media}" if media else "",
    ]))
    # 列表标题已包含集号与名称，保留额外镜号用于旧记录检索。
    shot = text(detail.get("shot_name"))
    compact = dict(detail, episode_number=None, shot_name="" if shot == escape(name) else detail.get("shot_name"))
    row = (f'<tr hidden data-order="{order or ""}" data-name="{escape(name)}" data-shot="{shot}">'
           f'<td>{visual}</td><td><div class="vl-title"><h4>{title}{escape(name)}</h4>'
           f'<span class="pill {css}">{state}</span></div><p class="vl-meta">{meta}</p>'
           f'{render_detail(compact, expanded=False, unavailable=unavailable)}</td></tr>')
    markdown = f'| {cell(title + name)} | {record or "—"} | {media or "—"} | {state} | {link} |'
    return row, markdown


def render_list(rows, directory, episode, scope):
    """对话内与独立浏览器共用同一张卡，兼容每条视频原有的播放页和 Markdown 入口。"""
    videos, html = [], []
    lines = ["| 分镜 | 记录 | 素材 | 状态 | 预览 |", "| --- | --- | --- | --- | --- |"]
    for item in rows:
        row, line = video_row(item, directory, videos, episode)
        html.append(row)
        lines.append(line)
    with open_card(directory, "video-list") as stream:
        template = Template(Path(__file__).with_suffix(".html").read_text(encoding="utf-8"))
        stream.write(template.substitute(
            root=Path(stream.name).stem, css=card_css(), studio=card_script(), rows="".join(html),
            scope=escape(scope), page_size=LIST_PAGE_SIZE,
            pager=Path(__file__).with_name("list_pager.js").read_text(encoding="utf-8"),
            script=Path(__file__).with_suffix(".js").read_text(encoding="utf-8")))
    delivery = card_delivery(stream.name)
    path = delivery["browser_path"]
    lines.append(f'\n[查看分镜视频]({quote(path, safe="/")})')
    view = dict(delivery, path=path, markdown="\n".join(lines), videos=videos, page_size=LIST_PAGE_SIZE, count=len(rows))
    return delivery, view


def completed_card(data, directory):
    """仅用原批次的生成结果构建一行。回执和媒体入口指向同一张卡，不再按名称或分集查找。"""
    row = {key: data[key] for key in ("media_id", "curtain_order", "storyboard_order", "storyboard_alias",
                                     "duration", "video_cover_url", "video_detail", "video_detail_unavailable")
           if key in data}
    row.update(id=data.get("storyboard_id"), video_state=1, media_url=public_url(data.get("media_url")))
    order = episode_order(row)
    scope = f"第 {order} 集" if order else "项目分镜"
    return render_list([row], directory, bool(order), scope + " · 共 1 个分镜")


def source_card(params, directory, fetch, episode_lookup):
    """点名单卡时只发一次精确请求。只有未指定目标和接口分页的分集卡才读取整集。"""
    episode = "curtain_id" in params
    single = targeted(params)
    whole = not single and episode and not {"page", "page_size"}.intersection(params)
    result = episode_sources(params, fetch) if whole else fetch(params)
    if result.get("code") != 200:
        return result
    rows = result.get("data")
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        return {"code": 502, "message": "分镜视频列表格式异常，请重新查询。", "data": None}
    if not whole and any(not matches_video(row, params) for row in rows):
        return {"code": 409, "message": "分镜超出本次查询范围，请重新查询。", "data": None}
    if single:
        # 同名视频不得默认取第一条，也不写入任何非目标播放器或详情页。
        if len(rows) > 1 or (number(result.get("total")) or 0) > 1:
            choices = [{k: row.get(k) for k in ("id", "media_id", "curtain_order", "storyboard_order")} for row in rows]
            return {"code": 409, "message": "匹配多条视频，请用分镜记录编号或素材编号指定一条。", "data": choices}
        if not rows:
            return {"code": 404, "message": "未找到指定的分镜视频，请核对分集、完整镜号或编号。", "data": None}
    scope = "项目分镜"
    if episode:
        orders = {order for row in rows if (order := episode_order(row))}
        if len(orders) > 1:
            return {"code": 409, "message": "分镜所属集数不一致，请重新查询该集。", "data": None}
        order = next(iter(orders)) if orders else number(episode_lookup())
        scope = f"第 {order} 集" if order else "当前分集"
    if single or whole:
        scope += f" · 共 {len(rows)} 个分镜"
    else:
        scope += f" · 接口第 {params.get('page', 1)} 页 · 本次 {len(rows)} 个分镜"
    try:
        _, result["media_view"] = render_list(rows, directory, episode, scope)
    except OSError:
        result["preview_error"] = "未能保存本次分镜视频卡，请检查输出目录。"
    return result
