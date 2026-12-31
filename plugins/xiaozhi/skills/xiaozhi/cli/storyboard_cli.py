"""Review episode prompts, edit shot references or replace a shared project image."""
import hashlib
import json
import os
import re
import secrets
from pathlib import Path

from local_images import upload_key, upload_ref

READ = "script shot-prompts"
EDIT = "script edit-storyboard"
REPLACE = "script replace-reference"
ADD = "script add-reference"
ASSET_SOURCES = [READ, "asset image-list", "upload sign", "upload finish"]


class Failure(ValueError):
    def __init__(self, message, code=409):
        self.code = code
        super().__init__(message)


def register(commands):
    # Internal filter for the picker. The user-facing image list has its own character view.
    commands["asset image-list"]["args"].pop("storyboard_only", None)
    for name in (READ, EDIT, REPLACE):
        commands[name]["storyboard_tool"] = True
        commands[name]["args"]["review_id"] = "string"
        commands[name]["scope_alternative"] = "卡片 --review-id 可代替项目、集数和自动化批次"
    commands[EDIT]["sources"] = [READ, EDIT]
    commands[ADD] = dict(
        storyboard_tool=True, sources=[READ, EDIT, "upload sign"],
        args=dict(review_id="string", shot_id="shot_id", revision="string", name="string",
                  changes="structure", image_url="url", confirm="affirmative"),
        required=["review_id", "shot_id", "revision", "confirm"],
        summary="给本镜追加一张独立参考图，保留原图。用 --file 或 --choose-file，选填 --name，可一并保存卡片 changes。续办使用原 finish_parameters。")
    spec = commands[REPLACE]
    spec["reference_mode"] = "storyboard"
    spec["sources"] = [READ, "upload sign", REPLACE]
    spec["required"] = [k for k in spec["required"] if k not in ("asset_id", "library_type", "image_url")]
    spec["summary"] += "。用 shot-prompts 返回的 shot_id（镜头 id）、revision 和 reference_index，传 --file 或 --choose-file 并加 --confirm。续办使用原 finish_parameters。"


def legacy_asset_upload(allowed, features):
    # A missing permission on a split catalog is not an old installation.
    return (REPLACE not in allowed and set(ASSET_SOURCES) <= allowed
            and any(f.get("key") == "storyboard" and READ in f["commands"] for f in features))


def add_asset_upload(visible, commands, allowed, features):
    # A local composite on older installations. Never send a request to an unlisted route.
    if legacy_asset_upload(allowed, features):
        spec = commands[REPLACE]
        visible[REPLACE] = dict(
            storyboard_tool=True, reference_mode="asset", sources=ASSET_SOURCES,
            args={k: v for k, v in spec["args"].items() if k != "image_url"},
            required=["review_id", "shot_id", "revision", "reference_index", "confirm"],
            summary="从分镜卡片定位项目图片，用 --file 或 --choose-file 加 --confirm 上传。已编辑分镜可能保留旧图。")


