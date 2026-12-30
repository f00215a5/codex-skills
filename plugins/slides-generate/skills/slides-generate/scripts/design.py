"""Export reusable design notes and palette files without opening a deck."""
import argparse
import json
import os
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import build
import config_versions as versions


def brief(theme, spec, note, typography):
    face = "明體" if spec["font"] == "serif" else "黑體"
    body = ("內文優先採用 Noto Sans TC，缺少時改用系統黑體"
            if spec.get("body_font") == "noto" else "內文採用系統黑體")
    details = []
    if "active_fill" in spec:
        details.append(f'選取列鋪 {spec["active_fill"]}，文字用 {spec.get("active_ink", spec["accent"])}，'
                       f'左側粗線用 {spec.get("active_line", spec["accent"])}。')
        details.append("")
    for name, (_, label) in build.STATUS.items():
        if name not in spec:
            continue
        fill = spec.get(name + "_fill")
        surface = f"使用 {fill}" if fill else "在內頁底色中混入 8% 狀態色"
        details.append(f'- {label}的框線用 {spec[name]}，標記文字用 {spec.get(name + "_ink", spec[name])}，'
                       f'選取區和下方說明{surface}。')
    return "\n".join([
        f'# {spec["label"]}（{theme}）', "",
        f'適合{note["use"]}。{note["brief"]}', "",
        f'封面底 {spec.get("cover_paper", spec["paper"])}，內頁與表格底 {spec["paper"]}，'
        f'正文 {spec["ink"]}，次要文字 {spec["muted"]}，'
        f'強調 {spec["accent"]}，結果底色 {spec["tint"]}，分隔線 {spec["rule"]}，'
        f'封面圖形用 {spec.get("art_accent", spec["accent"])} 與 {spec.get("signal", spec["accent"])}。', "",
        f'封面標題採用{face}。{body}，字重 {spec.get("body_weight", 400)}。以 16:9 桌面投影高度估算，'
        f'標題約 {typography["title"]}%，正文約 {typography["body"]}%，'
        f'表格約 {typography["data"]}%。主圖頁優先用短標題說清動作或結果，導句補足必要條件。縮短會改變原意時，保留完整標題。', "",
        '畫圖前逐頁選版。新 HTML 稿設定 layout_default 為 auto，需要例外才在單頁填 layout。表格預設全寬，兩欄文字表也要方便逐列核對。左側說明可獨立閱讀、右側表格僅作輔助時，可指定 split。泳道和多方數值比較用全寬 standard，短流程和選項可試分欄，單一主圖可試 diagonal。自製向量圖左上有透明留白時，可讓短標題與主圖共用高度，先確認文字與圖形互不遮擋。對照全寬後，主圖有放大且保留原本的閱讀順序才採用。每頁只強調一項操作或結果。箭身和轉折比格線醒目，箭頭清楚指向下一步，切換選項時維持對照位置。'
        '圖表以文字、符號及顏色共同標示狀態。原始系統截圖保持原色。', "",
        '大面積底色優先用低彩度色。靜態分組先用留白、對齊或細線，SVG 內的結果底板也要檢查。自製插圖按物件選用協調的輔助色，同一物件跨頁保持一致。'
        '可編輯的自製圖先保留原尺寸，依實際底色局部調色。仍不清楚再重繪或補局部底板，最後才移位縮圖。'
        '把最醒目的標示留給當前操作或主要結果。暗底降低次要框線亮度，保留文字和焦點對比。', "",
        '依本頁最長的結果與提示預留空間，切換時保持標題與按鈕位置。整頁無提示時不留提示區。', "",
        *details, "", note["avoid"], ""
    ])


def render(args):
    themes = build.style_config(args.config)
    builtins = build.load(build.ASSETS / "themes.json")["themes"]
    notes = build.load(build.ASSETS / "style-notes.json")
    # Validate every value before using a theme ID as an output directory.
    build.style_options(args.config, args.theme)
    exports = {}
    for key, spec in themes["themes"].items():
        note = dict(notes.get(spec.get("motif"), {
            "kind": "既有配置", "use": "延續既有簡報", "brief": "使用既有主題，按正文與表格的閱讀順序配置文字。",
            "avoid": "不要用裝飾或色塊遮住圖內文字。", "motif": "播放符號"
        }))
        # A brand override may replace the colours used in a named recipe.
        if spec != builtins.get(key):
            note.update(kind="自訂配色", use="指定版型", brief="沿用指定色票，標題與圖說依同一條基線對齊。",
                        avoid="以設定檔的實際色碼為準，切換後核對文字、背景、焦點與狀態。")
        config = dict(default=key, themes={key:spec}, typography=themes["typography"])
        config = versions.stamp(config, versions.STYLE)
        style = json.dumps(config, ensure_ascii=False, indent=2) + "\n"
        text = brief(key, spec, note, themes["typography"])
        if not args.theme or key == args.theme:
            exports[f"styles/{key}/style.json"] = style
            exports[f"styles/{key}/design.md"] = text
    return exports


def main():
    ap = argparse.ArgumentParser(description="匯出設計文字稿與配色檔")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--theme")
    ap.add_argument("--config", default=os.environ.get("SLIDES_GENERATE_CONFIG"))
    args = ap.parse_args()
    try:
        files = render(args)
        args.out.mkdir(parents=True, exist_ok=False)
        for filename, content in files.items():
            path = args.out / filename
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        print("設計檔已匯出至", args.out / "styles")
    except (OSError, ValueError, OverflowError) as exc:
        sys.exit(f"匯出失敗，{exc}")


if __name__ == "__main__":
    main()
