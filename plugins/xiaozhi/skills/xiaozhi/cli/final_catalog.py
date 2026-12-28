"""Project upload versions, origin tracking and delivery selection. Reads never bind."""

import hashlib
import re
from collections import Counter, defaultdict
from urllib.parse import unquote, urlsplit

FOLDERS = {
    "source": "上传原片",
    "edit": "生成成片",
    "audio": "生成音频",
    "dub": "成片翻配",
    "legacy": "独立素材",
}
LANGUAGES = dict(
    zip(
        "en ja zh ko fr es-MX de pt-BR th id vi ms fil it ru nl pl tr sv es-ES ar pt-PT fi da no cs hu el ro hi".split(),
        "英语 日语 中文 韩语 法语 西语（墨西哥） 德语 葡语（巴西） 泰语 印尼语 越南语 马来语 菲律宾语 意大利语 俄语 荷兰语 波兰语 土耳其语 瑞典语 西语（西班牙） 阿拉伯语 葡语（葡萄牙） 芬兰语 丹麦语 挪威语 捷克语 匈牙利语 希腊语 罗马尼亚语 印地语".split(),
    )
)


def ids(values, minimum=1):
    if (
        not isinstance(values, list)
        or not values
        or any(type(n) is not int or n < minimum for n in values)
        or len(set(values)) != len(values)
    ):
        raise ValueError("请提供非空且不重复的有效编号数组")
    return values


def state(row):
    status = int(row.get("second_state", 1))
    return "processing" if not status else "success" if status in (1, 2, 3) else "failed"


def order(v):
    return int(v.get("curtain_order") or 0)


def ready(v):
    return bool(v.get("media_url")) and state(v) == "success"


def metrics(rows):
    counts = Counter(map(state, rows))
    return {"成功": counts["success"], "生成中": counts["processing"], "失败": counts["failed"]}


def matches(row, p):
    if p.get("status") and p["status"] != state(row):
        return False
    if p.get("version") and p["version"] != row.get("version"):
        return False
    if p.get("language") and p["language"] != row.get("language"):
        return False
    hay = " ".join(str(row.get(k) or "") for k in ("storyboard_alias", "mark_text", "id", "parent_name"))
    return p.get("keyword", "").casefold() in (hay + f" 第{order(row)}集").casefold()


