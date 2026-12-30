"""管理 slides-generate 的本機偏好設定。

個人偏好只控制啟動主題、模式和閱讀倍率。舊檔的 preview 僅保留，
不影響簡報。查詢不建立檔案，單次產製不儲存操作紀錄。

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


PathLike = Union[str, os.PathLike]

PROFILE_FIELDS = ("version", "theme", "mode", "size")
PREVIEW_VALUES = ("always", "skip", "ask")
MODE_VALUES = ("projection", "reading")
SIZE_VALUES = (100, 125, 150, 175, 200)
THEME_ID = re.compile(r"[a-z][a-z0-9-]*\Z")

# Keep the insertion order stable: the profile is intentionally a small,
# reviewable document. Preserve optional legacy fields on explicit updates.
DEFAULT_PREFERENCES: Dict[str, Any] = {
    "version": 1,
    "theme": "folio",
    "mode": "projection",
    "size": 125,
}


def default_profile() -> Path:
    """回傳預設設定檔路徑，不建立目錄或檔案。"""

    codex_home = os.environ.get("CODEX_HOME")
    root = Path(codex_home).expanduser() if codex_home else Path.home() / ".codex"
    return root / "slides-generate" / "preferences.json"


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


def _read_json(path: Path) -> Any:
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

    actual = set(value)
    expected = set(PROFILE_FIELDS) | {"preview"}
    missing = [field for field in PROFILE_FIELDS if field not in actual]
    extra = sorted(actual - expected)
    if missing or extra:
        detail = []
        if missing:
            detail.append("缺少 " + "、".join(missing))
        if extra:
            detail.append("不支援 " + "、".join(str(field) for field in extra))
        raise ValueError(f"{source}需有 version、theme、mode、size，僅另接受舊欄位 preview（{'；'.join(detail)}）")

    version = value["version"]
    if type(version) is not int or version != 1:
        raise ValueError(f"{source}的 version 必須是整數 1")

    preview = value.get("preview", "ask")
    if not isinstance(preview, str) or preview not in PREVIEW_VALUES:
        raise ValueError(f"{source}的 preview 必須是 always、skip 或 ask")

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

    return {field: value[field] for field in (*PROFILE_FIELDS, "preview") if field in value}


def _load_profile(path: Path) -> Dict[str, Any]:
    return _validate(_read_json(path), source="設定檔")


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
) -> Dict[str, Any]:
    """從來源 JSON 儲存設定；只有明確呼叫此函式才會寫檔。

    預設不覆寫既有設定。使用 ``replace=True`` 時仍會先驗證原檔；原檔
    無效就停止，避免以新檔掩蓋損壞狀態，應先用 ``reset(..., confirm=True)``
    明確重設。
    """

    source_path = Path(source).expanduser()
    settings = _validate(_read_json(source_path), source="來源設定")
    target = _profile_path(profile)

    if target.exists():
        try:
            prior = _load_profile(target)
        except ValueError as exc:
            raise ValueError("原設定檔無效，未覆寫；請先執行 reset --confirm") from exc
        if not replace:
            raise FileExistsError("設定檔已存在，預設不覆寫；如確定要變更，請加上 --replace")

        if "preview" in prior:
            settings.setdefault("preview", prior["preview"])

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
        help="設定檔路徑；省略時使用 CODEX_HOME/slides-generate/preferences.json",
    )
    commands = parser.add_subparsers(dest="command", title="命令")

    commands.add_parser("show", help="顯示是否已記錄及目前設定值")

    save_parser = commands.add_parser("save", help="從嚴格 JSON 儲存設定")
    save_parser.add_argument("--from", dest="source", required=True, metavar="FILE", help="來源 JSON")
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
            settings = save(args.source, args.profile, replace=args.replace)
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
