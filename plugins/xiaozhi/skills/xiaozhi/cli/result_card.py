"""CLI 只读回执。只选取用于展示的字段，原响应不进入脚本或 HTML 属性。"""
from html import escape
from pathlib import Path

from card_delivery import card_css, card_delivery, card_script, list_text, open_card


# 仅在原命令已对账号开放时注册本地输出选项。预览与提交仍由原命令控制。
TITLES = {
    "feature list": "小吱功能清单",
    "project list": "制作项目",
    "episode list": "分集列表",
    "script preview": "自动化剧本",
    "asset upload-image": "项目图片入库",
    "upload credentials": "图片上传凭证",
    "asset delete-image": "删除项目图片",
    "video rename": "修改分镜视频名称",
    "video generate": "分镜视频生成",
    "smartclip create": "智能剪辑",
    "image upscale": "图片超分",
    "video erase-subtitles": "擦除视频字幕",
    "video enhance": "视频增强",
    "model list": "可用模型",
    "model images": "图片模型",
    "model videos": "视频模型",
    "credits project": "项目积分",
    "image status": "图片任务进度",
    "video status": "视频任务进度",
}


def text(value):
    """空值和不在预期内的复合字段不展开，保留合法的数字零。"""
    return escape(str(value)) if type(value) in (int, float, str) and value != "" else "—"


def fields(*pairs):
    cells = "".join(f"<dt>{key}</dt><dd>{text(value)}</dd>" for key, value in pairs if value not in (None, ""))
    return f"<dl>{cells}</dl>" if cells else ""


def row(title, caption="", extra=""):
    return (f'<article><div><h4>{text(title)}</h4>'
            + (f'<p>{text(caption)}</p>' if caption else "") + "</div>" + extra + "</article>")


def listing(command, data):
    """按服务端顺序展示本页数据，客户端搜索和翻页不改变权限范围。"""
    for v in data:
        if command == "feature list":
            yield row(v["name"], v.get("description", "").replace("**", ""))
        elif command == "project list":
            specs = [str(v[k]) for k in ("resolution", "radio") if v.get(k)]
            name = v.get("ai_project_name") or v.get("project_name") or "当前项目"
            timestamp = ("更新时间", v["updated_at"]) if v.get("updated_at") else ("创建时间", v.get("created_at"))
            yield row(name, " · ".join(specs), fields(timestamp))
        elif command == "episode list":
            label = f"第 {int(v['curtain_order'])} 集" if v.get("curtain_order") else "未分集"
            yield row(label, v.get("curtain_alias"))
        else:
            kind = {1: "图片", 2: "视频"}.get(v.get("model_type"), "其他")
            yield row(v.get("model_alias") or v.get("model_name"), v.get("model_version"),
                      fields(("类型", kind), ("模型编号", v.get("id"))))


def receipt(command, data):
    """返回状态、内容和提示。批次受理与生成完成分别展示。"""
    if not data:
        if command == "script preview":
            return "暂无记录", "", ""
        raise ValueError("无法核实操作回执")
    if data.get("cancelled"):
        return "已取消", "", ""
    media = ("素材编号", data.get("media_id"))
    batch = ("任务批次", data.get("ai_batch_key"))
    if command == "script preview":
        stats = (data.get("stats"), data.get("auto_stats"))
        if -1 in stats:
            state = "拆解失败"
        elif stats == (2, 4):
            state = "待确认资产"
        elif stats == (2, 5) or stats[0] in (3, 4):
            state = "资产已确认"
        else:
            state = "剧本进度"
        header = data.get("header") or {}
        summary = fields(("总集数", header.get("total_episodes")), ("资产模板", data.get("asset_skill_name")),
                         ("分镜模板", data.get("skill_name")))
        if header.get("logline"):
            summary += list_text(header["logline"])
        for item in data.get("episodes") or []:
            summary += row(f"第 {int(item['episode_number'])} 集", item.get("episode_title"),
                           fields(("分镜数", item.get("shot_count"))))
        return state, summary, "请核对全部角色、场景和道具。" if state == "待确认资产" else ""
    if command == "smartclip create" and data.get("submitted") is False:
        params = data["parameters"]
        order = " → ".join(str(int(n)) for n in params["storyboard_ids"])
        return "待确认", fields(("镜头顺序", order)) + list_text(params["script_content"]), "按输入视频总时长计费。请在对话中确认剧本和镜头顺序。"
    if command == "upload credentials":
        # 只输出单文件凭证落盘后的回执，禁止复制请求头、对象键、签名链接或凭证内容。
        path = Path(data["path"])
        if not path.is_absolute() or not path.name.startswith("xiaozhi-upload-") or path.suffix != ".json":
            raise ValueError("凭证文件路径异常")
        return "已保存到本机", fields(("上传编号", data["upload_id"]), ("私有文件", str(path))), "仅适用于本次指定的图片。请勿转发凭证文件。"
    if command == "asset upload-image":
        kind = {"character": "角色头像", "appearance": "角色造型", "scene": "场景", "prop": "道具"}
        return "已入库", fields(("图片类型", kind.get(data["kind"])), ("名称", data.get("ai_media_second_type")), media), ""
    if command == "asset delete-image":
        kind = {1: "角色", 2: "场景", 3: "道具"}.get(data.get("library_type"))
        return ("此前已删除" if data["already_deleted"] else "已删除",
                fields(("资产类型", kind), ("资产编号", data.get("asset_id")), media), "")
    if command == "video rename":
        return "已更新", fields(("视频名称", data["storyboard_name"]), ("分镜记录", data["storyboard_id"])), "仅修改显示名称。"
    if command == "video generate" and batch[1]:
        return "已受理", fields(batch, ("分镜记录", data.get("storyboard_id"))), "按原批次查询进度，无需重复提交。"
    if command == "credits project":
        quota = data.get("quota_integral")
        return "当前用量", fields(("已用积分", data.get("total_used_integral")),
                                  ("积分额度", "不限" if str(quota) == "-1" else quota)), ""
    if command in ("video status", "image status"):
        status = {-1: "生成失败", 0: "正在生成", 1: "已完成"}.get(data.get("state"), "待核实")
        # 上游失败信息可能包含签名链接，回执不复制原始诊断内容。
        hint = "请按原批次核实失败原因后再重试。" if status == "生成失败" else ""
        return status, fields(batch, media), hint
    if command == "smartclip create":
        return "已受理", fields(batch, ("剪辑记录", data["id"])), "请在智能剪辑列表中查看进度。"
    if not batch[1]:
        raise ValueError("缺少受理批次")
    return "已受理", fields(batch, media, ("分镜记录", data.get("project_storyboard_id"))), "可按原批次查询进度，无需重复提交。"


