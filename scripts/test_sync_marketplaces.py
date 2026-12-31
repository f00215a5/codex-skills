"""Exercise the release tool on a disposable copy of the two opt-in plugins."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from sync_marketplaces import sync


class MarketplaceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="市集 test ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        repo = Path(__file__).resolve().parents[1]
        self.catalog = Path(".agents/plugins/marketplace.json")
        for path in (self.catalog, Path("plugins/slides-generate"), Path("plugins/ui-ops-manual-lite")):
            if (repo / path).is_dir():
                shutil.copytree(repo / path, self.root / path, ignore=shutil.ignore_patterns(
                    "tests", "__pycache__", "venv", ".venv", ".claude-plugin"))
            else:
                (self.root / path).parent.mkdir(parents=True)
                shutil.copyfile(repo / path, self.root / path)
        self.index = self.root / ".claude-plugin/marketplace.json"
        self.slides = self.root / "plugins/slides-generate"
        self.manifest = self.slides / ".claude-plugin/plugin.json"

    def test_exact_scope_no_codex_changes_and_no_write_on_check(self):
        before = (self.root / self.catalog).read_bytes()
        self.assertTrue(sync(self.root, check=True))
        self.assertFalse(self.index.exists())
        sync(self.root)
        data = json.loads(self.index.read_bytes())
        self.assertEqual(data["name"], "derick-skills")
        self.assertEqual([p["source"] for p in data["plugins"]],
                         ["./plugins/slides-generate", "./plugins/ui-ops-manual-lite"])
        self.assertEqual((self.root / self.catalog).read_bytes(), before)
        self.assertEqual(json.loads(self.manifest.read_bytes())["displayName"], "互動簡報與講稿")
        self.assertNotIn("interface", json.loads(self.manifest.read_bytes()))
        self.assertFalse(sync(self.root, check=True))
        self.assertFalse(sync(self.root))

    def test_drift_and_repair(self):
        sync(self.root)
        old = self.manifest.read_bytes()
        path = self.slides / ".codex-plugin/plugin.json"
        data = json.loads(path.read_bytes())
        data.update(version="1.2.3-rc.1", description="新版簡報")
        path.write_text(json.dumps(data), encoding="utf-8")
        self.assertTrue(sync(self.root, check=True))
        self.assertEqual(old, self.manifest.read_bytes())
        sync(self.root)
        self.assertEqual(json.loads(self.manifest.read_bytes())["version"], data["version"])
        self.assertEqual(json.loads(self.index.read_bytes())["plugins"][0]["description"], data["description"])
        self.assertFalse(sync(self.root, check=True))

    def test_invalid_version_does_not_replace_the_previous_catalog(self):
        sync(self.root)
        before = self.manifest.read_bytes()
        path = self.slides / ".codex-plugin/plugin.json"
        data = json.loads(path.read_bytes())
        data["version"] = "not-a-release"
        path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(ValueError):
            sync(self.root)
        self.assertEqual(before, self.manifest.read_bytes())

    def test_reject_invalid_source_and_missing_entry_before_writing(self):
        path = self.root / self.catalog
        saved = path.read_bytes()
        catalog = json.loads(saved)
        plugin = next(p for p in catalog["plugins"] if p["name"] == "slides-generate")
        plugin["source"]["path"] = "../other"
        path.write_text(json.dumps(catalog), encoding="utf-8")
        with self.assertRaises(ValueError):
            sync(self.root)
        path.write_bytes(saved)
        lite = self.root / "plugins/ui-ops-manual-lite/skills/ui-guide-lite"
        (lite / "SKILL.md").rename(lite / "missing.md")
        with self.assertRaises((ValueError, OSError)):
            sync(self.root)
        self.assertFalse(self.index.exists())


if __name__ == "__main__":
    unittest.main()
