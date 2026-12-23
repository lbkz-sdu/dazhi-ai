"""Read or edit episode prompts, then display a fresh server snapshot."""
import hashlib
import json
import os
import re
import secrets
from pathlib import Path

READ = "script shot-prompts"
EDIT = "script edit-storyboard"


class Failure(ValueError):
    def __init__(self, message, code=409):
        self.code = code
        super().__init__(message)


def register(commands):
    for name in (READ, EDIT):
        commands[name]["storyboard_tool"] = True
        commands[name]["args"]["review_id"] = "string"
        commands[name]["scope_alternative"] = "卡片 --review-id 可代替项目、集数和自动化批次"
    commands[EDIT]["sources"] = [READ, EDIT]


def card_path(directory, key):
    if not isinstance(key, str) or not re.fullmatch(r"review-[a-f0-9]{32}", key):
        raise Failure("分镜卡片标识无效")
    return directory / (key + ".json")


def checked(reply):
    if reply["code"] != 200:
        raise Failure(reply.get("message") or "分镜请求失败", reply["code"])
    if not isinstance(reply.get("data"), dict):
        raise Failure("返回的分镜结果不完整", 502)
    return reply["data"]


def execute(args, params, spec, session, base_dir, send, valid, get_label):
    from shot_review import download_review, read_review, named_mentions
    from storyboard_cards import prompt_card

    editing = args.action == "edit-storyboard"
    for key, value in params.items():
        if not valid(value, spec["args"][key]):
            raise Failure("无效参数 " + key, 400)
    if editing and not args.confirm:
        raise Failure("按用户的修改指令保存时需加 --confirm", 400)

    account = hashlib.sha256((session["base_url"] + "|" + session["open_token"]).encode()).hexdigest()[:32]
    directory = base_dir / "storyboard-runs" / account
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    review = params.pop("review_id", None)
    scope = {}
    if review:
        path = card_path(directory, review)
        if not path.is_file():
            raise Failure("当前账号找不到这张分镜卡，请重新查询")
        scope = json.loads(path.read_text(encoding="utf-8"))
        for key in ("project_id", "episode_number", "ai_auto_batch_key"):
            if key == "episode_number" and not editing and key in params:
                if params[key] not in scope.get("episodes", [scope[key]]):
                    raise Failure("该集不在分镜卡的集数列表中，请按项目重新查询")
                continue
            if params.get(key, scope[key]) != scope[key]:
                raise Failure("卡片与项目、集数或批次不匹配")
            params[key] = scope[key]
    missing = set(spec["required"]) - set(params)
    if missing:
        raise Failure("缺少参数 " + ", ".join(sorted(missing)), 400)

    query = {key: params[key] for key in ("project_id", "episode_number") if key in params}
    saved = []
    if editing:
        names = scope.get("names")
        for change in params["changes"]:
            if isinstance(change, dict) and isinstance(change.get("prompt"), str):
                if names is None and "@" in change["prompt"]:
                    snapshot = read_review(lambda body: checked(send(READ, body)), query, session["base_url"])
                    if snapshot["ai_auto_batch_key"] != params["ai_auto_batch_key"]:
                        raise Failure("剧本批次已变化，请重新读取分镜")
                    names = {a["name"] for s in snapshot["shots"] for a in s["assets"]}
                change["prompt"] = named_mentions(change["prompt"], names or [])
        # Write exactly once. Only a fresh GET below can produce the updated card.
        result = send(EDIT, params)
        if result["code"] != 200:
            return result
        saved = (result.get("data") or {}).get("saved", [])

    try:
        data = read_review(lambda body: checked(send(READ, body)), query, session["base_url"])
        query["episode_number"] = data["episode_number"]
        batch = data["ai_auto_batch_key"]
        if params.get("ai_auto_batch_key", batch) != batch:
            raise Failure("剧本批次已变化，请按项目和集数重新查询")
        for shot in data["shots"]:
            shot.pop("review_id", None)  # Per-shot video references are unrelated to this card.
        if editing:
            data["saved"] = saved
            current = {s["id"]: s["prompt"] for s in data["shots"]}
            different = [c["id"] for c in params["changes"]
                         if current.get(c["id"]) != c["prompt"].replace("\r\n", "\n").replace("\r", "\n")]
            if different:
                data["changed_since_save"] = different

        data["review_id"] = "review-" + secrets.token_hex(16)
        path = card_path(directory, data["review_id"])
        with open(path, "x", encoding="utf-8", opener=lambda p, flags: os.open(p, flags, 0o600)) as out:
            episodes = {e["episode_number"] for e in data.get("episodes", [])}
            episodes.add(data["episode_number"])
            names = {a["name"] for shot in data["shots"] for a in shot["assets"]}
            json.dump({**query, "ai_auto_batch_key": batch, "episodes": sorted(episodes), "names": sorted(names)}, out)
        downloads, _ = download_review(data)
        data["image_download"] = downloads["image_download"]
        picker = args.chat_picker or Path.home() / ".local/share/lbkz-ai/image-previews"
        data.update(prompt_card(picker, data, get_label(query["project_id"])))
    except (ValueError, OSError, KeyError, TypeError) as error:
        if not editing:
            raise
        return {"code": getattr(error, "code", 502), "data": {**query, "saved": saved},
                "message": f"修改已保存，刷新分镜卡失败。请只重新查询，不要重复写入。{error}"}
    if data.get("changed_since_save"):
        return {"code": 409, "message": "已保存，重新查询的内容与提交稿有差异，卡片展示当前原文", "data": data}
    return {"code": 200, "message": "已保存并重新查询分镜提示词" if editing else "分镜提示词", "data": data}
