"""Shared FB batches. A local confirmation represents exactly one server request."""

import json
import time
from pathlib import Path

import final_video
from final_catalog import LANGUAGES, Catalog, ids, order, ready

ACTIONS = {"dub": "dubbing", "apply-bgm": "set_bgm", "auto-bgm": "generate_bgm"}
BATCH = set(ACTIONS) | set(final_video.ACTIONS) | {"retry"}
PARENT = "ai_project_final_video_id"
DEFAULT_PROMPT = "保持原片人声音量不变，单独大幅提高背景音乐的音量。对白时，以正常说话声为参照，配乐平均音量只比人声低约 1～2 dB，主旋律和节奏仍要清楚可闻。对白密集时精简伴奏，让每句台词清晰可辨，避免音乐随每句话忽大忽小。\n\n配乐紧跟人物情绪，强弱对比要鲜明。无对白时让主旋律走到前景。情绪升温时逐步推高音乐音量，增强节奏力度，铺开和声，在情绪高点充分展开。情绪回落时平滑收轻，仍能清楚听见旋律。\n\n背景音乐从第一帧响起，连续铺满整集，直到最后一帧。对白、转场和安静段落都用持续的和声或律动衔接，配乐全程不中断，不提前淡出。\n\n大幅压低环境声和动作音效，无论原片自带还是后期添加，都只在音乐后方隐约可闻。对白时音效接近无声，台词间隙也不抬高音效音量。普通动作不额外配音效，关键动作只留极轻的同步声，最响的瞬间也要远低于背景音乐。转场只用音乐衔接，不加转场音效。"


def audio_config(key, params):
    fields = ("sample_rate",)
    if key not in ("dub", "separate"):
        fields += ("pitch_rate", "loudness_rate", "speech_rate")
    return {k: params[k] for k in fields if k in params}


def credit(app, amount, metrics, strict=True):
    if not amount:
        return
    balance = app.api("balance")
    limit, used = int(balance["quota_integral"]), int(balance["total_used_integral"])
    if limit == -1:
        metrics["额度"] = "不限"
        return
    left = max(0, limit - used)
    metrics.update({"可用积分": left, "缺口": max(0, amount - left)})
    if strict and left < amount:
        raise ValueError(
            f"项目积分不足，预计预扣 {amount}，余额 {left}，还差 {amount - left}，请减少选择后重新预览"
        )


def busy(active, action, item):
    for task in active:
        if task["action"] != action:
            continue
        if action == "dubbing" and task.get("target_language") != item["dubbing_config"]["target_language"]:
            continue
        if (item.get(PARENT) and int(task.get("video_id") or 0) == int(item[PARENT])) or (
            item.get("project_video_id")
            and int(task.get("project_video_id") or 0) == int(item["project_video_id"])
        ):
            return True
    return False


