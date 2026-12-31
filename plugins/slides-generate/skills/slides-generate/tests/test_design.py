"""Check real decks, profiles, layout, and portable design exports."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build
import config_versions as versions
import preferences


def light(value):
    rgb = [v / 255 for v in bytes.fromhex(value[1:])]
    corrected = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in rgb]
    return .05 + sum(x*y for x, y in zip(corrected, (.2126, .7152, .0722)))


class DesignTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="試播 ")
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.env = dict(os.environ, CODEX_HOME=str(self.work / "偏好 目錄"), PATH="")
        self.env.pop("SLIDES_GENERATE_CONFIG", None)
        self.record = Path(self.env["CODEX_HOME"]) / "slides-generate/preferences.json"

    def run_tool(self, script, *args, ok=True):
        job = subprocess.run([sys.executable, "-B", "-I", "-S", "-X", "utf8",
                              str(ROOT / "scripts" / (script+".py")), *map(str, args)],
                             cwd=self.work, env=self.env, capture_output=True, encoding="utf-8")
        self.assertEqual(job.returncode == 0, ok, job.stderr)
        return job

    def render(self, name, *args):
        self.run_tool("build", build.ASSETS/"example.json", "--out", name, *args)
        self.assertTrue((self.work/name/"speaker.md").is_file())
        return (self.work/name/"index.html").read_text(encoding="utf-8")

    def test_contrast(self):
        themes = build.style_config()["themes"]
        for key in build.load(build.ASSETS/"style-notes.json"):
            spec = themes[key]
            for bg in ("paper", "tint"):
                for fg in ("ink", "accent", "muted", *build.STATUS):
                    pair = sorted([light(spec[bg]),light(spec[fg])])
                    self.assertGreaterEqual(pair[1]/pair[0], 4.5, (key,bg,fg))
            for k in build.STATUS:
                fg, paper = (bytes.fromhex(spec[x][1:]) for x in (k, "paper"))
                mixed = "#" + bytes(round(a*.08+b*.92) for a,b in zip(fg,paper)).hex()
                pair = sorted([light(spec[k]),light(mixed)])
                self.assertGreaterEqual(pair[1]/pair[0], 4.5, (key,k))

    def test_surface_and_waiting_palettes(self):
        schemes = build.style_config()["themes"]
        cases = {
            "folio": ("#FAF8F1", "#FAF8F1", "#EADBBC", "noto"),
            "poster": ("#E8CE82", "#FFF8E7", "#FFE2A2", "system"),
            "grove": ("#F5F1DE", "#F3F7EF", "#E8E0C7", "system"),
            "pulse": ("#CDC9C3", "#CDC9C3", "#F0DFC1", "noto"),
        }
        for key, expected in cases.items():
            spec = schemes[key]
            self.assertEqual((spec.get("cover_paper", spec["paper"]), spec["paper"],
                              spec["waiting_fill"], spec["body_font"]), expected)
            for foreground, background, ratio in [
                    ("waiting_ink", "waiting_fill", 4.5), ("ink", "waiting_fill", 4.5),
                    ("waiting", "waiting_fill", 3), ("active_line", "active_fill", 3),
                    ("active_ink", "active_fill", 4.5), ("active_ink", "tint", 4.5),
                    ("ink", "cover_paper", 4.5), ("muted", "cover_paper", 4.5)]:
                a, b = sorted((light(spec[foreground]), light(spec.get(background, spec["paper"]))))
                self.assertGreaterEqual(b/a, ratio, (key, foreground, background))

    def test_portable_role_overrides(self):
        config = self.work/"色彩配置.json"
        def rule(fields):
            config.write_text(json.dumps({"themes":{"folio":fields}}), encoding="utf8")
            return build.style_options(config, "folio")[1].splitlines()[1]
        change = rule({"cover_paper":"#E0E0E0", "waiting":"#333333", "waiting_ink":"#442200",
                       "waiting_fill":"#FFEEDD", "info_fill":"#AAAAFF", "body_weight":500})
        for expected in ("--cover-paper:#E0E0E0", "--waiting:#333333", "--waiting-ink:#442200",
                         "--waiting-fill:#FFEEDD", "--info-fill:#AAAAFF", "--body-weight:500"):
            self.assertIn(expected, change)
        self.assertNotIn("--waiting-fill:", rule({"waiting":"#664411"}))
        for k,v in [("body_weight", True), ("body_weight", 800), ("body_font", "custom"),
                    ("waiting_fill", "red"), ("cover_paper", "#ffffff;"), ("art_accent", []),
                    ("error_ink", "</style>"), ("active_line", "#abc")]:
            with self.assertRaises(ValueError, msg=k):
                rule({k:v})

    def test_design_export_uses_real_deck_theme(self):
        folder = self.work/"配色"
        self.run_tool("design", "--out", folder)
        self.assertFalse(list(folder.rglob("*.html")))
        for key, spec in build.style_config()["themes"].items():
            base = folder/"styles"/key
            style = build.load(base/"style.json")
            self.assertEqual((style["version"], style["plugin_version"]), (1, versions.WRITER))
            self.assertEqual(style["themes"][key], spec)
            self.assertEqual(style["default"], key)
            self.assertIn(spec["paper"], (base/"design.md").read_text(encoding="utf8"))
            self.assertIn(f'data-theme="{key}"', self.render("rebuild-"+key,"--config",base/"style.json"))
        self.assertFalse(self.record.exists())

    def test_export_validates_theme_before_writing(self):
        path = self.work/"bad.json"
        path.write_text(json.dumps({"themes":{"../bad":{}}}), encoding="utf8")
        self.run_tool("design","--out","forbidden","--config",path,ok=False)
        self.assertFalse((self.work/"forbidden").exists())

    def test_real_page_preview_requires_a_deck(self):
        self.run_tool("build","--out","forbidden",ok=False)
        self.assertFalse((self.work/"forbidden").exists())
        self.assertEqual(self.render("單頁", "--preview", "1").count("<section "),1)

    def test_layout_is_per_slide_and_independent_from_palette(self):
        d = build.load(build.ASSETS/"flow-example.json")
        d.pop("layout_default", None)  # Simulate legacy input with one explicit page.
        for page in d["slides"]:
            page.pop("layout", None)
        d["slides"][0]["layout"] = "split"
        build.check(d,self.work)
        for t in build.style_config()["themes"]:
            self.assertEqual(build.audience_html(d,{},None,t).count('class="split"'),1)
        for layout in ("grid",False,[],None):
            with self.assertRaises(ValueError):
                build.check_slide(dict(d["slides"][0],layout=layout), self.work)
        with self.assertRaises(ValueError):
            build.check_slide(dict(title="標題",lead="說明",cover=True,layout="split",visual="封面",say="講稿",cue="提示",operate=0,wait=0),self.work)

    def test_diagonal_is_per_page_with_shared_content(self):
        d = build.load(build.ASSETS/"flow-example.json")
        original = build.audience_md(d,{})
        d["slides"][0]["layout"] = "diagonal"
        d["slides"][1]["layout"] = "split"
        build.check(d,self.work)
        self.assertEqual(original, build.audience_md(d,{}))
        for theme in build.style_config()["themes"]:
            page = build.audience_html(d,{},None,theme)
            self.assertEqual(page.count('class="diagonal"'),1)
            self.assertEqual(page.count('class="split"'),1)
        with self.assertRaises(ValueError):
            build.check_slide(dict(title="標題",lead="說明",cover=True,layout="diagonal",visual="封面",say="口述",cue="提示",operate=0,wait=0),self.work)


    def test_retired_preview_is_removed_on_save(self):
        ref = self.work/"pref.json"
        ref.write_text(json.dumps(dict(version=1,theme="pulse",mode="projection",size=125,preview="always")),encoding="utf8")
        self.run_tool("preferences","save","--from",ref)
        self.assertNotIn("preview",build.load(self.record))
        self.assertIn("--paper:#CDC9C3",self.render("實稿"))
        ref.write_text(json.dumps(dict(preferences.DEFAULT_PREFERENCES,size=150,theme="pulse")),encoding="utf8")
        self.run_tool("preferences","save","--from",ref,"--replace")
        self.assertNotIn("preview",build.load(self.record))
        self.assertEqual(build.load(self.record)["size"],150)
        self.assertNotIn("preview",build.load(build.ASSETS/"preferences.example.json"))

    def test_profile_and_local_overrides(self):
        state = {"version":1, "theme":"pulse", "preview":"skip","mode":"reading","size":175}
        path = self.work/"習慣.json"
        path.write_text(json.dumps(state),encoding="utf8")
        self.run_tool("preferences","save","--from",path)
        self.assertIn('data-theme="pulse" data-mode="reading" data-reader-size="175"',self.render("一"))
        config = self.work/"style.json"
        config.write_text('{"default":"poster"}', encoding="utf8")
        self.env["SLIDES_GENERATE_CONFIG"] = str(config)
        self.assertIn('data-theme="poster"',self.render("二"))
        override = self.render("三","--theme","grove","--mode","projection","--size","125")
        self.assertIn('data-theme="grove" data-mode="projection" data-reader-size="125"',override)
        self.assertEqual(build.load(self.record),dict(version=4, plugin_version=versions.WRITER, theme="pulse",
                                                      mode="reading",size=175,first_run=False,settings_revision=1))
        self.env.pop("SLIDES_GENERATE_CONFIG")
        self.assertEqual(self.render("四"),self.render("一重開"))
        self.assertIn('data-theme="folio"',self.render("五","--no-profile"))

    def test_invalid_state_is_preserved(self):
        self.record.parent.mkdir(parents=True)
        for raw in ("bad",json.dumps(dict(preferences.DEFAULT_PREFERENCES,theme="unknown-brand"))):
            self.record.write_text(raw,encoding="utf8")
            self.run_tool("build",build.ASSETS/"example.json","--out","停下",ok=False)
            self.assertFalse((self.work/"停下").exists())
            self.assertEqual(self.record.read_text(encoding="utf8"),raw)
        self.assertIn('data-theme="paper"',self.render("沿用舊色","--theme","paper"))

    def test_real_content_remains_separate(self):
        data = build.load(build.ASSETS/"example.json")
        page = dict(cover=True, say="private-rehearsal", title="標題", lead="導句", visual="封面", cue="開場", operate=0, wait=0)
        data["slides"].insert(0,page)
        build.check(data,self.work)
        self.assertIn("標題",build.audience_md(data,{}))
        self.assertIn("private-rehearsal",build.rehearsal(data)[0])
        html = build.audience_html(data,{},None,"grove")
        for name in ("private-rehearsal","空白試播","匯出偏好","記住這組設定","preferences.json"):
            self.assertNotIn(name, html)
        with self.assertRaises(ValueError):
            build.check_slide(dict(page,steps=[]),self.work)


if __name__ == "__main__":
    unittest.main()
