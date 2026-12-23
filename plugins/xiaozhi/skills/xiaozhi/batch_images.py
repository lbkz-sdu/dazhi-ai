"""List project drafts, prepare one confirmed scope, then submit one image per selected asset or character appearance."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import uuid

HERE = Path(__file__).resolve().parent
CLI = HERE / "bin" / "lbkz-ai"
TYPES = {1: "角色定妆照", 2: "场景图", 3: "道具图"}


class RequestError(RuntimeError):
    def __init__(self, reply):
        super().__init__(reply.get("message") or "CLI 请求失败")
        self.code = reply.get("code")
        details = reply["data"] if isinstance(reply.get("data"), dict) else {}
        self.batch_key = details.get("ai_batch_key")
        self.callback = details.get("call_back_info")


def call(*args):
    process = subprocess.run([sys.executable, str(CLI), *map(str, args)],
                             capture_output=True, encoding="utf-8")
    reply = json.loads(process.stdout)
    if process.returncode or reply.get("code") != 200:
        raise RequestError(reply)
    return reply["data"]


def appearance_items(row):
    appearances = row.get("appearances", [])
    if len(appearances) != int(row.get("appearance_count", len(appearances))):
        raise ValueError("角色造型清单不完整，请重新查询")
    fields = ("variant_id", "outfit_number", "label")
    counts = {field: Counter(ap.get(field) for ap in appearances) for field in fields}
    character = row["alias"] or row["name"] or f"草稿 #{row['id']}"
    for index, ap in enumerate(appearances, 1):
        match = {}
        for field in fields:
            value = ap.get(field)
            if not value or counts[field][value] != 1:
                continue
            if field == "outfit_number" and value <= 0:
                continue
            if isinstance(value, str) and (not value.strip() or value != value.strip()):
                continue
            match = {field: value}
            break
        label = ap.get("label") or f"造型 {index}"
        name = label if label.startswith(character + "-") else f"{character}-{label}"
        prompt = ap.get("image_prompt") or ""
        item = dict(name=name, library_type=1, draft_id=int(row["id"]), target="appearance",
                    match=match, ready=bool(match and prompt.strip()))
        if not item["ready"]:
            item["reason"] = "缺少造型提示词" if match else "缺少可唯一匹配的造型标识"
        yield f"1:{row['id']}:outfit:{index}", item, prompt, ap.get("episode_numbers", [])


def target_args(row):
    args = ["--library-type", row["library_type"], "--draft-id", row["draft_id"]]
    if row["library_type"] == 1:
        args.extend(["--target", row.get("target", "face")])
    if row.get("target") == "appearance":
        args.extend(["--match", json.dumps(row["match"], ensure_ascii=False)])
    return args


def list_items(project, kinds, content=None):
    fingerprints = {}
    items = {}
    batch = None
    for kind in dict.fromkeys(kinds):
        page = 1
        seen = set()
        while True:
            data = call("asset", "draft-list", "--project-id", project, "--library-type", kind,
                        "--page-size", 100, "--page", page)
            if not data["ai_auto_batch_key"] or (batch and data["ai_auto_batch_key"] != batch):
                raise ValueError("读取期间剧本批次发生变化，请重新获取清单")
            batch = data["ai_auto_batch_key"]
            rows = data["list"]
            if kind == 2:
                rows = [(dict(leaf, scene_path=[l1["location_l1"], l2["location_l2"], leaf.get("atmosphere", "")]),
                         " / ".join(filter(None, [l1["location_l1"], l2["location_l2"],
                                                         leaf["location_l3"] or leaf["alias"]])))
                        for l1 in rows for l2 in l1["children"] for leaf in l2["children"]]
            else:
                rows = [(row, row["name"] or row["alias"]) for row in rows]
            before = len(seen)
            for row, name in rows:
                draft = int(row["id"])
                if draft <= 0:
                    raise ValueError("草稿 ID 无效")
                seen.add(draft)
                fingerprints[f"{kind}:{draft}"] = hashlib.sha256(row["image_prompt"].encode()).hexdigest()
                items[f"{kind}:{draft}"] = dict(name=name or f"草稿 #{draft}", library_type=kind,
                                                draft_id=draft, ready=bool(row["image_prompt"].strip()))
                if content is not None:
                    content[f"{kind}:{draft}"] = dict(prompt=row["image_prompt"], references=[],
                                                      episode_numbers=row.get("episode_numbers", []))
                    if kind == 2:
                        content[f"{kind}:{draft}"]["scene_path"] = row["scene_path"]
                if kind == 1:
                    for key, item, prompt, episodes in appearance_items(row):
                        if content is not None:
                            content[key] = dict(prompt=prompt, episode_numbers=episodes, references=[{
                                "source": "character_face", "draft_id": draft, "asset_id": row.get("asset_id"),
                                "name": name,
                            }])
                        items[key] = item
                        fingerprints[key] = hashlib.sha256(prompt.encode()).hexdigest()
            if len(seen) == int(data["total"]):
                break
            if kind == 2 or len(seen) == before or len(seen) > int(data["total"]):
                raise ValueError("资产清单不完整或已变化，请重新查询")
            page += 1
    return batch, items, fingerprints


def save(path, data):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as stream:
        try:
            json.dump(data, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(stream.name, path)
        finally:
            Path(stream.name).unlink(missing_ok=True)


def prepare(args, plan, path, project_name="当前项目"):
    if plan.get("results"):
        raise ValueError("本批已有提交记录，请查看结果")
    keys = [key for key, row in plan["items"].items() if row["ready"]] if args.all else list(dict.fromkeys(args.items))
    if not keys or any(k not in plan["items"] or not plan["items"][k]["ready"] for k in keys):
        raise ValueError("请确认清单中的可生成条目")
    first = plan["items"][keys[0]]
    preview = call("image", "generate-asset", "--preview", "--project-id", plan["project"],
                   *target_args(first))
    counts = [(label, sum(plan["items"][k]["library_type"] == kind for k in keys))
              for kind, label in TYPES.items()]
    summary = "、".join(f"{label} {n} 张" for label, n in counts if n)
    if first.get("target") == "appearance":
        summary = f"角色造型图 {len(keys)} 张 · {first['name']}" + (" 等" if len(keys) > 1 else "")
    preview["parameters"].update({k: v for k, v in vars(args).items()
                                  if k in ("model_id", "resolution", "aspect_ratio") and v is not None})
    sys.path.insert(0, str(HERE / "cli"))
    from generation_picker import write_chat_picker
    preview["project_name"] = project_name
    card = write_chat_picker(args.chat_picker, preview, 1, summary)["data"]
    plan.update(selection=keys, picker_id=card["picker_id"], sizes=preview["resolutions_by_model"])
    save(path, plan)
    return card


def submit(args, plan, path):
    if args.picker_id != plan.get("picker_id"):
        raise ValueError("选择器与当前已确认清单不匹配")
    sizes = plan["sizes"].get(str(args.model_id))
    if sizes is None or (sizes and args.resolution not in sizes) or not args.resolution.strip() or not args.aspect_ratio.strip():
        raise ValueError("图片参数与选择器不匹配")
    settings = [args.model_id, args.resolution, args.aspect_ratio]
    if plan.get("settings", settings) != settings:
        raise ValueError("本批已使用其他参数")
    plan["settings"] = settings
    results = plan.setdefault("results", {})
    pending = [k for k in plan["selection"] if k not in results]
    if pending and results and not args.resume:
        return {"results": results, "remaining": pending, "message": "本批上次中断，请先核实记录，确认后使用 --resume 继续未提交项"}
    if pending:
        kinds = [plan["items"][k]["library_type"] for k in pending]
        source, current, fingerprints = list_items(plan["project"], kinds)
        if source != plan["source"] or any(current.get(k) != plan["items"][k] or
                                           fingerprints.get(k) != plan["fingerprints"][k] for k in pending):
            raise ValueError("待生成草稿或提示词已变更，请重新列举并确认剩余条目")
    for key in pending:
        row = plan["items"][key]
        # Reserve before POST: a lost response or interrupted process may already have incurred a charge.
        results[key] = {"state": "待核实"}
        save(path, plan)
        try:
            data = call("image", "generate-asset", "--confirm", "--project-id", plan["project"],
                        *target_args(row), "--model-id", args.model_id, "--resolution", args.resolution,
                        "--aspect-ratio", args.aspect_ratio)
            if not data.get("ai_batch_key"):
                raise ValueError("提交结果缺少生成批次号")
            results[key] = {"state": "已提交", "ai_batch_key": data["ai_batch_key"]}
        except (RuntimeError, OSError, ValueError, TypeError, AttributeError) as error:
            if (row.get("target") == "appearance" and isinstance(error, RequestError)
                    and error.code == 409 and not error.batch_key and "定妆脸未生成成功" in str(error)):
                # The service rejects this before generation. A reviewed resume can retry it.
                del results[key]
                save(path, plan)
                return {"results": results, "remaining": [k for k in plan["selection"] if k not in results],
                        "blocked_item": key, "message": str(error)}
            results[key]["message"] = str(error)
            if isinstance(error, RequestError):
                results[key]["code"] = error.code
                if error.batch_key:
                    results[key]["ai_batch_key"] = error.batch_key
                if error.callback is not None:
                    results[key]["call_back_info"] = error.callback
            save(path, plan)
            break
        save(path, plan)
    return {"results": results, "remaining": [k for k in plan["selection"] if k not in results]}


def main():
    if sys.platform == "win32":
        raise ValueError("请在 WSL 中运行小吱批量任务。")
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    listing = sub.add_parser("list")
    listing.add_argument("--project-id", type=int, required=True)
    listing.add_argument("--types", type=int, choices=TYPES, nargs="+", required=True)
    listing.add_argument("--chat-picker", type=Path, help="在对话中按资产展示生图提示词")
    listing.add_argument("--items", nargs="+", help="只核对指定条目")
    picker = sub.add_parser("settings")
    scope = picker.add_mutually_exclusive_group(required=True)
    scope.add_argument("--all", action="store_true")
    scope.add_argument("--items", nargs="+")
    picker.add_argument("--chat-picker", type=Path, required=True)
    send = sub.add_parser("submit")
    send.add_argument("--picker-id", required=True)
    send.add_argument("--resume", action="store_true", help="Continue untouched items after reviewing an interrupted batch")
    send.add_argument("--confirm", action="store_true", required=True)
    for cmd in (picker, send):
        cmd.add_argument("--model-id", type=int, required=cmd is send)
        cmd.add_argument("--resolution", required=cmd is send)
        cmd.add_argument("--aspect-ratio", required=cmd is send)
    for cmd in (picker, send, sub.add_parser("status")):
        cmd.add_argument("--batch", type=uuid.UUID, required=True)
    args = parser.parse_args()
    client = runpy.run_path(str(CLI))
    session = client["read_session"]()
    owner = hashlib.sha256((session["base_url"] + "/" + session["open_token"]).encode()).hexdigest()
    directory = client["session_path"]().parent / "image-batches"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if args.action == "list":
        content = {}
        source, items, fingerprints = list_items(args.project_id, args.types, content)
        if args.items:
            if any(key not in items for key in args.items):
                raise ValueError("指定条目不在当前草稿清单中，请重新核对")
            selected = set(args.items)
            items = {key: row for key, row in items.items() if key in selected}
        response = dict(project_id=args.project_id, items={k: {**row, **content[k]} for k, row in items.items()},
                        submitted=False)
        for is_appearance, field in [(False, "batch"), (True, "appearance_batch")]:
            group = {k: row for k, row in items.items() if (row.get("target") == "appearance") == is_appearance}
            if not group and is_appearance:
                continue
            batch = str(uuid.uuid4())
            save(directory / batch, dict(owner=owner, project=args.project_id, source=source,
                                         items=group, fingerprints={k: fingerprints[k] for k in group}))
            response[field] = batch
        if args.chat_picker:
            sys.path.insert(0, str(HERE / "cli"))
            from prompt_review import write_prompt_review
            response["project_name"] = client["project_display_name"](args.project_id, session=session)
            response.update(write_prompt_review(args.chat_picker, response["items"], args.types, response["project_name"]))
        return response
    path = directory / str(args.batch)
    import fcntl
    with path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        plan = json.loads(path.read_text(encoding="utf-8"))
        if plan["owner"] != owner:
            raise ValueError("登录会话已变更，请重新核对项目和未提交清单")
        if args.action == "status":
            return {"project_id": plan["project"], "selection": plan.get("selection", []),
                    "items": plan["items"], "results": plan.get("results", {})}
        if args.action == "settings":
            return prepare(args, plan, path, client["project_display_name"](plan["project"], session=session))
        return submit(args, plan, path)


if __name__ == "__main__":
    try:
        print(json.dumps(main(), ensure_ascii=False))
    except Exception as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False))
        sys.exit(1)
