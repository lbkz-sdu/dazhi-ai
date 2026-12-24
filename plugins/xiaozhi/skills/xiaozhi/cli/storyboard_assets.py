"""Match older shot-prompts responses to the project's existing image upload API."""
from collections import Counter, defaultdict

from project_images import pages

SUBJECTS = {1: "character", 2: "scene", 3: "prop"}
PRIMARY = {1: "头像", 2: "主场景", 3: "主道具"}


def missing_outfits(fetch, project, batch):
    # Only accept explicit outfit labels of promoted characters in this production batch.
    def current(command, query):
        data = fetch(command, query)
        if data.get("ai_auto_batch_key") != batch or data.get("library_type") != 1:
            raise ValueError("角色造型与当前分镜批次不符")
        return data

    planned = Counter()
    query = {"project_id": project, "library_type": 1}
    for row in pages(current, "asset draft-list", query, "list", "total"):
        name = row["alias"].strip()
        for item in row["appearances"]:
            label = (item.get("label") or "").strip()
            if name and label and row.get("asset_id"):
                planned[row["asset_id"], name, name + "-" + label] += 1
    return planned


def target_for(ref, row, planned):
    kind = ref["library_type"]
    subject = SUBJECTS[kind]
    name = (row.get(subject + "_name") or "").strip()
    media = row.get("media_list") or []
    if not name or name.startswith("站位图-"):
        return
    if ref["media_id"]:
        matches = [m for m in media if m.get("id") == ref["media_id"]]
        if len(matches) != 1:
            return
        image = matches[0]
        if (image.get("ai_media_first_type") != kind or image.get("stats") != 1
                or image.get("second_state") != 2 or image.get("ai_project_id") != row["ai_project_id"]):
            return
        second = image.get("ai_media_second_type")
        if second == "主视觉":
            second = PRIMARY[kind]
    else:
        # Never infer a missing outfit from the displayed name alone.
        if kind == 1:
            if planned[ref["asset_id"], name, ref["name"]] != 1:
                return
            second = ref["name"]
        elif name == ref["name"]:
            second = PRIMARY[kind]
        else:
            return
    # An edited shot may keep pointing at an old image after another user uploads a new one.
    # Also compare this slot's versions with the private card snapshot before committing.
    categories = (second, "主视觉") if second == PRIMARY[kind] else (second,)
    versions = sorted(m["id"] for m in media if m.get("ai_media_second_type") in categories)
    if not ref["media_id"] and versions:
        return
    target = {"kind": subject, "asset_id": ref["asset_id"]}
    if second != PRIMARY[kind]:
        prefix = name + "-"
        if kind != 1 or not isinstance(second, str) or not second.startswith(prefix):
            return
        label = second[len(prefix):]
        if not label or label != label.strip():
            return
        target.update(kind="appearance", label=label)
    return dict(upload=target, second=second, media_id=ref["media_id"], name=ref["name"], versions=versions)


def bind_assets(data, fetch, only=None, groups=None):
    """Use the exact asset and media IDs. Keep private upload parameters out of the HTML."""
    pending = defaultdict(list)
    for shot in data["shots"]:
        for index, ref in enumerate(shot["assets"], 1):
            key = f'{shot["id"]}:{index}'
            if only and key != only:
                continue
            kind = ref["library_type"]
            if (kind in SUBJECTS and ref["asset_id"] > 0 and ref.get("purpose") != "blocking"
                    and not ref["name"].startswith("站位图-")):
                pending[kind].append((key, index, ref))

    targets = {}
    for kind, refs in pending.items():
        subject = SUBJECTS[kind]
        query = {"project_id": data["project_id"], "library_type": kind}
        wanted = {ref["asset_id"] for _, _, ref in refs}
        rows = defaultdict(list)
        try:
            source = (groups[kind] if groups is not None else
                      pages(fetch, "asset image-list", query, subject + "List", subject + "Count"))
            for row in source:
                if row["id"] in wanted and row.get("ai_project_id") == data["project_id"] and row.get("state") == 1:
                    rows[row["id"]].append(row)
        except (KeyError, TypeError, ValueError, OSError):
            # A failed auxiliary read must not prevent reading or editing the script.
            continue
        planned = Counter()
        if kind == 1 and any(not ref["media_id"] for _, _, ref in refs):
            try:
                planned = missing_outfits(fetch, data["project_id"], data["ai_auto_batch_key"])
            except (KeyError, TypeError, ValueError, OSError):
                pass
        for key, index, ref in refs:
            owners = rows[ref["asset_id"]]
            if len(owners) != 1:
                continue
            try:
                target = target_for(ref, owners[0], planned)
            except (KeyError, TypeError, AttributeError):
                continue
            if target:
                ref.update(reference_index=index, ai_media_second_type=target["second"])
                targets[key] = target
    return targets
