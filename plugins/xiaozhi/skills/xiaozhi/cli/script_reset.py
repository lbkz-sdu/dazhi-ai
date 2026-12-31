"""初始化失败后的剧本重置。卡片仅保留配置、文件路径和摘要，确认后才直传。"""
import fcntl
import hashlib
import json
from html import escape
from pathlib import Path
import re
import time

from card_delivery import card_css, card_delivery, card_script, open_card, publish
from document_upload import read_text, TEXT_LIMIT
from result_card import fields

TTL = 30 * 60
BATCH = "ai_auto_batch_key"


def template_label(fetch, project, kind, choice, current):
    """沿用模板直接显示预览中的名称。换模板时从当前账号的对应分类核对名称和分镜类型。"""
    field = "asset_skill" if kind == 2 else "skill"
    if not choice:
        raise ValueError("缺少模板，请先选择" + ("资产模板" if kind == 2 else "分镜模板"))
    if current.get(field + "_id") == choice:
        return current.get(field + "_name") or "原模板"
    page = 1
    while True:
        result = fetch("script skills", dict(project_id=project, type=kind, page=page, page_size=100))
        if result.get("code") != 200:
            raise ValueError("无法核对当前账号的模板，请先查询模板列表")
        catalog = result.get("data")
        if not isinstance(catalog, dict) or not isinstance(catalog.get("list"), list):
            raise ValueError("模板列表格式异常，请重新查询")
        rows = catalog.get("list") or []
        for row in rows:
            if isinstance(row, dict) and row.get("id") == choice:
                if (kind == 1 and current.get("skill_id") and current.get("skill_kind")
                        and row.get("skill_kind") != current["skill_kind"]):
                    raise ValueError("请选择与原分镜模板相同类型的模板")
                return row.get("skill_name") or "未命名模板"
        if not rows or page * 100 >= catalog.get("count", 0):
            raise ValueError("所选模板不可用，请重新选择")
        page += 1


def plan(fetch, params):
    """按项目查最新状态，不能用用户指定的旧批次或历史版本代替。"""
    project = params["project_id"]
    reply = fetch("script preview", {"project_id": project})
    current = reply.get("data") or {}
    if reply.get("code") != 200 or not isinstance(current, dict) or current.get("project_id") != project:
        raise ValueError("无法核对当前项目的剧本，请先查询进度")
    if (current.get("stats") != -1 or current.get("version_id") or not isinstance(current.get(BATCH), str)
            or not current[BATCH].strip()
            or params.get(BATCH, current[BATCH]) != current[BATCH]):
        raise ValueError("只能重置当前初始化失败的剧本，请重新查询进度")
    if current.get("can_reset") is not True:
        raise ValueError("当前账号无重置权限或服务尚未开放该操作")
    mode = params.get("gen_mode", current.get("gen_mode"))
    if mode not in (1, 2) or (mode == 1 and "skill_id" in params):
        raise ValueError("请选择基础或进阶模式，基础模式不使用分镜模板")
    body = dict(project_id=project, ai_auto_batch_key=current[BATCH], gen_mode=mode,
                asset_skill_id=params.get("asset_skill_id", current.get("asset_skill_id")))
    labels = {"asset": template_label(fetch, project, 2, body["asset_skill_id"], current)}
    if mode == 2:
        body["skill_id"] = params.get("skill_id", current.get("skill_id"))
        labels["shot"] = template_label(fetch, project, 1, body["skill_id"], current)
    return {"body": body, "labels": labels, "hint": current.get("reset_hint", ""),
            "original": [current.get(k) for k in ("gen_mode", "asset_skill_id", "skill_id", "skill_kind")]}


def replacement(path):
    """对实际将上传的 UTF-8 内容取摘要。确认前重读，文件变化时需重新预览。"""
    if not path:
        return {}, None
    path = path.expanduser().resolve()
    if path.suffix.lower() != ".txt" or not path.is_file():
        raise ValueError("请选择可读的 UTF-8 TXT 文件")
    text = read_text(path)
    if not text.strip() or len(text) > TEXT_LIMIT:
        raise ValueError("剧本不能为空或超过 512000 字符")
    return dict(path=str(path), length=len(text), sha256=hashlib.sha256(text.encode()).hexdigest()), text


