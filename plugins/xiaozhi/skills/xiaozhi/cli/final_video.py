"""成片视频目录、按用户顺序选片、服务端分组询价与结果回填。"""

import json
import sys
from collections import Counter

from final_catalog import FOLDERS, LANGUAGES, Catalog, ids, order, ready

# 旧命令 compose 专用于多轨合成，视频网关的 compose 在 CLI 中使用 stitch。
ACTIONS = {"stitch": "compose", "transcode": "transcode", "watermark": "watermark"}
LABELS = {"compose": "视频拼接", "transcode": "视频转码", "watermark": "添加水印"}
PARENT = "ai_project_final_video_id"


def watermarks(app):
    """按 COS 游标继续读取，允许中间页全部被图片校验过滤。"""
    items, args = [], {}
    while True:
        page = app.api("watermarks", **args)
        items.extend(page["list"])
        marker = page.get("next_marker")
        if not marker:
            return items
        if marker <= args.get("marker", ""):
            raise ValueError("水印目录分页异常，请重新查询")
        args["marker"] = marker


def source(row):
    """上传原片即使已绑定也按原片快照核验，生成视频使用素材编号。"""
    if row.get("project_video_id"):
        return {"project_video_id": row["project_video_id"], "source_ref": row["source_ref"]}
    return {PARENT: int(row["id"]), "media_id": int(row.get("media_id") or 0)}


def identity(ref):
    if ref.get("project_video_id"):
        return "source", int(ref["project_video_id"]), ref["source_ref"]
    return "video", int(ref[PARENT]), int(ref["media_id"])


def check_active(app, payload):
    """拼接不可静默丢片。整批在预览及确认时分别核对同操作的活动输入。"""
    active = app.api("video-batches", action=payload["action"], active=1)["items"]
    busy = {identity(ref) for group in active for ref in group["inputs"]}
    if any(identity(ref) in busy for group in payload["items"] for ref in group["inputs"]):
        raise ValueError("所选视频已有相同操作正在生成中，请刷新后重新选片")


def options(app, key, p):
    if key == "transcode":
        codec = p.get("codec", "H264").upper()
        target, peak = p.get("target_bitrate_mbps", 4.5), p.get("max_bitrate_mbps", 5)
        if codec not in ("H264", "H265"):
            raise ValueError("转码编码仅支持 H264、H265")
        if not (0 < target <= peak <= sys.float_info.max):
            raise ValueError("目标和峰值码率须为有限正数，目标不能超过峰值")
        return {"codec": codec, "target_bitrate_mbps": target, "max_bitrate_mbps": peak}
    if key == "watermark":
        opacity = p.get("opacity", 50)
        if not 0 <= opacity <= 100:
            raise ValueError("不透明度须为 0 至 100 的整数")
        if bool(p.get("watermark_url")) == bool(p.get("watermark_name")):
            raise ValueError("请从 final watermarks 选择一张公共 PNG 水印，指定名称或原图地址")
        matches = [
            w
            for w in watermarks(app)
            if (
                w["url"] == p.get("watermark_url")
                if p.get("watermark_url")
                else w["name"] == p["watermark_name"]
            )
        ]
        if len(matches) != 1:
            raise ValueError("水印不存在或同名，请重新查询并用 --watermark-url 精确选择")
        return {"watermark_url": matches[0]["url"], "watermark_opacity": opacity}
    return {}


