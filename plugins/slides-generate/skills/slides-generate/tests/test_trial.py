"""Offline, isolated tests. These fixtures contain no presentation or project inputs."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build


class BlankTrial(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="空白 模板 ")
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.prefs = self.base / "slides-generate" / "preferences.json"
        self.prefs.parent.mkdir()
        self.prefs.write_bytes(b"invalid PRIVATE-CANARY")
        self.initial = build.load_playback(ROOT / "assets/playback.json")

    def run_tool(self, folder, *args, ok=True):
        dest = self.base / folder
        env = dict(os.environ, CODEX_HOME=str(self.base), PATH="",
                   SLIDES_GENERATE_CONFIG=str(self.base / "unavailable.json"))
        proc = subprocess.run([sys.executable, "-B", "-I", "-S", "-X", "utf8",
                               str(ROOT / "scripts/build.py"), "--template", "--out", str(dest),
                               *map(str,args)], env=env, cwd=self.base, text=True,
                              encoding="utf8", capture_output=True)
        self.assertEqual(proc.returncode == 0, ok, proc.stderr)
        self.assertEqual(self.prefs.read_bytes(), b"invalid PRIVATE-CANARY")
        if not ok:
            self.assertNotIn("Traceback", proc.stderr)
            return proc.stderr
        self.assertEqual(sorted(i.name for i in dest.iterdir()), ["index.html","playback.json"])
        return (dest/"index.html").read_text(encoding="utf8"), build.load_playback(dest/"playback.json")

    def test_output_and_source_isolation(self):
        page, settings = self.run_tool("第一次")
        self.assertEqual(settings,self.initial)
        self.assertEqual(page.count("<section "),7)
        for needle in ("開始試播","播放設定","匯出設定","匯入設定","data:image/svg+xml;base64,",
                       "diagram linear","diagram decision","diagram lanes","class=\"branch\"",
                       'data-candidate="diagonal"', "class=\"table\""):
            self.assertIn(needle,page)
        for needle in ("PRIVATE-CANARY", str(self.base), "speaker.md", "fetch(", "localStorage",
                       "sessionStorage", "https://", "file://", "@@"):
            self.assertNotIn(needle,page)
        again,out=self.run_tool("重建", "--playback", self.base/"第一次/playback.json")
        self.assertEqual((page,settings),(again,out))

    def test_standard_layout_roundtrip_and_overrides(self):
        s=dict(self.initial,theme="pulse",themes=["pulse"],size=175,mode="reading",layout_default="standard",
               keyboard=False,progress=False,keep_selection=False)
        src=self.base/"試播結果.json"
        src.write_text(json.dumps(s), encoding="utf8")
        page,exported=self.run_tool("還原","--playback",src)
        self.assertEqual(s,exported)
        self.assertIn('data-theme="pulse" data-mode="reading" data-reader-size="175"',page)
        self.assertIn('"keyboard": false',page)
        self.assertEqual(page.count('data-request="standard"'),7)
        _,changed=self.run_tool("覆蓋","--playback",src,"--theme","grove","--size","150","--mode","projection")
        self.assertEqual(changed,dict(s,theme="grove",themes=["grove"],size=150,mode="projection"))
        self.assertEqual(build.load_playback(src),s)

    def test_invalid_files_do_not_appear(self):
        for args in [("missing.json",), ("--format","md"), ("--layout","split"),
                     ("--preview","1"), ("--profile","missing"), ("--playback",self.prefs),
                     ("--theme","unknown"), ("--size","101")]:
            with self.subTest(args=args):
                msg=self.run_tool("失敗",*args,ok=False)
                self.assertFalse((self.base/"失敗").exists())
                if args[0]=="missing.json":
                    self.assertIn("單獨使用",msg)

    def test_exact_schema(self):
        src=self.base/"錯誤.json"
        for patch_data in (dict(version=True),dict(version=5),dict(extra=3),dict(mode="screen"),
                           dict(first_run=1),dict(first_run="true"),dict(themes=[]),dict(themes=["pulse"]),
                           dict(themes=["folio","folio"]),dict(icon="https://invalid/mark.png"),
                           dict(theme=[]),dict(theme="../bad"),dict(size=125.5),dict(progress=0),
                           dict(keep_selection="true"),dict(layout_default="split"),dict(keyboard=1)):
            with self.subTest(changes=patch_data):
                src.write_text(json.dumps(dict(self.initial,**patch_data)),encoding="utf8")
                with self.assertRaises(ValueError):build.load_playback(src)
        for text in ["[]","{}",'{"version":1,"version":1}', '{"size":NaN}']:
            src.write_text(text,encoding="utf8")
            with self.assertRaises(ValueError):build.load_playback(src)

    def test_included_themes_and_pure_viewer(self):
        self.assertIs(self.initial["first_run"], True)
        single,_=self.run_tool("單一","--audience-only")
        self.assertIn('<label id="theme-switch" hidden>',single)
        self.assertIn('<g class="folio"',single)
        self.assertNotIn('<g class="pulse"',single)
        page,cfg=self.run_tool("兩款","--audience-only","--themes","folio,pulse","--icon","none")
        self.assertEqual(cfg["themes"],["folio","pulse"])
        self.assertEqual(cfg["icon"],"none")
        for needle in ('<label id="theme-switch">','<g class="pulse"','<g class="folio"'):
            self.assertIn(needle,page)
        for needle in ('<g class="poster"', 'id="setup"', 'id="preferences"', 'id="brand-button"', 'value="grove"'):
            self.assertNotIn(needle,page)
        self.assertLess(len(single),len(page))
        for args in [("--themes","pulse,pulse"),("--themes","unknown"),("--themes","pulse","--theme","folio"),
                     ("--themes","folio,"),("--icon","../logo.png")]:
            self.run_tool("拒絕",*args,ok=False)

    def test_first_run_and_legacy_preferences(self):
        import preferences
        src=self.base/"播放.json"
        path=self.base/"測試偏好.json"
        src.write_text(json.dumps(self.initial),encoding="utf8")
        with self.assertRaises(ValueError):preferences.save(src,path,playback=True)
        self.assertFalse(path.exists())
        ready=dict(self.initial,first_run=False,themes=["folio","pulse"],icon="screen")
        src.write_text(json.dumps(ready),encoding="utf8")
        preferences.save(src,path,playback=True)
        self.assertEqual(preferences.resolve(path),dict(ready,version=4,settings_revision=3))
        _,cfg=self.run_tool("回訪","--playback",src)
        self.assertEqual(cfg,ready)
        old={k:v for k,v in self.initial.items() if k not in ("first_run","themes","icon","plugin_version","output_dir","output_mode")}
        src.write_text(json.dumps(dict(old,version=1)),encoding="utf8")
        _,cfg=self.run_tool("舊檔","--playback",src)
        self.assertIs(cfg["first_run"],False)
        self.assertEqual(len(cfg["themes"]),7)
        self.assertEqual(cfg["icon"],"arrow")

    def test_blank_validation_is_explicit(self):
        content=build.load(ROOT/"assets/template.json")
        with self.assertRaises(ValueError):build.check(content, ROOT/"assets")
        for update in (dict(cue="PRIVATE"),dict(say="PRIVATE"),dict(image="outside.svg")):
            with self.assertRaises(ValueError):
                build.check_slide(dict(content["slides"][-1],**update),ROOT/"assets","auto",blank=True)
        with patch.object(build,"rehearsal",side_effect=AssertionError("unexpected notes")):
            with patch.object(sys,"argv",["build.py","--template","--out",str(self.base/"只試播")]):
                build.main()
        self.assertFalse((self.base/"只試播/speaker.md").exists())

    def test_existing_output_untouched(self):
        dest=self.base/"交付"
        dest.mkdir()
        (dest/"index.html").write_bytes(b"existing")
        self.run_tool("交付",ok=False)
        self.assertEqual((dest/"index.html").read_bytes(),b"existing")
        self.assertFalse((dest/"playback.json").exists())

    def test_custom_style_is_explicit(self):
        style=self.base/"配色.json"
        style.write_text('{"default":"poster","themes":{"poster":{"ink":"#121313"}}}',encoding="utf8")
        page,settings=self.run_tool("自訂","--config",style)
        self.assertEqual(settings["theme"],"poster")
        self.assertIn("--ink:#121313",page)
        self.assertNotIn(str(style),page)


if __name__=="__main__":
    unittest.main()
