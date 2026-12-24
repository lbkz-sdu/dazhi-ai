"""Project image choices and round-trip checks for explicit per-shot selections."""
import re
from collections import Counter
from urllib.parse import urlsplit

from image_preview import media_url, preview_urls
from project_images import pages
from shot_review import KINDS
from storyboard_assets import PRIMARY, SUBJECTS
from storyboard_cli import Failure


def library_image(kind, row, image):
    subject = (row.get(SUBJECTS[kind] + "_name") or "").strip()
    label = (image.get("ai_media_second_type") or "").strip()
    media_id = image.get("id")
    url = media_url(image.get("media_url"), image.get("domain") or row.get("domain") or "")
    if (not subject or not label or not url or type(media_id) is not int or media_id <= 0
            or image.get("ai_media_first_type") != kind or image.get("stats") != 1
            or image.get("second_state") not in (1, 2) or image.get("state") == -1
            or subject.startswith("站位图-") or label.startswith("站位图-")
            or re.search(r"\.(?:mp4|mov|webm|m4v|m3u8|mp3|wav|m4a|aac|ogg)$", urlsplit(url).path, re.I)):
        return
    if image.get("type") not in (2, 4) and not re.search(r"\.(?:png|jpe?g|webp|gif|avif|bmp)$", urlsplit(url).path, re.I):
        return
    if label in (PRIMARY[kind], "主视觉"):
        name = subject + "-头像" if kind == 1 else subject
    else:
        name = label if label.startswith(subject + "-") else subject + "-" + label
    if re.search(r"[{}\x00-\x1f]|<<|>>|\[\[|\]\]", name):
        return
    thumb = preview_urls(url, "", image.get("domain") or row.get("domain") or "",
                         image.get("thumbnail_url"))["thumbnail_url"]
    return dict(library_type=kind, asset_id=row["id"], media_id=media_id, name=name, subject=subject,
                label=label, image_url=url, thumbnail_url=thumb)


def load_library(data, fetch):
    """Read each project library once, including kinds unused in this episode."""
    images, errors, groups = {}, {}, {}
    scoped = data.get("supports_reference_edit") is True
    for kind, subject in SUBJECTS.items():
        query = dict(project_id=data["project_id"], library_type=kind)
        if scoped:
            query["storyboard_only"] = 1
        try:
            rows = list(pages(fetch, "asset image-list", query, subject + "List", subject + "Count"))
            groups[kind] = rows
            for row in rows:
                if (row.get("state") != 1 or type(row.get("id")) is not int or row["id"] <= 0
                        or (not scoped and row.get("ai_project_id") != data["project_id"])):
                    continue
                for image in row.get("media_list") or []:
                    item = library_image(kind, row, image)
                    if item:
                        images[kind, row["id"], item["media_id"]] = item
        except (KeyError, ValueError, TypeError, AttributeError, OSError):
            groups.setdefault(kind, [])
            errors[KINDS[kind]] = "项目" + KINDS[kind] + "图库加载失败，请重新查询分镜。"
    counts = Counter((i["library_type"], i["name"]) for i in images.values())
    index = Counter()
    for image in images.values():
        key = image["library_type"], image["name"]
        index[key] += 1
        image["version"] = f"版本 {index[key]}/{counts[key]}" if counts[key] > 1 else ""
    data.update(library=list(images.values()), library_errors=errors)
    return groups


def identity(ref):
    return [ref[k] for k in ("library_type", "asset_id", "media_id", "name")]


def locked(ref):
    return ref["library_type"] == 4 or ref.get("purpose") == "blocking" or ref["name"].startswith("站位图-")


def selection_snapshot(data):
    return {
        "choices": [identity(ref) for ref in data["library"]],
        "shots": {str(shot["id"]): {
            "revision": shot["revision"],
            "refs": [identity(r) for r in shot["assets"]],
            "uploads": [[r.get("file_key"), r["name"]] for r in shot["assets"] if r["library_type"] == 4],
            "locked": [i for i, r in enumerate(shot["assets"], 1) if locked(r) and r["library_type"] != 4],
        } for shot in data["shots"] if not shot["note"] and shot["sync_status"] not in ("pending", "pushed")},
    }


def validate_selections(changes, snapshot):
    """Retain references by original position and admit new images only from this card."""
    expected = {}
    choices = {tuple(i) for i in snapshot["choices"]}
    for item in changes:
        if "references" not in item:
            continue
        if type(item.get("id")) is not int:
            raise Failure("分镜编号无效", 400)
        shot = snapshot["shots"].get(str(item.get("id")))
        if not shot or item.get("revision") != shot["revision"]:
            raise Failure("分镜卡片或版本已变化，请重新查询")
        if not isinstance(item["references"], list):
            raise Failure("分镜参考图须使用数组", 400)
        kept, selected = set(), []
        for ref in item["references"]:
            if not isinstance(ref, dict):
                raise Failure("分镜参考图格式错误", 400)
            if set(ref) == {"reference_index"}:
                pos = ref["reference_index"]
                if (type(pos) is not int or not 1 <= pos <= len(shot["refs"])
                        or pos in kept or shot["refs"][pos - 1][0] == 4):
                    raise Failure("原分镜参考图序号无效")
                kept.add(pos)
                selected.append(shot["refs"][pos - 1])
            elif set(ref) == {"library_type", "asset_id", "media_id", "name"}:
                target = identity(ref)
                if (not all(type(v) is int for v in target[:3]) or not isinstance(target[3], str)
                        or tuple(target) not in choices):
                    raise Failure("所选图片不在当前项目的对应图库中，请刷新后重新选择")
                selected.append(target)
            else:
                raise Failure("分镜参考图字段错误", 400)
        if not kept.issuperset(shot["locked"]):
            raise Failure("不能移除分镜站位图")
        uploads = shot.get("uploads", [[None, r[3]] for r in shot["refs"] if r[0] == 4])
        removed = item.get("remove_uploads", [])
        if not isinstance(removed, list):
            raise Failure("移除的上传图片须使用列表", 400)
        names = [r[3] for r in selected] + [name for key, name in uploads if key not in removed]
        media = [r[2] for r in selected if r[2]]
        if len(names) != len(set(names)) or len(media) != len(set(media)):
            raise Failure("同一分镜不能重复引用图片或使用重名参考图")
        expected[item["id"]] = selected
    return expected
