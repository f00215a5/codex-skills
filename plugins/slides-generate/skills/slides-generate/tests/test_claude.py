"""Check that Claude and Codex can share code without sharing user state."""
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
import config_versions
import preferences


class ClaudeSlidesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="簡報 測試 ")
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.data = self.work / "plugin data"
        self.codex = self.work / "codex"
        self.env = dict(os.environ, CODEX_HOME=str(self.codex), CLAUDE_PLUGIN_DATA=str(self.data))

    def cli(self, script, *args):
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", ROOT / "scripts" / script, *args],
                                cwd=self.work, env=self.env, capture_output=True, encoding="utf8")
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_claude_edit_export_save_resume(self):
        page = self.work / "設定"
        result = json.loads(self.cli("startup.py", "--prompt", "/slides-generate:slides-generate 我要調整設定",
                                     "--prepare-only", "--out", page))
        self.assertEqual(result["launch"], "prepared")
        self.assertNotIn("url", result)
        self.assertFalse(self.data.exists())
        self.assertNotIn("Codex", (page / "index.html").read_text(encoding="utf8"))
        playback = page / "playback.json"
        settings = json.loads(playback.read_bytes())
        settings["first_run"] = False
        playback.write_text(json.dumps(settings), encoding="utf8")
        self.cli("preferences.py", "save", "--from", playback, "--playback")
        self.assertTrue((self.data / "preferences.json").is_file())
        again = self.work / "回訪"
        self.assertEqual(json.loads(self.cli("startup.py", "--prepare-only", "--out", again))["action"],
                         "continue")
        self.assertFalse(again.exists())
        self.assertFalse(self.codex.exists())

    def test_claude_config_fallback_and_explicit_profile(self):
        with patch.dict(os.environ, {"CLAUDECODE": "1", "CLAUDE_CONFIG_DIR": str(self.work)}, clear=True):
            self.assertEqual(preferences.default_profile(), self.work / "slides-generate/preferences.json")
            self.assertEqual(preferences._profile_path(self.work / "manual.json"), self.work / "manual.json")
        with patch.dict(os.environ, {"CODEX_HOME": str(self.codex), "CLAUDE_CONFIG_DIR": str(self.work)}, clear=True):
            self.assertEqual(preferences.default_profile(), self.codex / "slides-generate/preferences.json")

    def test_claude_only_manifest(self):
        skill = self.work / "skills/slides-generate"
        manifest = self.work / ".claude-plugin/plugin.json"
        manifest.parent.mkdir()
        manifest.write_text('{"name":"slides-generate","version":"1.2.3"}', encoding="utf8")
        with patch.object(config_versions, "__file__", str(skill / "scripts/config_versions.py")):
            self.assertEqual(config_versions.writer_version(), "1.2.3")


if __name__ == "__main__":
    unittest.main()
