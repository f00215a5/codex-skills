"""Resolve the output folder for a single delivery, never for settings or previews."""
from datetime import datetime
from itertools import count
import os
from pathlib import Path, PureWindowsPath
import re

FIELDS = ("output_mode", "output_dir")
DEFAULT = {"output_mode": "ask", "output_dir": ""}
QUESTION = "這次要將簡報儲存在哪個資料夾？"


def validate(settings):
    """Check portable path syntax without accessing a user's filesystem."""
    mode, folder = (settings.get(key) for key in FIELDS)
    if mode not in ("ask", "fixed", "new_folder") or not isinstance(folder, str):
        raise ValueError("請選擇輸出模式並確認輸出資料夾欄位。")
    if mode == "ask":
        if folder:
            raise ValueError("選擇每次詢問時，輸出資料夾應留空。")
        return
    invalid = "請填入輸出資料夾的完整路徑，例如 D:\\簡報 或 /Users/me/Slides。"
    if (not folder or folder.strip() != folder or len(folder) > 4096
            or re.search(r"[\x00-\x1f\x7f]", folder)):
        raise ValueError(invalid)
    if folder.startswith("/") and not folder.startswith("//"):
        if ".." in folder.split("/"):
            raise ValueError(invalid)
        return
    path = PureWindowsPath(folder)
    if (not path.is_absolute() or folder.replace("/", "\\").startswith(("\\\\?\\", "\\\\.\\"))
            or re.search(r'[<>:"|?*]', re.sub(r'^[a-zA-Z]:', '', folder))
            or any(part.endswith((" ", ".")) for part in path.parts[1:])):
        raise ValueError(invalid)


def resolve(settings, *, out=None, into=None, temporary=False):
    """Resolve an explicit single-use destination before consulting saved settings."""
    if out is not None:
        return out, "exclusive"
    if temporary:
        raise ValueError("空白模板與單頁試排請用 --out 指定新的工作目錄。")
    if into is not None:
        return into, "fixed"
    settings = {**DEFAULT, **settings}
    validate(settings)
    mode = settings["output_mode"]
    if mode == "ask":
        raise ValueError(QUESTION + " 請用 --into 指定這次的位置。")
    folder = Path(settings["output_dir"])
    if not folder.is_absolute():
        raise ValueError("此電腦不支援設定中的路徑，請重新指定輸出資料夾。")
    return folder, mode


def prepare(folder, policy):
    if policy != "new_folder":
        folder.mkdir(parents=True, exist_ok=policy == "fixed")
        return folder
    parent = folder
    parent.mkdir(parents=True, exist_ok=True)
    stem = datetime.now().strftime("簡報-%Y%m%d-%H%M%S")
    for i in count(1):
        child = parent / (stem if i == 1 else f"{stem}-{i}")
        try:
            child.mkdir()
            return child
        except FileExistsError:
            continue


def save(folder, files, policy, *, markdown=None):
    """Use one suffix for the whole set, including Markdown image references."""
    fixed = policy == "fixed"
    folder = prepare(folder, policy)
    for i in count(1):
        suffix = "" if i == 1 else f"-{i}"
        names = {name: Path(name).stem + suffix + Path(name).suffix for name in files}
        if fixed and any(os.path.lexists(folder / name) for name in names.values()):
            continue
        created = []
        try:
            for name, filename in names.items():
                body = files[name]
                if suffix and name == "slides.md" and markdown:
                    body = markdown(suffix)
                path = folder / filename
                with path.open("xb") as stream:
                    created.append(path)
                    stream.write(body if isinstance(body, bytes) else body.encode("utf-8"))
            return created
        except OSError as error:
            for path in created:
                path.unlink(missing_ok=True)
            if not fixed or not isinstance(error, FileExistsError):
                raise
