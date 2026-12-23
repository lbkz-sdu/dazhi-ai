"""Resolve the installed skill for this invocation, upgrading production releases on use."""
import fcntl
import hashlib
from http.client import HTTPException
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen

SKILL = Path("skills/xiaozhi")
RELEASE = SKILL / "cli/release.json"
MANIFEST = Path(".codex-plugin/plugin.json")
REPO = "https://github.com/lbkz-sdu/dazhi-ai.git"
REMOTE_RELEASE = "https://raw.githubusercontent.com/lbkz-sdu/dazhi-ai/main/plugins/xiaozhi/" + RELEASE.as_posix()
CHECK_INTERVAL = 3600


def version_key(version):
    if not isinstance(version, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("无效的正式版版本号")
    return tuple(map(int, version.split(".")))


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check_release(release):
    if release["environment"] != "production" or release["base_url"] != "https://ai-api.haokanju.cn":
        raise ValueError("更新包的发布环境不匹配")
    return version_key(release["version"])


def fetch_newer(root, current, state):
    with urlopen(REMOTE_RELEASE, timeout=4) as response:
        release = json.loads(response.read(1024 * 1024))
    if check_release(release) <= version_key(current.name):
        return current

    with tempfile.TemporaryDirectory(dir=state) as tmp:
        checkout = Path(tmp) / "repo"
        subprocess.run(["git", "clone", "--config", "core.autocrlf=false", "--quiet", "--depth", "1", "--branch", "main",
                        "--single-branch", REPO, str(checkout)], check=True, timeout=45,
                       env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        package = checkout / "plugins/xiaozhi"
        if package.resolve() != package or any(p.is_symlink() for p in package.rglob("*")):
            raise ValueError("更新包包含符号链接")
        manifest = read_json(package / MANIFEST)
        if (manifest["name"] != "xiaozhi" or manifest["version"] != release["version"]
                or read_json(package / RELEASE) != release):
            raise ValueError("发布信息已变化，稍后重试")
        required = ("SKILL.md", "bin/lbkz-ai", "cli/commands.json", "update_plugin.py")
        if not all((package / SKILL / name).is_file() for name in required):
            raise ValueError("更新包文件不完整")
        hashes = {p.relative_to(package).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in package.rglob("*") if p.is_file() and p != package / RELEASE}
        if hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest() != release["plugin_sha256"]:
            raise ValueError("插件文件与发布包校验值不一致")
        destination = root / release["version"]
        package.rename(destination)
        return destination


def resolve(skill):
    package = skill.parents[1]
    codex_dir = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser().resolve()
    root = codex_dir / "plugins/cache/lbkz/xiaozhi"
    if package.parent != root or not (package / RELEASE).is_file():
        return skill
    current = package
    try:
        if read_json(current / RELEASE)["environment"] != "production":
            return skill
        state = root.parent / ".xiaozhi-updates"
        state.mkdir(mode=0o700, exist_ok=True)
        with (state / "lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return skill
            # Old chats can still point at the previous installation after a successful upgrade.
            listing = subprocess.check_output(["codex", "plugin", "list", "-m", "lbkz", "--json"],
                                              timeout=8, stderr=subprocess.DEVNULL)
            active = next((p for p in json.loads(listing)["installed"]
                           if p["pluginId"] == "xiaozhi@lbkz" and p["enabled"]), None)
            if not active or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", active["version"]):
                return skill
            installed = root / active["version"]
            check_release(read_json(installed / RELEASE))
            current = installed
            stamp = state / ("checked-" + current.name)
            if stamp.exists() and 0 <= time.time() - stamp.stat().st_mtime < CHECK_INTERVAL:
                return current / SKILL
            current = fetch_newer(root, current, state)
            (state / ("checked-" + current.name)).touch()
    except (OSError, HTTPException, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(f"小吱自动更新检查未完成，继续使用 {current.name}：{exc}", file=sys.stderr)
    return current / SKILL


if __name__ == "__main__":
    print(resolve(Path(__file__).resolve().parent))
