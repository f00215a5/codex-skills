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
        self.assertIn("→ 停止",text)
        self.assertEqual(html.count('class="connector"'),5)
        self.assertEqual(html.count('class="rail"'),3)
        self.assertIn("--pct:66.6667%",html)
        self.assertNotIn("先指二樓",html)
        self.assertIn("先指二樓",build.rehearsal(d)[0])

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
