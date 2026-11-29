"""Build the project's script prompt selector from the bundled CLI's live catalogs."""
import argparse
import html
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from string import Template

HERE = Path(__file__).resolve().parent


def options(project_id, action, label):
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
    if not choices:
        raise ValueError(f"{label}暂无可选项")
    return "".join(f'<option value="{i}">{html.escape(name)} · #{i}</option>' for i, name in choices.items())


def build(project_id, mode, directory):
    asset = options(project_id, "asset-prompts", "拆资产格式-样本提示词")
    storyboard = ""
    if mode == 2:
        rows = options(project_id, "storyboard-prompts", "拆分镜格式-样本提示词")
        storyboard = ('<label class="form-label">拆分镜格式-样本提示词'
                      '<select class="form-select" name="skill_id" required>'
                      '<option value="" selected disabled>请选择</option>' + rows + '</select></label>')
    template = Template((HERE / "prompt_picker.html").read_text(encoding="utf-8"))
    css = (HERE / "cli" / "picker_actions.css").read_text(encoding="utf-8")
    directory = directory.resolve()
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", prefix="script-prompts-",
                                     suffix=".html", dir=directory, delete=False) as output:
        path = Path(output.name)
        output.write(template.substitute(picker=path.stem, project=project_id, mode=mode,
                                         asset=asset, storyboard=storyboard, action_css=css))
    return {"path": str(path), "picker_id": path.stem, "project_id": project_id, "gen_mode": mode,
            "submitted": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-id", type=int, required=True)
    parser.add_argument("--gen-mode", type=int, choices=(1, 2), default=2)
    parser.add_argument("--chat-picker", type=Path, required=True)
    args = parser.parse_args()
    try:
        data = build(args.project_id, args.gen_mode, args.chat_picker)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({"code": 1, "message": str(error)}, ensure_ascii=False))
        sys.exit(1)
    print(json.dumps({"code": 200, "data": data}, ensure_ascii=False))
