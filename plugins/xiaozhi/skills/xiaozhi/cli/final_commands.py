"""Project finals: visible local commands over the authenticated CLI API."""

import hashlib
import json
import os
import re
import secrets
import time
from collections import Counter
from pathlib import Path

import final_batch
import final_video
from final_catalog import (
    FOLDERS,
    LANGUAGES,
    Catalog,
    delivery,
    ids,
    metrics,
    order,
    ready,
)
from final_files import audio_files, export_files, upload, upload_plan

PAID = {
    "auto-bgm": "reference_video",
    "compose": "multi_track_edit",
    "dub": "dubbing",
    "text-audio": "text",
    "reference-audio": "reference_audio",
    "reference-video": "reference_video",
    "separate": "separation",
    "audio-edit": "audio_edit",
}
VERSION_ACTIONS = {"inherit", "move", "remove", "seal", "finalize"}
UPLOADS = {"watermark-upload", "upload", "upload-asset", "audio-upload", "upload-retry"}
WRITES = (
    UPLOADS
    | set(final_video.ACTIONS)
    | set(PAID)
    | VERSION_ACTIONS
    | {
        "bind",
        "share",
        "retry",
        "cancel",
        "delete",
        "apply-bgm",
        "mix",
        "update",
        "associate",
        "episode-create",
    }
)
PARENT = "ai_project_final_video_id"
RANGE = "episodes"
TARGET = "episodes video_id:int"
AUDIO_OUTPUT = "format sample_rate:int"
SOUND = AUDIO_OUTPUT + " loudness_rate:int pitch_rate:int speech_rate:int"
TRACK = "audio_id:int media_id:int"
TITLES = {}
# Open 只按接口分组，菜单中的操作可以共用同一个批次接口。
FEATURE_GROUPS = ("final_library", "final_production")


def register(commands):
    # Keep transport-only routes out of the user-facing parser.
    for name in list(commands):
        if name.startswith("final "):
            del commands[name]

    def add(key, title, sources, fields=""):
        if key in ("auto-bgm", "apply-bgm", "compose", "dub", "quote", "seal", "finalize", "applied"):
            sources += " episodes"
        if key in PAID or key in ("retry", "quote"):
            sources += " balance"
        if key in final_batch.BATCH:
            sources += " batches batch-plan batch-submit"
        if (
            key
            in (
                "list",
                "check",
                "export",
                "detail",
                "audio-list",
                "audio-export",
                "bind",
                "quote",
                "compose",
                "dub",
                "auto-bgm",
                "apply-bgm",
                "applied",
                "delete",
                "update",
                "mix",
            )
            or key in PAID
        ):
            sources += " sources"
        if key in ("status", "wait"):
            sources += " batches"
            fields += " batch_id"
        if key in (
            "list",
            "audio-list",
            "audio-export",
            "check",
            "export",
            "dub",
            "auto-bgm",
            "apply-bgm",
            "compose",
            "quote",
            "applied",
        ):
            fields += " version:int"
        if key in ("list", "check", "export", "dub", "compose", "quote", "applied", "apply-bgm", "auto-bgm"):
            fields += " folder"
        if key in ("list", "check", "export"):
            fields += " language"
        if key in ("list", "audio-list"):
            fields += " status"
        if key in ("list", "export", "dub", "auto-bgm", "apply-bgm", "compose", "quote"):
            fields += " source_ids:json ids:json"
        if key in ("compose", "quote"):
            fields += " audio_id:int media_id:int"
        TITLES[key] = title
        args = {"project_id": "int"}
        for term in fields.split():
            field, _, rule = term.partition(":")
            args[field] = rule or "string"
        if key in WRITES:
            args["confirm_card"] = "string"
        deps = ["final " + s for s in dict.fromkeys(sources.split())]
        if key in ("status", "wait", "audio-edit"):
            deps.append("audio status")
        commands["final " + key] = {
            "sources": deps,
            "summary": title,
            "args": args,
            "required": ["project_id"],
        }

    add("folders", "成片目录", "sources records", "version:int")
    add("watermarks", "公共水印", "watermarks", "groups:json")
    add("watermark-upload", "上传公共水印", "watermarks sign", "file")
    for key, params in (
        ("stitch", ""),
        ("transcode", ""),
        ("watermark", "watermark_name watermark_url opacity:int"),
    ):
        deps = "sources records video-batches " + ("watermarks" if key == "watermark" else "balance")
        add(
            key,
            final_video.LABELS[final_video.ACTIONS[key]],
            deps,
            "version:int folder episodes source_ids:json ids:json groups:json names:json " + params,
        )
    add("versions", "原片文件夹与终稿", "sources")
    add("bind", "关联原片供编辑", "records create", "source_id:int")
    add("languages", "翻配语言", "records")
    add(
        "upload-asset",
        "高级 · 上传独立编辑素材",
        "episodes episode-create sign create",
        "dir file episode:int auto_episode:flag",
    )
    add(
        "upload-retry",
        "重试未登记的上传",
        "sources episodes episode-create source-sign source-save sign create",
        "run_id",
    )
    add("inherit", "继承上一版原片", "sources source-change", "version:int folder_name episodes")
    add("move", "修改未封版原片集号", "sources source-change", "source_id:int episode:int version:int")
    add("remove", "移除未封版原片记录", "sources source-change", "source_id:int version:int")
    add("seal", "封存上传版本", "sources seal", "version:int episodes")
    add("finalize", "确认整版终稿", "sources finalize", "version:int episodes")
    add(
        "share",
        "分享",
        "sources share",
        "folder version:int language expires_in:int password download_limit:int",
    )
    add("batches", "本人近期批次或项目活动任务", "batches", "active:flag")
    add("cancel", "取消排队任务", "batches batch-cancel", "batch_id indexes:json")
    add("retry", "重试失败或已取消项", "sources records", "batch_id indexes:json")
    add(
        "audio-export",
        "下载音轨",
        "records",
        "episodes video_id:int audio_ids:json media_id:int output_dir zip:flag preview:flag all_versions:flag",
    )
    add("applied", "查询已使用该 BGM 的视频", "records", "episodes " + TRACK)
    add("episodes", "项目分集", "episodes")
    add("episode-create", "新增分集", "episodes episode-create", RANGE)
    add("list", "项目成片", "records", "episodes keyword")
    add("detail", "视频与音轨详情", "records", "video_id:int source_id:int")
    add("audio-list", "成片音频", "records", TARGET + " keyword")
    add("assets", "项目素材", "assets", "kind keyword")
    add("check", "成片检查", "episodes records", RANGE)
    add(
        "upload",
        "上传成片",
        "sources episodes episode-create source-sign source-save",
        "dir file episode:int auto_episode:flag version:int folder_name replace:flag",
    )
    add("audio-upload", "上传音频", "sign create", "file video_id:int")
    add("associate", "关联项目素材", "create episodes", "kind media_id:int episode:int video_id:int name")
    add(
        "update",
        "维护成片信息",
        "records update episodes",
        "kind id:int name remark sequence:int state:int history:int episode:int",
    )
    add("delete", "删除记录及关联音轨", "records delete", "kind id:int")
    add("mix", "保存多轨时间轴", "records update", "video_id:int clips:json original_audio:json mix_version")
    add("apply-bgm", "设置音频", "records update", RANGE + " " + TRACK)
    add(
        "export",
        "导出视频",
        "records episodes",
        "episodes output_dir zip:flag preview:flag latest:flag fallback_source:flag",
    )
    add("quote", "合成询价", "records quote", TARGET)
    add("status", "生成任务进度", "status", "ai_batch_key run_id")
    add("wait", "等待生成完成", "status", "ai_batch_key run_id timeout:int interval:int")
    for key, title, fields in [
        ("auto-bgm", "生成 BGM", RANGE + " prompt " + SOUND),
        ("compose", "多轨合成", TARGET),
        (
            "dub",
            "视频翻配",
            TARGET + " language enhancement glossary subtitle subtitles:json " + AUDIO_OUTPUT,
        ),
        ("text-audio", "文生音频", "video_id:int prompt duration:int " + SOUND),
        (
            "reference-audio",
            "人声参考",
            "video_id:int prompt audio_media_id:json image_media_id:int " + SOUND,
        ),
        ("reference-video", "视频参考生成", "video_id:int prompt audio_media_id:json " + SOUND),
        ("separate", "音频分轨", "video_id:int prompt media_id:int " + AUDIO_OUTPUT),
        ("audio-edit", "编辑成片对白", "video_id:int edits:json " + TRACK),
    ]:
        endpoint = "edit" if key == "audio-edit" else "generate"
        add(key, title, "records estimate " + endpoint, fields + " name" if key != "audio-edit" else fields)