def select(cat, p, selected, stitch):
    """按集时升序，显式编号保持给定顺序。分组允许原片和生成片交错、重复拼接。"""
    selectors = [k for k in ("episodes", "source_ids", "ids", "groups") if k in p]
    if len(selectors) != 1:
        raise ValueError("请指定一种选片方式：集数、原片编号、成片编号或有序分组")
    field = selectors[0]
    if field == "episodes":
        rows = cat.videos(p, selected)
        if selected and set(selected) != set(map(order, rows)):
            raise ValueError("缺少指定集，未生成计划，请核对目录")
        if len(set(map(order, rows))) != len(rows):
            raise ValueError("同集有多个结果，请指定编号或分组")
        groups = [rows]
    elif field == "groups":
        if "version" in p or "folder" in p:
            raise ValueError("有序分组按精确编号选片，不可同时筛选版本或目录")
        lookup = {
            (
                "source:" + str(v["project_video_id"])
                if v.get("project_video_id")
                else "video:" + str(v["id"])
            ): v
            for v in cat.rows
        }
        groups = p["groups"]
        if (
            not isinstance(groups, list)
            or not groups
            or len(groups) > 500
            or (not stitch and len(groups) != 1)
        ):
            raise ValueError("请提供非空分组，转码和水印只需一组")
        for group in groups:
            if (
                not isinstance(group, list)
                or not group
                or any(not isinstance(k, str) or k not in lookup for k in group)
            ):
                raise ValueError("分组请选择有效的 source:原片编号 或 video:成片编号")
        groups = [[lookup[k] for k in group] for group in groups]
    else:
        rows = cat.videos(p, [])
        by_id = {v["project_video_id" if field == "source_ids" else "id"]: v for v in rows}
        groups = [[by_id[n] for n in ids(p[field])]]
    if any(not g or (stitch and len(g) > 100) for g in groups) or sum(map(len, groups)) > 500:
        raise ValueError("请选 1 至 500 条视频，每组最多拼接 100 条")
    keys = []
    for group in groups:
        for v in group:
            if not ready(v) or (
                not v.get("editable") if v.get("project_video_id") else not v.get("media_id")
            ):
                raise ValueError("含不可用视频，请核对来源及生成状态")
        keys.append(tuple(identity(source(v)) for v in group))
    if len(set(keys)) != len(keys) or (not stitch and len(set(keys[0])) != len(keys[0])):
        raise ValueError("请勿重复提交相同组或重复处理同一视频")
    return groups


def plan(app, key, p, selected):
    cat = Catalog(app)
    groups = select(cat, p, selected, key == "stitch")
    config = options(app, key, p)
    names = p.get("names")
    total = len(groups) if key == "stitch" else len(groups[0])
    if names is not None and (
        not isinstance(names, list)
        or len(names) != total
        or any(not isinstance(n, str) or len(n.strip()) > 64 for n in names)
    ):
        raise ValueError("请按输出顺序提供名称数组，每项最多 64 字")
    payload = {"action": ACTIONS[key], "items": []}
    for i, group in enumerate(groups):
        item = {"inputs": [source(v) for v in group]}
        if config:
            item["options"] = config
        if names:
            item["output_names"] = [names[i]] if key == "stitch" else names
        payload["items"].append(item)
    check_active(app, payload)
    reply = app.api("batch-plan", payload=payload)
    if reply.get("payload", {}).get("action") != payload["action"]:
        raise ValueError("询价操作不匹配，请重试")
    # 服务端可能按上限拆组，按原序号核对来源，禁止漏片、换片或改变拼接顺序。
    requested = [v for g in payload["items"] for v in g["inputs"]]
    returned = reply["payload"]["items"]
    if (
        [ref for g in returned for ref in g["inputs"]] != requested
        or [n for g in returned for n in g["original_indexes"]] != list(range(1, len(requested) + 1))
        or (key == "stitch" and [len(g["inputs"]) for g in returned] != list(map(len, groups)))
    ):
        raise ValueError("询价返回的视频或顺序有变化，请重新选择")
    return quoted(reply, cat)


def quoted(reply, cat, retry=None):
    """逐组展示并原样保留服务端的报价快照，不按输出文件重复计算积分。"""
    payload = reply["payload"]
    action = payload["action"]
    if not payload["items"] or len(payload["items"]) != len(reply["quotes"]):
        raise ValueError("视频分组报价不完整")
    index = {identity(source(v)): v for v in cat.rows}
    items = []
    for i, (target, quote) in enumerate(zip(payload["items"], reply["quotes"])):
        amount = quote.get("integral")
        if (
            type(amount) is not int
            or (amount != 0 if action == "watermark" else amount <= 0)
            or target.get("expected_integral") != amount
        ):
            raise ValueError("视频组报价异常，请重新询价")
        clips = []
        for ref in target["inputs"]:
            v = index.get(identity(ref))
            if not v:
                raise ValueError("来源视频已变化，请重新查询")
            clips.append(
                {
                    k: v.get(k)
                    for k in ("curtain_order", "version", "folder_name", "storyboard_alias", "duration", "media_url")
                }
            )
        items.append(dict(title=f"第 {i + 1} 组", inputs_view=clips, body=target, **folder_labels(clips), **quote))
    amount = sum(x["integral"] for x in items)
    if (
        amount != reply.get("total_integral")
        or len(json.dumps(payload, ensure_ascii=False).encode()) > 1048576
    ):
        raise ValueError("视频总报价不一致或请求过大")
    if retry:
        payload.update(batch_id=retry["batch_id"], indexes=retry["indexes"])
    return {"items": items, "batch": payload, "metrics": {"预估积分": amount}}


def folder_labels(rows):
    """按输入顺序列出来源文件夹，跨目录拼接不能只显示第一条来源。"""
    names = list(dict.fromkeys(v["folder_name"] for v in rows if v.get("folder_name")))
    if not names:
        return {}
    return {"folder_name": names[0]} if len(names) == 1 else {"folder_names": names}


