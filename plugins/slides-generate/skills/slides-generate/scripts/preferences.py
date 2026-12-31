"""管理 slides-generate 的本機偏好設定。

個人偏好可記錄首次啟動、可用主題、左上圖示、模式、閱讀倍率和輸出資料夾。
讀取舊偏好時轉成目前格式，略過已停用的 preview。查詢和單次產製不寫檔。

命令列：

    python scripts/preferences.py [--profile FILE] show
    python scripts/preferences.py [--profile FILE] save --from FILE [--replace]
    python scripts/preferences.py [--profile FILE] reset --confirm

Python 3.9+、僅使用標準庫。
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from typing import Any, Dict, Mapping, Optional, Union

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import config_versions as versions
import destination

PathLike = Union[str, os.PathLike]

PROFILE_FIELDS = ("version", "theme", "mode", "size")
SETUP_FIELDS = ("first_run", "themes", "icon", "layout_default", "keep_selection", "keyboard", "progress")
MODE_VALUES = ("projection", "reading")
SIZE_VALUES = (100, 125, 150, 175, 200)
THEME_ID = re.compile(r"[a-z][a-z0-9-]*\Z")

# Defaults describe a new user. Older saved profiles are returning users.
DEFAULT_PREFERENCES: Dict[str, Any] = versions.stamp({
    "settings_revision": versions.SETTINGS,
    "first_run": True,
    **destination.DEFAULT,
    "theme": "folio",
    "mode": "projection",
    "size": 125,
}, versions.PROFILE)


def default_profile() -> Path:
    """回傳預設設定檔路徑，不建立目錄或檔案。"""

    # Claude Code also expands the data path in SKILL.md for --profile.
    if os.environ.get("CLAUDE_PLUGIN_DATA"):
        folder = Path(os.environ["CLAUDE_PLUGIN_DATA"]).expanduser()
    elif os.environ.get("CLAUDECODE") == "1":
        folder = Path(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude").expanduser() / "slides-generate"
    else:
        folder = Path(os.environ.get("CODEX_HOME") or "~/.codex").expanduser() / "slides-generate"
    # Keep the existing profile location. Only the JSON version identifies its format.
    full = folder / "preferences-v2.json"
    return full if full.is_file() else folder / "preferences.json"


def _profile_path(profile: Optional[PathLike]) -> Path:
    if profile is None:
        return default_profile()
    return Path(profile).expanduser()


def _duplicate_free_object(pairs: list) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"JSON 欄位重複：{key}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    # json.loads accepts NaN and Infinity by default although they are not
    # valid JSON values. Profiles deliberately use strict JSON.
    raise ValueError(f"JSON 不接受 {value}")


def read_json(path: Path) -> Any:
    """嚴格讀取 UTF-8 JSON，拒絕重複欄位和非有限常數。"""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"設定檔不是有效的 UTF-8：{path}") from exc
    except OSError as exc:
        raise OSError(f"無法讀取設定檔：{path}") from exc

    try:
        return json.loads(
            text,
            object_pairs_hook=_duplicate_free_object,
            parse_constant=_reject_constant,
        )
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"設定檔不是有效的 JSON：第 {exc.lineno} 行、第 {exc.colno} 欄"
        ) from exc
    except ValueError as exc:
        # This includes duplicate keys and non-JSON constants rejected above.
        raise ValueError(f"設定檔 JSON 格式錯誤：{exc}") from exc


def _validate(value: Any, *, source: str = "設定") -> Dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{source}最外層必須是 JSON 物件")

    version = versions.read_version(value, versions.PROFILE, source, writer_since=2)
    actual = set(value)
    expected = set(PROFILE_FIELDS) | set(SETUP_FIELDS)
    if version >= 2:
        expected.add("plugin_version")
    else:
        expected.add("preview")
    if version >= 3:
        expected.add("settings_revision")
        revision = value.get("settings_revision")
        if type(revision) is not int or not 1 <= revision <= versions.SETTINGS:
            raise ValueError(f"{source}的 settings_revision 不支援，請檢查設定或更新外掛")
    if version >= 4:
        expected.update(destination.FIELDS)
        if revision >= 3 or actual.intersection(destination.FIELDS):
            destination.validate(value)
    elif version == 3 and revision > 2:
        raise ValueError(f"{source}的 settings_revision 與格式不符")
    missing = [field for field in PROFILE_FIELDS if field not in actual]
    extra = sorted(actual - expected)
    if missing or extra:
        detail = []
        if missing:
            detail.append("缺少 " + "、".join(missing))
        if extra:
            detail.append("不支援 " + "、".join(str(field) for field in extra))
        raise ValueError(f"{source}欄位有誤（{'、'.join(detail)}）")

    theme = value["theme"]
    if not isinstance(theme, str) or not THEME_ID.fullmatch(theme):
        raise ValueError(f"{source}的 theme 必須是英文小寫主題 id（可含數字及連字號）")

    mode = value["mode"]
    if not isinstance(mode, str) or mode not in MODE_VALUES:
        raise ValueError(f"{source}的 mode 必須是 projection 或 reading")

    size = value["size"]
    if type(size) is not int or size not in SIZE_VALUES:
        allowed = "、".join(str(number) for number in SIZE_VALUES)
        raise ValueError(f"{source}的 size 必須是 {allowed} 其中之一")

    for key in ("first_run", "keyboard", "progress", "keep_selection"):
        if key in value and type(value[key]) is not bool:
            raise ValueError(f"{source}的 {key} 需使用 true 或 false")
    if "themes" in value:
        keys = value["themes"]
        if (not isinstance(keys, list) or not keys or
                not all(isinstance(k, str) and THEME_ID.fullmatch(k) for k in keys)
                or len(set(keys)) != len(keys) or theme not in keys):
            raise ValueError("請選一個或多個不同的主題，並包含開啟時的主題")
    if value.get("layout_default","auto") not in ("auto","standard"):
        raise ValueError("預設版面需為 auto 或 standard")
    if "icon" in value:
        from branding import validate_icon
        validate_icon(value["icon"])
    result = {key: value[key] for key in (*PROFILE_FIELDS[1:], *SETUP_FIELDS) if key in value}
    if version < 3:
        # v1 was used for both 0.3 and extended trials. v2 already knew
        # the 0.4 choices, even if optional fields were intentionally omitted.
        complete = all(k in value for k in SETUP_FIELDS if k != "first_run")
        result["settings_revision"] = 2 if version >= 2 or complete else 1
        return versions.stamp(result, versions.PROFILE)
    result["settings_revision"] = revision
    if version == 3:
        # Keep the last acknowledged revision. Defaults must not hide an upgrade.
        return versions.stamp(result, versions.PROFILE)
    return dict(value)


def _load_profile(path: Path) -> Dict[str, Any]:
    state = _validate(read_json(path), source="設定檔")
    # Existing profiles predate the introduction and remain valid returning users.
    state.setdefault("first_run", False)
    return state


def resolve(profile: Optional[PathLike] = None) -> Dict[str, Any]:
    """讀取偏好；缺檔時回傳預設值且不建立設定檔。

    ``profile`` 可傳 ``pathlib.Path`` 或其他 ``os.PathLike``。檔案存在但
    內容損壞或欄位不合法時會拋出 ``ValueError``；讀取權限等作業系統錯誤
    會拋出 ``OSError``。
    """

    path = _profile_path(profile)
    if not path.exists():
        return dict(DEFAULT_PREFERENCES)
    return _load_profile(path)


def show(profile: Optional[PathLike] = None) -> Dict[str, Any]:
    """回傳 ``show`` 命令的資料，不寫入設定檔。"""

    path = _profile_path(profile)
    return {"recorded": path.exists(), "settings": resolve(path)}


def acknowledge(profile, state):
    """Remember an explicit 'use defaults' choice without filling optional settings."""
    path = _profile_path(profile)
    if state["first_run"] or not path.is_file() or _load_profile(path) != state:
        raise ValueError("設定已變更，請重新檢查可用選項。")
    updated = versions.stamp({**destination.DEFAULT, **state, "settings_revision": versions.SETTINGS},
                             versions.PROFILE)
    _validate(updated)
    _atomic_write(path, updated, replace=True)


def _sync_parent(path: Path) -> None:
    """在支援的平台同步目錄項目；Windows 不對目錄做 fsync。"""

    if os.name == "nt":
        return
    try:
        descriptor = os.open(str(path), os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _atomic_write(path: Path, settings: Mapping[str, Any], *, replace: bool) -> None:
    """以同一目錄的暫存檔原子替換，並在替換後回讀驗證。"""

    parent = path.parent
    try:
        parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise OSError(f"無法建立設定檔目錄：{parent}") from exc

    descriptor = -1
    temporary: Optional[Path] = None
    try:
        descriptor, name = tempfile.mkstemp(
            prefix=f".{path.name}.", suffix=".tmp", dir=str(parent)
        )
        temporary = Path(name)
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            descriptor = -1
            json.dump(dict(settings), stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())

        # Validate the bytes before exposing them as the profile.
        if _load_profile(temporary) != dict(settings):
            raise OSError("暫存設定檔回讀結果不一致")
        if replace:
            os.replace(str(temporary), str(path))
        elif os.name == "nt":
            # Windows rename never replaces a file, even if it appears mid-save.
            os.rename(str(temporary), str(path))
        else:
            # Publish the complete file only if another writer did not get there first.
            os.link(str(temporary), str(path))
            temporary.unlink()
        temporary = None
        _sync_parent(parent)

        if _load_profile(path) != dict(settings):
            raise OSError("設定檔寫入後回讀結果不一致")
    except (OSError, ValueError):
        if descriptor != -1:
            try:
                os.close(descriptor)
            except OSError:
                pass
        if temporary is not None:
            try:
                temporary.unlink()
            except OSError:
                pass
        raise


def save(
    source: PathLike,
    profile: Optional[PathLike] = None,
    *,
    replace: bool = False,
    playback: bool = False,
) -> Dict[str, Any]:
    """從來源 JSON 儲存設定；只有明確呼叫此函式才會寫檔。

    預設不覆寫既有設定。使用 ``replace=True`` 時仍會先驗證原檔；原檔
    無效就停止，避免以新檔掩蓋損壞狀態，應先用 ``reset(..., confirm=True)``
    明確重設。
    """

    source_path = Path(source).expanduser()
    if playback:
        from build import load_playback
        original = read_json(source_path)
        source_data = load_playback(source_path, value=original)
        if source_data["first_run"]:
            raise ValueError("請先套用設定並重新匯出，再儲存為個人偏好")
        # Old exports never contained an output choice. Preserve it if already
        # saved, otherwise prompt at the next launch.
        if original["version"] < 4:
            for key in destination.FIELDS:
                source_data.pop(key)
        revision = 3 if "output_mode" in source_data else 2
        settings = _validate(versions.stamp(dict(source_data, settings_revision=revision),
                                            versions.PROFILE), source="播放設定")
    else:
        source_data = _validate(read_json(source_path), source="來源設定")
        settings = versions.stamp(source_data, versions.PROFILE)
    target = _profile_path(profile)

    if target.exists():
        try:
            prior = _load_profile(target)
        except ValueError as exc:
            raise ValueError("原設定檔無效，未覆寫；請先執行 reset --confirm") from exc
        if not replace:
            raise FileExistsError("設定檔已存在，預設不覆寫；如確定要變更，請加上 --replace")

        for key in (*SETUP_FIELDS, *destination.FIELDS):
            if key in prior:
                settings.setdefault(key, prior[key])
        settings["settings_revision"] = max(prior["settings_revision"], settings["settings_revision"])
        _validate(settings)

    settings.setdefault("first_run", False)
    _atomic_write(target, settings, replace=replace)
    return dict(settings)


def reset(profile: Optional[PathLike] = None, *, confirm: bool = False) -> bool:
    """在明確確認後移除設定檔，回傳移除後是否不存在。"""

    if not confirm:
        raise ValueError("重設設定檔需要明確指定 --confirm")

    path = _profile_path(profile)
    # ``exists`` 不會辨認失效 symlink；移除它仍是安全且明確的 reset。
    if path.exists() or path.is_symlink():
        if path.is_dir() and not path.is_symlink():
            raise OSError(f"設定路徑不是檔案，無法重設：{path}")
        try:
            path.unlink()
        except OSError as exc:
            raise OSError(f"無法重設設定檔：{path}") from exc
    if path.exists() or path.is_symlink():
        raise OSError(f"設定檔重設後仍存在：{path}")
    return True


class _ArgumentParser(argparse.ArgumentParser):
    """讓參數錯誤也維持台灣繁體中文。"""

    def error(self, message: str) -> None:  # pragma: no cover - argparse path
        self.print_usage(sys.stderr)
        self.exit(2, "錯誤：參數格式有誤，請使用 --help 查看用法。\n")


def _parser() -> argparse.ArgumentParser:
    parser = _ArgumentParser(
        description="查看、儲存或重設 slides-generate 的本機偏好設定。"
    )
    parser.add_argument(
        "--profile",
        metavar="FILE",
        help="指定個人設定檔，優先於 Claude 或 Codex 的預設路徑",
    )
    commands = parser.add_subparsers(dest="command", title="命令")

    commands.add_parser("show", help="顯示是否已記錄及目前設定值")

    save_parser = commands.add_parser("save", help="從嚴格 JSON 儲存設定")
    save_parser.add_argument("--from", dest="source", required=True, metavar="FILE", help="來源 JSON")
    save_parser.add_argument("--playback", action="store_true", help="經同意後將試播設定存為個人偏好")
    save_parser.add_argument(
        "--replace", action="store_true", help="明確要求變更時才覆寫既有設定"
    )

    reset_parser = commands.add_parser("reset", help="重設本機設定")
    reset_parser.add_argument("--confirm", action="store_true", help="確認移除設定檔")
    return parser


def main(argv: Optional[list] = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_usage(sys.stderr)
        print("錯誤：請指定 show、save 或 reset。", file=sys.stderr)
        return 2

    try:
        if args.command == "show":
            print(json.dumps(show(args.profile), ensure_ascii=False))
        elif args.command == "save":
            settings = save(args.source, args.profile, replace=args.replace, playback=args.playback)
            print(json.dumps({"saved": True, "settings": settings}, ensure_ascii=False))
        else:
            reset(args.profile, confirm=args.confirm)
            print(json.dumps({"reset": True, "recorded": False}, ensure_ascii=False))
    except (OSError, ValueError) as exc:
        print(f"錯誤：{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover - exercised by CLI tests
    raise SystemExit(main())