def public_features(features, commands):
    """Only list parser actions backed by the current account's authorized routes."""
    if not all(isinstance(f, dict) and isinstance(f.get("commands"), list) for f in features):
        return
    allowed = {cmd for f in features for cmd in f["commands"]}
    groups = {f.get("key"): f for f in features if f.get("key") in FEATURE_GROUPS}
    if not groups:
        return
    production = set(PAID) | set(final_video.ACTIONS) | {
        "retry", "cancel", "batches", "languages", "applied", "quote", "status", "wait", "mix", "apply-bgm",
    }
    first = next(iter(groups.values()))
    for group in groups.values():
        group["commands"] = []
    for name, spec in commands.items():
        if not name.startswith("final ") or not set(spec["sources"]) <= allowed:
            continue
        # 旧版或受限账号可能只返回一个分组。与 schema 一致，只按实际依赖判断可用性。
        key = "final_production" if name.split()[1] in production else "final_library"
        group = groups.get(key, first)
        group["commands"].append(name)


def menu_rows(features):
    """将已按接口权限筛选的成片命令展开为操作行，保留其他功能的顺序。"""
    if not all(isinstance(f, dict) and isinstance(f.get("commands"), list) for f in features):
        return features
    finals = [f for f in features if f.get("key") in FEATURE_GROUPS]
    if not finals:
        return features

    # 旧版 Open 只返回两组授权。随包文案只补名称和说明，不会补齐缺少的命令。
    labels = json.loads(Path(__file__).with_name("final_menu.json").read_text(encoding="utf-8"))
    rows = {}
    for group in finals:
        entries = group.get("entries")
        for name in group["commands"]:
            if name not in labels:
                continue
            # 服务端只能覆盖名称和说明，不能用展示字段增补命令或覆盖操作标识。
            label = labels[name].copy()
            entry = entries.get(name) if isinstance(entries, dict) else None
            if isinstance(entry, dict):
                for field in ("name", "description"):
                    # 旧 Open 的菜单仍可能宣传已下线的转码选项。该操作说明以随包命令为准。
                    if name == "final transcode" and field == "description":
                        continue
                    value = entry.get(field)
                    if isinstance(value, str) and value.strip():
                        label[field] = value
            rows[name] = dict(label, key=name.replace(" ", "_").replace("-", "_"), commands=[name])

    # 辅助命令随所属操作展示。只有辅助权限时保留独立入口，避免误报可执行主操作。
    related = {
        "final upload": {"upload-asset", "upload-retry", "episode-create", "inherit"},
        "final watermark": {"watermarks", "watermark-upload"},
        "final dub": {"languages"},
        "final apply-bgm": {"applied", "audio-upload", "audio-list", "audio-export"},
    }
    fallback = {
        "final_library": ("final folders", "成片版本与素材管理"),
        "final_production": ("final apply-bgm", "音轨与任务管理"),
    }
    extra = []
    for group in finals:
        target, title = fallback[group["key"]]
        remaining = []
        for name in group["commands"]:
            if name in rows:
                continue
            action = name.split()[1]
            parent = next((k for k, actions in related.items() if action in actions and k in rows), target)
            if parent in rows:
                rows[parent]["commands"].append(name)
            else:
                remaining.append(name)
        if remaining:
            extra.append(dict(key=group["key"], name=title, commands=remaining,
                              description="、".join(TITLES[n.split()[1]] for n in remaining) + "。"))

    # 在原成片菜单位置一次性插入，禁止把拼接和转码等共享接口的操作合并。
    index = features.index(finals[0])
    ordered = [rows[name] for name in labels if name in rows]
    return features[:index] + ordered + extra + [
        f for f in features[index:] if f.get("key") not in FEATURE_GROUPS
    ]


