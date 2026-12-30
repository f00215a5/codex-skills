"""Build reviewed static SVG variants. No raw author markup enters the HTML DOM."""
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import base64
import html
import json
import re
import sys
import xml.etree.ElementTree as ET

ROLE = re.compile(r"[a-z][a-z0-9-]{0,47}")
HEX = re.compile(r"#[0-9a-fA-F]{6}")
TOKENS = {"ink", "muted", "accent", "rule", "paper", "tint", "signal", "art_accent",
          "info", "success", "waiting", "warning", "error"}


def ensure(valid, message):
    if not valid:
        raise ValueError("svg_theme " + message)


def tone(color):
    # Keep the same classification as the theme menu, including custom palettes.
    rgb = bytes.fromhex(color[1:])
    return "light" if sum(c*w for c,w in zip(rgb,(.213,.715,.072))) >= 128 else "dark"


def contrast(a,b):
    def luminance(color):
        def linear(c):
            x = c/255
            return x/12.92 if x <= .04045 else ((x+.055)/1.055)**2.4
        return sum(linear(v)*weight for v,weight in zip(bytes.fromhex(color[1:]),(.2126,.7152,.0722)))
    lo,hi = sorted((luminance(a),luminance(b)))
    return (hi+.05)/(lo+.05)


def token(value):
    return isinstance(value,str) and (value in TOKENS or HEX.fullmatch(value))


def validate(page, blank):
    if "svg_theme" not in page:
        return
    spec = page["svg_theme"]
    ensure(not blank and isinstance(spec,dict) and spec.get("editable") is True and
           page.get("image_role") in ("illustration","diagram") and
           isinstance(page.get("image"),str) and page["image"].lower().endswith(".svg"),
           "僅適用於明示可編輯的自製 SVG 插圖或圖解")
    ensure(isinstance(spec.get("fallback","#FFFFFF"),str) and
           HEX.fullmatch(spec.get("fallback","#FFFFFF")), "備用底色需為 #RRGGBB")
    ensure(spec.keys()-{"editable","fallback"}, "請指定至少一組配色或替代圖")
    for key,rule in spec.items():
        if key in ("editable","fallback"):
            continue
        ensure(key in ("light","dark") or re.fullmatch(r"theme:[a-z][a-z0-9-]*",key),
               "配色鍵需為 light、dark 或 theme:主題代號")
        ensure(isinstance(rule,dict) and set(rule) <= {"colors","image","reviewed","backdrop"},
               "不支援的版本欄位")
        if "image" in rule:
            ensure(isinstance(rule["image"],str) and rule["image"].lower().endswith(".svg") and
                   rule.get("reviewed") is True, "替代圖需為已審查的 SVG")
        else:
            ensure("reviewed" not in rule, "reviewed 需搭配替代圖")
        if "backdrop" in rule:
            ensure(token(rule["backdrop"]), "底板色碼或主題色有誤")
        colors = rule.get("colors",{})
        ensure(isinstance(colors,dict), "colors 需為物件")
        for role,paint in colors.items():
            ensure(ROLE.fullmatch(role), "配色角色格式不符")
            if isinstance(paint,dict):
                ensure(set(paint)=={"color","against"} and token(paint["against"]), "請指定局部背景")
                paint = paint["color"]
            ensure(token(paint), "請使用色票名稱或 #RRGGBB")


@dataclass
class Drawing:
    base: bytes
    bindings: list
    folder: Path


def base_image(image):
    return image.base if isinstance(image,Drawing) else image


def signature(svg):
    root = ET.fromstring(svg)
    labels = Counter(" ".join("".join(n.itertext()).split()) for n in root.findall(".//{*}text"))
    return (float(root.get("width")),float(root.get("height")),
            tuple(map(float,re.split(r"[\s,]+",root.get("viewBox")))),labels)


def resolve(value,theme):
    if HEX.fullmatch(value):
        return value
    return theme.get(value, theme["accent"] if value in ("art_accent","signal") else None)


def paint(drawing, colors, theme, background, clean_svg):
    if not colors:
        return drawing.base
    unknown = set(colors)-{role for _,_,role in drawing.bindings}
    ensure(not unknown,"找不到標記 " + ", ".join(sorted(unknown)))
    root = ET.fromstring(drawing.base)
    nodes = list(root.iter())
    for index,attr,role in drawing.bindings:
        if role not in colors:
            continue
        spec = colors[role]
        if isinstance(spec,str):
            spec = {"color":spec,"against":background}
        color,against = (resolve(spec[k],theme) for k in ("color","against"))
        # Unknown local effects still need the final browser check. Do not
        # infer safety from a global colour match or mutate unmarked objects.
        node = nodes[index]
        minimum = 4.5 if node.tag.endswith(("}text","}tspan")) else 3
        if not color or not against or contrast(color,against)<minimum:
            return None
        node.set(attr,color)
    for node in nodes:
        node.tag = node.tag.split("}",1)[1]
    root.set("xmlns","http://www.w3.org/2000/svg")
    return clean_svg(ET.tostring(root,encoding="utf-8"))


def sources(page, drawing, themes, load_image, clean_svg):
    """One source per unique screen drawing. The reviewed base also serves print."""
    spec = page["svg_theme"]
    groups,panels,cache = {},{},{}
    for key,theme in themes.items():
        rule = spec.get("theme:"+key,spec.get(tone(theme["paper"])))
        variant,panel = drawing.base,spec.get("fallback","#FFFFFF")
        if rule is not None:
            chosen = drawing
            if "image" in rule:
                path = rule["image"]
                if path not in cache:
                    binds = []
                    data = load_image(drawing.folder,path,page["image_role"],bindings=binds)
                    ensure(signature(data)==signature(drawing.base),"替代圖的尺寸、viewBox 或文字不一致")
                    cache[path] = Drawing(data,binds,drawing.folder)
                chosen = cache[path]
            backing = resolve(rule["backdrop"],theme) if "backdrop" in rule else ""
            candidate = (paint(chosen,rule.get("colors",{}),theme,backing or theme["paper"],clean_svg)
                         if backing is not None else None)
            if candidate is not None:
                variant,panel = candidate,backing
            else:
                print(f"主題 {key} 的圖色不足或缺色，沿用原圖及備用底板，請核對。",file=sys.stderr)
        if panel:
            panels[key] = panel
        if variant != drawing.base:
            groups.setdefault(variant,[]).append(key)
    attrs = ' data-art="' + html.escape(json.dumps(panels,separators=(",",":")),quote=True) + '"'
    tags = []
    for data,keys in groups.items():
        uri = base64.b64encode(data).decode("ascii")
        tags.append(f'<source media="not all" data-themes="{" ".join(keys)}" srcset="data:image/svg+xml;base64,{uri}">')
    return attrs,"".join(tags)
