"""Format numbers select the reader. Plugin release IDs only identify the writer."""
import json
from pathlib import Path
import re

PLAYBACK = 4
PROFILE = 4
STYLE = 1
# Bump only when there are new user choices. Never infer this from WRITER.
SETTINGS = 3
RELEASE_PATTERN = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"


def check_release(value):
    if not isinstance(value, str) or len(value) > 128 or not re.fullmatch(RELEASE_PATTERN, value):
        raise ValueError("plugin_version 需為外掛版本，例如 0.4.0 或 0.4.0-rc.1")
    return value


def writer_version():
    skill = Path(__file__).resolve().parents[1]
    for directory in (".codex-plugin", ".claude-plugin"):
        manifest = skill.parent.parent / directory / "plugin.json"
        if manifest.is_file():
            info = json.loads(manifest.read_text(encoding="utf-8-sig"))
            if info.get("name") == "slides-generate":
                return check_release(info.get("version"))
    # A standalone skill can be copied without the plugin root.
    bundled = json.loads((skill / "assets" / "playback.json").read_text(encoding="utf-8-sig"))
    return check_release(bundled.get("plugin_version"))


WRITER = writer_version()


def stamp(data, schema):
    return {"version": schema, "plugin_version": WRITER,
            **{k: v for k, v in data.items() if k not in ("version", "plugin_version")}}


def read_version(data, latest, kind, *, unversioned=False, writer_since=None):
    if not isinstance(data, dict):
        raise ValueError(f"{kind}最外層需為 JSON 物件")
    if unversioned and "version" not in data and "plugin_version" not in data:
        return 0
    version = data.get("version")
    if type(version) is not int or not 1 <= version <= latest:
        raise ValueError(f"{kind}的 version 不支援，請使用相容的設定檔或更新外掛")
    if version >= (latest if writer_since is None else writer_since):
        check_release(data.get("plugin_version"))
    elif "plugin_version" in data:
        raise ValueError(f"{kind}的舊格式不能混用 plugin_version")
    return version