def plan(app, key, p, rows, missing):
    active = app.api("batches", active=1)["items"]
    result = [{"curtain_order": n, "skip": "缺少目标视频"} for n in sorted(missing)]
    chosen, targets = [], []
    if key == "retry":
        indexes = ids(p.get("indexes"), 0)
        reply = app.api("batch-plan", batch_id=p["batch_id"], indexes=indexes)
        payload = reply["payload"]
        if payload["action"] in final_video.LABELS:
            return final_video.quoted(reply, Catalog(app), p)
        for target in payload["items"]:
            if payload.get("dubbing_config"):
                target.setdefault("dubbing_config", payload["dubbing_config"])
            if busy(active, payload["action"], target):
                raise ValueError("重试目标已有活动任务")
            chosen.append(dict(curtain_order=target.get("episode"), notes=["重新提交 " + p["batch_id"]]))
    else:
        payload = {"action": ACTIONS[key]}
        subtitles = p.get("subtitles")
        if key == "apply-bgm":
            if not p.get("audio_id") or not p.get("media_id"):
                raise ValueError("请指定 --audio-id 和 --media-id")
            audio = app.one("audio", p["audio_id"])
            if not any(int(a["media_id"]) == p["media_id"] and a.get("audio_url") for a in audio["audios"]):
                raise ValueError("没有可用的对应音轨")
            payload["bgm"] = {k: p[k] for k in ("audio_id", "media_id")}
            track_name = audio.get("storyboard_alias") or "音频 #" + str(p["audio_id"])
        else:
            if key == "auto-bgm":
                p.setdefault("loudness_rate", 15)
                p.setdefault("sample_rate", 44100)
                payload["prompt"] = p.get("prompt") or DEFAULT_PROMPT
            payload["output_format"] = p.get("format", "mp3")
            audio = audio_config(key, p)
            if audio:
                payload["audio_config"] = audio
        if key == "dub":
            if p.get("language") not in LANGUAGES:
                raise ValueError("目标语言无效，使用 final languages 查看")
            if "subtitle" in p and (len(rows) != 1 or subtitles is not None):
                raise ValueError("多片翻配请用 --subtitles 为每条视频指定字幕")
            if "glossary" in p and ("subtitle" in p or subtitles is not None):
                raise ValueError("字幕与术语表互斥")
            if subtitles is not None and not isinstance(subtitles, dict):
                raise ValueError("字幕映射须为对象，键为 video:ID 或 source:ID")
            if "glossary" in p:
                glossary = json.loads(Path(p["glossary"]).expanduser().read_text(encoding="utf-8-sig"))
        for v in rows:
            item = {
                k: v[k]
                for k in (
                    "id",
                    "version",
                    "folder_name",
                    "curtain_order",
                    "folder",
                    "project_video_id",
                    "storyboard_alias",
                    "media_url",
                    "duration",
                )
                if k in v
            }
            if key == "apply-bgm":
                item["notes"] = [track_name, "从 00:00 替换 BGM，保留其他音轨"]
            if not ready(v) or (not v["id"] and not v.get("editable")):
                result.append(dict(item, skip="不可编辑或尚未生成成功"))
                continue
            target = {"episode": order(v)}
            if v.get("project_video_id"):
                target.update(project_video_id=v["project_video_id"], source_ref=v["source_ref"])
                if key == "apply-bgm" and v["id"]:
                    target["mix_version"] = v["mix_version"]
            else:
                target[PARENT] = v["id"]
                if key == "apply-bgm":
                    target["mix_version"] = v["mix_version"]
            if v["folder"] == "legacy" and not (p.get("ids") or p.get("video_id")) and v.get("curtain_id"):
                target["final_episode"] = v["curtain_id"]
            if key == "dub":
                cfg = dict(target_language=p["language"], dialogue_enhancement=p.get("enhancement", "off"))
                if "glossary" in p:
                    cfg["glossaries"] = glossary
                if subtitles is not None or p.get("subtitle"):
                    url = p.get("subtitle")
                    if subtitles is not None:
                        url = subtitles.get("video:" + str(v["id"])) if v["id"] else None
                        if v.get("project_video_id"):
                            url = url or subtitles.get("source:" + str(v["project_video_id"]))
                    if not isinstance(url, str) or not url:
                        raise ValueError(f"第 {order(v)} 集缺少字幕映射")
                    cfg["custom_subtitle"] = {"url": url, "format": "srt"}
                target["dubbing_config"] = cfg
            if busy(active, payload["action"], {**target, PARENT: v["id"]}):
                result.append(dict(item, skip="正在生成中"))
                continue
            if key != "apply-bgm":
                title = "剧情 BGM" if key == "auto-bgm" else LANGUAGES[p["language"]] + "翻配"
                target["storyboard_alias"] = p.get("name") or f"{title} · 第 {order(v)} 集"
            targets.append(target)
            chosen.append(item)
        if not targets:
            return {"items": result}
        payload["items"] = targets
        if len(targets) > 500:
            raise ValueError("单批最多 500 条")
        reply = app.api("batch-plan", payload=payload)
    if len(reply["quotes"]) != len(chosen):
        raise ValueError("批量报价条数异常")
    accepted = []
    for item, target, quote in zip(chosen, payload["items"], reply["quotes"]):
        result.append(item)
        item.update(quote)
        if quote.get("error"):
            continue
        if payload["action"] != "set_bgm":
            if int(quote["integral"]) <= 0:
                raise ValueError("未取得有效报价")
            target["expected_integral"] = int(quote["integral"])
        item["body"] = target
        accepted.append(target)
    payload["items"] = accepted
    if len(json.dumps(payload, ensure_ascii=False).encode()) > 1048576:
        raise ValueError("批次超过 1 MiB，请减少选择")
    return {
        "items": result,
        "batch": payload,
        "metrics": {"预估积分": sum(x.get("integral", 0) for x in result)},
    }


