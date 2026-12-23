"""Build the project's script prompt selector from the bundled CLI's live catalogs."""
import argparse
import html
import json
import runpy
import subprocess
import sys
from pathlib import Path
from string import Template

HERE = Path(__file__).resolve().parent


def options(project_id, action, label, selected=None):
    choices = {}
    page = 1
    while True:
        result = subprocess.run(
            [sys.executable, str(HERE / "bin/lbkz-ai"), "script", action,
             "--project-id", str(project_id), "--page", str(page), "--page-size", "100"],
            capture_output=True, text=True, encoding="utf-8",
        )
        reply = json.loads(result.stdout)
        if result.returncode or reply["code"] != 200:
            raise ValueError(f"{label}查询失败（{reply['code']}）：{reply.get('message', '')}")
        catalog = reply["data"]
        before = len(choices)
        for row in catalog["list"]:
            identifier = int(row["id"])
            if identifier <= 0:
                raise ValueError(f"{label}返回无效 ID")
            choices[identifier] = str(row["skill_name"]).strip()
        if len(choices) >= int(catalog["count"]):
            break
        if len(choices) == before:
            raise ValueError(f"{label}列表不完整，请重新查询")
        page += 1
    if selected is not None and selected not in choices:
        raise ValueError(f"{label}中查不到选定模板 #{selected}，请刷新候选列表")
    rows = ['<option value="" disabled' + (' selected' if selected is None else '') + '>请选择</option>',
            '<option value="upload">本地上传 ZIP…</option>']
    for identifier, name in choices.items():
        active = ' selected' if identifier == selected else ''
        rows.append(f'<option value="{identifier}"{active}>{html.escape(name)} · #{identifier}</option>')
    return ''.join(rows)


def build(project_id, mode, directory, asset_skill_id=None, skill_id=None, *, project_name=None):
    asset = options(project_id, "asset-prompts", "拆资产格式-样本提示词", asset_skill_id)
    if project_name is None:
        client = runpy.run_path(str(HERE / "bin/lbkz-ai"))
        project_name = client["project_display_name"](project_id)
    storyboard = ""
    if mode == 2:
        rows = options(project_id, "storyboard-prompts", "拆分镜格式-样本提示词", skill_id)
        storyboard = ('<label class="form-label">分镜拆解模板'
                      '<select class="form-select" name="skill_id" required>'
                       + rows + '</select></label>')
    template = Template((HERE / "prompt_picker.html").read_text(encoding="utf-8"))
    directory = directory.resolve()
    sys.path.insert(0, str(HERE / "cli"))
    from card_delivery import card_script, card_css, card_delivery, open_card
    with open_card(directory, "script-prompts") as output:
        path = Path(output.name)
        output.write(template.substitute(picker=path.stem, project=html.escape(project_name), mode=mode,
                                         asset=asset, storyboard=storyboard, css=card_css(), studio=card_script()))
    return {**card_delivery(path), "picker_id": path.stem, "project_id": project_id, "project_name": project_name, "gen_mode": mode,
            "submitted": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-id", type=int, required=True)
    parser.add_argument("--gen-mode", type=int, choices=(1, 2), default=2)
    parser.add_argument("--chat-picker", type=Path, required=True)
    parser.add_argument("--asset-skill-id", type=int)
    parser.add_argument("--skill-id", type=int)
    args = parser.parse_args()
    try:
        data = build(args.project_id, args.gen_mode, args.chat_picker, args.asset_skill_id, args.skill_id)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({"code": 1, "message": str(error)}, ensure_ascii=False))
        sys.exit(1)
    print(json.dumps({"code": 200, "data": data}, ensure_ascii=False))
