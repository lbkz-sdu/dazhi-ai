"""Loopback browser dialog for selecting generation settings (Python standard library)."""
import json
from card_delivery import card_script, card_css, card_delivery, open_card
from browser_dialog import open_dialog
from pathlib import Path


def model_label(row, include_id=False):
    alias = (row.get("model_alias") or "").strip()
    if alias:
        return f"{alias} · #{row['id']}" if include_id else alias
    name = " ".join(str(row[k]) for k in ("model_name", "model_version") if row.get(k))
    return f"{name} · #{row['id']}" if name else f"#{row['id']}"


def reference_summary(params):
    files = params.get("reference_files") or {}
    if not files:
        return ""
    rows = [f"图片{i} · @{alias} · {Path(path).name}" for i, (alias, path) in enumerate(files.items(), 1)]
    return "\n".join([*rows, params["prompt"]])


def picker_config(preview, kind, batch_summary=None):
    params = preview["parameters"]
    media = "图片" if kind == 1 else "视频"
    models = preview["image_models" if kind == 1 else "video_models"]
    target = next((label + " #" + str(params[key]) for key, label in
                   (("draft_id", "草稿"), ("asset_id", "资产"), ("curtain_id", "分集")) if key in params), "")
    episode = preview.get("episode_number") or (preview.get("video_detail") or {}).get("episode_number")
    if kind == 2 and episode:
        target = f"第 {episode} 集"
    project = preview.get("project_name") or "当前项目"
    context = " · ".join(filter(None, (project, target)))
    if params.get("reference_files") and params.get("ai_media_second_type"):
        context += " · " + params["ai_media_second_type"]
    heading = media + "生成"
    if kind == 1 and "draft_id" in params and params.get("library_type") == 1:
        heading = "角色造型图" if params.get("target") == "appearance" else "角色定妆照"
    if batch_summary:
        heading = "批量生成资产图片"
        context = f"{project} · {batch_summary}"
    shot_name = (preview.get("video_detail") or {}).get("shot_name")
    return {
        "video": kind == 2,
        "heading": heading,
        "references": reference_summary(params),
        "video_detail": preview.get("video_detail") if kind == 2 else None,
        "context": context,
        "target": " · ".join(filter(None, (context, shot_name, media))),
        "models": [[str(row["id"]), model_label(row)] for row in models],
        "videoConfigs": {str(row["id"]): row.get("video_config") or {} for row in models} if kind == 2 else {},
        "sizes": preview["resolutions_by_model"],
        "ratios": preview["aspect_ratio_examples"],
        "defaults": {k: params[k] for k in ("model_id", "resolution", "aspect_ratio", "duration", "storyboard_name") if k in params},
    }


def render_picker(config, picker_id):
    from video_detail import render_detail
    config = config.copy()
    detail = config.pop("video_detail", None)
    # JSON is embedded in a script element. Escape markup even in catalog labels.
    payload = json.dumps(config, ensure_ascii=True).replace("<", "\\u003c")
    template = Path(__file__).with_name("generation_chat_picker.html").read_text(encoding="utf-8")
    template = template.replace("__CARD_CSS__", card_css()).replace("__STUDIO__", card_script())
    # 提示词和模型名都可能包含模板标记，分别填入两个区段，不做二次替换。
    before, _, after = template.replace("__PICKER_ID__", picker_id).partition("__VIDEO_DETAIL__")
    return before + (render_detail(detail) if detail else "") + after.replace("__CONFIG__", payload)


def write_chat_picker(directory, preview, kind, batch_summary=None):
    """Write a self-contained selection form for the current conversation."""
    config = picker_config(preview, kind, batch_summary)
    with open_card(directory, "generation") as stream:
        path = Path(stream.name)
        stream.write(render_picker(config, path.stem))
    return {"code": 200, "message": "等待选择生成参数", "data": {
        "status": "needs_confirmation", "submitted": False, "picker_id": path.stem,
        **card_delivery(path),
        "agent_instruction": "最终回复原样输出 card_markdown（独立一行的卡片引用和浏览器备用链接）。"
                             "收到对应 picker_id 的用户确认后，用原目标与选定的全部参数加 --confirm 提交一次。"
    }}


def choose_settings(kind, params, models, resolutions, video_preview=None, *, project_name="当前项目"):
    """Wait for one explicit selection, e.g. choose_settings(1, params, models, load_sizes)."""
    model_options = {int(row["id"]): model_label(row) for row in models}
    template = Path(__file__).with_name("generation_picker.html").read_text(encoding="utf-8")
    page = template.replace("__CARD_CSS__", card_css()).replace("__STUDIO__", card_script()).encode()
    if video_preview is not None:
        config = picker_config(video_preview, kind)
        config["window"] = True
        if params.get("prompt") and not config.get("video_detail"):
            config["context"] += " · " + params["prompt"]
        fragment = render_picker(config, "generation-window")
        page = ('<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width,initial-scale=1"><title>生成视频</title>'
                '<body class="xz-page">' + fragment + '</body></html>').encode()
    data = {"kind": kind, "models": model_options, "project_name": project_name,
            "target": params.get("prompt") or ("草稿 #" + str(params.get("draft_id", ""))),
            "defaults": {k: params[k] for k in ("model_id", "resolution", "aspect_ratio") if k in params}}
    if params.get("reference_files"):
        data["target"] = "\n".join(filter(None, [params.get("ai_media_second_type"), reference_summary(params)]))

    def read_route(route):
        if route == "config":
            return data
        if resolutions is not None and route.startswith("sizes/") and route[6:] in {str(mid) for mid in model_options}:
            return {"sizes": resolutions(int(route[6:]))}

    def validate(item):
        fields = {"model_id", "resolution", "aspect_ratio"}
        if kind == 2:
            fields.add("duration")
            if isinstance(item, dict) and "storyboard_name" in item:
                fields.add("storyboard_name")
                if not isinstance(item["storyboard_name"], str) or not item["storyboard_name"].strip():
                    raise ValueError()
            duration = item.get("duration") if isinstance(item, dict) else None
            if type(duration) is not int or not (duration == -1 or 1 <= duration <= 2147483647):
                raise ValueError()
        if (not isinstance(item, dict) or set(item) != fields
                or type(item["model_id"]) is not int or item["model_id"] not in model_options
                or any(not isinstance(item[k], str) or not 0 < len(item[k].strip()) <= 64
                       for k in ("resolution", "aspect_ratio"))):
            raise ValueError()

    return open_dialog(page, read_route, validate, "请在浏览器选择生成参数", "请选择模型并填写完整规格")
