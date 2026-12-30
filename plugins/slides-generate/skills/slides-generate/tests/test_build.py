"""Run with Python 3.9+ via python -B -m unittest discover -s tests."""
import base64
from copy import deepcopy
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build


class BuildTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.deck = build.load(ROOT / "assets" / "example.json")

    def test_public_content_is_separate(self):
        self.deck["internal"] = "PRIVATE"
        self.deck["slides"][0].update(say="SAY-ONLY", cue="CUE-ONLY", visual="VIS-ONLY",
                                       title="@@CSS@@ </h1><script>alert(1)</script>")
        public = build.audience_html(self.deck, {}, None, None)
        self.assertIn("&lt;script&gt;", public)
        self.assertIn("@@CSS@@", public)
        script, _ = build.rehearsal(self.deck)
        for output in (public, build.audience_md(self.deck, {})):
            for hidden in ("PRIVATE", "SAY-ONLY", "CUE-ONLY", "VIS-ONLY", "<script>alert"):
                self.assertNotIn(hidden, output)
            for option in self.deck["slides"][0]["choices"]:
                self.assertIn(option["result"], output)
        self.assertIn("SAY-ONLY", script)
        self.assertNotIn("PRIVATE", script)

    def test_cases_need_complete_evidence_fields(self):
        for field, value in [("choices", []), ("say", ""), ("operate", -1), ("wait", True),
                             ("steps", []), ("wait", float("inf"))]:
            data = deepcopy(self.deck)
            data["slides"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                build.check(data, self.home)
        self.deck["slides"][0]["choices"][1].pop("result")
        with self.assertRaisesRegex(ValueError, "result"):
            build.check(self.deck, self.home)

    def test_table_width_and_numeric_column(self):
        table = self.deck["slides"][1]
        table["numeric"] = [len(table["columns"])]
        with self.assertRaises(ValueError):
            build.check(self.deck, self.home)
        table["numeric"] = []
        table["rows"][0].pop()
        with self.assertRaises(ValueError):
            build.check(self.deck, self.home)

    def test_time(self):
        self.assertEqual(build.duration("中"*220 + " word"*150), (120, 143))
        self.deck["slides"] = [dict(self.deck["slides"][0], say="字"*220, operate=8, wait=4)]
        self.deck.update(qa_seconds=10, minutes=1)
        before = build.rehearsal(self.deck)[1]
        self.assertIn("82–96", before)
        self.assertIn("預估超時", before)
        self.deck["slides"][0]["cue"] = "操作"*150
        self.assertEqual(before, build.rehearsal(self.deck)[1])
        self.deck["minutes"] = 1.5
        self.assertIn("可能超時", build.rehearsal(self.deck)[1])
        self.deck.pop("minutes")
        self.assertIn("未指定", build.rehearsal(self.deck)[1])

    def test_config(self):
        external = self.home / "主題.json"
        brand = build.load(ROOT / "assets" / "themes.json")["themes"]["night"]
        brand.update(label="品牌", accent="#FBE3AC")
        def set_style():
            external.write_text(json.dumps(dict(default="custom", themes={"custom": brand})), encoding="utf-8")
        set_style()
        self.assertEqual(build.style_options(external, None)[0], "custom")
        self.assertEqual(build.style_options(external, "tea")[0], "tea")
        self.assertIn("#FBE3AC", build.style_options(external, None)[1])
        brand["accent"] = "red</style>"
        set_style()
        with self.assertRaises(ValueError):
            build.style_options(external, None)

    def test_image_review_location_and_metadata(self):
        page = self.deck["slides"][0]
        del page["choices"]
        page.update(image="截圖.png", alt="測試圖片")
        with self.assertRaisesRegex(ValueError, "reviewed"):
            build.check(self.deck, self.home)
        page.update(reviewed=True, image="../x.png")
        with self.assertRaises(ValueError):
            build.check(self.deck, self.home)
        page["image"] = "截圖.png"
        def chunk(key, value):
            return struct.pack(">I", len(value)) + key + value + struct.pack(">I", zlib.crc32(key+value))
        data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
                + chunk(b"tEXt", b"Title\0PRIVATE") + chunk(b"IDAT", zlib.compress(bytes(4))) + chunk(b"IEND", b""))
        (self.home / page["image"]).write_bytes(data)
        checked = build.check(self.deck, self.home)
        self.assertNotIn(b"PRIVATE", checked[1])
        public = build.audience_html(self.deck, checked, None, None)
        self.assertIn(base64.b64encode(checked[1]).decode(), public)
        self.assertNotIn("截圖.png", public)
        for fields, control in [({}, "auto"), ({"image_role":"illustration"}, "off"),
                                ({"image_role":"screenshot", "zoom":"auto"}, "auto"),
                                ({"image_role":"diagram", "zoom":False}, "off"),
                                ({"image_role":"illustration", "zoom":True}, "on")]:
            variant = dict(page, **fields)
            build.check_slide(variant, self.home)
            figure = build.panel(variant, checked[1])
            self.assertEqual("data-auto" in figure, control == "auto")
            self.assertEqual("<button" in figure, control != "off")
            self.assertIn('alt="測試圖片"', figure)

    def vector_page(self):
        page = self.deck["slides"][0]
        del page["choices"]
        page.update(image="插圖 A.SVG", image_role="illustration", alt="數量對照", reviewed=True)
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 460 160">'
               '<g transform="translate(1 0)" fill="#008080"><path d="M1 2h76" stroke="black"/>'
               '<text x="80" y="40" text-anchor="middle" font-family="sans-serif">'
               '數量 <tspan font-size="22">2.5</tspan> 公斤 &amp; 件數</text></g></svg>')
        (self.home / page["image"]).write_text(svg, encoding="utf8")
        return page, svg

    def test_transparent_corner_is_opt_in(self):
        page, _ = self.vector_page()
        page.update(layout="diagonal", zoom=False)
        for enabled in (False, True):
            page["clear_corner"] = enabled
            pictures = build.check(self.deck, self.home)
            self.assertEqual(" data-clear-corner" in build.panel(page, pictures[1]), enabled)

    def test_transparent_corner_rejects_unsafe_inputs(self):
        page, _ = self.vector_page()
        page.update(layout="diagonal", zoom=False, clear_corner=True)
        for patch in (dict(zoom=True), dict(layout="split"), dict(image_role="screenshot"),
                      dict(image="x.png"), dict(clear_corner="yes"), dict(image_role="auto")):
            with self.subTest(patch=patch), self.assertRaisesRegex(ValueError, "clear_corner"):
                build.check_slide(dict(page, **patch), self.home)

    def test_transparent_corner_needs_a_picture(self):
        page = dict(self.deck["slides"][0], layout="diagonal", clear_corner=True)
        with self.assertRaisesRegex(ValueError, "clear_corner"):
            build.check_slide(page, self.home)

    def test_vector_html_and_markdown(self):
        page, _ = self.vector_page()
        checked = build.check(self.deck, self.home)
        html = build.audience_html(self.deck, checked, None, None)
        self.assertIn('width="460" height="160"', html)
        self.assertIn('src="data:image/svg+xml;base64,' + base64.b64encode(checked[1]).decode(), html)
        self.assertNotIn("<tspan", html)
        self.assertIn('alt="數量對照"', html)
        self.assertIn(" 公斤 &amp; 件數", checked[1].decode())
        self.assertIn(b"Microsoft JhengHei", checked[1])
        self.assertNotIn("<button", build.panel(page, checked[1]))
        self.assertIn("<button", build.panel(dict(page, zoom=True), checked[1]))
        self.assertIn("data-auto", build.panel(dict(page, image_role="diagram"), checked[1]))
        file = self.home / "案例.json"
        file.write_text(json.dumps(self.deck), encoding="utf8")
        out = self.home / "文字 版本"
        subprocess.run([sys.executable, "-B", "-I", "-S", str(ROOT/"scripts"/"build.py"),
                        str(file), "--format", "md", "--out", str(out)], check=True, capture_output=True)
        self.assertEqual((out/"page-01.svg").read_bytes(), checked[1])
        self.assertIn("![數量對照](page-01.svg)", (out/"slides.md").read_text("utf8"))

    def test_vector_rejects_active_or_unreviewed_content(self):
        page, svg = self.vector_page()
        for fields in (dict(reviewed=False),dict(image_role="screenshot"),dict(image="../插圖 A.SVG")):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                build.check_slide(dict(page, **fields), self.home)
        for fragment in ('<script/>', '<image href="a.png"/>', '<foreignObject/>', '<style/>',
                         '<rect fill="url(#paint)"/>', '<rect stroke="u&#114;l(#paint)"/>',
                         '<g onclick="action()"/>', '<text style="fill:red">字</text>',
                         '<a href="link"/>', '<use href="#shape"/>', '<animate/>',
                         '<g xmlns="urn:other"/>', '<tspan/>', '<!--hidden-->', '<metadata/>'):
            with self.subTest(fragment=fragment), self.assertRaises(ValueError):
                build.clean_svg(svg.replace('</svg>', fragment + '</svg>').encode())
        for prefix in ('<!DOCTYPE svg>', '<?xml-stylesheet href="a"?>'):
            with self.assertRaises(ValueError):
                build.clean_svg((prefix + svg).encode())

    def test_vector_dimensions_and_limits(self):
        _, svg = self.vector_page()
        def replace(s):
            return svg.replace('viewBox="0 0 460 160"',s).encode()
        self.assertIn(b'viewBox="0 0 460.0 160.0"', build.clean_svg(replace('width="460px" height="160"')))
        for bad in ('', 'width="0" height="30"', 'viewBox="0 0 50 -2"', 'viewBox="0 0 inf 1"',
                    'viewBox="0 0 1"', 'width="100%" height="50%"', 'width="1" height="99999"'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                build.clean_svg(replace(bad))
        for data in (b"<svg", b" "*2097153, svg.encode("utf-16"),
                     b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"/>',
                     svg.replace('</svg>', '<g>'*33 + '</g>'*33 + '</svg>').encode()):
            with self.assertRaises(ValueError):
                build.clean_svg(data)

    def test_invalid_zoom_input(self):
        page = self.deck["slides"][0]
        with self.assertRaisesRegex(ValueError, "圖片頁"):
            build.check_slide(dict(page, zoom=False), self.home)
        del page["choices"]
        page.update(image="a.png", alt="試排", reviewed=True)
        for value in (1, 0, "true", "false", None, [], {}):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "zoom"):
                build.check_slide(dict(page, zoom=value), self.home)
        with self.assertRaisesRegex(ValueError, "image_role"):
            build.check_slide(dict(page, image_role="banner"), self.home)

    def test_cli_in_another_directory(self):
        cmd = [sys.executable, "-I", "-B", "-X", "utf8", str(ROOT / "scripts" / "build.py"),
               str(ROOT / "assets" / "example.json"), "--out", "示例",
               "--format", "md", "--audience-only"]
        first = subprocess.run(cmd, cwd=self.home, capture_output=True)
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual([p.name for p in (self.home / "示例").iterdir()], ["slides.md"])
        second = subprocess.run(cmd, cwd=self.home, capture_output=True)
        self.assertNotEqual(second.returncode, 0)

    def test_density_uses_only_the_busiest_choice(self):
        page = deepcopy(self.deck["slides"][0])
        n, _ = build.density(page)
        page.update(say="內部口述" * 300, visual="畫面" * 100)
        self.assertEqual(n, build.density(page)[0])
        page["choices"][0]["result"] = "長" * 140
        before, alerts = build.density(page)
        self.assertTrue(alerts)
        page["choices"][1]["result"] = "短" * 100
        self.assertEqual(before, build.density(page)[0])

    def test_type_settings_are_shared_and_bounded(self):
        cfg = self.home / "type.json"
        cfg.write_text('{"typography":{"body":3.65}}', encoding="utf-8")
        css = build.style_options(cfg, "tea")[1]
        self.assertEqual(css.count("--body-ratio:3.65"), 1)
        self.assertEqual(css, build.style_options(cfg, "night")[1])
        for bad in [1, 5, True, "3.5;"]:
            cfg.write_text(json.dumps({"typography":{"body":bad}}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "body"):
                build.style_options(cfg, None)

    def test_page_landmarks_and_reader(self):
        out = build.audience_html(self.deck, {}, None, None)
        self.assertEqual(out.count("<h1 "), 1)
        self.assertEqual(out.count('<h2 tabindex="-1">'), len(self.deck["slides"]))
        self.assertIn('data-label="金額（新臺幣元）"', out)
        for key in ("project", "read", "smaller", "larger", "reset"):
            self.assertIn(f'id="{key}"', out)

    def test_diagrams_and_alternatives(self):
        d = build.load(ROOT/"assets"/"flow-example.json")
        build.check(d,self.home)
        html = build.audience_html(d,{},None,None)
        text = build.audience_md(d,{})
        for kind in d["required_flows"]:
            self.assertIn(f'class="diagram {kind}"',html)
        for p in d["slides"]:
            for it in p["flow"]["items"]:
                self.assertIn(it["label"],text)
                self.assertIn(it["label"],html)
        self.assertIn("route stop",html)
        self.assertIn("【提示】已核准 → 另提更正單",text)
        self.assertNotIn("停止",text)
        self.assertEqual(html.count('class="connector"'),5)
        self.assertEqual(html.count('class="rail"'),3)
        self.assertIn("--pct:66.6667%",html)
        self.assertNotIn("先指二樓",html)
        self.assertIn("先指二樓",build.rehearsal(d)[0])

    def test_legacy_decision_routing(self):
        d = build.load(ROOT/"assets"/"flow-example.json")
        f = d["slides"][0]["flow"]
        for item in f["items"]:
            item.pop("status")
            item["detail"] = "補充文字"
        build.check(d, self.home)
        self.assertIn("→ 停止", build.audience_md(d, {}))
        self.assertIn("<em>停止</em>", build.flow_html(f))
        self.assertIn("--pass:2", build.flow_html(f))

    def test_decision_status_and_routing_are_independent(self):
        d = build.load(ROOT/"assets"/"flow-example.json")
        f = d["slides"][0]["flow"]
        for item in f["items"]:
            item.pop("detail", None)
        for key, (_, label) in build.STATUS.items():
            f["items"][-1]["status"] = key
            build.check(d, self.home)
            body = build.flow_html(f)
            self.assertNotIn("figcaption", body)
            self.assertIn(f'data-status="{key}"', body)
            self.assertIn("--pass:2", body)
            self.assertEqual(body.count('class="single-end"'), 2)
            self.assertNotIn("停止", body)
            line = next(s for s in build.audience_md(d, {}).splitlines() if "已核准 →" in s)
            self.assertIn("【" + label + "】", line)
            self.assertNotIn(f["end"], line)
        for field, value in [("status", "red"), ("status", []), ("status", None), ("detail", " ")]:
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, field):
                build.flow_parts(dict(f, items=[f["items"][0], dict(f["items"][1], **{field:value})]))

    def test_custom_status_palette_and_legacy_theme(self):
        cfg = self.home / "theme.json"
        for key in ("night", "paper", "tea"):
            theme = build.load(ROOT/"assets"/"themes.json")["themes"][key]
            old = {k:v for k,v in theme.items() if k not in build.STATUS}
            for color in (None, "#AB1234", "#XYZ123", False):
                if color is not None:
                    old["error"] = color
                cfg.write_text(json.dumps({"themes":{"legacy":old}}), encoding="utf8")
                if color is not None and color != "#AB1234":
                    with self.assertRaisesRegex(ValueError, "色碼"):
                        build.style_options(cfg, "legacy")
                else:
                    rule = build.style_options(cfg, "legacy")[1].splitlines()[-1]
                    for state in build.STATUS:
                        self.assertIn(f"--{state}:#", rule)
                    if color:
                        self.assertIn("--error:" + color, rule)

    def test_diagram_contract(self):
        d = build.load(ROOT/"assets"/"flow-example.json")
        for i,change in [(0,{"stop":True}),(1,{"detail":""}),(2,{"before":-1}),(2,{"after":"33%"}),(3,{"role":""})]:
            draft=deepcopy(d)
            draft["slides"][i]["flow"]["items"][0].update(change)
            with self.subTest(i=i),self.assertRaises(ValueError):
                build.check(draft,self.home)
        d["slides"].pop()
        with self.assertRaisesRegex(ValueError,"lanes"):
            build.check(d,self.home)

    def test_preview_from_one_page(self):
        command=[sys.executable,"-I","-B","-X","utf8",str(ROOT/"scripts"/"build.py"),
                 str(ROOT/"assets"/"flow-example.json"),"--out",str(self.home/"preview"),"--preview","4"]
        subprocess.run(command,check=True,capture_output=True)
        self.assertEqual((self.home/"preview"/"index.html").read_text(encoding="utf-8").count("<section "),1)
        self.assertNotEqual(subprocess.run(command[:-1]+["0"],capture_output=True).returncode,0)

    def test_diagram_escape_and_density(self):
        d=build.load(ROOT/"assets"/"flow-example.json")
        p=d["slides"][0]
        p["flow"]["items"][1]["detail"]="重"*155
        p["flow"]["items"][2]["label"]="<x-marker>"
        build.check(d,self.home)
        self.assertTrue(build.density(p)[1])
        out=build.audience_html(d,{},None,None)
        self.assertNotIn("<x-marker>",out)
        self.assertIn("&lt;x-marker&gt;",out)


if __name__ == "__main__":
    unittest.main()