def render(directory, data, title, hint, preview=None):
    """仅将展示字段写入卡片，不含剧本原文、文件路径和签名。"""
    actions = ""
    if preview:
        body, labels, file = preview["body"], preview["labels"], preview["file"]
        source = f"替换为 {Path(file['path']).name}（{file['length']} 字符）" if file else "沿用原文"
        content = fields(("原批次", body[BATCH]), ("剧本", source),
                         ("模式", "基础" if body["gen_mode"] == 1 else "进阶"),
                         ("资产模板", f"{labels['asset']} · #{body['asset_skill_id']}"),
                         ("分镜模板", f"{labels['shot']} · #{body['skill_id']}" if "shot" in labels else None))
        actions = """<div class="actions">
<button class="btn" type="button" data-reset="cancel">取消</button>
<button class="btn primary" type="button" data-reset="confirm">确认重置</button>
</div><output role="status"></output>"""
    else:
        content = fields(("新版本", f"V{data['version_no']}" if data.get("version_no") else None),
                         ("新批次", data.get(BATCH)), ("模板关联", data.get("skill_bind_error")))
    with open_card(directory, "script-reset") as stream:
        path = Path(stream.name)
        stream.write(f"""<style>{card_css()}</style>
<section class="xz-card xz-result" lang="zh-CN" id="{path.stem}"><div class="shell compact">
<header class="topbar"><h2>重置剧本</h2><span class="context">{escape(data['project_name'])}</span></header>
<h3>{escape(title)}</h3><div class="result-rows">{content}</div>
<p>{escape(hint)}</p>{actions}</div></section><script>""")
        stream.write(card_script())
        if preview:
            stream.write("\n" + Path(__file__).with_suffix(".js").read_text(encoding="utf-8"))
        stream.write("</script>")
    return card_delivery(path)


def ticket(folder, project, token, preview=None):
    """同一环境、登录和项目只保留最新卡。并发确认和取消只能有一个成功。"""
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / str(project)
    with (folder / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if preview is not None:
            publish(path, json.dumps(dict(card=token, created=time.time(), plan=preview)).encode())
            return
        if not re.fullmatch(r"script-reset-[a-f0-9]{24}", token) or not path.is_file():
            raise ValueError("重置卡已处理或与项目、账号不符，请重新预览")
        saved = json.loads(path.read_bytes())
        if saved.get("card") != token:
            raise ValueError("请使用该项目最新的重置卡")
        path.unlink()
        if not 0 <= time.time() - saved["created"] < TTL:
            raise ValueError("重置卡已过期，请重新预览")
        return saved["plan"]


def execute(args, params, session, folder, fetch, submit, label):
    """只有匹配且未过期的确认能发起一次写入。结果不明时不自动重试。"""
    identity = "\n".join(session[k] for k in ("base_url", "open_token", "login_token"))
    folder = folder / hashlib.sha256(identity.encode()).hexdigest()
    directory = args.chat_picker or folder / "views"
    project = params["project_id"]
    data = dict(project_id=project, submitted=False)
    if args.confirm_card is None and args.cancel_card is None:
        preview = plan(fetch, params)
        preview["file"], _ = replacement(args.text_file)
        preview["project_name"] = label()
        data.update(preview["body"], project_name=preview["project_name"], status="pending")
        title = "确认在原项目重新拆解资产？"
        hint = (preview["hint"] + " 保留旧版本，以新批次重新初始化。要换模板或原文，请先在对话中说明并重新预览。").strip()
        data.update(render(directory, data, title, hint, preview))
        data["confirm_card"] = Path(data["path"]).stem
        ticket(folder, project, data["confirm_card"], preview)
        return {"code": 200, "message": title, "data": data}

    if set(params) != {"project_id"} or args.text_file is not None:
        raise ValueError("确认和取消只能使用原项目及卡片编号，修改参数请重新预览")
    token = args.confirm_card if args.confirm_card is not None else args.cancel_card
    saved = ticket(folder, project, token)
    data["project_name"] = saved["project_name"]
    if args.cancel_card is not None:
        title, hint = "已取消重置", "保留原批次，未重新拆解。"
        data.update(status="cancelled", cancelled=True)
    else:
        if saved["body"]["project_id"] != project:
            raise ValueError("重置卡与当前项目不符，请重新预览")
        fresh = plan(fetch, saved["body"])
        file, text = replacement(Path(saved["file"]["path"]) if saved["file"] else None)
        if dict(fresh, file=file, project_name=label()) != saved:
            raise ValueError("项目、模板或原文已变化，请重新预览")
        body = dict(fresh["body"], confirm=True)
        if text is not None:
            body["base_text"] = text
        result = submit(body)
        if result.get("code") != 200:
            return result
        row = result.get("data")
        if (not isinstance(row, dict) or row.get("project_id") != project
                or not isinstance(row.get(BATCH), str) or not row[BATCH].strip()
                or row.get("old_ai_auto_batch_key") != body[BATCH] or row[BATCH] == body[BATCH]):
            raise ValueError("无法核实重置结果，请按项目查询最新批次，勿重复提交")
        data.update(row, status="accepted", submitted=True)
        title, hint = "剧本重置已受理", "请按新批次查询拆解进度。"
        if row.get("skill_bind_error"):
            title, hint = "已创建新批次，模板关联异常", "请核对新批次的模板，勿重复重置。"
    try:
        data.update(render(directory, data, title, hint))
    except (ValueError, TypeError, OSError):
        data["preview_error"] = "无法生成回执卡，请按返回的批次和状态核对结果。"
    return {"code": 200, "message": title, "data": data}
