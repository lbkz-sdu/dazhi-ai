"""Append a local image to one shot, without changing the project's asset library."""
import re

from storyboard_cli import Failure, checked
from storyboard_library import identity


def add_target(params, changes):
    """Merge the upload with the card's pending edits so a single save covers both."""
    target = next((c for c in changes if c.get("id") == params["shot_id"]), None)
    if target is None:
        target = {"id": params["shot_id"], "revision": params["revision"]}
        changes.append(target)
    elif target.get("revision") != params["revision"]:
        raise Failure("新增参考图与编辑内容的分镜版本不一致")
    return target


def check_uploads(current, changes, selections, target, requested):
    """Check every edited shot against a fresh snapshot before opening the file chooser."""
    if current.get("supports_reference_upload") is not True:
        raise Failure("当前 Open 暂不支持新增或移除本镜上传图，请更新后重新查询。未上传任何图片。")
    shots = {s["id"]: s for s in current["shots"]}
    expected = {}
    seen = set()
    name = None
    for change in changes:
        key = change.get("id")
        if type(key) is not int or key in seen or set(change) - {"id", "revision", "prompt", "references", "remove_uploads"}:
            raise Failure("分镜编号重复或修改字段无效", 400)
        seen.add(key)
        shot = shots.get(key)
        if (not shot or shot["revision"] != change.get("revision") or shot["note"]
                or shot["sync_status"] in ("pending", "pushed")):
            raise Failure("分镜已变化或暂不可编辑，请重新查询后核对")
        prompt = change.get("prompt", shot["prompt"])
        if not isinstance(prompt, str) or not prompt.strip() or "\x00" in prompt:
            raise Failure("分镜提示词不能为空或包含无效字符", 400)
        if change is not target and "remove_uploads" not in change:
            continue
        files = [r for r in shot["assets"] if r["library_type"] == 4]
        allowed = {r["file_key"] for r in files if r.get("removable") and r.get("file_key")}
        remove = change.get("remove_uploads", [])
        if (not isinstance(remove, list) or any(not isinstance(k, str) or k not in allowed for k in remove)
                or len(set(remove)) != len(remove) or ("remove_uploads" in change and not remove)):
            raise Failure("请指定本镜中可移除的上传图片")
        kept = [r for r in files if r.get("file_key") not in remove]
        # Web attachments use positional keys, which can change when another file is removed.
        files_after = [(r["name"], r["media_id"]) for r in kept]
        # Implicit @ bindings may append library images, but cannot displace existing ones.
        original = [identity(r) for r in shot["assets"] if r["library_type"] != 4]
        expected[key] = (files_after, original if key not in selections else [])
        if change is target:
            names = {r["name"] for r in kept}
            if key in selections:
                names.update(r[3] for r in selections[key])
            else:
                names.update(r["name"] for r in shot["assets"] if r["library_type"] != 4)
            name = requested.strip() if requested is not None else next(
                f"参考图{i}" for i in range(1, len(names) + 2) if f"参考图{i}" not in names)
            if not 1 <= len(name) <= 64 or re.search(r"[@{}/\\\x00-\x1f\x7f-\x9f]|<<|>>|\[\[|\]\]", name):
                raise Failure("参考图名称需为 1 到 64 字，不能含 @、控制符或图片标记", 400)
            if name in names:
                raise Failure("本镜已有同名参考图，请换个名称")
            files_after.append((name, 0))
    return expected, name


def attach(args, params, target, name, upload):
    """Upload only after confirming scope, version, draft and name. Never take a path from the card."""
    from local_images import upload_key, upload_ref
    if "image_url" in params:
        ref = upload_ref(params)
        identifier = upload_key(ref)
        if args.file or args.choose_file or not re.fullmatch(r"[0-9a-f]{32}", identifier):
            raise Failure("续办请使用原上传地址，不再选择文件", 400)
    else:
        if not (args.file or args.choose_file):
            raise Failure("请用 --file 或 --choose-file 指定一张本地图片", 400)
        result = upload(params["project_id"])
        if result["code"] != 200 or result["data"].get("cancelled"):
            return result
        ref = upload_ref(checked(result))
    target["add_uploads"] = [{**ref, "name": name}]


def upload_failed(review, target, changes, code, message):
    # Reuse the ticket only if the original revision still matches. Avoid a second PUT.
    request = dict(review_id=review, shot_id=target["id"], revision=target["revision"], **target["add_uploads"][0])
    request["changes"] = [{k: v for k, v in item.items() if k != "add_uploads"} for item in changes]
    return {"code": code, "message": f"{message}。图片已上传，请先核对分镜，勿重复上传。",
            "data": {"finish_parameters": request}}


def matches_uploads(shot, expected, added):
    names_and_ids, original = expected
    library = [identity(r) for r in shot["assets"] if r["library_type"] != 4]
    files = [r for r in shot["assets"] if r["library_type"] == 4]
    if shot["note"] or library[:len(original)] != original or [(r["name"], r["media_id"]) for r in files] != names_and_ids:
        return False
    if added and shot["id"] == added["shot_id"]:
        return bool(files and not files[-1]["missing"] and files[-1].get("file_key") == added["file_key"])
    return True