def options(parser, spec, read_json):
    parser.add_argument("--chat-picker", type=Path, help="保存可视化卡片的目录")
    for key, rule in spec["args"].items():
        flag = "--" + key.replace("_", "-")
        if rule == "flag":
            parser.add_argument(flag, action="store_true", default=None)
        else:
            parser.add_argument(
                flag, type={"int": int, "float": float, "json": read_json}.get(rule, str), help=rule
            )


def need(p, *names):
    for key in names:
        if key not in p or p[key] is None or p[key] == "":
            raise ValueError("请提供 --" + key.replace("_", "-"))


def orders(s):
    if not s or s == "all":
        return []
    result = set()
    for part in s.split(","):
        if not re.fullmatch(r"[1-9]\d{0,3}(-[1-9]\d{0,3})?", part):
            raise ValueError("集数请使用 1-5,8 或 all")
        a, b = int(part.split("-")[0]), int(part.split("-")[-1])
        if a > b:
            raise ValueError("集数范围无效")
        result.update(range(a, b + 1))
    return sorted(result)


def summary(v):
    return {
        k: v[k]
        for k in (
            "id",
            "curtain_order",
            "storyboard_alias",
            "duration",
            "version",
            "folder_name",
            "folder_names",
            "project_video_id",
            "folder",
            "language",
            "title",
            "file",
            "size",
        )
        if k in v
    }


def index_episodes(rows):
    result = {}
    for row in rows:
        n = order(row)
        if n and n in result:
            raise ValueError(f"第 {n} 集有多个同号分集，请先处理")
        if n:
            result[n] = int(row["id"])
    return result


def generation(key, p, v):
    body = {PARENT: v["id"], "action": PAID[key]}
    if key == "audio-edit":
        need(p, "audio_id", "media_id", "edits")
        return dict(body, final_audio_id=p["audio_id"], media_id=p["media_id"], edits=p["edits"])
    if p.get("episodes") and v.get("folder") in ("source", "legacy") and v.get("curtain_id"):
        body["final_episode"] = v["curtain_id"]
    if "name" in p:
        body["storyboard_alias"] = p["name"]
    if key == "compose":
        mix = v["final_mix"]
        if not mix["clips"]:
            raise ValueError("未配置音轨")
        return dict(
            body,
            original_audio=mix["original_audio"],
            mix_version=v["mix_version"],
            clips=[{"media_id": c["media_id"], "start_ms": c["start_ms"]} for c in mix["clips"]],
        )
    need(p, "prompt")
    body["prompt"] = p["prompt"]
    if key == "text-audio":
        need(p, "duration")
    if key == "separate":
        need(p, "media_id")
        body["audio_media_id"] = [p["media_id"]]
    body.update({k: p[k] for k in ("duration", "audio_media_id", "image_media_id") if k in p})
    audio = final_batch.audio_config(key, p)
    if audio:
        body["audio_config"] = audio
    body["output_format"] = p.get("format", "mp3")
    return body


def mix_body(p, v):
    need(p, "mix_version", "clips", "original_audio")
    if p["mix_version"] != v["mix_version"]:
        raise ValueError("时间轴已变化，请重新查看详情")
    clips, original = p["clips"], p["original_audio"]
    if type(original) is not bool or not isinstance(clips, list) or len(clips) > 16:
        raise ValueError("需要原声布尔值和最多 16 条音轨")
    for c in clips:
        if not isinstance(c, dict):
            raise ValueError("音轨格式错误")
        need(c, "audio_id", "media_id", "start_ms")
        if (
            any(type(c[k]) is not int or c[k] < 1 for k in ("media_id", "audio_id"))
            or type(c["start_ms"]) is not int
            or not 0 <= c["start_ms"] <= 2147483647
            or type(c.get("bgm", False)) is not bool
        ):
            raise ValueError("音轨编号、起点或 BGM 标记无效")
    if sum(bool(c.get("bgm")) for c in clips) > 1:
        raise ValueError("最多一条 BGM")
    data = {
        "kind": "video",
        "id": v["id"],
        "mix_version": v["mix_version"],
        "final_mix": {"original_audio": original, "clips": clips},
    }
    return data


class Failure(ValueError):
    def __init__(self, message, key=None, code=400):
        super().__init__(message)
        self.batch = key
        self.code = code


