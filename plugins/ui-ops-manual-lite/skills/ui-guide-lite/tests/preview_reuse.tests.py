"""Content reuse must preserve every caption, source binding and crop."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.shared import Inches
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import preview_docx as preview


class ReuseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        src = self.root / "圖片.png"
        im = Image.new("RGB", (100, 30), "white")
        im.paste("blue", (0, 0, 50, 30))
        im.save(src)
        self.doc = Document()
        self.path = self.root / "manual.docx"
        for i in range(2):
            self.doc.add_picture(str(src), width=Inches(2))
            self.doc.add_paragraph(f"Caption {i}")
        self.doc.save(self.path)
        self.first = preview.build_preview(self.path, self.root / "first", 96)
        self.before = self.root / "first/preview.json"
        self.before.write_text(json.dumps(self.first))

    def again(self, dpi=96):
        self.doc.save(self.path)
        return preview.build_preview(self.path, self.root / "again", dpi, self.before)

    def test_duplicate_occurrences_keep_captions(self):
        self.assertEqual((self.first["scaled_count"], self.first["reused_count"]), (1, 1))
        self.doc.paragraphs[1].text = "Revised"
        second = self.again()
        self.assertEqual(second["scaled_count"], 0)
        self.assertEqual([v["caption"] for v in second["blocks"] if "images" in v], ["Revised", "Caption 1"])
        self.assertEqual(second["render_visual"]["status"], "not_performed")

    def test_different_crop(self):
        rect = OxmlElement("a:srcRect")
        rect.set("l", "50000")
        self.doc.element.xpath("//pic:blipFill")[0].insert(1, rect)
        data = self.again()
        self.assertEqual(data["scaled_count"], 1)
        self.assertNotEqual(data["images"][0]["preview_sha256"], data["images"][1]["preview_sha256"])

    def test_different_dpi_and_size(self):
        self.doc.inline_shapes[0].width = Inches(3)
        self.assertEqual(self.again(120)["scaled_count"], 2)

    def test_stale_png_is_regenerated(self):
        (self.before.parent / self.first["images"][0]["path"]).write_bytes(b"corrupt")
        self.assertEqual(self.again()["scaled_count"], 1)

    def test_failed_structure_prevents_preview(self):
        audit = self.root / "audit.json"
        audit.write_text(json.dumps(dict(mechanical_status="failed")))
        out = self.root / "blocked"
        self.assertNotEqual(preview.main(["--docx", str(self.path), "--output-dir", str(out),
                                          "--structure-report", str(audit)]), 0)
        self.assertFalse((out / "images").exists())


if __name__ == "__main__":
    unittest.main()