def public_features(features):
    """Split the combined storyboard entry from older Open releases in place."""
    if not all(isinstance(f, dict) and isinstance(f.get("commands"), list) for f in features):
        return
    allowed = {cmd for f in features for cmd in f["commands"]}
    if not {READ, "upload sign"} <= allowed:
        features[:] = [f for f in features if f.get("key") != "storyboard_references"]
    description = "可指定本地文件、聊天附件或 Codex 生成图作为角色造型图、场景图或道具图。"
    if {EDIT, "asset image-list"} <= allowed:
        description = ("点「＋ 添加」按角色、场景、道具追加项目图片，点 × 移除。"
                       "保存选图和「添加本地图片」需配套 Open。上传项目共享图时，" + description)
    for index, feature in enumerate(features):
        commands = feature["commands"]
        if feature.get("key") == "storyboard_references" and any(
                text in feature.get("description", "") for text in ("本地换图", "点空位或 ＋")):
            feature["description"] = description + "引用同一造型、场景或道具的分镜跨集同步更新。"
        if feature.get("key") != "storyboard" or not {READ, EDIT, REPLACE}.intersection(commands):
            continue
        entries = []
        remaining = [cmd for cmd in commands if cmd not in (READ, EDIT, REPLACE)]
        if remaining:
            entries.append(dict(feature, name="查询和重新生成分镜", commands=remaining,
                                description="查询分镜进度、镜头详情和参考素材，按集或整部重新生成分镜剧本。"))
        if READ in commands and EDIT in commands:
            entries.append(dict(key="storyboard_prompts", name="查看和修改分镜提示词", commands=[READ, EDIT],
                                description="按集数和镜号查看提示词，在卡片中或通过对话修改一镜或多镜。输入 @ 选择参考图，可批量保存并查看最新内容。"))
        elif READ in commands:
            entries.append(dict(key="storyboard_prompts", name="查看分镜提示词", commands=[READ],
                                description="按集数和镜号查看分镜提示词和参考图。"))
        legacy = legacy_asset_upload(allowed, features)
        if legacy or (READ in commands and REPLACE in commands and "upload sign" in allowed):
            scope = ("上传会更新项目共享图片，已编辑的分镜可能保留旧图。" if legacy else
                     "引用同一造型、场景或道具的分镜跨集同步更新。")
            entries.append(dict(key="storyboard_references", name="上传和更换分镜参考图", commands=[REPLACE],
                                description=description + scope))
        features[index:index + 1] = entries
        return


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


def current_reference(params, query, send, base, targets):
    from shot_review import read_review

    snapshot = read_review(lambda body: checked(send(READ, body)), query, base)
    shot = next((row for row in snapshot["shots"] if row["id"] == params["shot_id"]), None)
    if (snapshot["ai_auto_batch_key"] != params["ai_auto_batch_key"] or not shot
            or shot["revision"] != params["revision"] or shot["note"]
            or shot["sync_status"] in ("pending", "pushed")):
        raise Failure("分镜已变化或暂不可编辑，请重新查询后核对")
    index = params["reference_index"]
    asset = shot["assets"][index - 1] if index <= len(shot["assets"]) else {}
    target = None
    if targets is not None:
        from storyboard_assets import bind_assets
        key = f'{shot["id"]}:{index}'
        target = targets.get(key)
        if (not target or has_server_bindings(snapshot)
                or bind_assets(snapshot, lambda name, body: checked(send(name, body)), key).get(key) != target):
            raise Failure("无法确认原卡片的共享图片，请重新查询分镜后核对")
    if (asset.get("reference_index") != index or asset.get("library_type") not in (1, 2, 3)
            or not asset.get("asset_id") or not asset.get("ai_media_second_type")):
        raise Failure("请选择分镜中可更换的角色造型、场景或道具")
    for key in ("library_type", "asset_id"):
        if params.get(key, asset[key]) != asset[key]:
            raise Failure("所选资产与分镜不匹配")
        params[key] = asset[key]
    return target


def has_server_bindings(data):
    return any("reference_index" in ref or "ai_media_second_type" in ref
               for shot in data["shots"] for ref in shot["assets"])


def finish_asset(params, target, send):
    body = dict(target["upload"], project_id=params["project_id"], **upload_ref(params))
    try:
        result = send("upload finish", body)
        receipt = checked(result)
        if (not receipt.get("media_id") or receipt.get("ai_media_second_type") != target["second"]
                or receipt.get("upload_id") != upload_key(body)
                or any(receipt.get(k) != body[k] for k in ("project_id", "asset_id", "kind"))):
            raise Failure("入库回执与目标不符", 502)
        receipt.update(shot_id=params["shot_id"], library_type=params["library_type"],
                       reference_index=params["reference_index"], previous_media_id=target["media_id"],
                       scope="project", name=target["name"])
        return result
    except Failure as error:
        return {"code": error.code, "message": f"{error}。请先核对项目图片，勿重复上传",
                "data": {"asset_finish_parameters": body}}