class Catalog:
    def __init__(self, app, load_records=True):
        self.raw = app.api("sources")
        self.uploads = [
            r
            for r in self.raw["video_list"]
            if int(r.get("file_type", 1)) == 1 and int(r["version"]) > 0 and int(r["episode_number"]) > 0
        ]
        self.versions = {int(r["version_no"]): dict(r) for r in self.raw["version_list"]}
        # 封版记录和未封版原片都可能提供目录名。继承的原片路径可能指向旧目录，不能据此猜名称。
        for r in self.uploads:
            meta = self.versions.setdefault(int(r["version"]), {})
            if not (meta.get("folder_name") or "").strip() and (r.get("folder_name") or "").strip():
                meta["folder_name"] = r["folder_name"]
        self.rows = []
        self.by_id = {}
        if not load_records:
            return
        records = app.pages(kind="video")
        parents = {int(v["id"]): v for v in records}
        bound = {
            (r.get("left_info") or {}).get("source_ref"): r
            for r in records
            if (r.get("left_info") or {}).get("project_video_id")
        }
        for row in self.uploads:
            v = bound.get(row["source_ref"], {})
            self.rows.append(
                dict(
                    v,
                    id=int(v["id"]) if v else None,
                    folder="source",
                    version=int(row["version"]),
                    folder_name=self.folder_name(row["version"]),
                    project_video_id=int(row["id"]),
                    source_ref=row["source_ref"],
                    editable=bool(v or row["editable"]),
                    curtain_order=int(row["episode_number"]),
                    second_state=int(v.get("second_state", 1)),
                    storyboard_alias=v.get("storyboard_alias") or row.get("file_name"),
                    duration=row.get("duration") or v.get("duration"),
                    media_url=v.get("media_url") or row.get("playback_url"),
                    final_mix=v.get("final_mix", {"clips": [], "original_audio": True}),
                )
            )
        for v in records:
            if (v.get("left_info") or {}).get("project_video_id"):
                continue
            seen, parent, version = set(), v, None
            while parent and parent["id"] not in seen:
                seen.add(parent["id"])
                info = parent.get("left_info") or {}
                if info.get("source_version"):
                    version = int(info["source_version"])
                    break
                parent = parents.get(int(info.get("source_video_id") or parent.get("source_video_id") or 0))
            if version and not v.get("ai_auto_batch_key"):
                continue
            req = v.get("send_json") or {}
            if not isinstance(req, dict):
                req = {}
            language = (req.get("dubbing_config") or {}).get("target_language") or req.get("target_language")
            folder = ("dub" if language or req.get("dubbing_config") else "edit") if version else "legacy"
            if version:
                self.versions.setdefault(version, {})
            self.rows.append(
                dict(
                    v,
                    folder=folder,
                    version=version,
                    folder_name=self.folder_name(version),
                    language=language,
                )
            )
        self.rows.sort(
            key=lambda r: (-(r.get("version") or 0), order(r), r["folder"] != "source", -int(r["id"] or 0))
        )
        self.by_id = {int(v["id"]): v for v in self.rows if v["id"]}

    def folder_name(self, version):
        """目录名仅用于展示。原片缺名时保留未知状态，独立素材没有来源目录。"""
        if not version:
            return None
        name = self.versions.get(int(version), {}).get("folder_name")
        return (name or "").strip() or "未命名文件夹"

    @property
    def next_folder_name(self):
        """未封版的目录已命名时，补传提示沿用实际名称。"""
        version = self.raw["next_version"]
        return (self.versions.get(version, {}).get("folder_name") or "").strip() or self.raw["next_folder_name"]

    def version_rows(self):
        items = []
        # 同名文件夹可用前两条原片的集号和时长辨认。只使用目录已有信息，不额外读取视频。
        by_version = defaultdict(list)
        for video in self.uploads:
            by_version[int(video["version"])].append(video)
        for n, row in sorted(self.versions.items(), reverse=True):
            videos = sorted(by_version[n], key=lambda v: int(v["episode_number"]))
            status = "终稿" if int(row.get("is_final", 0)) else "已封版" if row.get("id") else "待封版"
            name = self.folder_name(n)
            items.append(
                dict(
                    version=n,
                    version_id=row.get("id"),
                    folder_name=name,
                    title=name,
                    folder_status=status,
                    notes=[f"{len(videos)} 条原片"],
                    episode_preview=[
                        dict(episode=int(v["episode_number"]), duration=v.get("duration")) for v in videos[:2]
                    ],
                )
            )
        return items

    def scoped(self, p, strict=True):
        folder, version = p.get("folder"), p.get("version")
        if p.get("status") and p["status"] not in ("success", "processing", "failed"):
            raise ValueError("状态请选择 success、processing 或 failed")
        if folder and folder not in FOLDERS:
            raise ValueError("请选择 source、edit、audio、dub 或 legacy")
        if version and (version not in self.versions or folder == "legacy"):
            raise ValueError("原片文件夹无效")
        if strict and not version and folder != "legacy" and not (p.get("ids") or p.get("source_ids")):
            if len(self.versions) > 1:
                raise ValueError(
                    "有多个原片文件夹，请选择" + "、".join(
                        f"「{row['folder_name']}」" for row in self.version_rows()
                    )
                )
            version = next(iter(self.versions), None)
        return version

    def videos(self, p, selected, strict=True):
        exact = "ids" in p or "source_ids" in p
        version = self.scoped(p, strict)
        folder = p.get("folder")
        if p.get("language"):
            if folder and folder != "dub":
                raise ValueError("语言仅用于翻配目录")
            folder = "dub"
        if not folder and not exact and strict:
            folder = "source" if version else "legacy"
        if folder == "audio":
            raise ValueError("音频请使用 audio-list 或 audio-export")
        edit_ids = set(ids(p["ids"])) if "ids" in p else set()
        sources = set(ids(p["source_ids"])) if "source_ids" in p else set()
        rows = [
            v
            for v in self.rows
            if (not folder or v["folder"] == folder)
            and (not selected or order(v) in selected)
            and (not version or v["version"] == version)
            and (not exact or v["id"] in edit_ids or v.get("project_video_id") in sources)
            and matches(v, p)
        ]
        if exact and (
            edit_ids - {v["id"] for v in rows} or sources - {v.get("project_video_id") for v in rows}
        ):
            raise ValueError("部分指定记录不存在、原片已替换或不符合筛选，请重新查询")
        return rows

    def audio(self, app, p, selected):
        args = {"group_by_episode": 1}
        if "video_id" in p:
            args["ai_project_final_video_id"] = p["video_id"]
        result = []
        for v in app.pages(kind="audio", **args):
            parent = self.by_id.get(int(v["ai_project_final_video_id"]))
            if not parent:
                continue
            row = dict(
                v,
                version=parent["version"],
                folder_name=parent.get("folder_name"),
                folder="audio",
                parent_name=parent.get("storyboard_alias"),
                curtain_order=order(parent),
                shared_bill=bool(v.get("ai_auto_batch_key"))
                and v["ai_auto_batch_key"] == parent.get("ai_auto_batch_key"),
            )
            if (not selected or order(row) in selected) and matches(row, p):
                result.append(row)
        return result

    def check(self, p, expected):
        version = self.scoped(p)
        source = self.videos(dict(version=version) if version else {"folder": "legacy"}, [])
        groups = defaultdict(list)
        for v in self.rows:
            if v["version"] == version:
                groups[order(v)].append(v)
        items = []
        target = p.get("folder", "dub" if p.get("language") else "source")
        if target == "audio" or p.get("language") and target != "dub":
            raise ValueError("检查仅支持视频目录，指定语言时请选 dub")
        for n in sorted(
            set(expected) | (set(groups) if not p.get("episodes") or p["episodes"] == "all" else set())
        ):
            originals = [v for v in source if order(v) == n]
            matches_result = [v for v in groups[n] if v["folder"] == target and matches(v, p)]
            notes = []
            if not originals:
                notes.append("缺少成片")
            elif len(originals) > 1:
                notes.append("原片重复")
            elif not ready(originals[0]):
                notes.append("原片不可用")
            elif not originals[0]["id"]:
                notes.append("未绑定")
            elif not originals[0]["final_mix"]["clips"]:
                notes.append("未配置音轨")
            if target in ("edit", "dub") and not any(map(ready, matches_result)):
                notes.append("缺少成功结果")
            if len(matches_result) > 1:
                notes.append("多个结果")
            if any(state(v) == "failed" for v in groups[n]):
                notes.append("含失败记录")
            items.append(
                dict(
                    curtain_order=n,
                    version=version,
                    folder_name=self.folder_name(version),
                    notes=notes,
                    versions=len(groups[n]),
                    exportable=sum(map(ready, matches_result if target in ("edit", "dub") else originals)),
                )
            )
        return {
            "items": items,
            "metrics": {
                "分集": len(items),
                "可导出": sum(v["exportable"] for v in items),
                **{
                    label: sum(note in i["notes"] for i in items)
                    for label, note in [
                        ("缺片", "缺少成片"),
                        ("未绑定", "未绑定"),
                        ("缺结果", "缺少成功结果"),
                        ("多结果", "多个结果"),
                        ("失败集", "含失败记录"),
                        ("未配音轨", "未配置音轨"),
                    ]
                },
            },
        }

    def directory(self, p):
        version = self.raw["next_version"]
        if p.get("version", version) != version:
            raise ValueError(f"仅可写入未封版的文件夹「{self.next_folder_name}」")
        name = p.get("folder_name", self.raw["next_folder_name"]).strip()
        if name != self.raw["next_folder_name"]:
            if not name or name in (".", "..", "生成音频", "生成成片", "成片翻配"):
                raise ValueError("目录名无效")
            name += "_version_" + str(version)
        existing = [r for r in self.uploads if int(r["version"]) == version]
        locked = {
            unquote(urlsplit(r["video_url"]).path).split("/")[-2] for r in existing if "/" in r["video_url"]
        }
        if len(locked) > 1 or locked and "folder_name" in p and name not in locked:
            raise ValueError("沿用现有目录补传，请勿更改目录")
        name = next(iter(locked), name)
        if len(name) > 200 or re.search(r'[\\/:*?"<>|#%\x00-\x1f]', name):
            raise ValueError("目录名无效")
        return version, name, {int(v["episode_number"]): v for v in existing}

    def change(self, key, p, selected):
        version = p.get("version")
        if key in ("seal", "finalize"):
            rows = [r for r in self.uploads if int(r["version"]) == version]
            numbers = sorted(int(v["episode_number"]) for v in rows)
            if not rows or numbers != list(range(1, len(numbers) + 1)) or selected and selected != numbers:
                raise ValueError("原片文件夹不存在、缺集或与指定范围不一致，请先核对原片")
            snapshot = hashlib.sha256(",".join(sorted(v["source_ref"] for v in rows)).encode()).hexdigest()
            body = dict(version=version, snapshot=snapshot, confirm=True)
            if key == "finalize":
                if not self.versions[version].get("id"):
                    raise ValueError("请先封版")
                body.update(
                    version_id=int(self.versions[version]["id"]),
                    previous_id=int(self.raw["final_version_id"]),
                )
            elif version != self.raw["next_version"]:
                raise ValueError("只能封存当前未封版的目录")
            return {
                "items": [
                    dict(
                        version=version,
                        folder_name=self.folder_name(version),
                        title=self.folder_name(version),
                        notes=["集号 " + ",".join(map(str, numbers))],
                        body=body,
                    )
                ]
            }
        version, name, existing = self.directory(p)
        if key == "inherit":
            rows = [
                r
                for r in self.uploads
                if int(r["version"]) == self.raw["current_version"]
                and (not selected or int(r["episode_number"]) in selected)
            ]
            if not rows or set(selected) - {int(r["episode_number"]) for r in rows}:
                raise ValueError("上一版缺少指定原片")
        else:
            rows = [r for r in existing.values() if int(r["id"]) == p.get("source_id")]
            if not rows:
                raise ValueError("请指定当前未封版目录内的 --source-id")
        items = []
        for r in rows:
            n = int(r["episode_number"])
            dest = p.get("episode") if key == "move" else n
            if not dest or (key == "move" and dest in existing):
                raise ValueError("请用 --episode 指定未占用的新集号")
            item = dict(version=version, folder_name=name, curtain_order=n, title=r["file_name"])
            if key == "inherit" and n in existing:
                item["skip"] = "该集已存在"
            else:
                item["body"] = dict(
                    version=version,
                    operation=key,
                    project_video_id=int(r["id"]),
                    source_ref=r["source_ref"],
                    episode=dest,
                    folder_name=name,
                    confirm=True,
                )
                item["notes"] = [
                    {
                        "inherit": "复制上一版到 " + name,
                        "move": f"移至第 {dest} 集",
                        "remove": "仅移除上传记录，保留云文件和编辑历史，物理目录分享仍可能包含该文件",
                    }[key]
                ]
            items.append(item)
        return {"items": items}


