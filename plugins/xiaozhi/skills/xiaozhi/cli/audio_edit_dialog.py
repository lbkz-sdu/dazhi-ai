"""Render the inline speech editor and consume a matching confirmation once."""
import hashlib
import json
import math
import re
from pathlib import Path

from card_delivery import card_script, card_css, card_delivery, open_card


def render_card(directory, source, duration, edits, preview=False, project_name=""):
    if type(duration) not in (int, float) or not math.isfinite(duration) or duration <= 0:
        raise ValueError("获取不到视频时长")
    config = {"projectName": project_name, "source": {"media_id": source["media_id"]},
              "duration": duration, "edits": edits, "preview": preview}
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    with open_card(directory, "audio-edit") as stream:
        path = Path(stream.name)
        fragment = template.replace("__CARD_CSS__", card_css()).replace("__STUDIO__", card_script()).replace("__PICKER_ID__", path.stem)
        fragment = fragment.replace("__PAGER__", Path(__file__).with_name("list_pager.js").read_text(encoding="utf-8"))
        stream.write(fragment.replace("__CONFIG__", json.dumps(config).replace("<", "\\u003c")))
    return {"picker_id": path.stem, **card_delivery(path, inline_only=True)}


def pending_dir(session):
    identity = session["base_url"] + "\n" + session["login_token"] + "\n" + session["open_token"]
    key = hashlib.sha256(identity.encode()).hexdigest()
    return Path.home() / ".local/share/lbkz-ai/audio-confirmations" / key


def prepare_card(directory, source, duration, edits, session, project_name=""):
    pending = pending_dir(session)
    pending.mkdir(mode=0o700, parents=True, exist_ok=True)
    card = render_card(directory or pending, source, duration, edits, project_name=project_name)
    (pending / card["picker_id"]).write_text(json.dumps({"source": source, "duration": duration}), encoding="utf-8")
    return {"code": 200, "message": "请在对话卡片中确认音频编辑", "data": {
        **card, **source, "status": "needs_confirmation", "submitted": False,
        "agent_instruction": "在最终回复中独立一行原样输出 card_markdown。等待本卡确认消息后按确认的 edits 提交一次。"
    }}


def consume_card(picker_id, source, edits, session):
    if not re.fullmatch(r"audio-edit-[0-9a-f]{24}", picker_id):
        raise ValueError("音频编辑卡片编号无效")
    path = pending_dir(session) / picker_id
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        if state["source"] != source or not edits:
            raise ValueError("请使用原卡片对应的素材和已确认的编辑内容")
        for edit in edits:
            span = edit.get("search_range", {})
            start, end = span.get("start_time"), span.get("end_time")
            if type(start) is not int or type(end) is not int or not 1 <= start < end <= state["duration"]:
                raise ValueError("起止时间必须为源文件范围内的正整数秒")
        # Unlink before the paid request so concurrent or repeated messages cannot submit twice.
        path.unlink()
    except FileNotFoundError:
        raise ValueError("音频编辑卡片不存在或已提交，请核对原任务") from None
