"""Round-trip supported settings without keeping retired options or rewriting inputs."""
from argparse import Namespace
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build
import config_versions as versions
import design
import preferences


class SettingsVersions(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.input = self.folder / "input.json"
        self.profile = self.folder / "profile.json"
        self.play = preferences.read_json(ROOT / "assets/playback.json")
        self.pref = preferences.read_json(ROOT / "assets/preferences.example.json")

    def write(self, value):
        self.input.write_text(json.dumps(value), encoding="utf8")
        return self.input

    def test_shipped_files_match_writer(self):
        for item, version in ((self.play, 4), (self.pref, 4),
                              (preferences.read_json(ROOT / "assets/themes.json"), 1)):
            self.assertEqual(item["version"], version)
            self.assertEqual(item["plugin_version"], versions.WRITER)
            versions.check_release(item["plugin_version"])

    def test_version_one_playback_uses_available_palette(self):
        profile = {k: v for k, v in self.play.items()
                   if k not in ("plugin_version", "first_run", "icon", "themes", "output_dir", "output_mode")}
        profile.update(version=1, theme="custom", keep_selection=False)
        palette = self.folder / "style.json"
        palette.write_text(json.dumps({"themes": {"custom": build.style_config()["themes"]["tea"]}}))
        path = self.write(profile)
        upgraded = build.load_playback(path, config=palette)
        self.assertFalse(upgraded["first_run"])
        self.assertFalse(upgraded["keep_selection"])
        self.assertEqual(upgraded["icon"], "arrow")
        self.assertEqual(upgraded["themes"], list(build.style_config(palette)["themes"]))
        self.assertEqual(upgraded["version"], 4)
        self.assertEqual(upgraded["output_mode"], "ask")
        self.assertEqual(preferences.read_json(path), profile)

    def test_playback_to_profile_preserves_switches_and_uses_new_format(self):
        source = dict(self.play, version=2, themes=["pulse","tea"], theme="tea", icon="none",
                      first_run=False, progress=False, keyboard=False, size=175, layout_default="standard")
        for key in ("plugin_version", "output_dir", "output_mode"):
            del source[key]
        output = preferences.save(self.write(source), self.profile, playback=True)
        self.assertEqual(output, dict(source, version=4, settings_revision=2, plugin_version=versions.WRITER))
        self.assertEqual(output, preferences.resolve(self.profile))
        self.assertEqual(preferences.read_json(self.input), source)
        self.assertEqual(build.load_playback(self.input), dict(source, version=4, output_mode="ask",
                                                              output_dir="", plugin_version=versions.WRITER))

    def test_retired_preview_does_not_override_first_run(self):
        older = dict(version=1, theme="folio", mode="reading", size=125, preview="always")
        self.assertFalse(preferences.resolve(self.write(older))["first_run"])
        self.assertEqual(preferences.read_json(self.input), older)
        self.profile.write_text(json.dumps(dict(self.pref, first_run=True, keyboard=False)))
        saved = preferences.save(self.input, self.profile, replace=True)
        self.assertTrue(saved["first_run"])
        self.assertFalse(saved["keyboard"])
        self.assertNotIn("preview", saved)
        self.assertEqual(saved, preferences.resolve(self.profile))

    def test_palette_retains_typography_and_omits_scale(self):
        old = {"themes": {"folio": {"scale": 1.2, "accent": "#002244"}}, "typography": {"body": 3.7}}
        with contextlib.redirect_stderr(io.StringIO()):
            files = design.render(Namespace(config=self.write(old), theme="folio"))
        style = json.loads(files["styles/folio/style.json"])
        self.assertEqual(style["themes"]["folio"]["accent"], "#002244")
        self.assertNotIn("scale", style["themes"]["folio"])
        self.assertEqual(style["typography"]["body"], 3.7)
        self.assertEqual(preferences.read_json(self.input), old)
        self.assertEqual(style, versions.stamp(style, 1))
        build.style_options(self.write(style), "folio")

    def test_current_formats_reject_retired_fields(self):
        with self.assertRaises(ValueError):
            preferences.resolve(self.write(dict(self.pref, preview="skip")))
        with self.assertRaises(ValueError):
            build.style_options(self.write(versions.stamp({"themes":{"folio":{"scale":1}}},1)), "folio")

    def test_newer_writer_with_supported_format_and_unsupported_format(self):
        valid = dict(self.pref, plugin_version="1.2.3-rc.1+test")
        self.assertEqual(preferences.resolve(self.write(valid)), valid)
        saved = preferences.save(self.input, self.profile)
        self.assertEqual(saved["plugin_version"], versions.WRITER)
        future = dict(valid, version=versions.PROFILE + 1)
        self.profile.write_text(json.dumps(future))
        with self.assertRaises(ValueError):
            preferences.save(self.input, self.profile, replace=True)
        self.assertEqual(preferences.read_json(self.profile), future)

    def test_invalid_or_future_metadata_never_changes_input(self):
        for loader, source in ((build.load_playback, self.play), (preferences.resolve, self.pref),
                               (build.style_config, versions.stamp({"default": "tea"}, 1))):
            for invalid in ({"version": source["version"]+1}, {"version": True}, {"version":"1"},
                            {"plugin_version":False}, {"plugin_version":"0.4"}, {"plugin_version":".."},
                            {"plugin_version":"1.0.0\n"}):
                with self.subTest(loader=loader.__name__, value=invalid):
                    data = dict(source, **invalid)
                    with self.assertRaises(ValueError):
                        loader(self.write(data))
                    self.assertEqual(preferences.read_json(self.input), data)
            for key in ("plugin_version", "version"):
                with self.assertRaises(ValueError):
                    loader(self.write({k:v for k,v in source.items() if k != key}))


if __name__ == "__main__":
    unittest.main()