class Finals:
    def __init__(self, project, send, folder, session, can_read_folders=False):
        self.can_read_folders = can_read_folders
        self.project = project
        self.send = send
        self.folder = folder
        self.binding = hashlib.sha256((session["base_url"] + session["open_token"]).encode()).hexdigest()

    def api(self, endpoint, **values):
        name = "final " + endpoint
        if endpoint == "audio-status":
            name = "audio status"
        else:
            values["project_id"] = self.project
        result = self.send(name, values)
        data = result.get("data") or {}
        if result["code"] != 200:
            batch = data.get("ai_batch_key") if isinstance(data, dict) else None
            raise Failure(result.get("message") or "请求失败", batch, result["code"])
        if not isinstance(data, dict):
            raise Failure("成片响应格式无效", code=502)
        return data

    def pages(self, endpoint="records", **params):
        rows = []
        seen = set()
        page = 1
        while True:
            data = self.api(endpoint, page=page, page_size=100, **params)
            for row in data["list"]:
                identity = row.get("id") or row.get("media_id")
                if identity in seen:
                    raise Failure("分页期间记录发生变化，请刷新")
                seen.add(identity)
                rows.append(row)
            if len(rows) >= int(data["total"]):
                return rows
            if not data["list"]:
                raise Failure("列表已变化，请刷新")
            page += 1

    def one(self, kind, rid):
        rows = self.pages(kind=kind, id=rid)
        if len(rows) != 1:
            raise Failure("记录不存在")
        return rows[0]

    def run(self, key, p):
        if "confirm_card" in p:
            if len(p) != 1:
                raise ValueError("确认时仅传项目和原卡编号")
            return self.commit(key, p["confirm_card"])
        selected = orders(p.get("episodes"))
        kind = p.get("kind", "video")
        if kind not in ("video", "audio"):
            raise ValueError("kind 可选 video、audio")
        if key in ("status", "wait"):
            if sum(bool(p.get(k)) for k in ("run_id", "batch_id", "ai_batch_key")) != 1:
                raise ValueError("请输入一种运行编号、服务端批次号或单条任务号")
            return final_batch.poll(self, key, p) if p.get("batch_id") else self.poll(key, p)
        if key == "batches":
            reply = self.api("batches", **({"active": 1} if p.get("active") else {}))
            return {"items": reply.get("items", reply.get("list", []))}
        if key in ("cancel", "retry"):
            need(p, "batch_id", "indexes")
            indexes = ids(p["indexes"], 0)
            if key == "retry":
                return final_batch.plan(self, key, p, [], [])
            rows = self.api("batches", batch_id=p["batch_id"])["items"]
            queued = {r["index"]: r for r in rows if r["state"] == "queued"}
            if set(indexes) - queued.keys():
                raise ValueError("只能取消仍在排队的项，请核对序号")
            return {
                "items": [
                    {
                        "title": "取消排队",
                        "notes": [f"序号 {i} · 第 {queued[i]['episode']} 集" for i in indexes],
                        "body": dict(p, confirm=True),
                    }
                ]
            }
        if key == "watermarks":
            if "groups" in p and not (
                isinstance(p["groups"], list)
                and len(p["groups"]) == 1
                and isinstance(p["groups"][0], list)
                and 1 <= len(p["groups"][0]) <= 500
                and all(
                    isinstance(v, str) and re.fullmatch(r"(source|video):[1-9]\d*", v) for v in p["groups"][0]
                )
            ):
                raise ValueError("请提供一组有序视频编号")
            return {"items": final_video.watermarks(self), "groups": p.get("groups")}
        if key in final_video.ACTIONS:
            return final_video.plan(self, key, p, selected)
        if key == "languages":
            return {"items": [{"title": f"{title} · {code}"} for code, title in LANGUAGES.items()]}
        if key == "versions":
            cat = Catalog(self, False)
            return {
                "items": cat.version_rows(),
                "metrics": {"原片": len(cat.uploads)},
                "next_version": cat.raw["next_version"],
                "next_folder_name": cat.next_folder_name,
            }
        if key in VERSION_ACTIONS:
            if key in ("seal", "finalize") and not selected:
                selected = sorted(index_episodes(self.pages("episodes")))
            return Catalog(self, False).change(key, p, selected)
        if key == "share":
            folder = p.get("folder")
            if (
                folder not in ("source", "edit", "audio", "dub")
                or ("version" in p) != (folder == "source")
                or ("language" in p and (folder != "dub" or p["language"] not in LANGUAGES))
            ):
                raise ValueError("原片分享必须指定文件夹，生成目录包含所有来源，只有翻配能指定语言")
            cat = Catalog(self, False)
            if folder == "source" and not any(int(v["version"]) == p["version"] for v in cat.uploads):
                raise ValueError("没有可分享的原片文件夹")
            if (p.get("expires_in") and not 60 <= p["expires_in"] <= 94608000) or p.get(
                "download_limit", 0
            ) > 1000000:
                raise ValueError("有效期为 0 或 60–94608000 秒，下载限额最多 1000000")
            if "password" in p and not 4 <= len(p["password"].strip()) <= 128:
                raise ValueError("访问密码需 4–128 位")
            body = dict(p, confirm=True)
            body["folder_type"] = body.pop("folder")
            body.setdefault("expires_in", 604800)
            body.setdefault("download_limit", 0)
            scope = (
                cat.folder_name(p["version"])
                if folder == "source"
                else "所有来源文件夹"
            )
            return {
                "items": [
                    {
                        "title": (FOLDERS[folder] + " · " + scope + " " + p.get("language", "")).strip(),
                        "notes": [
                            "分享整个物理目录，含未展示文件，页面筛选无效",
                            "已设密码" if p.get("password") else "无密码",
                        ],
                        "body": body,
                    }
                ]
            }
        if key == "episodes":
            return {"items": sorted(self.pages("episodes"), key=order)}
        if key == "assets":
            return {
                "kind": kind,
                "items": self.pages(
                    "assets", kind=kind, **({"keyword": p["keyword"]} if p.get("keyword") else {})
                ),
            }
        if key in ("list", "check", "export", "detail", "audio-list", "audio-export", "bind"):
            cat = Catalog(self)
            if key in ("bind", "detail"):
                if bool(p.get("source_id")) == bool(p.get("video_id")):
                    raise ValueError("指定 --source-id 或 --video-id")
                v = cat.videos(
                    {"source_ids": [p["source_id"]]} if p.get("source_id") else {"ids": [p["video_id"]]}, []
                )[0]
                if key == "bind":
                    if v["id"]:
                        return {"items": [dict(summary(v), skip="已关联")]}
                    if not v["editable"]:
                        raise ValueError("原片仅支持预览")
                    return {
                        "items": [
                            dict(
                                summary(v),
                                body=dict(
                                    kind="video",
                                    project_video_id=v["project_video_id"],
                                    source_ref=v["source_ref"],
                                ),
                            )
                        ]
                    }
                if v["id"]:
                    v["tracks"] = self.pages(kind="audio", ai_project_final_video_id=v["id"])
                    v["library"] = cat.audio(self, {}, [])
                return {"items": [v]}
            if key in ("audio-list", "audio-export"):
                if p.get("all_versions") and p.get("version"):
                    raise ValueError("全项目和指定版本不能同时选择")
                version = cat.scoped(
                    p,
                    key == "audio-export"
                    and not p.get("all_versions")
                    and not any(k in p for k in ("audio_ids", "video_id", "media_id")),
                )
                rows = cat.audio(self, p, selected)
                if key == "audio-export":
                    need(p, "output_dir")
                    tracks = audio_files(rows, p)
                    for n in sorted(set(selected) - {order(r) for r in tracks}):
                        tracks.append(dict(curtain_order=n, folder="audio", error="本集没有匹配音轨"))
                    result = export_files(tracks, p)
                    scope = (
                        "本片"
                        if p.get("video_id")
                        else "指定音轨"
                        if p.get("audio_ids") or p.get("media_id")
                        else "指定分集"
                        if selected
                        else "全项目"
                        if p.get("all_versions")
                        else cat.folder_name(version) or "当前目录"
                    )
                    result["metrics"].update(
                        范围=scope,
                        音频记录=len({r["id"] for r in tracks if r.get("media_id")}),
                        音轨=sum(bool(r.get("media_id")) for r in tracks),
                    )
                    return result
                return {
                    "items": rows,
                    "metrics": dict(
                        metrics(rows), 音频记录=len(rows), 音轨=sum(len(r.get("audios") or []) for r in rows)
                    ),
                }
            if key == "check":
                return cat.check(p, selected or [order(e) for e in self.pages("episodes")])
            rows = cat.videos(p, selected, key == "export")
            if key == "export":
                need(p, "output_dir")
                scope = (
                    []
                    if selected or p.get("ids") or p.get("source_ids")
                    else [order(e) for e in self.pages("episodes") if order(e)]
                )
                return export_files(delivery(cat, rows, p, selected, scope), p)
            counts = metrics(rows)
            counts.update(Counter(FOLDERS[r["folder"]] for r in rows))
            return {"items": rows, "metrics": counts}
        if key == "upload-retry":
            need(p, "run_id")
            records = [json.loads(line) for line in self.path(p["run_id"], "run").read_text().splitlines()]
            if (
                not records
                or records[0].get("action") not in UPLOADS
                or records[0].get("project") != self.project
                or records[0].get("binding") != self.binding
            ):
                raise ValueError("上传记录与当前项目或账号不匹配")
            rows = []
            for record in records[1:]:
                if "retry" not in record:
                    continue
                body = record["retry"]
                old = record["result"]
                rows.append(
                    dict(summary(old), file=old["file"], notes=[old["error"], "仅重试未登记文件"], body=body)
                )
            if not rows:
                raise ValueError("没有可重试的文件，登记结果不明确时请先查询目录")
            return {"items": rows}
        if key in UPLOADS:
            return upload_plan(self, key, p)
        if key == "episode-create":
            if not selected:
                raise ValueError("指定要创建的集数")
            existing = index_episodes(self.pages("episodes"))
            return {
                "items": [
                    {
                        "curtain_order": n,
                        **({"skip": "分集已存在"} if n in existing else {"body": {"curtain_order": n}}),
                    }
                    for n in selected
                ]
            }
        if key == "associate":
            need(p, "kind", "media_id")
            if (kind == "audio" and "episode" in p) or (kind == "video" and "video_id" in p):
                raise ValueError("视频按 episode 归集，音频挂在 video_id 下")
            body = {"kind": kind, "media_id": p["media_id"]}
            if kind == "audio":
                need(p, "video_id")
                body[PARENT] = p["video_id"]
            elif "episode" in p:
                body["curtain_id"] = self.episode(p["episode"])
            if "name" in p:
                body["storyboard_alias"] = p["name"]
            return {
                "items": [{"body": body, "notes": ["独立素材，不登记上传版本"] if kind == "video" else []}]
            }
        if key == "audio-edit" and "edits" not in p:
            need(p, "audio_id", "media_id", "video_id")
            audio = self.one("audio", p["audio_id"])
            if int(audio[PARENT]) != p["video_id"] or p["media_id"] not in audio["audio_media_id"]:
                raise ValueError("音轨与所属视频不匹配")
            return {"items": [audio], "editor": p}
        if key in ("delete", "update"):
            need(p, "kind", "id")
            row = self.one(kind, p["id"])
            if kind == "video":
                if (row.get("left_info") or {}).get("project_video_id") and (
                    key == "delete" or "episode" in p
                ):
                    raise ValueError("绑定原片不可删除或移集，请使用版本管理")
            body = {"id": row["id"], "kind": kind}
            item = {**summary(row), "body": body}
            if key == "delete":
                item["affected"] = self.affected(row, kind)
                item["notes"] = ["将软删除此记录及所列音轨，云端素材保留"]
                body["confirm"] = True
            else:
                for src, dst in [
                    ("name", "storyboard_alias"),
                    ("remark", "mark_text"),
                    ("sequence", "sequence"),
                    ("history", "storyboard_his"),
                    ("state", "second_state"),
                ]:
                    if src in p:
                        body[dst] = p[src]
                if "episode" in p:
                    if kind != "video" or len(body) != 2:
                        raise ValueError("请单独移动视频分集")
                    body["curtain_id"] = self.episode(p["episode"])
                    item["notes"] = [f"视频与所属音频移至第 {p['episode']} 集"]
                if len(body) == 2:
                    raise ValueError("未提供修改项")
            return {"items": [item]}
        if (
            int("episodes" in p) + int("video_id" in p) + int("ids" in p or "source_ids" in p)
        ) != 1 and key != "applied":
            raise ValueError("请指定一种目标，集数、视频 ID 或原片 ID")
        if key == "applied":
            need(p, "audio_id", "media_id")
        cat = Catalog(self)
        query = {k: p[k] for k in ("ids", "source_ids", "version", "folder") if k in p}
        if p.get("video_id"):
            query["ids"] = [p["video_id"]]
        rows = cat.videos(query, selected)
        if p.get("episodes") == "all":
            selected = sorted(
                set(index_episodes(self.pages("episodes"))) | {order(v) for v in rows if order(v)}
            )
        if key in ("quote", "compose", "applied") and ("audio_id" in p or "media_id" in p):
            need(p, "audio_id", "media_id")
            rows = [
                v
                for v in rows
                if any(
                    c.get("bgm") and c["audio_id"] == p["audio_id"] and c["media_id"] == p["media_id"]
                    for c in v["final_mix"]["clips"]
                )
            ]
        if key == "applied":
            return {"items": rows}
        counts = Counter(map(order, rows))
        if key in final_batch.ACTIONS:
            if p.get("episodes") and any(v["folder"] == "legacy" and counts[order(v)] > 1 for v in rows):
                raise ValueError("同集有多条独立素材，请用 --ids 指定视频")
            if any(
                v["folder"] not in ("source", "legacy", "edit" if key == "dub" else "source") for v in rows
            ):
                raise ValueError("配乐请选择原片，翻配可选择原片或生成成片")
            return final_batch.plan(self, key, p, rows, set(selected) - set(map(order, rows)))
        items = []
        for v in rows:
            item = summary(v)
            items.append(item)
            try:
                if not v["id"]:
                    raise ValueError("原片尚未绑定，请先执行 final bind")
                if not ready(v) or (counts[order(v)] > 1 and not p.get("ids")):
                    raise ValueError("视频不可用或集数重复")
                if key == "mix":
                    item["body"] = mix_body(p, v)
                elif key == "quote":
                    args = (
                        {"final_episode": v["curtain_id"]}
                        if p.get("episodes") and v["folder"] in ("source", "legacy") and v.get("curtain_id")
                        else {}
                    )
                    item.update(self.api("quote", ai_project_final_video_id=v["id"], **args))
                    item["track_count"] = len(v["final_mix"]["clips"])
                else:
                    body = generation(key, p, v)
                    estimate = self.api("estimate", **body)
                    if key == "audio-edit":
                        del body["action"]
                    item.update(estimate)
                    item["body"] = dict(body, expected_integral=estimate["integral"], confirm=True)
            except (ValueError, OSError) as e:
                item["error"] = str(e)
        for n in sorted(set(selected) - set(map(order, rows))):
            items.append({"curtain_order": n, "skip": "无匹配的可用视频或音轨"})
        data = {
            "items": items,
            "metrics": {"预估积分": sum(i.get("integral", 0) for i in items)}
            if key in PAID or key == "quote"
            else {},
        }
        if key == "quote":
            final_batch.credit(self, data["metrics"]["预估积分"], data["metrics"], strict=False)
        return data

    def episode(self, n):
        episodes = index_episodes(self.pages("episodes"))
        if n not in episodes:
            raise ValueError("目标分集不存在")
        return episodes[n]

    def affected(self, row, kind):
        tracks = [row] if kind == "audio" else self.pages(kind="audio", ai_project_final_video_id=row["id"])
        return [{"audio_id": t["id"], "media_ids": t.get("audio_media_id") or []} for t in tracks]

    def path(self, token, ext):
        if not re.fullmatch("[a-f0-9]{32}", token):
            raise ValueError("无效的操作编号")
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        return self.folder / (token + "." + ext)

    def plan(self, key, data):
        rows = [r for r in data["items"] if "body" in r]
        if rows:
            amount = sum(r.get("integral", 0) for r in rows)
            final_batch.credit(self, amount, data.setdefault("metrics", {}))
            token = secrets.token_hex(16)
            doc = dict(
                project=self.project,
                binding=self.binding,
                action=key,
                items=[
                    {k: v for k, v in row.items() if k not in ("inputs_view", "media_url")} for row in rows
                ],
                batch=data.get("batch"),
                amount=amount,
                created=time.time(),
            )
            with private(self.path(token, "plan")) as f:
                json.dump(doc, f, ensure_ascii=False)
            for row in rows:
                row["body"].pop("password", None)
            if data.get("batch"):
                data["batch"] = {k: v for k, v in data["batch"].items() if k != "items"}
            data.update(confirm_card=token, planned=len(rows))
        return data

    def commit(self, key, token):
        path = self.path(token, "plan")
        journal = self.path(token, "run")
        if journal.exists() or not path.is_file():
            raise ValueError("确认编号不存在或已使用，请按原编号查询")
        doc = json.loads(path.read_text())
        if (
            doc["binding"] != self.binding
            or doc["project"] != self.project
            or key != doc["action"]
            or time.time() - doc["created"] > 3600
        ):
            raise ValueError("确认已过期或项目、账号、操作不匹配")
        final_batch.credit(self, doc.get("amount", 0), {})
        result = {"items": [], "run_id": token}
        if key in final_batch.BATCH and not doc.get("batch"):
            raise ValueError("旧版计划需重新预览")
        if key == "upload" and any("target" not in row["body"] for row in doc["items"]):
            raise ValueError("旧版独立上传计划需用 upload-asset 重新预览")
        if doc.get("batch"):
            payload = doc["batch"]
            # 已签发的旧确认卡可能指定自定义转码设置，不能换成默认设置后直接扣费。
            if payload["action"] == "transcode" and any(v.get("options") for v in payload["items"]):
                raise ValueError("转码设置已更新，请重新选片并预览")
            targets = [v for v in payload["items"] if v.get("project_video_id")]
            if targets:
                current = {int(v["id"]): v["source_ref"] for v in self.api("sources")["video_list"]}
                if any(current.get(v["project_video_id"]) != v["source_ref"] for v in targets):
                    raise ValueError("上传原片已变化，请重新预览")
            video = payload["action"] in final_video.LABELS
            if video and key != "retry":
                final_video.check_active(self, payload)
            active = [] if video else self.api("batches", active=1)["items"]
            if any(
                final_batch.busy(active, payload["action"], {**v, PARENT: v.get(PARENT) or row.get("id")})
                for v, row in zip(payload["items"], doc["items"])
            ):
                raise ValueError("部分目标已在生成中，请重新预览")
            # A single journal entry claims all rows and keeps the original request ID for recovery.
            with private(journal) as f:
                log(f, dict(binding=self.binding, project=self.project, action=key, request_id=token))
                try:
                    accepted = self.api("batch-submit", request_id=token, payload=payload, confirm=True)
                    if not accepted.get("batch_id"):
                        raise ValueError("未收到批次号，请查原运行编号")
                    log(f, accepted)
                    result.update(batch_id=accepted["batch_id"], pending=True, operation=payload["action"])
                    result["items"] = [
                        dict(summary(r), outcome="正在生成中", index=i, batch_id=accepted["batch_id"])
                        for i, r in enumerate(doc["items"])
                    ]
                except (OSError, ValueError) as e:
                    result.update(operation=payload["action"], uncertain=True)
                    result["items"] = [{"error": str(e) + "，请查原运行编号，勿重复提交"}]
                    log(f, result["items"][0])
            path.unlink(missing_ok=True)
            return result
        # Exclusive creation claims the entire plan before the first write. Never replay on timeout.
        with private(journal) as f:
            log(
                f,
                {
                    "binding": self.binding,
                    "project": self.project,
                    "action": key,
                    "planned": [summary(row) for row in doc["items"]],
                },
            )
            for row in doc["items"]:
                body = row.pop("body")
                item = summary(row)
                if key in UPLOADS | {"share"} and row.get("notes"):
                    item["notes"] = row["notes"]
                result["items"].append(item)
                log(f, {"started": item})
                try:
                    if key in UPLOADS:
                        reply = upload(self, body)
                    else:
                        endpoint = {
                            "seal": "seal",
                            "finalize": "finalize",
                            "share": "share",
                            "bind": "create",
                            "inherit": "source-change",
                            "move": "source-change",
                            "remove": "source-change",
                            "cancel": "batch-cancel",
                            "delete": "delete",
                            "associate": "create",
                            "episode-create": "episode-create",
                            "audio-edit": "edit",
                        }.get(key, "generate" if key in PAID else "update")
                        if key == "compose" and "final_episode" not in body:
                            current = self.one("video", body[PARENT])
                            if current["mix_version"] != body["mix_version"]:
                                raise ValueError("时间轴已变化，请刷新后重新询价")
                        if key == "delete":
                            current = self.one(body["kind"], body["id"])
                            if self.affected(current, body["kind"]) != row["affected"] or summary(
                                current
                            ) != summary(row):
                                raise ValueError("删除范围已变化，需重新预览")
                        reply = self.api(endpoint, **body)
                        if key == "cancel" and reply.get("cancelled") != len(body["indexes"]):
                            item.update(reply)
                            raise ValueError("部分任务已出队，请重新查询批次")
                    if key == "share" and not reply.get("share_url"):
                        raise ValueError("未收到分享链接，请核实分享结果")
                    if key in PAID and not reply.get("ai_batch_key"):
                        raise ValueError("未取得批次号，请查询记录，勿重复提交")
                    if "id" in item:
                        item["source_id"] = item.pop("id")
                    item.update(reply)
                    item["outcome"] = "已提交" if key in PAID else "已完成"
                except (ValueError, OSError) as e:
                    item["error"] = str(e)
                    if getattr(e, "batch", None):
                        item["ai_batch_key"] = e.batch
                entry = {"result": item}
                if key in UPLOADS and item.get("error") and not body.pop("_registering", False):
                    entry["retry"] = body
                    result["retry_upload"] = True
                log(f, entry)
        try:
            path.unlink(missing_ok=True)
        except OSError:
            result["warning"] = "计划文件清理失败，运行编号已占用，请勿重复执行"
        return result

    def poll(self, key, p):
        if bool(p.get("run_id")) == bool(p.get("ai_batch_key")):
            raise ValueError("请指定 --run-id 或 --ai-batch-key")
        if "run_id" in p:
            journal = self.path(p["run_id"], "run")
            if not journal.is_file():
                raise ValueError("找不到该操作记录，请检查运行编号及当前会话")
            lines = journal.read_text().splitlines()
            if not lines:
                raise ValueError("运行记录尚未就绪，请稍后重查")
            header = json.loads(lines[0])
            if header["project"] != self.project or header["binding"] != self.binding:
                raise ValueError("操作记录与当前项目或会话不匹配")
            if header.get("request_id"):
                receipt = json.loads(lines[1]) if len(lines) > 1 else {}
                batch_id = receipt.get("batch_id")
                if not batch_id:
                    batch_id = self.api("batches", request_id=header["request_id"])["batch_id"]
                return dict(final_batch.poll(self, key, dict(p, batch_id=batch_id)), run_id=p["run_id"])
            rows = []
            for line in lines[1:]:
                record = json.loads(line)
                if "started" in record:
                    rows.append(dict(record["started"], error="未收到响应，勿重复提交"))
                else:
                    rows[-1] = record["result"]
            for unstarted in header.get("planned", [])[len(rows) :]:
                rows.append(dict(unstarted, skip="尚未开始"))
        else:
            rows = [{"ai_batch_key": p["ai_batch_key"]}]
        stop = time.monotonic() + p.get("timeout", 600)
        while True:
            pending = False
            for row in rows:
                batch = row.get("ai_batch_key")
                if not batch or row.get("stats") in (-1, 3):
                    continue
                try:
                    response = self.api(
                        "audio-status" if batch.startswith("AE_") else "status", ai_batch_key=batch
                    )
                    row.pop("error", None)
                    row.pop("outcome", None)
                    row.update(response)
                    pending |= row["stats"] in (0, 1)
                except Failure as e:
                    row["error"] = str(e)
            remaining = stop - time.monotonic()
            if key != "wait" or remaining <= 0 or not pending:
                return {"items": rows, "pending": pending, "run_id": p.get("run_id")}
            time.sleep(min(max(2, p.get("interval", 10)), remaining))