def render(command, response, directory, project=""):
    """输出独立的卡片引用，复用公共翻页、响应式布局和浏览器入口。"""
    title = TITLES[command]
    data = response["data"]
    tool = ""
    if command in ("feature list", "project list", "episode list", "model list", "model images", "model videos"):
        records = data.get("list", []) if isinstance(data, dict) else data or []
        content = "".join(listing(command, records))
        status = f"本次 {len(records)} 项" if records else "暂无记录"
        hint = ""
        if len(records) > 1:
            tool = '<input type="search" placeholder="搜索当前列表" aria-label="搜索当前列表">'
    else:
        status, content, hint = receipt(command, data)
        if (command in ("video generate", "video status") and data.get("ai_batch_key")
                and str(data.get("model_type", 2)) == "2"):
            # 完成时由 video_list 直接交付单镜视频卡，这里仅展示受理、进度或失败详情。
            from video_detail import render_detail
            detail = data.get("video_detail")
            content += render_detail(detail, unavailable=data.get("video_detail_unavailable") and not detail)
    reset = ""
    if (command == "script preview" and data and data.get("stats") == -1 and data.get("can_reset") is True
            and data.get("ai_auto_batch_key") and not data.get("version_id")):
        # 此处只发出预览请求，尚无可用于提交的确认卡编号。
        tool = f'<button type="button" class="btn" data-reset="preview" data-batch="{text(data["ai_auto_batch_key"])}">重置剧本</button>'
        hint = data.get("reset_hint") or "可先预览重置方案，确认后重新拆解资产。"
        reset = Path(__file__).with_name("script_reset.js").read_text(encoding="utf-8")
    state = {"拆解失败": "failed", "生成失败": "failed", "已完成": "ready", "已入库": "ready",
             "已受理": "accepted", "正在生成": "accepted", "已更新": "ready",
             "已保存到本机": "ready", "待确认": "draft", "待确认资产": "draft"}.get(status, "")
    context = f'<span class="context">{text(project)}</span>' if project else ""
    body = f"""<style>{card_css()}</style>
<section class="xz-card xz-result" lang="zh-CN"><div class="shell compact">
<header class="topbar"><h2>{title}</h2>{context}</header>
<div class="result-bar"><span class="pill {state}">{status}</span>{tool}</div>
<div class="result-rows">{content}</div>
<p class="meta" role="status" hidden>没有匹配的记录</p>
<p class="meta">{escape(hint)}</p><output></output></div></section>"""
    script = Path(__file__).with_name("list_pager.js").read_text(encoding="utf-8")
    with open_card(directory, "result") as stream:
        stream.write(body + "<script>" + card_script() + "\n" + reset + "\n(() => {\n" + script + """
const root = document.currentScript.previousElementSibling;
const box = root.querySelector('.result-rows'), rows = [...box.querySelectorAll('article')];
const search = root.querySelector('input');
if (rows.length) {
  const page = listPager(box);
  const filter = () => {
    const term = search?.value.trim().toLowerCase() || '';
    const matches = rows.filter(row => {
      row.hidden = !row.textContent.toLowerCase().includes(term);
      return !row.hidden;
    });
    page(matches, true);
    root.querySelector('[role=status]').hidden = matches.length > 0;
  };
  if (search) search.oninput = filter;
  filter();
}
})();
</script>""")
    return card_delivery(stream.name)