def replace_reference(args, params, query, send, upload, base, targets=None):
    # A successful write changes the revision. Replaying the original receipt must still work.
    if "image_url" in params:
        if targets is not None or args.file or args.choose_file or not {"asset_id", "library_type"} <= params.keys():
            raise Failure("续办请原样传入 finish_parameters，不再选择文件", 400)
    else:
        if not (args.file or args.choose_file):
            raise Failure("请用 --file 或 --choose-file 指定一张本地图片", 400)
        target = current_reference(params, query, send, base, targets)
        result = upload(params["project_id"])
        if result["code"] != 200 or result["data"].get("cancelled"):
            return result
        params.update(upload_ref(result["data"]))
        if target:
            # The old upload endpoint doesn't check a shot revision inside its asset lock.
            # Recheck the card after the user has picked and uploaded the file.
            current_reference(params, query, send, base, targets)
            return finish_asset(params, target, send)

    try:
        result = send(REPLACE, params)
        receipt = checked(result)
        if (not receipt.get("media_id") or not receipt.get("ai_media_second_type")
                or receipt.get("upload_id") != upload_key(params) or any(receipt.get(k) != params[k] for k in
                ("project_id", "shot_id", "reference_index", "library_type", "asset_id"))):
            raise Failure("换图回执不完整，请核对项目图片列表", 502)
    except Failure as error:
        return {"code": error.code, "message": str(error), "data": {"finish_parameters": params}}
    return result


def verify_reference(data, receipt, previous):
    # This response covers one episode. Do not infer a project-wide shot count from it.
    matches = []
    different = []
    target_found = False
    for shot in data["shots"]:
        for asset in shot["assets"]:
            if any(asset.get(k) != receipt[k] for k in ("library_type", "asset_id", "ai_media_second_type")):
                continue
            matches.append(shot["id"])
            if asset["media_id"] != receipt["media_id"] or asset["missing"] or shot["note"]:
                different.append(shot["id"])
            if shot["id"] == receipt["shot_id"] and asset.get("reference_index") == receipt["reference_index"]:
                target_found = True
    if not target_found:
        different.append(receipt["shot_id"])
    # A stale or missing link may no longer be resolvable through the legacy library.
    for key, target in previous.items():
        if target["upload"]["asset_id"] == receipt["asset_id"] and target["second"] == receipt["ai_media_second_type"]:
            shot_id = int(key.split(":")[0])
            if shot_id not in matches:
                different.append(shot_id)
    data["matching_shot_ids"] = sorted(set(matches))
    if different:
        data["changed_since_save"] = sorted(set(different))


