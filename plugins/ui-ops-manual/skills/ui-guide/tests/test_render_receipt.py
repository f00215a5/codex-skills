"""Negative controls for the official page gate, without starting Word."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import audit_delivery
import render_receipt as receipts
import review_checklist


class PageGateTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.doc = self.root / "文件.docx"
        self.doc.write_bytes(b"fixture")
        self.settings = self.root / "settings.json"
        self.settings.write_text(json.dumps(dict(fonts="font v1", layout="Letter", rendererVersion="Word 16")))
        self.pages = [self.root / f"page-{i}.png" for i in (1, 2)]
        for i, path in enumerate(self.pages):
            Image.new("RGB", (8, 8), ("red", "blue")[i]).save(path)
        self.manifest = self.root / "render-evidence.json"
        self.meta = dict(SourceSha256=receipts.sha(self.doc), Renderer="word", WordVersion="16",
                         Pages=list(map(str, self.pages)), PageCount=2)
        self.manifest.write_text(json.dumps(self.meta))
        receipts.freeze(self.doc, self.root, self.settings, "manual", 180)
        self.receipt = self.root / "render-receipt.json"
        files = [{"kind": "page" if p in self.pages else "support", "path": p.name}
                 for p in self.pages + [self.settings, self.receipt]]
        inv = dict(builder={"id": "fixture"}, render_receipt=self.receipt.name,
                   render_settings=self.settings.name, reviewed_files=files)
        inventory = self.root / "inventory.json"
        inventory.write_text(json.dumps(inv))
        catalog = review_checklist.read(review_checklist.CATALOG)
        pending = review_checklist.prepare(self.doc, inventory, self.root, catalog)
        self.assertEqual(pending["overall"], "blocked")
        self.assertTrue(all(r["status"] == "pending" for r in pending["acceptance"]["items"]))
        pending.update(reviewer={"id": "test-only"}, overall="pass")
        for row in pending["acceptance"]["items"]:
            row.update(reason="Synthetic coverage fixture", applicable=True, status="pass",
                       evidence=[v["path"] for v in files])
        self.record = review_checklist.summarize(pending, self.doc, self.root, catalog)

    def review(self, record):
        result, _ = audit_delivery._independent_review(
            record, self.root / "review.json", self.doc, receipts.sha(self.doc), set(),
            require_acceptance=True, acceptance_catalog_path=review_checklist.CATALOG)
        return result

    def test_padded_export_keeps_its_original_names_and_order(self):
        for n, p in enumerate(self.pages, 1):
            self.pages[n-1] = p.rename(p.with_name(f"page-{n:02}.png"))
        self.meta["Pages"] = list(map(str, self.pages))
        self.manifest.write_text(json.dumps(self.meta))
        info = receipts.inspect_export(self.doc, self.manifest)
        self.assertEqual([v["path"] for v in info["pages"]], ["page-01.png", "page-02.png"])
        self.meta["Pages"].reverse()
        self.manifest.write_text(json.dumps(self.meta))
        with self.assertRaisesRegex(ValueError, "sequence"):
            receipts.inspect_export(self.doc, self.manifest)

    def test_padded_duplicate_alias_rejected(self):
        (self.root / "page-01.png").write_bytes(self.pages[0].read_bytes())
        with self.assertRaisesRegex(ValueError, "set_invalid"):
            receipts.inspect_export(self.doc, self.manifest)

    def test_full_coverage(self):
        result = self.review(self.record)
        self.assertEqual(result["status"], "pass", result.get("reason_codes"))

    def test_omitted_page_even_when_remaining_records_are_consistent(self):
        rec = copy.deepcopy(self.record)
        rec["reviewed_files"].pop(1)
        for check in rec["checks"].values():
            check["evidence"].remove("page-2.png")
        for row in rec["acceptance"]["items"]:
            row["evidence"].remove("page-2.png")
            row["actual_artifacts"] = [a for a in row["actual_artifacts"] if a["path"] != "page-2.png"]
        result = self.review(rec)
        self.assertEqual(result["status"], "blocked")
        self.assertIn("render_page_coverage_mismatch", result["reason_codes"])

    def test_repeated_page_and_incomplete_visual_review(self):
        rec = copy.deepcopy(self.record)
        rec["reviewed_files"].append(rec["reviewed_files"][0])
        self.assertIn("render_page_coverage_mismatch", self.review(rec)["reason_codes"])
        self.record["checks"]["visual"]["evidence"] = ["page-1.png"]
        self.assertIn("render_visual_coverage_mismatch", self.review(self.record)["reason_codes"])

    def test_rejects_stale_source_engine_settings_and_pages(self):
        for path, content in [(self.doc, b"revision"), (self.settings, self.settings.read_bytes() + b" "),
                              (self.manifest, json.dumps(dict(self.meta, WordVersion="17")).encode()),
                              (self.pages[0], self.pages[1].read_bytes())]:
            with self.subTest(path=path):
                before = path.read_bytes()
                path.write_bytes(content)
                with self.assertRaises(ValueError):
                    receipts.verify(self.doc, self.receipt, self.settings)
                path.write_bytes(before)
        self.pages[1].unlink()
        self.assertEqual(self.review(self.record)["status"], "blocked")

    def test_bad_sequence_or_missing_receipt(self):
        for names in [[str(self.pages[0])] * 2, list(map(str, self.pages[::-1])), []]:
            self.manifest.write_text(json.dumps(dict(self.meta, Pages=names)))
            with self.assertRaises(ValueError):
                receipts.inspect_export(self.doc, self.manifest)
        del self.record["render_receipt"]
        self.assertEqual(self.review(self.record)["status"], "blocked")


if __name__ == "__main__":
    unittest.main()
