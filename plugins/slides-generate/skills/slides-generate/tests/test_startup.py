"""Startup decisions without account, network, business data, or a system browser."""
from argparse import Namespace
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest import TestCase, mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build
import config_versions as versions
import preferences
import startup


class Startup(TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(prefix="簡報 settings ")
        self.addCleanup(d.cleanup)
        self.folder = Path(d.name)
        self.profile = self.folder / "偏好.json"
        self.out = self.folder / "顯示 設定"
        self.base = dict(version=1, theme="tea", mode="reading", size=150)
        self.options = dict(profile=self.profile, out=self.out, edit=False, prompt=None,
                            decision=None, revision=None, browser="chrome", config=None, prepare_only=True)

    def write(self, **patch):
        self.profile.write_text(json.dumps(dict(self.base, **patch)), encoding="utf8")
        return self.profile.read_bytes()

    def start(self, **patch):
        return startup.run(Namespace(**dict(self.options, **patch)))

    def test_first_use_opens_chrome_without_profile_writes(self):
        with mock.patch.object(startup, "chrome_path", return_value=Path("chrome.exe")), \
             mock.patch.object(startup.folder_picker, "start", return_value="http://127.0.0.1:8888/abc/") as picker, \
             mock.patch.object(startup.subprocess, "Popen") as spawn, \
             mock.patch.object(startup.webbrowser, "open_new_tab") as system:
            spawn.return_value.poll.return_value = None
            result = self.start(prepare_only=False)
            self.assertEqual(result["reason"], "first")
            self.assertEqual(result["launch"], "requested")
            picker.assert_called_once_with((self.out/"index.html").resolve(), "")
            self.assertEqual(result["url"],"http://127.0.0.1:8888/abc/")
            self.assertEqual(spawn.call_args.args[0], ["chrome.exe","--new-tab",result["url"]])
            system.assert_not_called()
        self.assertFalse(self.profile.exists())
        self.assertTrue(build.load_playback(self.out/"playback.json")["first_run"])
        self.assertEqual(sorted(x.name for x in self.out.iterdir()), ["index.html", "playback.json"])

    def test_first_use_respects_new_and_known_preferences(self):
        self.write(first_run=True, keyboard=False)
        self.assertEqual(self.start()["reason"],"first")
        self.assertFalse(build.load_playback(self.out/"playback.json")["keyboard"])

    def test_legacy_new_fields_only_and_three_choices(self):
        before = self.write(keyboard=False, icon="pages", progress=False, preview="always")
        notice = self.start()
        self.assertEqual(notice["action"],"ask")
        self.assertEqual(set(notice["added"]), {"themes","layout_default","keep_selection","output_mode"})
        self.assertEqual(set(notice["choices"]), {"open","defaults","later"})
        self.assertFalse(self.out.exists())
        self.assertTrue(self.start(decision="later", revision=notice["revision"])["deferred"])
        self.assertEqual(self.start(),notice)
        self.assertEqual(self.profile.read_bytes(),before)
        opened = self.start(decision="open",revision=notice["revision"])
        self.assertEqual(opened["reason"],"update")
        self.assertEqual(self.profile.read_bytes(),before)
        preset = build.load_playback(self.out/"playback.json")
        self.assertEqual(preset["theme"],"tea")
        self.assertEqual(preset["icon"],"pages")
        self.assertFalse(preset["keyboard"])
        self.assertFalse(preset["progress"])
        self.assertFalse(preset["first_run"])
        self.assertEqual(preset["themes"], list(build.style_config()["themes"]))
        self.assertNotIn("settings_revision",preset)
        self.assertNotIn("preview",preset)
        self.assertEqual(self.start(),notice)
        self.assertEqual(self.start(decision="defaults",revision=notice["revision"])["acknowledged"],3)
        current = preferences.read_json(self.profile)
        self.assertNotIn("preview",current)
        self.assertNotIn("themes",current)
        self.assertEqual(current["settings_revision"],3)
        self.assertEqual(current["output_mode"],"ask")
        self.assertFalse(current["keyboard"])
        self.assertEqual(self.start()["action"],"continue")

    def test_future_new_option_after_ack_and_bugfix_without_options(self):
        self.write(version=4,plugin_version="0.4.1-rc.1",settings_revision=3,first_run=False,
                   output_mode="ask", output_dir="")
        self.assertEqual(self.start()["action"],"continue")
        with mock.patch.object(versions,"WRITER","0.4.1"):
            self.assertEqual(self.start()["action"],"continue")
        with mock.patch.object(versions,"SETTINGS",4), \
             mock.patch.dict(startup.ADDITIONS,{4:{"new_option":"新選項"}}):
            notice = self.start()
            self.assertEqual(notice["added"],{"new_option":"新選項"})
            self.assertEqual(notice["revision"],4)
            self.start(decision="defaults",revision=4)
            self.assertEqual(self.start()["action"],"continue")

    def test_complete_legacy_profiles_prompt_for_output_only(self):
        for old in (dict(version=2, plugin_version="0.4.0-rc.5"),
                    dict(version=3, plugin_version="0.4.0", settings_revision=2),
                    dict(themes=["tea","folio"], icon="none", layout_default="auto",
                         keyboard=False, progress=False, keep_selection=False)):
            with self.subTest(profile=old):
                original = self.write(first_run=False, **old)
                notice = self.start()
                self.assertEqual(notice["action"],"ask")
                self.assertEqual(set(notice["added"]), {"output_mode"})
                self.assertIn("輸出資料夾", notice["question"])
                self.assertEqual(self.start(decision="later", revision=3)["output"]["mode"], "ask")
                self.assertEqual(self.start(),notice)
                self.assertEqual(original, self.profile.read_bytes())
                self.assertFalse(self.out.exists())
                self.start(decision="defaults", revision=3)
                result = self.start()
                self.assertEqual(result["action"],"continue")
                self.assertIn("資料夾", result["output"]["question"])
                self.assertEqual(preferences.resolve(self.profile)["size"], 150)
                self.assertEqual(startup.plan(preferences.resolve(self.profile),True)["reason"],"edit")

    def test_marketplace_command_reopens_with_switches_and_no_private_metadata(self):
        before = self.write(first_run=False, themes=["tea","folio"], icon="spark", keyboard=False,
                            progress=False, layout_default="standard", keep_selection=False)
        prompt = "$slides-generate 我要調整設定"
        manifest = ROOT.parent.parent / ".codex-plugin/plugin.json"
        if manifest.is_file():
            metadata = preferences.read_json(manifest)
            prompts = metadata["interface"]["defaultPrompt"]
            self.assertEqual(len(prompts),3)
            self.assertEqual(prompts[1],prompt)
            onboarding = metadata["extensions"]["com.openai"]["onboardingSkill"]
            self.assertEqual((ROOT.parent.parent / onboarding).resolve(),ROOT/"SKILL.md")
        result = self.start(prompt=prompt)
        self.assertEqual(result["reason"],"edit")
        self.assertNotIn("settings_revision",build.load_playback(self.out/"playback.json"))
        page = (self.out/"index.html").read_text("utf8")
        self.assertIn("const openSettings=true",page)
        self.assertIn("我要調整設定",page)
        self.assertNotIn(self.folder.name,page)
        self.assertEqual(self.profile.read_bytes(),before)
        self.assertEqual(build.load_playback(self.out/"playback.json")["themes"],["tea","folio"])

    def test_prompt_aliases_and_reject_unrelated_task(self):
        for text in ("我要調整設定", "@互動簡報與講稿 我要調整設定。",
                     "$slides-generate:slides-generate 我要調整設定",
                     "[@互動簡報與講稿](plugin://slides-generate@codex-skills) 我要調整設定"):
            self.assertTrue(startup.is_edit_request(text))
        with self.assertRaises(ValueError):
            self.start(prompt="幫我製作互動簡報和逐頁講稿")
        self.assertFalse(self.out.exists())

    def test_no_confirmation_without_pending_and_matching_revision(self):
        with self.assertRaises(ValueError):
            self.start(decision="defaults",revision=2)
        self.assertFalse(self.profile.exists())
        before = self.write()
        for revision in (None,1,2,4):
            with self.assertRaises(ValueError):
                self.start(decision="defaults",revision=revision)
        self.assertEqual(before,self.profile.read_bytes())
        state=preferences.resolve(self.profile)
        changed=self.write(mode="projection")
        with self.assertRaises(ValueError):
            preferences.acknowledge(self.profile,state)
        self.assertEqual(changed,self.profile.read_bytes())

    def test_invalid_preference_keeps_original_and_no_output(self):
        for revision in (0,3,True,"2",None):
            before=self.write(version=3,plugin_version="0.4.0",settings_revision=revision)
            with self.assertRaises(ValueError):
                self.start(edit=True)
            self.assertEqual(self.profile.read_bytes(),before)
            self.assertFalse(self.out.exists())

    def test_picker_start_failure_opens_static_editor(self):
        with mock.patch.object(startup,"chrome_path",return_value=Path("chrome.exe")), \
             mock.patch.object(startup.folder_picker, "start", side_effect=OSError()), \
             mock.patch.object(startup,"launch",return_value=True) as launch:
            result=self.start(prepare_only=False)
        launch.assert_called_once_with((self.out/"index.html").resolve().as_uri(),"chrome")
        self.assertNotIn("url",result)
        self.assertIn("完整路徑",result["message"])
        self.assertFalse(self.profile.exists())

    def test_missing_chrome_does_not_fall_back_to_other_browser(self):
        with mock.patch.object(startup,"chrome_path",return_value=None), \
             mock.patch.object(startup.webbrowser,"open_new_tab") as default:
            result=self.start(prepare_only=False)
            default.assert_not_called()
        self.assertEqual(result["launch"],"manual")
        self.assertTrue(Path(result["page"]).is_file())

    def test_external_theme_requires_matching_palette_without_reset(self):
        initial=self.write(theme="office",themes=["office","tea"], first_run=False)
        with self.assertRaisesRegex(ValueError,"配色檔"):
            self.start(edit=True)
        self.assertFalse(self.out.exists())
        palette=self.folder/"公司 配色.json"
        palette.write_text(json.dumps({"themes":{"office":build.style_config()["themes"]["folio"]}}))
        self.assertEqual(self.start(edit=True,config=palette)["reason"],"edit")
        self.assertEqual(build.load_playback(self.out/"playback.json")["themes"],["office","tea"])
        self.assertEqual(initial,self.profile.read_bytes())

    def test_cli_isolated_no_env_palette_no_override(self):
        env=dict(os.environ, CODEX_HOME=str(self.folder/"環境"),PATH="",
                 SLIDES_GENERATE_CONFIG=str(self.folder/"missing.json"))
        cmd=[sys.executable,"-B","-I","-S","-X","utf8",str(ROOT/"scripts/startup.py"),"--edit",
             "--out",str(self.out),"--prepare-only","--browser","chrome"]
        def invoke():
            return subprocess.run(cmd,env=env,cwd=self.folder,capture_output=True,text=True,encoding="utf8")
        first=invoke()
        self.assertEqual(first.returncode,0,first.stderr)
        self.assertEqual(json.loads(first.stdout)["reason"],"first")
        old=(self.out/"index.html").read_bytes()
        self.assertNotEqual(invoke().returncode,0)
        self.assertEqual(old,(self.out/"index.html").read_bytes())
        self.assertFalse((self.folder/"環境").exists())

    def test_saving_export_completes_setup_and_suppresses_notice(self):
        self.write()
        self.start(edit=True)
        preferences.save(self.out/"playback.json",self.profile,replace=True,playback=True)
        self.assertEqual(self.start()["action"],"continue")
        self.assertEqual(preferences.resolve(self.profile)["settings_revision"],versions.SETTINGS)
        self.assertEqual(versions.SETTINGS,max(startup.ADDITIONS))
        self.assertEqual(set(startup.ADDITIONS[2]), set(preferences.SETUP_FIELDS)-{"first_run"})
