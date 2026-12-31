"""Decide whether to open preferences. Only use the packaged blank sample."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import webbrowser

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import build
import config_versions as versions
import preferences
import destination
import folder_picker


# Each revision lists only newly selectable options. Do not add fixes, metadata
# or renamed fields to this list. The labels should match the controls.
ADDITIONS = {
    2: {
        "themes": "單一或多個主題",
        "icon": "左上角圖示",
        "layout_default": "內頁排版",
        "keep_selection": "返回時保留選項",
        "keyboard": "鍵盤換頁",
        "progress": "顯示進度條",
    },
    3: {"output_mode": "輸出資料夾（每次詢問、固定輸出或每次建立新資料夾）"},
}
CHOICES = {"open": "開啟設定頁", "defaults": "沿用預設值，下次不再提醒", "later": "稍後提醒"}
PROMPT = "我要調整設定"


def is_edit_request(text):
    # The host can pass through the skill token or strip the mention.
    return bool(re.fullmatch(
        r"(?:(?:\$slides-generate(?::slides-generate)?|/slides-generate:slides-generate|@互動簡報與講稿|\[@互動簡報與講稿\]\(plugin://slides-generate@[^)\s]+\))\s*)?"
        + PROMPT + r"[。！!]?", text.strip()))


def changes(state):
    seen = state["settings_revision"]
    return {key: label for revision, fields in ADDITIONS.items()
            if seen < revision <= versions.SETTINGS
            for key, label in fields.items() if key not in state}


def proceed(state, **result):
    mode = state.get("output_mode", "ask")
    output = {"mode": mode, "directory": state.get("output_dir", "")}
    if mode == "ask":
        output["question"] = destination.QUESTION
    return {"action": "continue", "output": output, **result}


def plan(state, edit=False):
    if edit or state["first_run"]:
        return {"action": "open", "reason": "first" if state["first_run"] else "edit"}
    new = changes(state)
    if not new:
        return proceed(state)
    choices = dict(CHOICES)
    if "output_mode" in new:
        choices["defaults"] = "採用預設值（每次詢問輸出位置），不再提醒更新"
    return {"action": "ask", "revision": versions.SETTINGS, "added": new,
            "question": "新增了下列設定。原有選擇會保留。\n" +
                        "\n".join("• " + label for label in new.values()) + "\n\n要開啟設定頁嗎？",
            "choices": choices}


def write_editor(folder, state, config=None):
    # Only the private settings editor receives the chosen destination, never project or CLI paths.
    preset = build.load_playback(build.ASSETS / "playback.json")
    catalog = build.style_config(config)["themes"]
    for key in (*preferences.PROFILE_FIELDS[1:], *preferences.SETUP_FIELDS, *destination.FIELDS):
        if key in state:
            preset[key] = state[key]
    if "themes" not in state:
        preset["themes"] = [state["theme"]] if state["first_run"] else list(catalog)
    if preset["theme"] not in catalog or any(key not in catalog for key in preset["themes"]):
        raise ValueError("找不到已儲存的主題，請指定對應的配色檔。原設定已保留。")
    template = build.load(build.ASSETS / "template.json")
    images = build.check(template, build.ASSETS, blank=True)
    # A saved full-width preference suppresses, but does not invalidate,
    # the template's diagonal example. Check the original as build.py does.
    template["layout_default"] = preset["layout_default"]
    page = build.audience_html(template, images, config, preset["theme"], preset["mode"],
                               preset["size"], playback=preset, blank=True, open_settings=True)
    folder.mkdir(parents=True, exist_ok=False, mode=0o700)
    page_path = folder / "index.html"
    page_path.write_bytes(page.encode("utf-8"))
    (folder / "playback.json").write_bytes((json.dumps(preset, ensure_ascii=False, indent=2)+"\n").encode("utf-8"))
    return page_path.resolve()


def chrome_path():
    candidates = []
    if sys.platform == "win32":
        for key in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            if os.environ.get(key):
                candidates.append(Path(os.environ[key]) / "Google/Chrome/Application/chrome.exe")
    elif sys.platform == "darwin":
        for folder in (Path("/Applications"), Path.home() / "Applications"):
            candidates.append(folder / "Google Chrome.app/Contents/MacOS/Google Chrome")
    else:
        candidates.extend(Path(p) for p in (shutil.which("google-chrome-stable"), shutil.which("google-chrome")) if p)
    return next((path for path in candidates if path.is_file()), None)


def launch(url, browser):
    if browser == "chrome":
        chrome = chrome_path()
        if chrome is None:
            return False
        proc = subprocess.Popen([str(chrome), "--new-tab", url], stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return proc.poll() in (None, 0)
    return webbrowser.open_new_tab(url)


def run(args):
    if args.prompt is not None and not is_edit_request(args.prompt):
        raise ValueError("這個入口只接受「我要調整設定」。")
    state = preferences.resolve(args.profile)
    result = plan(state, edit=args.edit or args.prompt is not None)
    if args.decision:
        if result["action"] != "ask" or result["revision"] != args.revision:
            raise ValueError("提醒內容已變更，請重新檢查設定。")
        if args.decision == "defaults":
            preferences.acknowledge(args.profile, state)
            return proceed(state, acknowledged=versions.SETTINGS)
        if args.decision == "later":
            return proceed(state, deferred=True)
        result = {"action": "open", "reason": "update", "added": result["added"]}
    elif args.revision is not None:
        raise ValueError("請搭配這次提醒的選擇。")
    if result["action"] != "open":
        return result
    page = write_editor(args.out, state, args.config)
    result["page"] = str(page)
    if args.prepare_only:
        result["launch"] = "prepared"
    else:
        url = page.as_uri()
        if args.browser != "chrome" or chrome_path() is not None:
            try:
                url = folder_picker.start(page, state.get("output_dir", ""))
                result["url"] = url
            except (OSError, ValueError, subprocess.SubprocessError):
                result["message"] = "無法啟動資料夾選擇器，請在設定頁直接輸入完整路徑。"
        try:
            opened = launch(url, args.browser)
        except (OSError, webbrowser.Error):
            opened = False
        result["launch"] = "requested" if opened else "manual"
        if not opened:
            result["message"] = "無法啟動指定瀏覽器。請用指定的瀏覽器開啟設定頁連結。"
    return result


def main():
    ap = argparse.ArgumentParser(description="首次使用、自訂簡報設定和新選項提醒。")
    ap.add_argument("--profile", type=Path)
    ap.add_argument("--config", type=Path, help="有使用自訂主題時，指定原配色檔")
    ap.add_argument("--out", type=Path, required=True, help="尚未建立的設定頁目錄")
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--edit", action="store_true", help="直接編輯目前設定")
    group.add_argument("--prompt", help="傳入市集的調整設定提示")
    group.add_argument("--decision", choices=CHOICES, help="收到使用者選擇後才指定")
    ap.add_argument("--revision", type=int, help="搭配 --decision 指定剛才提示的版本")
    ap.add_argument("--browser", choices=("chrome", "default"), default="default")
    ap.add_argument("--prepare-only", action="store_true", help="由呼叫端負責開啟頁面")
    args = ap.parse_args()
    try:
        print(json.dumps(run(args), ensure_ascii=False))
    except (ValueError, OSError, OverflowError) as exc:
        ap.exit(1, f"設定頁未完成，{exc}\n")


if __name__ == "__main__":
    main()
