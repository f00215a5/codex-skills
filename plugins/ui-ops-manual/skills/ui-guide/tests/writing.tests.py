"""Shared writing behavior, exercised through real OOXML in both profiles."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

from docx import Document
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_docx
import content_candidates


class Writing(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        Image.new("RGB", (240, 120), "white").save(self.root / "annotated.png")
        self.step = dict(action="選擇「收件資料」。", caption="紅框 1 標出「收件資料」。", image="annotated.png")
        self.section = dict(title="查看收件地址", steps=[self.step],
                            preconditions="訂單已出貨。", impact="畫面顯示原來的地址。",
                            failure="按「取消」可關閉視窗。", verification="在「修改紀錄」查看舊地址。")

    def build(self):
        manifest = dict(title="訂單查詢", updateLog=[], chapters=[
            dict(title="已出貨訂單", sections=[self.section])])
        doc = Document()
        build_docx.build(doc, manifest, self.root)
        path = self.root / "draft.docx"
        doc.save(path)
        return [p.text for p in Document(path).paragraphs]

    def test_action_caption_and_results_are_distinct(self):
        paragraphs = self.build()
        for text in [self.step["action"], self.step["caption"], *(
            self.section[key] for key in ("preconditions", "impact", "failure", "verification"))]:
            self.assertEqual(paragraphs.count(text), 1)
        self.assertLess(paragraphs.index(self.step["action"]), paragraphs.index(self.step["caption"]))

    def test_list_repeats_its_single_level_in_the_word_override(self):
        from docx.oxml.ns import qn
        self.section["steps"].append(dict(action="按「取消」。"))
        self.build()
        doc = Document(self.root / "draft.docx")
        root = doc.part.numbering_part.element
        ids = [p._p.xpath("./w:pPr/w:numPr/w:numId/@w:val")[0] for p in doc.paragraphs
               if p.text in (self.step["action"], "按「取消」。")]
        self.assertEqual(len(ids), 2)
        self.assertEqual(ids[0], ids[1])
        num = next(n for n in root.findall(qn("w:num")) if n.get(qn("w:numId")) == ids[0])
        abstract_id = num.find(qn("w:abstractNumId")).get(qn("w:val"))
        abstract = next(a for a in root.findall(qn("w:abstractNum")) if a.get(qn("w:abstractNumId")) == abstract_id)
        self.assertEqual(abstract.find(qn("w:multiLevelType")).get(qn("w:val")), "singleLevel")
        override = num.find(qn("w:lvlOverride"))
        self.assertEqual(override.find(qn("w:startOverride")).get(qn("w:val")), "1")
        expected = [(c.tag, dict(c.attrib)) for c in abstract.find(qn("w:lvl"))]
        self.assertEqual([(c.tag, dict(c.attrib)) for c in override.find(qn("w:lvl"))], expected)

    def test_keep_illustration_caption_and_table_header_with_their_content(self):
        self.section["fields"] = [dict(name="地址", definition="送貨地址")]
        self.build()
        doc = Document(self.root / "draft.docx")
        ps = doc.paragraphs
        i = next(n for n,p in enumerate(ps) if p._p.xpath(".//w:drawing"))
        self.assertEqual(ps[i-1].text, self.step["action"])
        self.assertTrue(ps[i-1].paragraph_format.keep_with_next)
        self.assertTrue(ps[i].paragraph_format.keep_with_next)
        self.assertTrue(ps[i+1].paragraph_format.keep_together)
        for table in doc.tables:
            for cell in table.rows[0].cells:
                self.assertTrue(cell.paragraphs[0].paragraph_format.keep_with_next)

    def test_one_update_table_with_all_versions_and_optional_legacy_metadata(self):
        entries = [dict(version="1.0", date="2025-03-01", changes="新增查詢"),
                   dict(version="1.1", date="2025-03-02", changes="補充收件地址")]
        for legacy in (False, True):
            data = dict(title="訂單查詢", updateLog=entries, chapter=dict(title="訂單明細"))
            if legacy:
                data["revision"] = dict(version="1.1", date="2025-03-02", summary="舊摘要")
            path = self.root / "manual.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            doc = Document()
            build_docx.build(doc, build_docx.load_manifest(path), self.root)
            out = self.root / "versions.docx"
            doc.save(out)
            saved = Document(out)
            self.assertEqual([p.text for p in saved.paragraphs].count("更新紀錄"), 1)
            self.assertNotIn("修訂狀態", [p.text for p in saved.paragraphs])
            self.assertEqual(len(saved.tables), 1)
            self.assertEqual([[c.text for c in r.cells] for r in saved.tables[0].rows],
                             [["版本", "日期", "更新內容"], ["1.0", "2025-03-01", "新增查詢"],
                              ["1.1", "2025-03-02", "補充收件地址"]])

    def test_default_gate_rejects_duplicate_or_legacy_revision_table(self):
        import audit_delivery
        for header in (["版本", "日期", "更新內容"], ["文件版本", "日期", "本次修訂摘要"]):
            d = Document()
            build_docx.setup_styles(d, build_docx.DEFAULT_FONT, build_docx.NAVY)
            build_docx.add_update_log(d, [dict(version="1.0", date="2025-03-01", changes="新增查詢")])
            build_docx.build_tables(d, [["1.0", "2025-03-01", "PRIVATE-VALUE"]], header)
            out = self.root / "duplicate.docx"
            d.save(out)
            report = audit_delivery.audit_docx(out, require_default_layout=True)
            self.assertEqual(report["default_layout"]["status"], "fail")
            self.assertIn("update_record_table_duplicate", [f["code"] for f in report["findings"]])
            self.assertNotIn("PRIVATE-VALUE", json.dumps(report))
            self.assertNotIn("update_record_table_duplicate", [f["code"] for f in audit_delivery.audit_docx(out)["findings"]])

    def test_version_basis_and_business_table_are_separate_from_update_history(self):
        import audit_delivery
        doc = Document()
        data = dict(title="訂單查詢", updateLog=[dict(version="1.0", date="2025-03-01", changes="新增查詢")],
                    versionBasis={"source": "product", "basis": "v1"}, chapter=dict(title="訂單明細"))
        build_docx.build(doc, data, self.root)
        build_docx.build_tables(doc, [["1", "送出", "檢查"]], ["編號", "操作", "說明"])
        out = self.root / "basis.docx"
        doc.save(out)
        self.assertEqual([p.text for p in doc.paragraphs if p.style.name.startswith("Heading")][:2],
                         ["更新紀錄", "版本依據"])
        self.assertEqual(audit_delivery.audit_docx(out, require_default_layout=True)["default_layout"]["status"], "pass")

    def test_default_palette_reaches_the_real_document(self):
        from docx.oxml.ns import qn
        self.section["fields"] = [dict(name="地址", definition="送貨地址")]
        self.build()
        doc = Document(self.root / "draft.docx")
        self.assertEqual(str(doc.paragraphs[0].runs[0].font.color.rgb), "173F70")
        caption = next(p for p in doc.paragraphs if p.text == self.step["caption"])
        self.assertEqual(str(caption.runs[0].font.color.rgb), "173F70")
        for level in range(1, 4):
            self.assertEqual(str(doc.styles[f"Heading {level}"].font.color.rgb), "173F70")
        for table in doc.tables:
            for cell in table.rows[0].cells:
                self.assertEqual(cell._tc.xpath(".//w:shd")[0].get(qn("w:fill")), "D8E8FA")
                self.assertEqual(str(cell.paragraphs[0].runs[-1].font.color.rgb), "173F70")
        self.assertEqual(doc._element.xpath("//w:pPr/w:shd")[0].get(qn("w:fill")), "EEF5FD")

    def test_legacy_steps_still_work(self):
        del self.step["action"]
        self.assertIn(self.step["caption"], self.build())

    def test_caption_required_when_action_has_an_image(self):
        self.step.pop("caption")
        with self.assertRaisesRegex(ValueError, "caption"):
            self.build()

    def test_duplicate_caption_is_not_a_second_action(self):
        self.step["caption"] = self.step["action"]
        with self.assertRaisesRegex(ValueError, "different"):
            self.build()

    def test_table_and_paragraph_review_without_text_disclosure(self):
        doc = Document()
        doc.add_table(rows=1, cols=1).cell(0, 0).text = "可清除。未見字數限制。"
        for text in ["長度限制待確認", "操作後檢核：目前設定與歷程分開核對。",
                     "不要把無變更按鈕誤認為無設定。", "在「目前設定」查看地址。",
                     "狀態顯示「待確認」時，開啟訂單。", "請勿關閉視窗，以免中斷上傳。"]:
            doc.add_paragraph(text)
        path = self.root / "checks.docx"
        doc.save(path)
        before = path.read_bytes()
        report = content_candidates.inspect_docx(path)
        self.assertEqual(report["status"], "review_required")
        self.assertEqual(report["semantic_review"], "not_performed")
        entries = {w["code"]: w["paragraphs"] for w in report["warnings"]}
        self.assertEqual(entries["editorial_wording_candidate"], [1, 2, 3, 4])
        self.assertNotIn("待確認", json.dumps(report, ensure_ascii=False))
        self.assertEqual(path.read_bytes(), before)

    def test_verified_literal_and_warning_remain_intact(self):
        self.step.pop("image")
        self.step.pop("caption")
        self.step["action"] = "狀態顯示「待確認」時，請勿重複送出。"
        self.assertIn(self.step["action"], self.build())


if __name__ == "__main__":
    unittest.main()
