"""Interactive Studio cards. Reference pictures are rendered from downloaded files only."""
import base64
import json
import subprocess
import sys
import tempfile
from html import escape
from pathlib import Path

from asset_review import local_previews
from card_delivery import card_css, card_script, open_card, card_delivery
from shot_review import KINDS
from storyboard_library import locked


def larger_preview(path, temp):
    try:
        if sys.platform == "darwin":
            subprocess.run(["/usr/bin/sips", "-s", "format", "jpeg", "-s", "formatOptions", "75",
                            "-Z", "800", str(path), "--out", str(temp)], capture_output=True, check=True, timeout=20)
        else:
            from PIL import Image, ImageOps
            with Image.open(path) as img:
                img.thumbnail((800, 800))
                ImageOps.exif_transpose(img).convert("RGB").save(temp, quality=75)
        return "data:image/jpeg;base64," + base64.b64encode(temp.read_bytes()).decode("ascii")
    except (ImportError, OSError, ValueError, subprocess.SubprocessError):
        return ""


def prompt_card(directory, data, label):
    files = data["image_download"]["files"]
    images = [{"image_number": f["image_number"], "url": f["local_path"]} for f in files]
    previews = local_previews(images, files)
    thumbnails = []
    paths = {}
    originals = {ref["local_path"] for shot in data["shots"] for ref in shot["assets"]}
    # Store a single thumbnail and one compressed enlargement per local original, even across shots.
    with tempfile.TemporaryDirectory() as work:
        for local, (thumb, _) in previews.items():
            n = paths[local] = len(paths) + 1
            thumbnails.append(f'<img data-thumb="{n}" src="{escape(thumb)}">')
            large = larger_preview(local, Path(work) / f"{n}.jpg") if local in originals else ""
            if large:
                thumbnails.append(f'<img data-large="{n}" src="{large}">')
    pictures = "<template data-local-thumbs>" + "".join(thumbnails) + "</template>"
    shots = []
    for shot in data["shots"]:
        refs = [{"kind": "上传" if a["library_type"] == 4 else KINDS[a["library_type"]], "name": a["name"],
                 "outfit": a.get("ai_media_second_type") if a["library_type"] == 1 else None,
                 "locked": locked(a),
                 "removable": a.get("removable") is True, "file_key": a.get("file_key"),
                 "number": paths.get(a["local_path"]), "reference_index": a.get("reference_index"),
                 "key": [a.get("asset_id"), a.get("media_id")], "missing": a["missing"]} for a in shot["assets"]]
        note = shot["note"]
        if shot["sync_status"] in ("pending", "pushed"):
            note = "分镜同步中，暂不能修改"
        shots.append(dict(id=shot["id"], revision=shot["revision"], name=shot["name"], prompt=shot["prompt"],
                          refs=refs, note=note))

    focus = data.get("added_reference", {}).get("shot_id")
    saved = {focus} if focus else set(data.get("saved", []))
    first = next((i for i, shot in enumerate(shots) if shot["id"] in saved), 0)
    library = [dict(kind=KINDS[ref["library_type"]], key=[ref["asset_id"], ref["media_id"]],
                    name=ref["name"], subject=ref["subject"], label=ref["label"], version=ref["version"],
                    number=paths.get(ref["local_path"])) for ref in data.get("library", [])]
    payload = dict(shots=shots, review_id=data["review_id"], first=first,
                   library=library, library_errors=data.get("library_errors", {}),
                   can_edit_references=data.get("can_edit_references", False),
                   supports_reference_edit=data.get("supports_reference_edit", False),
                   supports_reference_upload=data.get("supports_reference_upload", False),
                   can_upload_reference=data.get("can_upload_reference", False),
                   reference_mode=data.get("reference_mode", "storyboard"),
                   episode=data["episode_number"], episodes=data.get("episodes", []),
                   context=f'{label} · 共 {len(shots)} 镜')
    template = Path(__file__).with_name("storyboard_prompts.html").read_text(encoding="utf-8")
    pager = Path(__file__).with_name("list_pager.js").read_text(encoding="utf-8")
    with open_card(directory, "storyboard-prompts") as card:
        path = Path(card.name)
        template = template.replace("__ROOT__", path.stem).replace("__CARD_CSS__", card_css())
        template = template.replace("__STUDIO__", card_script()).replace("__PAGER__", pager)
        for slot, source in (("__MENTIONS__", "storyboard_mentions.js"), ("__EDITOR__", "storyboard_editor.js"),
                             ("__PICKER__", "storyboard_picker.js")):
            template = template.replace(slot, Path(__file__).with_name(source).read_text(encoding="utf-8"))
        template = template.replace("__PICTURES__", pictures)
        card.write(template.replace("__DATA__", json.dumps(payload, ensure_ascii=True).replace("<", "\\u003c")))
    return card_delivery(path)
