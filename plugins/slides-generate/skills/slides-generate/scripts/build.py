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
import xml.etree.ElementTree as ET
import zlib

# Python -I removes the script directory from the import path.
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import preferences
import destination
import branding
import artwork
import config_versions as versions

ASSETS = Path(__file__).resolve().parent.parent / "assets"
COLORS = ("paper", "ink", "muted", "accent", "tint", "rule")
CLOCK = ('<svg viewBox="0 0 24 24" stroke="currentColor" stroke-width="2.3" fill="none" '
         'aria-hidden="true"><circle cx="12" cy="12" r="10"/>'
         '<path d="M12 5.5V12l4.5 3" stroke-linecap="round"/></svg>')
STATUS = {"success": ("✓", "通過"), "waiting": (CLOCK, "等待"), "warning": ("!", "注意"),
          "error": ("×", "受阻"), "info": ("i", "提示")}
ROLE_COLORS = ("signal", "cover_paper", "art_accent", "active_fill", "active_ink", "active_line",
               *(f"{name}_{part}" for name in STATUS for part in ("ink", "fill")))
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


def clean_png(data):
    # Strip ancillary chunks, including EXIF and textual metadata. Pixel review is still needed.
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


# Only accept static drawings. Rebuild a fresh document, never embed author markup in the DOM.
SVG_NS = "http://www.w3.org/2000/svg"
SVG_FIELDS = {
    "svg": "width height viewBox", "g": "", "path": "d", "line": "x1 y1 x2 y2",
    "rect": "x y rx ry width height", "circle": "cx cy r", "ellipse": "cx cy rx ry",
    "polygon": "points", "polyline": "points", "text": "x y dx dy", "tspan": "x y dx dy",
}
SVG_PAINT = set(("fill fill-opacity stroke stroke-opacity stroke-width stroke-linejoin "
                 "stroke-linecap stroke-dasharray opacity transform font-family font-size "
                 "font-weight text-anchor dominant-baseline letter-spacing fill-rule").split())


def svg_value(key, value):
    # Constrain paint values to literal colors. No styles, references or CSS escapes.
    if key in ("fill", "stroke"):
        return re.fullmatch(r"#(?:[\da-fA-F]{3,4}|[\da-fA-F]{6}|[\da-fA-F]{8})|[a-zA-Z]+", value)
    if key == "transform":
        return re.fullmatch(r"(?:(?:translate|rotate|scale|matrix|skewX|skewY)\s*\([0-9.eE+,\s-]+\)[\s,]*)+", value)
    if key == "font-family":
        return re.fullmatch(r"""[\w\s,'"-]+""", value)
    if key == "d":
        return re.fullmatch(r"[MmZzLlHhVvCcSsQqTtAa0-9.eE+,\s-]+", value)
    return re.fullmatch(r"[a-zA-Z0-9.,%+\s-]+", value)


def clean_svg(data, *, bindings=None):
    require(len(data) <= 2 * 1024 * 1024, "SVG 超過 2 MiB，請簡化圖形")
    try:
        source = data.decode("utf-8-sig").strip()
    except UnicodeDecodeError as exc:
        raise ValueError("SVG 請使用 UTF-8") from exc
    source = re.sub(r"^<\?xml\s+[^?]*\?>", "", source, count=1)
    require("\0" not in source and "<!" not in source and "<?" not in source,
            "SVG 請移除宣告、註解及處理指令")
    try:
        root = ET.fromstring(source)
    except ET.ParseError as exc:
        raise ValueError("SVG 格式有誤") from exc
    prefix = "{" + SVG_NS + "}"
    require(root.tag == prefix + "svg", "SVG 需宣告標準 xmlns")
    count = 0

    def copy_node(el, parent=None, depth=0):
        nonlocal count
        count += 1
        index = count - 1
        require(depth <= 32 and count <= 10000, "SVG 過於複雜，請簡化圖形")
        name = el.tag.removeprefix(prefix)
        require(el.tag.startswith(prefix) and name in SVG_FIELDS, "SVG 僅支援靜態圖形與文字")
        if parent is not None:
            require(name != "svg" and ((parent in ("svg", "g") and name != "tspan") or
                    (parent in ("text", "tspan") and name == "tspan")), "SVG 元素層級不支援")
        node = ET.Element(name)
        for key, val in el.attrib.items():
            if bindings is not None and key in ("data-fill","data-stroke"):
                attr = key[5:]
                require(artwork.ROLE.fullmatch(val) and attr in el.attrib and
                        el.attrib[attr].strip().lower() not in ("none","transparent"),
                        "SVG 配色標記需有角色與原色")
                bindings.append((index,attr,val))
                continue
            require(key in SVG_PAINT or key in SVG_FIELDS[name].split(), f"SVG 不支援 {key} 屬性")
            require(svg_value(key, val.strip()), f"SVG 的 {key} 值不支援")
            node.set(key, val.strip())
        if name in ("text", "tspan"):
            node.text = el.text
        else:
            require(not (el.text or "").strip(), "SVG 文字請放在 text 內")
        for child in el:
            sub = copy_node(child, name, depth + 1)
            if name in ("text", "tspan"):
                sub.tail = child.tail
            else:
                require(not (child.tail or "").strip(), "SVG 文字請放在 text 內")
            node.append(sub)
        return node

    svg = copy_node(root)
    require(any(el.tag not in ("svg", "g") for el in svg.iter()), "SVG 缺少圖形或文字")
    svg.set("xmlns", SVG_NS)
    if "viewBox" in svg.attrib:
        coords = re.split(r"[\s,]+", svg.get("viewBox"), maxsplit=4)
        require(len(coords) == 4, "SVG viewBox 需有四個數字")
        box = [float(v) for v in coords]
        require(all(map(math.isfinite, box)) and min(box[2:]) > 0,
                "SVG viewBox 需有四個數字及正寬高")
    else:
        box = None
    dims = [svg.get(k) for k in ("width", "height")]
    if all(v is None for v in dims):
        require(box, "SVG 需要 viewBox 或明確寬高")
        w, h = box[2:]
    else:
        require(all(v and re.fullmatch(r"\d+(?:\.\d+)?(?:px)?", v) for v in dims),
                "SVG 寬高請使用正數或 px")
        w, h = (float(v.removesuffix("px")) for v in dims)
    require(1 <= w <= 32768 and 1 <= h <= 32768, "SVG 寬高超出範圍")
    if not box:
        svg.set("viewBox", f"0 0 {w} {h}")
    svg.set("width", format(w, ".12g"))
    svg.set("height", format(h, ".12g"))
    if "font-family" not in svg.attrib:
        svg.set("font-family", "Microsoft JhengHei, PingFang TC, Noto Sans TC, sans-serif")
    return ET.tostring(svg, encoding="utf-8")