def outputs(batch, index=None):
    """拼接每组一个结果，其他操作按组内一基序号回填，避免部分失败时视频错位。"""
    rows = []
    for group in batch["items"]:
        action = group["action"]
        stitch = action == "compose"
        files = {f.get("video_index") or 1: f for f in group.get("outputs") or []}
        names = group.get("output_names") or []
        for i, ref in enumerate(group["inputs"], 1):
            if (stitch and i > 1) or i in (group.get("deleted_indexes") or []):
                continue
            output = files.get(i, {})
            file = output.get("file") or {}
            url = file.get("url") or ""
            if not url.startswith("https://"):
                url = ""
            state = group["state"]
            pending = state in ("queued", "running", "unknown")
            if state in ("success", "partial_success"):
                state = "success" if url else "failed"
            refs = group["inputs"] if stitch else [ref]
            sources = [(index or {}).get(identity(r), {}) for r in refs]
            versions = sorted({v["version"] for v in sources if v.get("version")})
            pos = group["index"] + 1 if stitch else group["original_indexes"][i - 1]
            title = (names[i - 1] if i <= len(names) else "") or (
                "" if stitch else sources[0].get("storyboard_alias")
            )
            meta = group.get("output_meta") or {}
            info = meta.get(str(i), {}) if isinstance(meta, dict) else {}
            row = {
                "batch_id": batch["batch_id"],
                "index": group["index"],
                "action": action,
                "folder": action,
                "state": state,
                "second_state": 0 if pending else 1 if state == "success" else -1,
                "title": title or f"{LABELS[action]} · {pos}",
                "media_url": url,
                "original_index": pos,
                **folder_labels(sources),
                "versions": versions,
                "version": versions[0] if len(versions) == 1 else None,
                "duration_ms": file.get("duration_ms"),
                "mark_text": info.get("mark_text"),
                "progress": group.get("progress"),
                "options": group.get("options"),
                "billable_integral": output.get("billable_integral"),
            }
            if not stitch:
                row.update(video_index=i, curtain_order=sources[0].get("curtain_order"))
            if state in ("failed", "unknown"):
                error = output.get("error") or group.get("error")
                if isinstance(error, dict):
                    error = error.get("message") or error.get("code")
                row["failure_reason"] = error or ("请按原批次核对" if pending else "未返回可用视频")
                if not pending:
                    row["error"] = row["failure_reason"]
            rows.append(row)
    return rows


def folders(app, p, with_video):
    """目录计数按当前可见文件统计。每个版本独立列出，结果目录保留零条项。"""
    cat = Catalog(app)
    if p.get("version") and p["version"] not in cat.versions:
        raise ValueError("原片文件夹不存在")
    rows = cat.rows + cat.audio(app, {}, [])
    index = {identity(source(v)): v for v in cat.rows}
    incomplete = 0
    video_folders = LABELS if with_video else {}
    for action in video_folders:
        offset = 0
        seen = set()
        while True:
            page = app.api("video-batches", action=action, offset=offset)
            incomplete += page.get("incomplete", 0)
            for batch in page["list"]:
                if batch["batch_id"] in seen:
                    raise ValueError("目录在分页期间发生变化，请刷新")
                seen.add(batch["batch_id"])
                rows.extend(outputs(batch, index))
            if page["next_offset"] is None:
                break
            if page["next_offset"] <= offset:
                raise ValueError("成片批次分页异常，请刷新")
            offset = page["next_offset"]
    counts = Counter((v["folder"], v.get("version") if v["folder"] == "source" else None) for v in rows)
    directories = [
        {
            "folder": "source",
            "version": v["version"],
            "name": v["folder_name"],
            "count": counts["source", v["version"]],
        }
        for v in cat.version_rows()
    ]
    for key in ("edit", *video_folders, "dub", "audio", "legacy"):
        if key != "legacy" or counts[key, None]:
            directories.append(
                {"folder": key, "name": (LABELS.get(key) or FOLDERS[key]), "count": counts[key, None]}
            )
    warning = f"{incomplete} 个批次仍在同步，目录可能不完整" if incomplete else ""
    if not with_video:
        warning = "当前账号或服务尚未开放视频拼接、转码和水印目录。"
    return {
        "items": rows,
        "directories": directories,
        "version": p.get("version"),
        "languages": LANGUAGES,
        "next_version": cat.raw["next_version"],
        "next_folder_name": cat.next_folder_name,
        "warning": warning,
    }
