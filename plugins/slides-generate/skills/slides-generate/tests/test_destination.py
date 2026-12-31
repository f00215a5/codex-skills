"""Check delivery and upgrades in isolated folders, including actual HTML and Markdown."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build
import destination
import preferences
import startup


class OutputFolders(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="slides test ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / "固定 交付 PRIVATE-PATH"
        self.profile = self.root / "slides-generate" / "preferences-v2.json"
        self.profile.parent.mkdir()
        self.play = self.root / "trial.json"
        self.sample = ROOT / "assets/example.json"
        self.preset = dict(build.load_playback(ROOT / "assets/playback.json"), first_run=False)

    def configure(self, mode, directory=None):
        value = dict(self.preset, output_mode=mode,
                     output_dir="" if mode == "ask" else str(directory or self.folder))
        self.play.write_text(json.dumps(value), encoding="utf8")
        return preferences.save(self.play, self.profile, playback=True, replace=True)

    def run_build(self, *options, ok=True, source=None):
        env = dict(os.environ, CODEX_HOME=str(self.root))
        env.pop("SLIDES_GENERATE_CONFIG", None)
        cmd = [sys.executable, "-B", "-I", "-S", "-X", "utf8", str(ROOT / "scripts/build.py"),
               str(source or self.sample), *map(str, options)]
        proc = subprocess.run(cmd, cwd=self.root, env=env, text=True, encoding="utf8", capture_output=True)
        self.assertEqual(proc.returncode == 0, ok, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        return proc.stdout if ok else proc.stderr

    def test_ask_once_per_deck_and_override_without_rewriting(self):
        self.configure("ask")
        original = self.profile.read_bytes()
        for _ in range(2):
            self.assertIn(destination.QUESTION, self.run_build(ok=False))
            self.assertFalse(self.folder.exists())
        self.run_build("--into", self.folder)
        self.assertTrue((self.folder / "index.html").is_file())
        self.assertIn(destination.QUESTION, self.run_build(ok=False))
        self.assertEqual(original, self.profile.read_bytes())

    def test_fixed_directory_keeps_files_and_numbers_each_set(self):
        self.configure("fixed")
        self.folder.mkdir()
        (self.folder / "speaker.md").write_bytes(b"original")
        (self.folder / "other.txt").write_bytes(b"keep")
        for i in (2, 3):
            result = self.run_build()
            for name in (f"index-{i}.html", f"speaker-{i}.md"):
                self.assertIn(name, result)
                self.assertNotIn("PRIVATE-PATH", (self.folder/name).read_text(encoding="utf8"))
        self.assertEqual((self.folder / "speaker.md").read_bytes(), b"original")
        self.assertEqual((self.folder / "other.txt").read_bytes(), b"keep")
        self.assertFalse((self.folder / "index.html").exists())

    def test_new_folder_once_for_each_build_including_same_second(self):
        self.configure("new_folder")
        self.run_build()
        self.run_build("--playback", self.play)
        children = list(self.folder.iterdir())
        self.assertEqual(len(children), 2)
        for child in children:
            self.assertEqual({f.name for f in child.iterdir()}, {"index.html", "speaker.md"})
        with mock.patch.object(destination, "datetime") as clock:
            clock.now.return_value.strftime.return_value = "sample"
            self.assertEqual(destination.prepare(self.folder, "new_folder").name, "sample")
            self.assertEqual(destination.prepare(self.folder, "new_folder").name, "sample-2")

    def test_temporary_outputs_overrides_and_foreign_path(self):
        self.configure("new_folder")
        self.run_build("--preview", 1, ok=False)
        self.run_build("--preview", 1, "--out", self.root / "preview")
        self.run_build("--out", self.root/"manual")
        self.run_build("--into", self.root/"manual")
        self.assertTrue((self.root/"manual/index-2.html").is_file())
        self.assertFalse(self.folder.exists())
        foreign = "/Users/me/Slides" if os.name == "nt" else r"D:\Slides"
        self.configure("fixed", foreign)
        self.assertIn("不支援", self.run_build(ok=False))
        self.run_build("--out", self.root/"override")
        self.assertFalse(self.folder.exists())

    def test_invalid_paths_do_not_replace_a_good_profile(self):
        self.configure("fixed")
        before = self.profile.read_bytes()
        for mode, path in (("fixed",""), ("fixed","a/b"), ("new_folder","/a/../b"),
                           ("fixed",r"D:\bad*"), ("ask","/old"), ("other",""),
                           ("fixed",False), ("new_folder","/a\nb")):
            with self.subTest(mode=mode, path=path), self.assertRaises(ValueError):
                self.play.write_text(json.dumps(dict(self.preset,output_mode=mode,output_dir=path)))
                preferences.save(self.play, self.profile, playback=True, replace=True)
        self.assertEqual(before, self.profile.read_bytes())

    def test_old_playback_does_not_acknowledge_or_erase_a_destination(self):
        old = dict(self.preset, version=3, plugin_version="0.4.0", keyboard=False)
        for field in destination.FIELDS:
            del old[field]
        old_file = self.root / "old.json"
        old_file.write_text(json.dumps(old))
        pending = preferences.save(old_file, self.profile, playback=True)
        self.assertEqual(startup.plan(pending)["action"], "ask")
        self.configure("fixed")
        current = preferences.save(old_file, self.profile, playback=True, replace=True)
        self.assertFalse(current["keyboard"])
        self.assertEqual(startup.plan(current)["output"], {"mode":"fixed","directory":str(self.folder)})
        editor = self.root / "editor"
        startup.write_editor(editor, current)
        playback = build.load_playback(editor / "playback.json")
        self.assertEqual(playback["output_dir"], str(self.folder))
        self.assertFalse(self.folder.exists())

    def test_markdown_numbering_keeps_image_references(self):
        self.configure("fixed")
        page = build.load(self.sample)["slides"][0]
        del page["choices"]
        page.update(image="picture.svg", image_role="illustration", alt="圖示", reviewed=True)
        (self.root/"picture.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 200"><circle cx="90" cy="90" r="40"/></svg>')
        source = self.root / "slides.json"
        data = dict(build.load(self.sample), slides=[page], required_flows=[])
        source.write_text(json.dumps(data), encoding="utf8")
        self.run_build("--format","md",source=source)
        self.run_build("--format","md",source=source)
        self.assertIn("(page-01-2.svg)", (self.folder/"slides-2.md").read_text(encoding="utf8"))
        self.assertTrue((self.folder/"page-01-2.svg").exists())
