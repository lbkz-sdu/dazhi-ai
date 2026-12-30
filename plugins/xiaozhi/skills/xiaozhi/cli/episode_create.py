"""分镜视频使用正式项目分集。按集号核对目标，只接受本次创建卡的选择。"""
import hashlib
import json
import re
import time
from html import escape
from pathlib import Path

from card_delivery import card_css, card_delivery, card_script, open_card
from final_commands import private

CREATE = "episode create"
SOURCES = ["episode list", "final episode-create"]
TTL = 3600


def register(commands):
    # 与成片共用按项目加锁、按集号查重的接口，组合命令按两项原始授权取交集。
    commands[CREATE] = {
        "summary": "创建分镜集数。先用 --chat-picker DIR 核对，再用 --confirm-card 或 --cancel-card 回传本卡编号。",
        "sources": SOURCES, "required": ["project_id", "episode_number"],
        "args": {"project_id": "positive", "episode_number": "positive"},
        "card_actions": ["--confirm-card", "--cancel-card"],
    }


def public_features(features):
    """在成片菜单折叠内部命令前按原始授权判断，不把创建权限授予只读账号。"""
    if not all(isinstance(f, dict) and isinstance(f.get("commands"), list) for f in features):
        return
    allowed = {cmd for f in features for cmd in f["commands"]}
    if not set(SOURCES) <= allowed:
        return
    index = next(i for i, f in enumerate(features) if "episode list" in f["commands"])
    features.insert(index + 1, {
        "key": "episode_create", "name": "创建分镜集数", "commands": [CREATE],
        "description": "按集号创建项目分集。生成分镜视频前如缺少该集，先在卡片中选择是否创建。已有分集直接复用。",
    })


def number(value):
    """兼容旧服务返回的十进制字符串，拒绝布尔、浮点及非数字编号。"""
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,10}", value):
        value = int(value)
    if type(value) is not int or not 0 <= value <= 2147483647:
        raise ValueError("分集数据异常，请重新查询分集列表")
    return value


def lookup(reply, project, episode):
    """episode list 可能合并子项目。只匹配当前项目的一条有效分集，查询不完整时禁止创建。"""
    rows = reply.get("data")
    if not isinstance(rows, list) or number(reply.get("total")) != len(rows):
        raise ValueError("分集清单不完整，无法判断是否需要创建")
    found = None
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("分集缺少所属项目，请重新查询")
        owner = number(row.get("project_id"))
        if not owner:
            raise ValueError("分集缺少所属项目，请重新查询")
        if owner != project or str(row.get("state", 1)) != "1":
            continue
        if number(row.get("curtain_order")) != episode:
            continue
        if found is not None:
            raise ValueError(f"第 {episode} 集有多个同号分集，请先核对项目")
        found = number(row.get("id"))
        if not found:
            raise ValueError("分集编号异常，无法继续")
    return found


def render(directory, data, headline, detail):
    """浏览器与内嵌卡共用一份表单。回传只包含选择、本卡编号和集号。"""
    pending = data["status"] == "needs_episode_confirmation"
    with open_card(directory, "episode-create") as stream:
        path = Path(stream.name)
        actions = ""
        if pending:
            actions = """
            <div class="actions">
              <button class="btn" type="button" data-action="cancel">暂不创建</button>
              <button class="btn primary" type="button" data-action="confirm">确认创建</button>
            </div><output role="status"></output>"""
        stream.write(f"""<style>{card_css()}
.xz-card.episode-card .shell {{max-width:640px}}
.episode-card .question {{display:grid;gap:7px}}
.episode-card h4 {{font-size:1.22em}}
.episode-card .question p {{color:var(--ink-soft)}}
.episode-card .actions {{gap:12px}}
@container (max-width:410px) {{.episode-card .actions .btn {{flex:1;padding-inline:8px}}}}
</style>
<section class="xz-card episode-card" lang="zh-CN" id="{path.stem}" data-episode="{data['episode_number']}">
  <div class="shell"><header class="topbar"><h3>分镜集数</h3>
    <span class="context">{escape(data['project_name'])}</span></header>
    <div class="panel"><div class="question"><h4>{escape(headline)}</h4>
    <p>{escape(detail)}</p></div>{actions}</div>
  </div>
</section><script>""")
        stream.write(card_script())
        if pending:
            stream.write(Path(__file__).with_suffix(".js").read_text(encoding="utf-8"))
        stream.write("</script>")
    return card_delivery(path)