def load_image(folder, image, role, *, bindings=None):
    rel = Path(image)
    require(not rel.drive and not rel.root and ".." not in rel.parts, "圖片請用相對路徑")
    path = (folder / rel).resolve()
    ext = path.suffix.lower()
    require(folder in path.parents and ext in (".png", ".svg") and ext == rel.suffix.lower(),
            "限輸入目錄內的 PNG 或靜態 SVG")
    if ext == ".png":
        return clean_png(path.read_bytes())
    require(role != "screenshot", "操作截圖請先遮蔽並扁平化為 PNG")
    with path.open("rb") as stream:
        return clean_svg(stream.read(2 * 1024 * 1024 + 1),bindings=bindings)


def image_extension(image):
    return "svg" if image.startswith(b"<svg") else "png"


def flow_parts(flow):
    """Validate routes and return only the fields actually shown to the audience."""
    require(isinstance(flow, dict), "flow 需為物件")
    kind = flow.get("kind")
    require(kind in ("linear", "decision", "lanes", "compare"), "未知圖解類型")
    items = listing(flow.get("items"), "items", 2)
    fields = {"linear": ("label", "detail"), "decision": ("label", "action"),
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
        allowed = set(fields) | {"decision": {"stop", "status", "detail"},
                                 "compare": {"before", "after"}}.get(kind, set())
        require(set(item) <= allowed, "圖解分項有未支援的欄位")
        require(item["label"] not in names, "圖解節點名稱重複")
        names.add(item["label"])
        visible.append(item["label"])
        if kind == "decision":
            stop = item.get("stop", False)
            require(type(stop) is bool and not (stopped and not stop), "請將停止分支排在最後")
            visible.append(item["action"])
            if "status" in item:
                status = item["status"]
                require(isinstance(status, str) and status in STATUS, "status 需為 " + "、".join(STATUS))
                visible.append(STATUS[status][1])
            elif stop:
                visible.append("停止")
            if "detail" in item:
                words(item, "detail")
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
        if notes:
            visible.append(max(notes, key=lambda x: len(re.sub(r"\s+", "", x))))
    if kind == "lanes":
        require(2 <= len(roles) <= 4, "泳道圖需有兩到四個角色")
        visible.extend(roles)
    return visible


LAYOUTS = ("standard", "split", "diagonal", "auto")


def layout_request(page, default=None, override=None):
    """Resolve intent without overwriting the author's input or inferring the age of a deck."""
    if page.get("cover"):
        return "standard", "cover"
    if override is not None:
        return override, "override"
    if "layout" in page:
        return page["layout"], "page"
    if default is not None:
        return default, "deck"
    return "legacy", "legacy"


def check_slide(page, folder, default=None, *, blank=False):
    words(page, "title", "lead")
    artwork.validate(page,blank)
    if blank:
        require(not {"visual", "say", "cue", "operate", "wait"}.intersection(page),
                "空白模板不可包含講者資料")
        require("image" not in page or page["image"] == "template-art.svg", "空白模板只使用內建插圖")
    else:
        words(page, "visual", "say", "cue")
        for key in ("operate", "wait"):
            number(page.get(key), key)
    modes = [k for k in ("cover", "flow", "steps", "choices", "columns", "image") if k in page]
    require(len(modes) == 1, "請選用 cover、flow、steps、choices、columns 或 image 其中一種")
    mode = modes[0]
    require(page.get("layout", "standard") in LAYOUTS, "layout 只接受 standard、split、diagonal 或 auto")
    require(mode != "cover" or page.get("layout", "standard") == "standard", "封面請使用預設編排")
    layout, _ = layout_request(page, default)
    require(mode == "image" or not {"zoom", "image_role"}.intersection(page),
            "zoom 與 image_role 僅適用於圖片頁")
    if "clear_corner" in page:
        require(type(page["clear_corner"]) is bool, "clear_corner 請使用布林值")
        if page["clear_corner"]:
            require(mode == "image" and layout in ("diagonal", "auto")
                    and page.get("image_role") in ("illustration", "diagram")
                    and str(page.get("image", "")).lower().endswith(".svg")
                    and page.get("zoom") is False,
                    "clear_corner 只適用於關閉放大的對角 SVG 插圖或圖解")
    if mode == "cover":
        require(page["cover"] is True, "封面請設 cover 為 true")
        return None
    if mode == "flow":
        flow_parts(page["flow"])
        return None
    if mode == "image":
        words(page, "image", "alt")
        zoom = page.get("zoom", "auto")
        require(type(zoom) is bool or zoom == "auto", "zoom 只接受 auto、true 或 false")
        require(page.get("image_role", "auto") in ("auto", "screenshot", "diagram", "illustration"),
                "image_role 需為 auto、screenshot、diagram 或 illustration")
        require(page.get("reviewed") is True, "請先人工檢查圖片遮蔽，再設定 reviewed")
        if "svg_theme" in page:
            bindings = []
            image = load_image(folder,page["image"],page["image_role"],bindings=bindings)
            return artwork.Drawing(image,bindings,folder)
        return load_image(folder, page["image"], page.get("image_role"))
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


def check(data, folder, *, blank=False):
    words(data, "title", "label")
    if "layout_default" in data:
        require(data["layout_default"] in LAYOUTS, "layout_default 只接受 standard、split、diagonal 或 auto")
    require(type(data.get("example")) is bool, "example 需註明是否為示例")
    if "minutes" in data:
        require(number(data["minutes"], "minutes") > 0, "時長需大於零")
    number(data.get("qa_seconds", 0), "qa_seconds")
    images = {}
    for i, page in enumerate(listing(data.get("slides"), "slides"), 1):
        try:
            require(isinstance(page, dict), "每頁需為物件")
            image = check_slide(page, folder, data.get("layout_default"), blank=blank)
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
    elif "image" in page:
        notes.append("另查圖中文字與放大效果")
    if total > 120:
        notes.append("資訊較多，先移除重複說明或移至講稿")
    return total, notes


def style_config(path=None):
    config = preferences.read_json(ASSETS / "themes.json")
    versions.read_version(config, versions.STYLE, "內建配色")
    themes = config["themes"]
    typography = config["typography"]
    if path:
        custom = preferences.read_json(Path(path))
        version = versions.read_version(custom, versions.STYLE, "配色設定", unversioned=True)
        require(set(custom) <= {"version", "plugin_version", "default", "themes", "typography"}
                and isinstance(custom.get("themes", {}), dict), "配色設定含有不支援的欄位或主題格式錯誤")
        ratios = custom.get("typography", {})
        require(isinstance(ratios, dict) and set(ratios) <= set(typography), "字級欄位有誤")
        typography.update(ratios)
        for key, values in custom.get("themes", {}).items():
            require(isinstance(values, dict), "主題需為物件")
            if not version and "scale" in values:
                values = {k: v for k, v in values.items() if k != "scale"}
                print("已略過停用的 scale，字級使用 typography。", file=sys.stderr)
            merged = themes.get(key, {}).copy()
            # A legacy single-colour override must still reach its dependent surfaces.
            for role in STATUS:
                if role in values:
                    merged.pop(role + "_ink", None)
                    merged.pop(role + "_fill", None)
            if "paper" in values:
                merged.pop("cover_paper", None)
            if "accent" in values:
                for name in ("art_accent", "active_ink", "active_line", "active_fill"):
                    merged.pop(name, None)
            themes[key] = {**merged, **values}
        config.update({k: custom[k] for k in ("default",) if k in custom})
    return config


def style_options(path, selected, *, settings=None, include=None):
    config = settings if settings is not None else style_config(path)
    themes, typography = config["themes"], config["typography"]
    selected = selected or config["default"]
    require(isinstance(selected, str) and selected in themes, "找不到指定主題")
    ranges = {"title": (6, 7), "outcome": (4.5, 5.5), "body": (3.3, 3.8),
              "data": (3, 3.5), "note": (2.5, 2.8)}
    for k, (lo, hi) in ranges.items():
        require(lo <= number(typography.get(k), k) <= hi, f"typography.{k} 需介於 {lo} 和 {hi}")
    ratios = ";".join(f"--{k}-ratio:{typography[k]}" for k in ranges)
    css, options = [":root{" + ratios + "}"], []
    for key in (include if include is not None else themes):
        require(key in themes, "找不到指定主題")
        theme = themes[key]
        require(re.fullmatch("[a-z][a-z0-9-]*", key), "主題 ID 請用小寫英文、數字與連字號")
        words(theme, "label", "font", *COLORS)
        require(set(theme) <= {"label", "font", "motif", "body_font", "body_weight",
                               *COLORS, *STATUS, *ROLE_COLORS}, "主題屬性有誤")
        face, weight = theme.get("body_font", "system"), theme.get("body_weight", 400)
        require(face in ("noto", "system") and type(weight) is int and 300 <= weight <= 700,
                "body_font 需為 noto 或 system，body_weight 需為 300 至 700 的整數")
        motif = theme.get("motif", "plain")
        require(motif in ("folio", "grove", "pulse", "poster", "plain"), "封面圖形設定有誤")
        require(theme["font"] in FONTS, "字型有誤")
        colors = {k: theme[k] for k in (*COLORS, *STATUS, *ROLE_COLORS) if k in theme}
        require(all(isinstance(v, str) and re.fullmatch("#[0-9a-fA-F]{6}", v) for v in colors.values()),
                "色碼須用 #RRGGBB")
        # Legacy custom themes have no state palette. Choose a light/dark baseline by background.
        light = artwork.tone(theme["paper"]) == "light"
        palette = themes["paper" if light else "night"]
        props = [f"--{k}:{colors[k]}" for k in COLORS]
        props.append("--signal:" + colors.get("signal", colors["accent"]))
        props.append("--cover-paper:" + colors.get("cover_paper", colors["paper"]))
        props.append("--art-accent:" + colors.get("art_accent", colors["accent"]))
        props.append(f"--body-weight:{weight}")
        props.extend("--" + k.replace("_", "-") + ":" + colors[k] for k in ROLE_COLORS
                     if k in colors and k not in ("signal", "cover_paper", "art_accent"))
        props.extend(f"--{k}:{colors.get(k, palette[k])}" for k in STATUS)
        props.append(f'--heading:{FONTS[theme["font"]]}')
        css.append(f'html[data-theme="{key}"]' + "{" + ";".join(props) + "}")
        flag = " selected" if key == selected else ""
        tone = "light" if light else "dark"
        options.append(f'<option value="{key}" data-motif="{motif}" data-face="{face}" data-tone="{tone}"{flag}>{e(theme["label"])}</option>')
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
        captions = []
        out.append(f'<div class="origin">{e(flow["start"])}</div>'
                   f'<div class="paths" role="group" aria-label="{e(flow["start"])}" style="--pass:{count}">')
        for j, it in enumerate(items):
            stop = it.get("stop", False)
            attr, badge = "", "<em>停止</em>" if stop else ""
            if "status" in it:
                status = it["status"]
                symbol, label = STATUS[status]
                attr = f' data-status="{status}"'
                badge = f'<em><b aria-hidden="true">{symbol}</b> {label}</em>'
            end = "" if stop else f'<em class="single-end">{e(flow["end"])}</em>'
            detail = e(it.get("detail", ""))
            note = f'<span class="print-note">{detail}</span>' if detail else ""
            captions.append(f'<span{attr}{"" if j==0 else " hidden"}>{detail}</span>')
            out.append(f'<div class="route {"stop" if stop else "pass"}" data-route="{j+1}"{attr}>'
                       f'<button type="button" aria-pressed="{str(j==0).lower()}">'
                       f'<strong>{e(it["label"])}</strong><span>{e(it["action"])}</span>{badge}{end}</button>'
                       f'{note}</div>')
        out.append(f'<div class="finish">{e(flow["end"])}</div></div>')
        if any(it.get("detail", "").strip() for it in items):
            out.append('<figcaption aria-live="polite">' + ''.join(captions) + '</figcaption>')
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


def panel(page, image, themes=None):
    if "flow" in page:
        return flow_html(page["flow"])
    if image:
        art, sources = "", ""
        if isinstance(image,artwork.Drawing):
            art,sources = artwork.sources(page,image,themes or {},load_image,clean_svg)
            image = image.base
        b64 = base64.b64encode(image).decode("ascii")
        if image_extension(image) == "svg":
            svg = ET.fromstring(image)
            width, height = (float(svg.get(k)) for k in ("width", "height"))
            frame = f'class="picture vector" style="--ratio:{width / height:.10f}"'
            if page.get("clear_corner"):
                frame += " data-clear-corner"
            mime = "svg+xml"
        else:
            width, height = struct.unpack_from(">II", image, 16)
            frame, mime = 'class="picture"', "png"
        zoom, role = page.get("zoom", "auto"), page.get("image_role", "auto")
        control = ""
        if zoom is True or (zoom == "auto" and role != "illustration"):
            auto = "" if zoom is True else ' hidden data-auto'
            control = f'<button class="zoom" type="button" aria-haspopup="dialog"{auto}>放大畫面</button>'
        tag = (f'<img width="{max(1,round(width))}" height="{max(1,round(height))}" '
               f'src="data:image/{mime};base64,{b64}" alt="{e(page["alt"])}">')
        if sources:
            tag = f'<picture>{sources}{tag}</picture>'
        return f'<figure {frame}{art}>{tag}{control}</figure>'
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
        controls.append(f'<button aria-pressed="{state}"><span>{e(opt["label"])}</span></button>')
        outcomes.append(f'<article{"" if j == 0 else " hidden"}>'
                        f'<span class="state">{e(opt["label"])}</span>'
                        f'<h3>{e(opt["action"])}</h3><p>{e(opt["result"])}</p></article>')
    return (f'<div class="branch"><div class="options" role="group" aria-label="{e(page["question"])}">'
            f'<h3>{e(page["question"])}</h3>{"".join(controls)}</div>'
            f'<div class="outcome" aria-live="polite">{"".join(outcomes)}</div></div>')


def layout_candidate(page):
    """Classify by structure, never by a particular title, theme or business domain."""
    if page.get("cover"):
        return "cover", "cover"
    if "image" in page:
        if page.get("image_role") == "screenshot":
            return "standard", "screenshot"
        if page.get("image_role") in ("diagram", "illustration"):
            return "diagonal", "figure"
        return "standard", "unclassified-image"
    if "flow" in page:
        flow = page["flow"]
        kind, count = flow["kind"], len(flow["items"])
        if (kind == "decision" and count <= 4) or (kind == "linear" and count <= 3):
            return "split", kind
        return "standard", "wide-flow"
    if "choices" in page and len(page["choices"]) <= 4:
        return "split", "options"
    if "steps" in page and len(page["steps"]) <= 3:
        return "split", "steps"
    # Tables already organize the comparison. A supporting table can opt into split.
    return "standard", "comparison"


def layout_advice(slides, default=None, override=None, first=1):
    """Report unset pages separately from a deliberate uniform layout."""
    candidates, omitted, notes = [], [], []
    all_wide = True
    for i, p in enumerate(slides, first):
        if p.get("cover"):
            continue
        candidate, _ = layout_candidate(p)
        request, source = layout_request(p, default, override)
        if source == "legacy":
            omitted.append(str(i))
        if request not in ("standard", "legacy"):
            all_wide = False
        if candidate != "standard":
            candidates.append(str(i))
    if omitted:
        notes.append("第 " + "、".join(omitted) + ' 頁未設定版型，沿用全寬。新稿可在最外層加上 "layout_default": "auto"。')
    if all_wide and candidates:
        notes.append("目前均為全寬。可比較第 " + "、".join(candidates) + " 頁的其他構圖，保留全寬亦可。")
    return "\n".join(notes)


def audience_html(data, images, config, theme, mode="projection", size=125, *, override=None,
                  playback=None, blank=False, open_settings=False):
    require(override is None or override in LAYOUTS, "本次指定的版型不支援")
    require(mode in preferences.MODE_VALUES and type(size) is int and size in preferences.SIZE_VALUES,
            "啟動模式或閱讀字級不支援")
    design = style_config(config)
    catalog = design["themes"]
    chosen = playback.get("themes") if playback else None
    if chosen is not None:
        require(theme in chosen and all(k in catalog for k in chosen), "請確認可用主題包含開啟時的主題，並載入必要的色票")
    # Only the editable trial needs the entire catalog. The actual audience
    # deck compiles selected theme definitions and their cover graphics once.
    include = list(catalog) if blank or chosen is None else chosen
    selected, css, options = style_options(config, theme, settings=design, include=include)
    art_themes = {key:catalog[key] for key in include}
    motifs = {catalog[k].get("motif","plain") for k in include}
    sections, index = [], []
    for i, page in enumerate(data["slides"], 1):
        title = e(page["title"].replace("\n", ""))
        index.append(f'<option value="{i}">{i:02}　{title}</option>')
        heading = f'<h2 tabindex="-1">{e(page["title"])}</h2><p class="lead">{e(page["lead"])}</p>'
        requested, source = layout_request(page, data.get("layout_default"), override)
        candidate, basis = layout_candidate(page)
        if page.get("cover"):
            art = (ASSETS / "covers.html").read_text(encoding="utf-8")
            if len(include) < len(catalog):
                art = re.sub(r'(?ms)^    <g class="([a-z]+)"[^>]*>.*?^    </g>\s*?(?=\n|$)',
                             lambda m: m[0] if m[1] in motifs else "", art)
            if blank:
                heading += ('<button id="start" type="button">開始試播'
                            '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 12h16m-7-7 7 7-7 7"/></svg></button>')
            body = f'<div class="cover"><div>{heading}</div>{art}</div>'
        else:
            content = panel(page, images.get(i), art_themes)
            layout = candidate if requested == "auto" else requested
            # Keep the same nodes and selection when the trial changes layout.
            if layout in ("split", "diagonal") or (blank and candidate in ("split", "diagonal")):
                wrapper = "" if layout == "standard" else layout
                body = (f'<div class="{wrapper}"><div class="intro">{heading}</div>'
                        f'<div class="subject">{content}</div></div>')
            else:
                body = heading + content
        sections.append(f'<section aria-label="第 {i} 頁" data-request="{requested}" '
                        f'data-candidate="{candidate}" data-basis="{basis}" data-source="{source}"'
                        f'{"" if i == 1 else " hidden"}>{body}</section>')
    css += "\n" + (ASSETS / "flows.css").read_text(encoding="utf-8")
    parts = dict(TITLE=e(data["title"]), LABEL=e(data["label"]), THEME=selected, CSS=css,
                 MODE=mode, SIZE=str(size), STYLES=(ASSETS / "styles.css").read_text(encoding="utf-8"),
                 OPTIONS=options, COUNT=str(len(index)), INDEX="".join(index), PAGES="\n".join(sections),
                 EXAMPLE='<span class="example">虛構示例</span>' if data["example"] else "")
    behavior = {key: playback.get(key, True) if playback else True for key in PLAYBACK_SWITCHES}
    icon = playback.get("icon","arrow") if playback else "arrow"
    parts.update(ICON=branding.mark(icon), THEMEHIDDEN=" hidden" if len(include)==1 else "")
    parts.update(BEHAVIOR=json.dumps(behavior), STUDIO="", SETTINGS="", CONTROLS="", TRIAL="")
    if blank:
        parts["STYLES"] += "\n" + (ASSETS / "trial.css").read_text(encoding="utf-8")
        parts["ICON"] = '<button id="brand-button" type="button" aria-label="設定左上角圖示" title="設定左上角圖示">' + parts["ICON"] + '</button>'
        marks = "".join(f'<button type="button" data-mark="{key}" title="{title}" aria-label="{title}">{branding.mark(key)}</button>'
                        for key, (title, _) in branding.MARKS.items())
        chips = "".join(f'<label class="chip"><input type="checkbox" value="{key}">'
                        f'<span class="samples" aria-hidden="true" style="--a:{catalog[key]["accent"]};--b:{catalog[key].get("signal",catalog[key]["ink"])};--c:{catalog[key]["paper"]}"></span>'
                        f'<span>{e(catalog[key]["label"])}</span></label>' for key in include)
        parts["SETTINGS"] = (ASSETS / "trial.html").read_text(encoding="utf-8").replace("<!--icons-->", marks).replace("<!--themes-->", chips)
        parts["CONTROLS"] = ('<button id="customize" type="button" aria-haspopup="dialog">簡報設定</button>'
                             '<button id="preferences" type="button" aria-haspopup="dialog">'
                             '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 7h5m4 0h9M3 17h9m4 0h5"/>'
                             '<circle cx="10" cy="7" r="2.4"/><circle cx="14" cy="17" r="2.4"/></svg>播放設定</button>')
        parts["TRIAL"] = ('<div id="compare"><label>內頁排版<select id="layout" aria-describedby="layout-note">'
                          '<option value="auto">依內容自動安排</option><option value="standard">每頁都用全寬</option>'
                          '</select></label><output id="actual"></output>'
                          '<button id="layout-help" aria-label="查看排版圖解" title="查看排版圖解" aria-haspopup="dialog">?</button></div>')
        setup = versions.stamp(dict(first_run=playback["first_run"], themes=chosen or include, icon=icon,
                                    **{key: playback[key] for key in destination.FIELDS}), versions.PLAYBACK)
        parts["STUDIO"] = ("const openSettings=" + json.dumps(open_settings) + ";\n" +
                           "const setup=" + json.dumps(setup).replace("<", "\\u003c") +
                           ";\nconst releasePattern=" + json.dumps(versions.RELEASE_PATTERN) + ";\n" +
                           (ASSETS / "trial.js").read_text(encoding="utf-8"))
    template = (ASSETS / "deck.html").read_text(encoding="utf-8")
    return re.sub(r"@@([A-Z]+)@@", lambda m: parts[m[1]], template)


def md(value):
    plain = html.escape(" ".join(value.splitlines()).strip(), quote=False)
    plain = re.sub(r"([\\`*_\[\]|~])", r"\\\1", plain)
    return re.sub(r"^(?:([#+-])|(\d+)([.)]))", lambda m: (m[2] or "") + "\\" + (m[1] or m[3]), plain)


def audience_md(data, images, image_suffix=""):
    lines = ["# " + md(data["title"]), "", md(data["label"]) + (" · 虛構示例" if data["example"] else "")]
    for i, p in enumerate(data["slides"], 1):
        lines.extend(["", f'## {i}. {md(p["title"])}', "", md(p["lead"]), ""])
        if p.get("cover"):
            continue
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
                    status = f'【{STATUS[it["status"]][1]}】' if "status" in it else ""
                    dest = "" if it.get("stop") else " → " + md(f["end"])
                    if it.get("stop") and not status:
                        dest = " → 停止"
                    detail = "。" + md(it["detail"]) if "detail" in it else ""
                    lines.append(f'- {status}{label} → {md(it["action"])}{dest}{detail}')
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
            lines.append(f'![{md(p["alt"])}](page-{i:02}{image_suffix}.{image_extension(artwork.base_image(images[i]))})')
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


PLAYBACK_SWITCHES = ("keep_selection", "keyboard", "progress")


def load_playback(path, *, config=None, value=None):
    """Load portable display settings without opening a presentation or a user profile."""
    if value is None:
        value = preferences.read_json(path)
    fields = {"version", "theme", "mode", "size", "layout_default", *PLAYBACK_SWITCHES}
    version = versions.read_version(value, versions.PLAYBACK, "播放設定", writer_since=3)
    if version >= 2:
        fields.update(("first_run","themes","icon"))
    if version >= 3:
        fields.add("plugin_version")
    if version >= 4:
        fields.update(destination.FIELDS)
        destination.validate(value)
    require(set(value) == fields,
            "播放設定欄位不符，請使用空白試播匯出的 playback.json")
    require(isinstance(value["theme"], str) and preferences.THEME_ID.fullmatch(value["theme"]),
            "播放設定的主題代號無效")
    require(value["mode"] in preferences.MODE_VALUES and type(value["size"]) is int
            and value["size"] in preferences.SIZE_VALUES, "播放設定的模式或閱讀倍率無效")
    require(value["layout_default"] in ("auto", "standard"), "播放版面只接受 auto 或 standard")
    for key in PLAYBACK_SWITCHES:
        require(type(value[key]) is bool, f"{key} 需使用 true 或 false")
    if version < 4:
        value = {**value, **destination.DEFAULT}
    if version == 1:
        themes = list(style_config(config)["themes"])
        require(value["theme"] in themes, "舊播放設定的主題不在可用色票中，請提供對應的配色檔")
        return versions.stamp(dict(value, first_run=False, themes=themes, icon="arrow"), versions.PLAYBACK)
    keys = value["themes"]
    require(type(value["first_run"]) is bool, "first_run 需使用 true 或 false")
    require(isinstance(keys,list) and keys and all(isinstance(k,str) and preferences.THEME_ID.fullmatch(k) for k in keys)
            and len(set(keys)) == len(keys) and value["theme"] in keys, "主題清單不可空白、重複或缺少開啟時的主題")
    branding.validate_icon(value["icon"])
    return versions.stamp(value, versions.PLAYBACK) if version < versions.PLAYBACK else value


def initial_display(args, state=None):
    if state is None:
        state = (preferences.DEFAULT_PREFERENCES if args.no_profile
                 else preferences.resolve(args.profile))
    external = preferences.read_json(Path(args.config)) if args.config else {}
    if args.config:
        versions.read_version(external, versions.STYLE, "配色設定", unversioned=True)
    theme = args.theme or external.get("default", state["theme"])
    require(isinstance(theme, str) and theme, "主題名稱不可空白")
    return theme, args.mode or state["mode"], args.size or state["size"]


def display_arguments(ap):
    ap.add_argument("--theme")
    ap.add_argument("--themes", help="指定要包含的主題，使用逗號分隔，只有一款時固定使用該主題")
    ap.add_argument("--icon", choices=(*branding.MARKS, "none"), help="指定左上角圖示")
    ap.add_argument("--config", help="指定主題配色與字級檔")
    profile = ap.add_mutually_exclusive_group()
    profile.add_argument("--profile", type=Path, help="改讀指定的操作偏好")
    profile.add_argument("--no-profile", action="store_true", help="本次不讀個人操作偏好")
    ap.add_argument("--mode", choices=preferences.MODE_VALUES)
    ap.add_argument("--size", type=int, choices=preferences.SIZE_VALUES, help="閱讀模式字級百分比")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", type=Path, nargs="?")
    ap.add_argument("--template", action="store_true", help="只用內建佔位資料生成空白互動模板及播放設定")
    ap.add_argument("--playback", type=Path, help="套用試播匯出的 playback.json，不修改個人偏好")
    output = ap.add_mutually_exclusive_group()
    output.add_argument("--out", type=Path, help="指定新的輸出目錄，若已存在就停止")
    output.add_argument("--into", type=Path, help="只在本次使用指定資料夾，同名檔案自動編號")
    ap.add_argument("--format", choices=("html", "md"), default="html")
    display_arguments(ap)
    ap.add_argument("--audience-only", action="store_true")
    ap.add_argument("--layout", choices=LAYOUTS, help="僅限本次 HTML，覆蓋所有內頁的選版，封面除外")
    ap.add_argument("--preview", type=int, help="只試排指定頁，頁次從 1 開始")
    args = ap.parse_args()
    try:
        require(bool(args.input) != args.template, "請指定簡報輸入，或單獨使用 --template")
        require(not args.template or (args.format == "html" and args.preview is None and
                args.layout is None and args.profile is None), "空白模板限 HTML，不能指定實稿試排、覆蓋版型或個人檔")
        require(not args.playback or (args.format == "html" and args.profile is None),
                "--playback 限 HTML，不能同時指定 --profile")
        if args.config is None and not (args.template or args.playback):
            args.config = os.environ.get("SLIDES_GENERATE_CONFIG")
        preset = None
        if args.template or args.playback:
            preset = load_playback(args.playback or ASSETS / "playback.json", config=args.config)
        if not preset and not args.no_profile and (
                args.format == "html" or not (args.out or args.into)):
            preset = preferences.resolve(args.profile)
        folder, policy = destination.resolve(preset or {}, out=args.out, into=args.into,
                                             temporary=args.template or args.preview is not None)
        data = load(ASSETS / "template.json" if args.template else args.input)
        require(args.format=="html" or (args.themes is None and args.icon is None), "主題清單與圖示只用於 HTML")
        require(args.format == "html" or args.layout is None, "--layout 僅適用於 HTML")
        if args.preview is not None:
            pages = listing(data.get("slides"), "slides")
            require(1 <= args.preview <= len(pages), "試排頁次超出範圍")
            data = dict(data, slides=[pages[args.preview-1]], required_flows=[])
            print(f"單頁試排，原稿第 {args.preview} 頁。時間僅供試排。")
        images = check(data, ASSETS if args.template else args.input.resolve().parent, blank=args.template)
        if args.format == "html" and preset and "layout_default" in preset:
            # Validate the original page contract first. A full-width trial may
            # temporarily suppress a valid diagonal page with clear_corner.
            data = dict(data, layout_default=preset["layout_default"])
        if not any("flow" in p for p in data["slides"]):
            print("未使用原生圖解。有流程、分支、交接或資料變化時請核對圖解與講稿。", file=sys.stderr)
        if args.template:
            files, summary = {}, "已建立空白互動模板 index.html 和播放設定 playback.json。"
        else:
            script, summary = rehearsal(data)
            files = {} if args.audience_only else {"speaker.md": script}
        if args.format == "html":
            if args.playback and args.theme is None and args.themes is None:
                args.theme = preset["theme"]
            theme, mode, size = initial_display(args, preset)
            preset = dict(preset or {})
            if args.themes is not None:
                chosen = [k.strip() for k in args.themes.split(",")]
                require(all(chosen) and len(set(chosen)) == len(chosen), "請指定一個或多個不同的主題")
                if theme not in chosen and args.theme is None:
                    theme = chosen[0]
                preset["themes"] = chosen
            elif preset.get("themes") and theme not in preset["themes"]:
                preset["themes"] = [theme] if len(preset["themes"]) == 1 else [*preset["themes"],theme]
            if args.icon:
                preset["icon"] = args.icon
            if not args.template and preset.get("first_run") and "themes" not in preset:
                preset["themes"] = [theme]
            files["index.html"] = audience_html(data, images, args.config, theme, mode, size,
                                                override=args.layout, playback=preset,
                                                blank=args.template and not args.audience_only)
            if args.template and args.audience_only:
                summary = "已建立純播放的空白範例和播放設定，未加入設定介面。"
            if args.template:
                exported = versions.stamp(dict(preset, theme=theme, mode=mode, size=size), versions.PLAYBACK)
                files["playback.json"] = json.dumps(exported, ensure_ascii=False, indent=2) + "\n"
            advice = layout_advice(data["slides"], data.get("layout_default"), args.layout, args.preview or 1)
            if advice and not args.template:
                print(advice, file=sys.stderr)
            for i, page in enumerate(data["slides"], 1):
                characters, alerts = density(page)
                print(f"第 {i} 頁最多約 {characters} 字", *alerts, sep="　")
        else:
            require(not (args.theme or args.mode or args.size), "Markdown 不套用 HTML 主題或播放選項")
            files["slides.md"] = audience_md(data, images)
            for i, image in images.items():
                b = artwork.base_image(image)
                files[f"page-{i:02}.{image_extension(b)}"] = b
        paths = destination.save(folder, files, policy,
                                 markdown=lambda suffix: audience_md(data, images, suffix))
        print(summary)
        for path in paths:
            print(path.absolute())
    except (ValueError, OSError, OverflowError) as exc:
        sys.exit(f"產製失敗，{exc}")


if __name__ == "__main__":
    main()
