"""偏好設定模組的流程測試；僅使用暫存目錄，不碰真實偏好。"""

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
import preferences


class PreferencesTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        self.profile = self.home / "設定" / "preferences.json"
        self.source = self.home / "來源.json"

    @staticmethod
    def settings(**changes):
        value = dict(preferences.DEFAULT_PREFERENCES)
        value.update(changes)
        return value

    def write_source(self, **changes):
        value = self.settings(**changes)
        self.source.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        return value

    def run_cli(self, *arguments, env=None):
        return subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                str(ROOT / "scripts" / "preferences.py"),
                *map(str, arguments),
            ],
            cwd=str(ROOT),
            text=True,
            encoding="utf-8",
            capture_output=True,
            env=env,
        )

    def test_first_use_returns_defaults_without_writing(self):
        self.assertEqual(preferences.resolve(self.profile), preferences.DEFAULT_PREFERENCES)
        self.assertFalse(self.profile.exists())
        result = self.run_cli("--profile", self.profile, "show")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            json.loads(result.stdout),
            {"recorded": False, "settings": preferences.DEFAULT_PREFERENCES},
        )
        self.assertFalse(self.profile.exists())

    def test_explicit_save_is_reused_on_a_later_run(self):
        expected = self.write_source(first_run=False, theme="night", mode="reading", size=150)
        saved = self.run_cli("--profile", self.profile, "save", "--from", self.source)
        self.assertEqual(saved.returncode, 0, saved.stderr)
        self.assertEqual(preferences.resolve(self.profile), expected)

        later = self.run_cli("--profile", self.profile, "show")
        self.assertEqual(later.returncode, 0, later.stderr)
        self.assertEqual(json.loads(later.stdout), {"recorded": True, "settings": expected})

    def test_single_run_override_does_not_write_or_change_saved_choice(self):
        expected = self.write_source(keyboard=False, theme="night")
        self.assertEqual(preferences.save(self.source, self.profile), expected)
        before = self.profile.read_bytes()

        # A caller can apply a one-run choice to a copy. The preferences module
        # does not persist it unless save() is explicitly requested.
        effective = preferences.resolve(self.profile)
        effective["keyboard"] = True
        self.assertTrue(effective["keyboard"])
        self.assertEqual(preferences.resolve(self.profile), expected)
        self.assertEqual(self.profile.read_bytes(), before)

    def test_replace_requires_explicit_flag_and_changes_only_after_it(self):
        initial = self.write_source(first_run=False, size=100)
        self.assertEqual(preferences.save(self.source, self.profile), initial)
        changed = self.write_source(first_run=False, mode="reading", size=200)

        blocked = self.run_cli("--profile", self.profile, "save", "--from", self.source)
        self.assertEqual(blocked.returncode, 1)
        self.assertIn("覆寫", blocked.stderr)
        self.assertEqual(preferences.resolve(self.profile), initial)

        replaced = self.run_cli(
            "--profile", self.profile, "save", "--from", self.source, "--replace"
        )
        self.assertEqual(replaced.returncode, 0, replaced.stderr)
        self.assertEqual(preferences.resolve(self.profile), changed)

    def test_corrupt_profile_is_not_overwritten_and_reset_requires_confirmation(self):
        self.profile.parent.mkdir(parents=True)
        corrupt = b'{"version": 1, "preview": "always",'
        self.profile.write_bytes(corrupt)
        self.write_source(first_run=False)

        with self.assertRaises(ValueError):
            preferences.resolve(self.profile)
        blocked = self.run_cli(
            "--profile", self.profile, "save", "--from", self.source, "--replace"
        )
        self.assertEqual(blocked.returncode, 1)
        self.assertIn("原設定檔無效", blocked.stderr)
        self.assertEqual(self.profile.read_bytes(), corrupt)

        not_confirmed = self.run_cli("--profile", self.profile, "reset")
        self.assertEqual(not_confirmed.returncode, 1)
        self.assertTrue(self.profile.exists())

        reset = self.run_cli("--profile", self.profile, "reset", "--confirm")
        self.assertEqual(reset.returncode, 0, reset.stderr)
        self.assertFalse(self.profile.exists())
        self.assertEqual(preferences.resolve(self.profile), preferences.DEFAULT_PREFERENCES)

    def test_unknown_lowercase_theme_is_preserved_for_external_validation(self):
        expected = self.write_source(theme="customer-2026")
        self.assertEqual(preferences.save(self.source, self.profile), expected)
        self.assertEqual(preferences.resolve(self.profile)["theme"], "customer-2026")

    def test_preference_cli_does_not_need_another_tool_on_path(self):
        expected = self.write_source(first_run=False, mode="reading", size=175)
        environment = dict(os.environ)
        environment["PATH"] = ""
        result = self.run_cli(
            "--profile", self.profile, "save", "--from", self.source, env=environment
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(preferences.resolve(self.profile), expected)

    def test_invalid_strict_json_does_not_create_profile(self):
        self.source.write_text(
            '{"version": 1, "preview": "ask", "theme": "folio", '
            '"mode": "projection", "size": 125, "extra": true}',
            encoding="utf-8",
        )
        result = self.run_cli("--profile", self.profile, "save", "--from", self.source)
        self.assertEqual(result.returncode, 1)
        self.assertIn("不支援 extra", result.stderr)
        self.assertFalse(self.profile.exists())

    def test_missing_source_is_reported_without_creating_profile(self):
        missing = self.home / "不存在.json"
        result = self.run_cli("--profile", self.profile, "save", "--from", missing)
        self.assertEqual(result.returncode, 1)
        self.assertIn("無法讀取設定檔", result.stderr)
        self.assertFalse(self.profile.exists())

    def test_default_profile_uses_codex_home_without_touching_real_home(self):
        with patch.dict(os.environ, {"CODEX_HOME": str(self.home)}, clear=False):
            expected = self.home / "slides-generate" / "preferences.json"
            self.assertEqual(preferences.default_profile(), expected)
            self.assertEqual(preferences.resolve(), preferences.DEFAULT_PREFERENCES)
            self.assertFalse(expected.exists())

    def test_full_default_alongside_legacy(self):
        with patch.dict(os.environ, {"CODEX_HOME": str(self.home)}, clear=False):
            old = preferences.default_profile()
            old.parent.mkdir()
            old.write_text('{"version":1,"theme":"folio","mode":"projection","size":125}', encoding="utf8")
            old_bytes = old.read_bytes()
            full = old.with_name("preferences-v2.json")
            settings = self.settings(first_run=False, theme="pulse", themes=["folio","pulse"], icon="screen")
            full.write_text(json.dumps(settings),encoding="utf8")
            self.assertEqual(preferences.show()["settings"], settings)
            self.assertEqual(preferences.resolve(old)["theme"], "folio")
            self.assertFalse(preferences.resolve()["first_run"])
            self.assertEqual(old.read_bytes(), old_bytes)
            full.write_text("invalid", encoding="utf8")
            with self.assertRaises(ValueError):
                preferences.resolve()

    def test_concurrent_creation_and_read_only_destination(self):
        self.write_source(first_run=False)
        operation = "rename" if os.name == "nt" else "link"
        original = getattr(os, operation)

        def create_before_publish(src, dst):
            Path(dst).write_text(json.dumps(self.settings(theme="pulse")),encoding="utf8")
            return original(src,dst)

        with patch.object(os, operation, side_effect=create_before_publish):
            with self.assertRaises(FileExistsError):
                preferences.save(self.source, self.profile)
        self.assertEqual(preferences.resolve(self.profile)["theme"], "pulse")
        with patch.object(os, "replace", side_effect=PermissionError("read-only")):
            with self.assertRaises(PermissionError):
                preferences.save(self.source, self.profile, replace=True)
        self.assertEqual(preferences.resolve(self.profile)["theme"], "pulse")
        self.assertEqual(list(self.profile.parent.iterdir()), [self.profile])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
