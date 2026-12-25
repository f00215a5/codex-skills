"""Build a self-contained audience deck and a separate rehearsal script. Python 3.9+."""
import argparse
import base64
import html
import json
import math
import os
from pathlib import Path
import re
import struct
import sys
import zlib

ASSETS = Path(__file__).resolve().parent.parent / "assets"
COLORS = ("paper", "ink", "muted", "accent", "tint", "rule")
FONTS = {"sans": '"Microsoft JhengHei","PingFang TC","Noto Sans TC",sans-serif',
         "serif": '"Songti TC","Noto Serif TC","PMingLiU",serif'}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load(path):
    obj = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    require(isinstance(obj, dict), "JSON 最外層需為物件")
    return obj


def words(obj, *fields):
    for key in fields:
        require(isinstance(obj.get(key), str) and obj[key].strip(), f"{key} 需要文字")


def number(value, field):
    require(type(value) in (int, float) and math.isfinite(value) and value >= 0,
            f"{field} 需要非負數")
    return value


def listing(value, name, count=1):
    require(isinstance(value, list) and len(value) >= count, f"{name} 至少需 {count} 筆")
    return value


def clean_png(folder, image):
    # Strip ancillary chunks, including EXIF and textual metadata. Pixel review is still needed.
    rel = Path(image)
    require(not rel.drive and not rel.root and ".." not in rel.parts, "圖片請用相對路徑")
    path = (folder / rel).resolve()
    require(folder in path.parents and path.suffix.lower() == ".png", "限輸入目錄內的 PNG")
    data = path.read_bytes()
    require(data.startswith(b"\x89PNG\r\n\x1a\n"), "圖片不是 PNG")
    out = bytearray(data[:8])
    pos = 8
    chunks = []
    while pos + 12 <= len(data):
        length, kind = struct.unpack_from(">I4s", data, pos)
        end = pos + length + 12
        require(end <= len(data) and zlib.crc32(data[pos+4:end-4]) == int.from_bytes(
            data[end-4:end], "big"), "PNG 損毀")
        if kind in (b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS", b"sRGB", b"gAMA", b"cHRM"):
            out.extend(data[pos:end])
        chunks.append(kind)
        if kind == b"IEND":
            break
        pos = end
    require(chunks and chunks[0] == b"IHDR" and b"IDAT" in chunks and chunks[-1] == b"IEND",
            "PNG 缺少必要區段")
    return bytes(out)


def flow_parts(flow):
    """Validate routes and return only the fields actually shown to the audience."""
    require(isinstance(flow, dict), "flow 需為物件")
    kind = flow.get("kind")
    require(kind in ("linear", "decision", "lanes", "compare"), "未知圖解類型")
    items = listing(flow.get("items"), "items", 2)
    fields = {"linear": ("label", "detail"), "decision": ("label", "action", "detail"),
              "lanes": ("role", "label"), "compare": ("label",)}[kind]
    require(len(items) <= (4 if kind == "decision" else 5), "圖解節點太多，請按階段拆圖")
    require(set(flow) <= {"kind", "items", *{"decision": ("start", "end"),
            "compare": ("before", "after", "unit", "effect")}.get(kind, ())}, "圖解有未支援的欄位")
    visible, notes = [], []
    if kind == "decision":
        words(flow, "start", "end")
        visible += [flow["start"], flow["end"]]
    if kind == "compare":
        words(flow, "before", "after", "unit", "effect")
        visible += [flow["before"], flow["after"], flow["effect"]]
    roles, names = [], set()
    stopped = False
    for item in items:
        require(isinstance(item, dict), "圖解分項需為物件")
        words(item, *fields)
        allowed = set(fields) | {"decision": {"stop"}, "compare": {"before","after"}}.get(kind,set())
        require(set(item) <= allowed, "圖解分項有未支援的欄位")
        require(item["label"] not in names, "圖解節點名稱重複")
        names.add(item["label"])
        visible.append(item["label"])
        if kind == "decision":
            stop = item.get("stop", False)
            require(type(stop) is bool and not (stopped and not stop), "請將停止分支排在最後")
            visible.append(item["action"])
            if stop:
                visible.append("停止")
            notes.append(item["detail"])
            stopped = stop
        elif kind == "lanes":
            if item["role"] not in roles:
                roles.append(item["role"])
        elif kind == "linear":
            visible.append(item["detail"])
        else:
            for key in ("before", "after"):
                value = number(item.get(key), key)
                visible.append(f'{value}{flow["unit"]}')
    if kind == "decision":
        require(not items[0].get("stop"), "至少需要一條可通往終點的路徑")
        visible.append(max(notes, key=lambda x: len(re.sub(r"\s+", "", x))))
    if kind == "lanes":
        require(2 <= len(roles) <= 4, "泳道圖需有兩到四個角色")
        visible.extend(roles)
    return visible


def check_slide(page, folder):
    words(page, "title", "lead", "visual", "say", "cue")
    for key in ("operate", "wait"):
        number(page.get(key), key)
    modes = [k for k in ("flow", "steps", "choices", "columns", "image") if k in page]
    require(len(modes) == 1, "請選用 flow、steps、choices、columns 或 image 其中一種")
    mode = modes[0]
    if mode == "flow":
        flow_parts(page["flow"])
        return None
    if mode == "image":
        words(page, "image", "alt")
        require(page.get("reviewed") is True, "請先人工檢查圖片遮蔽，再設定 reviewed")
        return clean_png(folder, page["image"])
    if mode == "columns":
        cols = listing(page[mode], mode)
        require(all(isinstance(c, str) and c.strip() for c in cols), "欄名不可空白")
        for row in listing(page.get("rows"), "rows"):
            require(isinstance(row, list) and len(row) == len(cols)
                    and all(isinstance(c, str) for c in row), "各列須為與欄數一致的字串陣列")
        nums = page.get("numeric", [])
        require(isinstance(nums, list) and all(type(n) is int and 0 <= n < len(cols) for n in nums),
                "numeric 需填有效的欄索引")
    else:
        labels = set()
        if mode == "choices":
            words(page, "question")
        for item in listing(page[mode], mode, 2 if mode == "choices" else 1):
            require(isinstance(item, dict), "分項需為物件")
            words(item, "label", *(("action", "result") if mode == "choices" else ("detail",)))
            if mode == "choices":
                require(item["label"] not in labels, "選項名稱重複")
                labels.add(item["label"])
    return None


def check(data, folder):
    words(data, "title", "label")
    require(type(data.get("example")) is bool, "example 需註明是否為示例")
    if "minutes" in data:
        require(number(data["minutes"], "minutes") > 0, "時長需大於零")
    number(data.get("qa_seconds", 0), "qa_seconds")
    images = {}
    for i, page in enumerate(listing(data.get("slides"), "slides"), 1):
        try:
            require(isinstance(page, dict), "每頁需為物件")
            image = check_slide(page, folder)
            if image:
                images[i] = image
        except ValueError as exc:
            raise ValueError(f"第 {i} 頁，{exc}") from exc
    requested = data.get("required_flows", [])
    require(isinstance(requested, list) and all(k in ("linear","decision","lanes","compare") for k in requested),
            "required_flows 請列出需要的圖解類型")
    shown = {p["flow"]["kind"] for p in data["slides"] if "flow" in p}
    missing = set(requested) - shown
    require(not missing, "缺少指定圖解 " + "、".join(sorted(missing)))
    return images


def e(value):
    return html.escape(value, quote=True)


def density(page):
    """Estimate the busiest visible state, excluding navigation and speaker notes."""
    def count(*parts):
        return sum(len(re.sub(r"\s+", "", text)) for text in parts)

    total = count(page["title"], page["lead"])
    notes = []
    if "flow" in page:
        total += count(*flow_parts(page["flow"]))
    elif "steps" in page:
        items = page["steps"]
        total += sum(count(item["label"], item["detail"]) for item in items)
        if len(items) > 5 or any(count(item["detail"]) > 30 for item in items):
            notes.append("檢查流程長度，必要時拆頁")
    elif "columns" in page:
        total += count(*page["columns"]) + sum(count(*r) for r in page["rows"])
        if len(page["columns"]) > 4 or len(page["rows"]) > 5:
            notes.append("檢查表格欄列與數字對齊")
    elif "choices" in page:
        items = page["choices"]
        total += count(page["question"], *(item["label"] for item in items))
        total += max(count(item["label"], item["action"], item["result"]) for item in items)
        if len(items) > 4:
            notes.append("選項超過四個，檢查是否可分組")
    else:
        notes.append("另查圖中文字與放大效果")
    if total > 120:
        notes.append("資訊較多，先移除重複說明或移至講稿")
    return total, notes


def style_options(path, selected):
    config = load(ASSETS / "themes.json")
    themes = config["themes"]
    typography = config["typography"]
    if path:
        custom = load(path)
        require(set(custom) <= {"default", "themes", "typography"} and isinstance(custom.get("themes", {}), dict),
                "設定只接受 default、themes 與 typography")
        ratios = custom.get("typography", {})
        require(isinstance(ratios, dict) and set(ratios) <= set(typography), "字級欄位有誤")
        typography.update(ratios)
        for key, values in custom.get("themes", {}).items():
            require(isinstance(values, dict), "主題需為物件")
            themes[key] = {**themes.get(key, {}), **values}
        config.update({k: custom[k] for k in ("default",) if k in custom})
    selected = selected or config["default"]
    require(isinstance(selected, str) and selected in themes, "找不到指定主題")
    ranges = {"title": (6, 7), "outcome": (4.5, 5.5), "body": (3.3, 3.8),
              "data": (3, 3.5), "note": (2.5, 2.8)}
    for k, (lo, hi) in ranges.items():
        require(lo <= number(typography.get(k), k) <= hi, f"typography.{k} 需介於 {lo} 和 {hi}")
    ratios = ";".join(f"--{k}-ratio:{typography[k]}" for k in ranges)
    css, options = [":root{" + ratios + "}"], []
    for key, theme in themes.items():
        require(re.fullmatch("[a-z][a-z0-9-]*", key), "主題 ID 請用小寫英文、數字與連字號")
        words(theme, "label", "font", *COLORS)
        require(set(theme) <= {"label", "font", "scale", *COLORS}, "主題屬性有誤")
        require(theme["font"] in FONTS and .85 <= number(theme.get("scale", 1), "scale") <= 1.25,
                "字型或字級比例有誤")
        if "scale" in theme:
            print("舊版 scale 已停用，請用 typography 統一設定各主題的字級。", file=sys.stderr)
        require(all(re.fullmatch("#[0-9a-fA-F]{6}", theme[k]) for k in COLORS), "色碼須用 #RRGGBB")
        props = [f"--{k}:{theme[k]}" for k in COLORS]
        props.append(f'--heading:{FONTS[theme["font"]]}')
        css.append(f'html[data-theme="{key}"]' + "{" + ";".join(props) + "}")
        flag = " selected" if key == selected else ""
        options.append(f'<option value="{key}"{flag}>{e(theme["label"])}</option>')
    return selected, "\n".join(css), "".join(options)


def flow_html(flow):
    kind, items = flow["kind"], flow["items"]
    n = len(items)
    labels = dict(linear="步驟圖", decision="分支流程圖", lanes="角色泳道圖", compare="前後差異圖")
    out = [f'<figure class="diagram {kind}" aria-label="{labels[kind]}" style="--n:{n}">']
    if kind == "compare":
        maximum = max(1, *(it[k] for it in items for k in ("before","after")))
        out.append(f'<div class="pair headings"><strong>{e(flow["before"])}</strong>'
                   f'<strong>{e(flow["after"])}</strong></div>')
        for it in items:
            out.append(f'<div class="pair"><strong>{e(it["label"])}</strong>')
            for key in ("before", "after"):
                pct = it[key] / maximum * 100
                out.append(f'<div class="bar {key}"><span class="sr">{e(flow[key])} </span>'
                           f'<i aria-hidden="true" style="--pct:{pct:.4f}%"></i>'
                           f'<b>{it[key]}{e(flow["unit"])}</b></div>')
            out.append('</div>')
        out.append(f'<figcaption>{e(flow["effect"])}</figcaption>')
    elif kind == "decision":
        count = sum(not it.get("stop") for it in items)
        out.append(f'<div class="origin">{e(flow["start"])}</div>'
                   f'<div class="paths" role="group" aria-label="{e(flow["start"])}" style="--pass:{count}">')
        for j, it in enumerate(items):
            stop = it.get("stop", False)
            end = '<em>停止</em>' if stop else f'<em class="single-end">→ {e(flow["end"])}</em>'
            out.append(f'<div class="route {"stop" if stop else "pass"}" data-route="{j+1}">'
                       f'<button type="button" aria-pressed="{str(j==0).lower()}">'
                       f'<strong>{e(it["label"])}</strong><span>{e(it["action"])}</span>{end}</button>'
                       f'<span class="print-note">{e(it["detail"])}</span></div>')
        out.append(f'<div class="finish">{e(flow["end"])}</div></div>'
                   '<figcaption aria-live="polite">')
        for j, it in enumerate(items):
            out.append(f'<span{"" if j==0 else " hidden"}>{e(it["detail"])}</span>')
        out.append('</figcaption>')
    else:
        roles = list(dict.fromkeys(it["role"] for it in items)) if kind=="lanes" else []
        out.append(f'<div class="tracks" style="--rows:{len(roles) or 1}">')
        for i, role in enumerate(roles):
            out.append(f'<div class="rail" aria-hidden="true" style="grid-row:{i+1}"><strong>{e(role)}</strong></div>')
        for j, it in enumerate(items):
            row = roles.index(it["role"]) if roles else 0
            delta = roles.index(items[j+1]["role"])-row if roles and j<n-1 else 0
            col = j + (2 if roles else 1)
            out.append(f'<div class="event" style="grid-row:{row+1};grid-column:{col}">')
            role = f'<span class="actor">{e(it["role"])}</span>' if roles else ""
            detail = "" if roles else f'<span>{e(it["detail"])}</span>'
            out.append(f'<button type="button" aria-pressed="{str(j==0).lower()}">'
                       f'<small>{j+1:02}</small>{role}<strong>{e(it["label"])}</strong>{detail}</button>')
            if j<n-1:
                out.append(f'<i class="connector" aria-hidden="true" style="--d:{delta};--h:{abs(delta)};--y:{min(delta,0)}"></i>')
            out.append('</div>')
        out.append('</div>')
    return ''.join(out) + '</figure>'


def panel(page, image):
    if "flow" in page:
        return flow_html(page["flow"])
    if image:
        b64 = base64.b64encode(image).decode("ascii")
        width, height = struct.unpack_from(">II", image, 16)
        return ('<figure><button class="zoom" aria-haspopup="dialog" title="放大畫面">'
                f'<img width="{width}" height="{height}" src="data:image/png;base64,{b64}" alt="{e(page["alt"])}">'
                '<span>放大畫面</span></button></figure>')
    if "steps" in page:
        steps = "".join(f'<li><strong>{e(v["label"])}</strong><span>{e(v["detail"])}</span></li>'
                        for v in page["steps"])
        return f'<ol class="steps">{steps}</ol>'
    if "columns" in page:
        def row(cells, tag):
            body = ""
            for j, cell in enumerate(cells):
                attr = ' class="num"' if j in page.get("numeric", []) else ""
                attr += ' scope="col"' if tag == "th" else f' data-label="{e(page["columns"][j])}"'
                body += f"<{tag}{attr}>{e(cell)}</{tag}>"
            return f"<tr>{body}</tr>"
        head = row(page["columns"], "th")
        body = "".join(row(cells, "td") for cells in page["rows"])
        return f'<div class="table"><table><thead>{head}</thead><tbody>{body}</tbody></table></div>'
    controls, outcomes = [], []
    for j, opt in enumerate(page["choices"]):
        state = "true" if j == 0 else "false"
        controls.append(f'<button aria-pressed="{state}">{e(opt["label"])}</button>')
        outcomes.append(f'<article{"" if j == 0 else " hidden"}>'
                        f'<span class="state">{e(opt["label"])}</span>'
                        f'<h3>{e(opt["action"])}</h3><p>{e(opt["result"])}</p></article>')
    return (f'<div class="branch"><div class="options" role="group" aria-label="{e(page["question"])}">'
            f'<h3>{e(page["question"])}</h3>{"".join(controls)}</div>'
            f'<div class="outcome" aria-live="polite">{"".join(outcomes)}</div></div>')


def audience_html(data, images, config, theme):
    selected, css, options = style_options(config, theme)
    sections, index = [], []
    for i, page in enumerate(data["slides"], 1):
        title = e(page["title"])
        index.append(f'<option value="{i}">{i:02}　{title}</option>')
        sections.append(f'<section aria-label="第 {i} 頁"{"" if i == 1 else " hidden"}>'
                        f'<h2 tabindex="-1">{title}</h2><p class="lead">{e(page["lead"])}</p>'
                        f'{panel(page, images.get(i))}</section>')
    css += "\n" + (ASSETS / "flows.css").read_text(encoding="utf-8")
    parts = dict(TITLE=e(data["title"]), LABEL=e(data["label"]), THEME=selected, CSS=css,
                 OPTIONS=options, COUNT=str(len(index)), INDEX="".join(index), PAGES="\n".join(sections),
                 EXAMPLE='<span class="example">虛構示例</span>' if data["example"] else "")
    template = (ASSETS / "deck.html").read_text(encoding="utf-8")
    return re.sub(r"@@([A-Z]+)@@", lambda m: parts[m[1]], template)


def md(value):
    plain = html.escape(" ".join(value.splitlines()).strip(), quote=False)
    plain = re.sub(r"([\\`*_\[\]|~])", r"\\\1", plain)
    return re.sub(r"^(?:([#+-])|(\d+)([.)]))", lambda m: (m[2] or "") + "\\" + (m[1] or m[3]), plain)


def audience_md(data, images):
    lines = ["# " + md(data["title"]), "", md(data["label"]) + (" · 虛構示例" if data["example"] else "")]
    for i, p in enumerate(data["slides"], 1):
        lines.extend(["", f'## {i}. {md(p["title"])}', "", md(p["lead"]), ""])
        if "flow" in p:
            f = p["flow"]
            if f["kind"] == "decision":
                lines.append("**" + md(f["start"]) + "**")
            for j,it in enumerate(f["items"],1):
                label = md(it["label"])
                if f["kind"] == "compare":
                    unit = md(f["unit"])
                    lines.append(f'- {label}　{md(f["before"])} {it["before"]}{unit} → {md(f["after"])} {it["after"]}{unit}')
                elif f["kind"] == "decision":
                    dest = "停止" if it.get("stop") else md(f["end"])
                    lines.append(f'- {label} → {md(it["action"])} → {dest}。{md(it["detail"])}')
                elif f["kind"] == "lanes":
                    lines.append(f'{j}. **{md(it["role"])}**　{label}')
                else:
                    lines.append(f'{j}. **{label}**　{md(it["detail"])}')
            if "effect" in f:
                lines.extend(["",md(f["effect"])])
        elif "choices" in p:
            lines.extend([f'**{md(p["question"])}**', ""])
            for v in p["choices"]:
                lines.append(f'- **{md(v["label"])}**　{md(v["action"])}。{md(v["result"])}')
        elif "columns" in p:
            def row(values):
                return "| " + " | ".join(values) + " |"
            lines.append(row(map(md, p["columns"])))
            lines.append(row("---:" if j in p.get("numeric", []) else "---" for j in range(len(p["columns"]))))
            lines.extend(row(map(md, r)) for r in p["rows"])
        elif i in images:
            lines.append(f'![{md(p["alt"])}](page-{i:02}.png)')
        else:
            for n, v in enumerate(p["steps"], 1):
                lines.append(f'{n}. **{md(v["label"])}**　{md(v["detail"])}')
    return "\n".join(lines) + "\n"


def duration(say):
    zh = len(re.findall(r"[\u3400-\u9fff\uf900-\ufaff]", say))
    other = len(re.findall(r"[A-Za-z0-9]+(?:[,.'][A-Za-z0-9]+)*", say))
    return tuple(math.ceil(60 * (zh / cpm + other / wpm)) for cpm, wpm in [(220, 150), (180, 130)])


def rehearsal(data):
    qa = data.get("qa_seconds", 0)
    low = high = qa
    lines = []
    for i, p in enumerate(data["slides"], 1):
        a, b = duration(p["say"])
        low += a + p["operate"] + p["wait"]
        high += b + p["operate"] + p["wait"]
        lines.extend(["", f'## {i}. {md(p["title"])}', "",
                      f'畫面　{md(p["visual"])}', "", md(p["say"]), "", f'操作提示　{md(p["cue"])}', "",
                      f'口述約 {a}–{b} 秒，操作 {p["operate"]} 秒，等待 {p["wait"]} 秒。'])
    budget = data.get("minutes")
    status = "未指定總時長"
    if budget:
        outcome = "預估超時" if low > budget*60 else "可能超時" if high > budget*60 else "預估可在時間內完成"
        status = f"預留 {budget} 分鐘，{outcome}"
    summary = f"全程估計 {low:g}–{high:g} 秒，含問答 {qa:g} 秒。{status}。"
    title = f'# {md(data["title"])}｜講者稿' + ("（虛構示例）" if data["example"] else "")
    return "\n".join([title, "", summary, "", "依字數估計，實際時間以彩排為準。"] + lines) + "\n", summary


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", type=Path)
    ap.add_argument("--out", required=True, type=Path, help="請指定新的輸出目錄")
    ap.add_argument("--format", choices=("html", "md"), default="html")
    ap.add_argument("--theme")
    ap.add_argument("--config", default=os.environ.get("SLIDES_GENERATE_CONFIG"))
    ap.add_argument("--audience-only", action="store_true")
    ap.add_argument("--preview", type=int, help="只試排指定頁，頁次從 1 開始")
    args = ap.parse_args()
    try:
        data = load(args.input)
        if args.preview is not None:
            pages = listing(data.get("slides"), "slides")
            require(1 <= args.preview <= len(pages), "試排頁次超出範圍")
            data = dict(data, slides=[pages[args.preview-1]], required_flows=[])
            print(f"單頁試排，原稿第 {args.preview} 頁。時間僅供試排。")
        images = check(data, args.input.resolve().parent)
        if not any("flow" in p for p in data["slides"]):
            print("未使用原生圖解。有流程、分支、交接或資料變化時請核對圖解與講稿。", file=sys.stderr)
        script, summary = rehearsal(data)
        files = {} if args.audience_only else {"speaker.md": script}
        if args.format == "html":
            files["index.html"] = audience_html(data, images, args.config, args.theme)
            for i, page in enumerate(data["slides"], 1):
                characters, alerts = density(page)
                print(f"第 {i} 頁最多約 {characters} 字", *alerts, sep="　")
        else:
            require(not args.theme, "Markdown 不套用 HTML 主題")
            files["slides.md"] = audience_md(data, images)
            files.update({f"page-{i:02}.png": b for i, b in images.items()})
        args.out.mkdir(parents=True, exist_ok=False)
        for name, body in files.items():
            (args.out / name).write_bytes(body if isinstance(body, bytes) else body.encode("utf-8"))
        print(summary)
    except (ValueError, OSError, OverflowError) as exc:
        sys.exit(f"產製失敗，{exc}")


if __name__ == "__main__":
    main()