def execute(args, params, spec, session, base_dir, send, valid, get_label, upload=None,
            reference_mode="storyboard", can_select=False, can_upload=False):
    from shot_review import download_review, read_review, named_mentions
    from storyboard_cards import prompt_card
    from storyboard_library import identity, load_library, selection_snapshot, validate_selections
    from storyboard_uploads import add_target, attach, check_uploads, matches_uploads, upload_failed

    def fetch(name, body):
        return checked(send(name, body))

    adding = args.action == "add-reference"
    editing = adding or args.action == "edit-storyboard"
    replacing = args.action == "replace-reference"
    writing = editing or replacing
    for key, value in params.items():
        if not valid(value, spec["args"][key]):
            raise Failure("无效参数 " + key, 400)
    if writing and not args.confirm:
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
            if key == "episode_number" and not writing and key in params:
                if params[key] not in scope.get("episodes", [scope[key]]):
                    raise Failure("该集不在分镜卡的集数列表中，请按项目重新查询")
                continue
            if params.get(key, scope[key]) != scope[key]:
                raise Failure("卡片与项目、集数或批次不匹配")
            params[key] = scope[key]
    missing = set(spec["required"]) - set(params)
    if review:
        missing.discard("review_id")
    if missing:
        raise Failure("缺少参数 " + ", ".join(sorted(missing)), 400)

    query = {key: params[key] for key in ("project_id", "episode_number") if key in params}
    saved = []
    added = None
    if replacing:
        if reference_mode == "readonly" or scope.get("reference_mode", "storyboard") != reference_mode:
            raise Failure("换图功能已变化，请重新查询分镜卡片")
        targets = scope.get("targets", {}) if reference_mode == "asset" else None
        result = replace_reference(args, params, query, send, upload, session["base_url"], targets)
        if result["code"] != 200 or result["data"].get("cancelled"):
            return result
        receipt = result["data"]
        saved = [params["shot_id"]]
    if editing:
        names = scope.get("names")
        changes = params.setdefault("changes", [])
        if not isinstance(changes, list) or not all(isinstance(c, dict) for c in changes):
            raise Failure("请提交分镜修改列表", 400)
        if any("add_uploads" in change for change in changes):
            raise Failure("请用 script add-reference 选择本镜新增图片", 400)
        target = add_target(params, changes) if adding else None
        has_files = adding or any("remove_uploads" in c for c in changes)
        current = None
        if has_files:
            if not can_upload:
                raise Failure("当前账号未开放本镜图片上传", 403)
            if review and not scope.get("supports_reference_upload"):
                raise Failure("这张卡片不支持本镜上传，请更新 Open 后重新查询分镜")
            current = read_review(lambda body: fetch(READ, body), query, session["base_url"])
            if current["ai_auto_batch_key"] != params["ai_auto_batch_key"]:
                raise Failure("剧本批次已变化，请重新读取分镜")
            names = {a["name"] for s in current["shots"] for a in s["assets"]}
        expected_refs = {}
        if any("references" in change for change in changes):
            if not can_select:
                raise Failure("当前账号不能从项目图库选图", 403)
            snapshot = scope.get("selection")
            if not review:
                current = current or read_review(lambda body: fetch(READ, body), query, session["base_url"])
                if current["ai_auto_batch_key"] != params["ai_auto_batch_key"]:
                    raise Failure("剧本批次已变化，请重新读取分镜")
                if current.get("supports_reference_edit") is True:
                    load_library(current, fetch)
                    snapshot = selection_snapshot(current)
                    names = {a["name"] for s in current["shots"] for a in s["assets"]}
            if not snapshot:
                raise Failure("这张卡片不支持保存选图，请更新 Open 后重新查询分镜。尚未提交任何修改。")
            expected_refs = validate_selections(changes, snapshot)
            names = set(names or []) | {ref[3] for refs in expected_refs.values() for ref in refs}
        expected_files = {}
        if has_files:
            expected_files, name = check_uploads(current, changes, expected_refs, target, params.get("name"))
            if adding:
                names.add(name)
        for change in changes:
            if isinstance(change.get("prompt"), str):
                if names is None and "@" in change["prompt"]:
                    snapshot = read_review(lambda body: checked(send(READ, body)), query, session["base_url"])
                    if snapshot["ai_auto_batch_key"] != params["ai_auto_batch_key"]:
                        raise Failure("剧本批次已变化，请重新读取分镜")
                    names = {a["name"] for s in snapshot["shots"] for a in s["assets"]}
                change["prompt"] = named_mentions(change["prompt"], names or [])
        if adding:
            stop = attach(args, params, target, name, upload)
            if stop:
                return stop
            added = {"shot_id": target["id"], "name": name, "file_key": "cli-image-" + upload_key(target["add_uploads"][0])}
            params = dict(query, ai_auto_batch_key=params["ai_auto_batch_key"], changes=changes, confirm=True)
        # Write exactly once. Only a fresh GET below can produce the updated card.
        try:
            result = send(EDIT, params)
        except Failure as error:
            if adding:
                return upload_failed(review, target, changes, error.code, str(error))
            raise
        if result["code"] != 200:
            if adding:
                return upload_failed(review, target, changes, result["code"], result.get("message") or "保存失败")
            return result
        saved = (result.get("data") or {}).get("saved", [])

    try:
        data = read_review(lambda body: checked(send(READ, body)), query, session["base_url"])
        query["episode_number"] = data["episode_number"]
        batch = data["ai_auto_batch_key"]
        if params.get("ai_auto_batch_key", batch) != batch:
            raise Failure("剧本批次已变化，请按项目和集数重新查询")
        targets = {}
        data["can_edit_references"] = can_select
        data["supports_reference_edit"] = data.get("supports_reference_edit") is True
        data["supports_reference_upload"] = data.get("supports_reference_upload") is True
        data["can_upload_reference"] = can_upload
        groups = load_library(data, fetch) if can_select and data["shots"] else None
        if reference_mode == "asset":
            if has_server_bindings(data):
                # An installation with server-owned bindings must grant the dedicated operation.
                reference_mode = "readonly"
            else:
                from storyboard_assets import bind_assets
                targets = bind_assets(data, fetch, groups=groups)
        data["reference_mode"] = reference_mode
        for shot in data["shots"]:
            shot.pop("review_id", None)  # Per-shot video references are unrelated to this card.
        if writing:
            data["saved"] = saved
        if added:
            data["added_reference"] = added
        if replacing:
            data["replacement"] = receipt
            verify_reference(data, receipt, scope.get("targets", {}))
        if editing:
            current = {s["id"]: s for s in data["shots"]}
            different = []
            for change in params["changes"]:
                shot_id = change["id"]
                shot = current.get(shot_id)
                if (not shot or (shot_id in expected_files and
                        not matches_uploads(shot, expected_files[shot_id], added)) or ("prompt" in change and
                        shot["prompt"] != change["prompt"].replace("\r\n", "\n").replace("\r", "\n"))
                        or (shot_id in expected_refs and expected_refs[shot_id] !=
                            [identity(r) for r in shot["assets"] if r["library_type"] != 4])):
                    different.append(shot_id)
            if different:
                data["changed_since_save"] = different

        data["review_id"] = "review-" + secrets.token_hex(16)
        path = card_path(directory, data["review_id"])
        with open(path, "x", encoding="utf-8", opener=lambda p, flags: os.open(p, flags, 0o600)) as out:
            episodes = {e["episode_number"] for e in data.get("episodes", [])}
            episodes.add(data["episode_number"])
            names = {a["name"] for shot in data["shots"] for a in shot["assets"]}
            selection = selection_snapshot(data) if data["supports_reference_edit"] and groups else None
            json.dump({**query, "ai_auto_batch_key": batch, "episodes": sorted(episodes), "names": sorted(names),
                       "reference_mode": reference_mode, "targets": targets, "selection": selection,
                       "supports_reference_upload": can_upload and data["supports_reference_upload"]}, out)
        downloads, _ = download_review(data)
        data["image_download"] = downloads["image_download"]
        picker = args.chat_picker or Path.home() / ".local/share/lbkz-ai/image-previews"
        data.update(prompt_card(picker, data, get_label(query["project_id"])))
    except (ValueError, OSError, KeyError, TypeError) as error:
        if not writing:
            raise
        details = {**query, "saved": saved}
        if replacing:
            details["replacement"] = receipt
        if added:
            details["added_reference"] = added
        return {"code": getattr(error, "code", 502), "data": details,
                "message": f"修改已保存，刷新分镜卡失败。请只重新查询，不要重复写入。{error}"}
    if replacing:
        if data.get("changed_since_save"):
            return {"code": 409, "message": "图片已入库，但分镜回读不一致，请先核对，不要重复上传", "data": data}
        if reference_mode == "asset":
            return {"code": 200, "message": "项目共享图片已更新并回读本集，其他集已编辑的分镜可能仍保留旧图", "data": data}
        return {"code": 200, "message": "已更换共享参考图，所有引用同一造型、场景或道具的分镜同步使用新图", "data": data}
    if data.get("changed_since_save"):
        return {"code": 409, "message": "已保存，重新查询的内容与提交稿有差异，卡片展示当前原文", "data": data}
    if added:
        return {"code": 200, "message": "已添加本镜参考图并核对保存结果，项目共享图片保持不变", "data": data}
    if editing and (expected_refs or expected_files):
        return {"code": 200, "message": "已保存并核对所选分镜的参考图和提示词", "data": data}
    return {"code": 200, "message": "已保存并重新查询分镜提示词" if editing else "分镜提示词", "data": data}