def delivery(catalog, rows, p, selected, episodes):
    if p.get("ids") or p.get("source_ids"):
        return rows
    version = catalog.scoped(p)
    folder = p.get("folder", "dub" if p.get("language") else "source" if version else "legacy")
    if folder == "dub" and not p.get("language"):
        raise ValueError("请指定翻配语言或明确的记录 ID")
    if p.get("fallback_source") and folder != "edit":
        raise ValueError("仅生成成片可显式回退同版原片")
    originals = {order(v): v for v in catalog.rows if v["version"] == version and v["folder"] == "source"}
    result = []
    for n in selected or sorted(set(episodes) | set(originals) | set(map(order, rows))):
        group = [v for v in rows if order(v) == n]
        ok = [v for v in group if ready(v)]
        if len(ok) == 1 or ok and p.get("latest") and folder in ("edit", "dub"):
            result.append(dict(ok[0], notes=["已选最新成功结果"] if len(ok) > 1 else []))
        elif (
            not ok
            and group
            and all(state(v) == "failed" for v in group)
            and p.get("fallback_source")
            and n in originals
            and ready(originals[n])
        ):
            result.append(dict(originals[n], notes=["生成失败，回退同版原片"], fallback=True))
        else:
            result.append(
                dict(
                    curtain_order=n,
                    version=version,
                    folder_name=catalog.folder_name(version),
                    error="同集多条，请指定 ID" if ok else "缺少可交付文件",
                )
            )
    if not result:
        raise ValueError("没有可交付的分集")
    return result