def batch_origins(app, items, video):
    """按原片快照或成片记录关联来源。只涉及上传原片时无需遍历生成记录。"""
    refs = [ref for group in items for ref in group["inputs"]] if video else items
    cat = Catalog(app, load_records=any(not ref.get("project_video_id") for ref in refs))
    if video:
        # 视频结果必须匹配原输入的 source_ref，原片被替换后不能按集数猜来源。
        if cat.rows:
            return {final_video.identity(final_video.source(v)): v for v in cat.rows}
        return {
            ("source", int(row["id"]), row["source_ref"]): dict(
                version=int(row["version"]),
                folder_name=cat.folder_name(row["version"]),
                curtain_order=int(row["episode_number"]),
            )
            for row in cat.uploads
        }

    names = {int(row["id"]): cat.folder_name(row["version"]) for row in cat.uploads}
    for item in items:
        source_id = int(item.get("project_video_id") or 0)
        name = names.get(source_id) if source_id else cat.by_id.get(int(item.get("video_id") or 0), {}).get("folder_name")
        if name:
            item["folder_name"] = name
    return {}


def poll(app, key, p):
    stop = time.monotonic() + p.get("timeout", 600)
    while True:
        data = app.api("batches", batch_id=p["batch_id"])
        for item in data["items"]:
            item["curtain_order"] = item.get("episode")
            if item["state"] == "failed" and not item.get("error"):
                item["error"] = "生成失败"
        data.update(pending=not data["done"], metrics=data["counts"])
        if key != "wait" or data["done"] or time.monotonic() >= stop:
            # 只在返回时补全一次来源。目录临时不可读不能影响既有任务回执。
            video = data.get("action") in final_video.LABELS
            origins = {}
            if app.can_read_folders and data["items"]:
                try:
                    origins = batch_origins(app, data["items"], video)
                except (ValueError, OSError, KeyError, TypeError):
                    data["warning"] = "来源文件夹暂不可读，可稍后刷新目录。"
            if video:
                data["groups"] = data["items"]
                data["items"] = final_video.outputs(data, origins)
            elif data.get("action") in ("generate_bgm", "dubbing"):
                # FB 回执仅含子批次。结束时按原 FA 号取视频与音轨，不在每次轮询中重复读取。
                for item in data["items"]:
                    if item["state"] == "success" and item.get("ai_batch_key"):
                        try:
                            detail = app.api("status", ai_batch_key=item["ai_batch_key"])
                            for name in ("video", "audio", "billable_points", "duration"):
                                if detail.get(name) is not None:
                                    item[name] = detail[name]
                            if not item.get("video") and not item.get("audio"):
                                item["notes"] = ["媒体同步中，请刷新原批次"]
                        except (ValueError, OSError) as exc:
                            item["notes"] = ["媒体暂不可读，请刷新原批次", str(exc)]
            return data
        time.sleep(min(p.get("interval", 10), max(0, stop - time.monotonic())))