def consume(folder, token, scope):
    """先核对账号、环境、项目和集号，再原子删除。并发确认和取消只能有一方成功。"""
    if not re.fullmatch(r"episode-create-[0-9a-f]{24}", token):
        raise ValueError("创建分集卡片编号无效")
    path = folder / token
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        if saved.get("scope") != scope:
            raise ValueError("卡片与当前项目或集号不符，请重新核对")
        path.unlink()
    except FileNotFoundError:
        raise ValueError("创建分集卡片已处理或与当前账号不符，请重新查询") from None
    if not 0 <= time.time() - saved["created"] < TTL:
        raise ValueError("创建分集卡片已过期，请重新查询")


def execute(project, episode, session, folder, directory, label, curtain, create, confirm=None, cancel=None):
    """仅在缺集且收到匹配的确认时调用一次创建接口，绝不提交视频。"""
    scope = {"project_id": project, "episode_number": episode}
    identity = "\n".join(session[k] for k in ("base_url", "open_token", "login_token"))
    pending = folder / hashlib.sha256(identity.encode()).hexdigest()
    directory = directory or pending / "views"
    data = dict(scope, project_name=label, submitted=False, video_submitted=False)
    if confirm is not None or cancel is not None:
        consume(pending, confirm if confirm is not None else cancel, scope)

    if cancel is not None:
        data.update(status="cancelled", cancelled=True)
        title = f"已取消创建第 {episode} 集"
        detail = "未提交分集创建或视频生成。"
    elif curtain:
        data.update(status="existing", curtain_id=curtain)
        title = f"第 {episode} 集已存在"
        detail = "可直接使用该集，无需重复创建。"
    elif confirm is None:
        title = f"第 {episode} 集还未创建，是否创建？"
        detail = "仅在当前项目新建这一集，不消耗积分。生成分镜视频需要另行确认。"
        pending.mkdir(mode=0o700, parents=True, exist_ok=True)
        data.update(status="needs_episode_confirmation",
                    agent_instruction="原样展示 card_markdown，等待本卡确认或取消。只能用 episode create 处理回传，不得提交视频。")
        data.update(render(directory, data, title, detail))
        token = Path(data["path"]).stem
        with private(pending / token) as stream:
            json.dump({"scope": scope, "created": time.time()}, stream)
        data.update(confirm_card=token)
        return {"code": 200, "message": title, "data": data}
    else:
        # SER 可能复用并发创建的同号分集，回执只承诺该集可用。
        reply = create()
        if reply["code"] != 200:
            return reply
        row = reply.get("data")
        expected = {"project_id": project, "curtain_order": episode, "state": 1}
        if (not isinstance(row, dict) or type(row.get("id")) is not int or not 1 <= row["id"] <= 2147483647
                or any(type(row.get(k)) is not int or row[k] != v for k, v in expected.items())):
            raise ValueError("无法核实创建结果，请先查询分集列表，勿重复提交")
        data.update(status="ready", curtain_id=row["id"], submitted=True)
        title = f"第 {episode} 集已就绪"
        detail = "已创建或复用该集，未提交视频生成。"

    try:
        data.update(render(directory, data, title, detail))
    except OSError as error:
        # 回执展示失败不改变已完成的操作。
        data["preview_error"] = f"无法生成分集回执卡，请以本次返回状态为准。{error}"
    return {"code": 200, "message": title, "data": data}