def private(path):
    return open(path, "x", encoding="utf-8", opener=lambda name, flags: os.open(name, flags, 0o600))


def log(f, item):
    f.write(json.dumps(item, ensure_ascii=False) + "\n")
    f.flush()
    os.fsync(f.fileno())


def execute(args, params, spec, send, folder, session, label=None):
    need(params, "project_id")
    for field, value in params.items():
        rule = spec["args"][field]
        if rule == "int" and (
            type(value) is not int
            or (
                field
                not in {
                    "speech_rate",
                    "pitch_rate",
                    "loudness_rate",
                    "opacity",
                    "sequence",
                    "history",
                    "download_limit",
                    "expires_in",
                }
                and value < 1
            )
        ):
            raise ValueError(f"{field} 整数参数无效")
        if rule == "float" and type(value) not in (int, float):
            raise ValueError(f"{field} 须为数值")
        if (rule == "string" and not isinstance(value, str)) or (rule == "flag" and type(value) is not bool):
            raise ValueError(f"{field} 参数类型无效")
    if any(params.get(k, 0) < 0 for k in ("expires_in", "download_limit")):
        raise ValueError("有效期和下载限额不可为负")
    if params.get("episodes") == "":
        raise ValueError("请明确输入集数或 all")
    key = args.action
    app = Finals(params.pop("project_id"), send, folder, session, "final sources" in spec["sources"])
    if "confirm_card" in params and not params["confirm_card"]:
        raise ValueError("请提供有效的确认编号")
    if key == "folders":
        data = final_video.folders(app, params, "final video-batches" in spec["sources"])
        data["actions"] = spec["actions"]
    else:
        data = app.run(key, params)
    if key in WRITES and not params.get("confirm_card") and not data.get("editor"):
        app.plan(key, data)
    rows = data["items"]
    errors = sum((bool(r.get("error")) and r.get("state") != "unknown") or r.get("stats") == -1 for r in rows)
    skips = sum(bool(r.get("skip")) for r in rows)
    if key in ("folders", "versions", "list") and len({r["version"] for r in rows if r.get("version")}) > 1:
        # 对话表格和浏览器卡片使用同一来源名，数字编号仅留给后续请求。
        data["agent_instruction"] = (
            "向用户按原片文件夹名称列出选项，使用 folder_name，保留名称末尾的数字。"
            "不要用版本号代替名称。未明确选择时先询问，同名时用集数和时长辅助区分。"
        )
    if data.get("action"):
        data["operation"] = data["action"]
    if key == "dub" or data.get("operation") == "dubbing":
        data["languages"] = LANGUAGES
    if key == "folders":
        errors = 0  # 目录内的历史失败任务不代表本次查询失败
    data.update(
        project_name=label or "当前项目",
        project_id=app.project,
        action=key,
        title=TITLES[key],
        failed=errors,
        skipped=skips,
    )
    if args.chat_picker:
        from final_card import render

        try:
            data.update(render(data, args.chat_picker))
        except (ValueError, OSError) as e:
            data["preview_error"] = str(e)
    return {
        "code": 409 if errors or (key in WRITES and not rows) else 200,
        "message": f"共 {len(rows)} 项，失败 {errors}，跳过 {skips}",
        "data": data,
    }
