"""Portable checks for the shared screen/print contract. See chrome_layout.cjs for geometry."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import build
import design


class LayoutTest(unittest.TestCase):
    def setUp(self):
        self.demo = build.load(build.ASSETS / 'flow-example.json')

    def test_auto_candidates_follow_structure_not_language(self):
        for slide, expected in zip(self.demo["slides"], ["split", "split", "standard", "standard"]):
            self.assertEqual(build.layout_candidate(dict(slide, title="Unrelated title"))[0], expected)
        self.assertEqual(build.layout_candidate(dict(choices=[1, 2]))[0], "split")
        self.assertEqual(build.layout_candidate(dict(choices=[1]*5))[0], "standard")
        self.assertEqual(build.layout_candidate(dict(steps=[1]*3))[0], "split")
        self.assertEqual(build.layout_candidate(dict(steps=[1]*4))[0], "standard")

    def test_tables_keep_their_own_column_structure(self):
        for cols, nums in [(["狀態","說明"],[]), (["Category","Notes"],[]),
                           (["品項","件數"],[1]), (["A","B","C"],[]), (["項目"],[])]:
            p = dict(columns=cols, numeric=nums)
            with self.subTest(columns=cols, numeric=nums):
                self.assertEqual(build.layout_candidate(p), ("standard","comparison"))
                self.assertEqual(build.layout_advice([p], "auto"), "")
                self.assertEqual(build.layout_advice([p], "standard"), "")
                self.assertNotIn("均為全寬", build.layout_advice([p]))

    def test_table_respects_explicit_split_at_each_level(self):
        page = dict(self.demo["slides"][0], columns=["Item","Location"], rows=[["Tent","Shelf A"]])
        del page["flow"]
        for default, single, override, source, split in [
                ("auto",None,None,"deck",False), ("auto","split",None,"page",True),
                ("split",None,None,"deck",True), ("split","auto",None,"page",False),
                ("auto","standard","split","override",True),
                ("auto","split","auto","override",False), (None,None,None,"legacy",False)]:
            with self.subTest(default=default, single=single, override=override):
                d = dict(self.demo, slides=[dict(page,layout=single) if single else page], required_flows=[])
                if default is None:
                    d.pop("layout_default")
                else:
                    d["layout_default"] = default
                build.check(d,ROOT)
                html = build.audience_html(d,{},None,"folio",override=override)
                self.assertIn(f'data-source="{source}"',html)
                self.assertIn('data-candidate="standard" data-basis="comparison"',html)
                self.assertEqual('class="split"' in html,split)
                self.assertIn("Shelf A", html)

    def test_mixed_deck_only_recommends_review_for_non_table_candidates(self):
        table = dict(columns=["項目","位置"])
        advice = build.layout_advice([table,self.demo["slides"][0]], "standard")
        self.assertIn("第 2 頁", advice)
        self.assertNotIn("第 1", advice)
        self.assertEqual(build.layout_candidate(dict(steps=[1,2,3])), ("split","steps"))
        self.assertEqual(build.layout_candidate(dict(choices=[1,2])), ("split","options"))

    def test_auto_image_classification_and_explicit_permission(self):
        for role in ["auto", "screenshot", "illustration", "diagram"]:
            p = dict(image="file.svg", image_role=role)
            self.assertEqual(build.layout_candidate(p)[0], "diagonal" if role in ("illustration","diagram") else "standard")
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory).resolve()
            (base/"test.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100"><rect width="30" height="30"/></svg>', encoding="utf8")
            p = dict(self.demo["slides"][0], layout="auto", image="test.svg", alt="試驗", image_role="diagram", zoom=False, reviewed=True)
            del p["flow"]
            d = dict(self.demo, slides=[p], required_flows=[])
            html = build.audience_html(d,build.check(d,base),None,"folio")
            self.assertIn('class="diagonal"', html)
            self.assertNotIn('data-clear-corner>', html)
            p.update(clear_corner=True)
            self.assertIn('data-clear-corner>',build.audience_html(d,build.check(d,base),None,"folio"))
            with self.assertRaises(ValueError):
                build.check_slide(dict(p,zoom=True),base)

    def test_legacy_explicit_and_auto_keep_different_intent(self):
        first = self.demo["slides"][0]
        first.pop("layout", None)
        pages = [first,dict(first,layout="standard"),dict(first,layout="auto")]
        legacy = dict(self.demo,slides=pages)
        legacy.pop("layout_default", None)
        out = build.audience_html(legacy,{},None,"folio")
        self.assertIn('data-request="legacy"',out)
        self.assertIn('data-request="standard"',out)
        self.assertIn('data-request="auto" data-candidate="split"',out)
        self.assertEqual(out.count('class="split"'),1)
        self.assertIn('1、2',build.layout_advice(pages[:2]))
        self.assertIn('第 1 頁未設定版型',build.layout_advice(pages))
        self.assertEqual(build.layout_advice(self.demo["slides"][2:]), "")

    def test_deck_defaults_resolve_without_editing_source(self):
        page = self.demo["slides"][0]
        self.assertNotIn("layout", page)
        self.assertEqual(self.demo["layout_default"], "auto")
        for default in build.LAYOUTS:
            d = dict(self.demo, layout_default=default)
            before = json.dumps(d)
            build.check(d, ROOT)
            self.assertEqual(build.layout_request(page, default), (default, "deck"))
            self.assertEqual(build.layout_request(dict(page,layout="standard"), default), ("standard", "page"))
            self.assertEqual(build.layout_request(dict(page,layout="auto"), default, "standard"), ("standard", "override"))
            html = build.audience_html(d, {}, None, "poster", override="standard")
            self.assertEqual(html.count('data-source="override"'), 4)
            self.assertNotIn('class="split"', html)
            self.assertEqual(json.dumps(d), before)

    def test_default_never_reaches_cover_or_alters_markdown_and_script(self):
        cover = dict(self.demo["slides"][0],cover=True)
        del cover["flow"]
        base = dict(self.demo, slides=[cover]+self.demo["slides"])
        base.pop("layout_default")
        for default in build.LAYOUTS:
            d = dict(base, layout_default=default)
            build.check(d, ROOT)
            self.assertEqual(build.layout_request(cover, default, "split"), ("standard", "cover"))
            self.assertIn('data-source="cover"', build.audience_html(d,{},None,"grove",override="split"))
            self.assertEqual(build.audience_md(base,{}), build.audience_md(d,{}))
            self.assertEqual(build.rehearsal(base), build.rehearsal(d))

    def test_invalid_deck_default_rejected_even_with_explicit_pages(self):
        for value in ("legacy", "AUTO", None, {}, 0, False, ["auto"], ""):
            with self.assertRaisesRegex(ValueError,"layout_default"):
                build.check(dict(self.demo, layout_default=value), ROOT)
        with self.assertRaisesRegex(ValueError,"layout"):
            build.check(dict(self.demo,slides=[dict(self.demo["slides"][0],layout=None)]),ROOT)

    def test_partial_omissions_reported_independently_of_all_wide(self):
        page = self.demo["slides"][0]
        pages = [dict(page,layout="split"),page,dict(page,layout="auto")]
        self.assertIn("第 2 頁未設定", build.layout_advice(pages))
        self.assertIn("第 8 頁未設定", build.layout_advice([page], first=8))
        self.assertEqual(build.layout_advice(pages,"auto"), "")
        self.assertEqual(build.layout_advice(pages,override="auto"), "")
        self.assertNotIn("未設定", build.layout_advice(pages,"auto","standard"))
        self.assertIn("均為全寬", build.layout_advice(pages,"auto","standard"))
        self.assertEqual(build.layout_advice([{"columns":["n","amount"],"numeric":[1]}],"standard"),"")

    def test_inherited_clear_corner_requires_opt_in_and_compatible_image(self):
        p = dict(self.demo["slides"][0], image="art.svg",alt="圖",reviewed=True,zoom=False,
                 image_role="illustration",clear_corner=True)
        del p["flow"]
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root/"art.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 200"><rect width="40" height="40"/></svg>',encoding="utf8")
            d = dict(self.demo, slides=[p], required_flows=[])
            images = build.check(d,root)
            self.assertIn('data-clear-corner>', build.audience_html(d,images,None,"pulse"))
            for default in ("standard","split"):
                with self.assertRaisesRegex(ValueError, "clear_corner"):
                    build.check(dict(d,layout_default=default),root)
            with self.assertRaisesRegex(ValueError, "clear_corner"):
                build.check(dict(d,slides=[dict(p,layout="standard")]),root)

    def test_no_cover_reflow(self):
        p = dict(self.demo["slides"][0],cover=True,layout="auto")
        del p["flow"]
        with self.assertRaises(ValueError):
            build.check_slide(p,ROOT)

    def test_shared_arrow_geometry(self):
        html=build.audience_html(self.demo,{},None,"folio")
        self.assertGreaterEqual(html.count('clip-path:var(--arrow-right)'),4)
        self.assertGreaterEqual(html.count('clip-path:var(--arrow-down)'),2)
        self.assertNotIn('class="single-end">→',html)

    def test_only_optional_details_create_a_shared_caption(self):
        flow = next(s['flow'] for s in self.demo['slides'] if s.get('flow', {}).get('kind') == 'decision')
        for item in flow['items']:
            item.pop('detail', None)
        self.assertNotIn('<figcaption', build.flow_html(flow))
        flow['items'][2]['detail'] = 'Only when selected <explanation>'
        result = build.flow_html(flow)
        self.assertEqual(result.count('Only when selected &lt;explanation&gt;'), 2)
        self.assertEqual(result.count('class="print-note"'), 1)
        self.assertEqual(result.count('<figcaption aria-live="polite">'), 1)
        self.assertIn(' hidden>Only when selected', result)

    def test_hidden_results_are_inert_on_screen_and_expanded_in_print(self):
        out = build.audience_html(self.demo, {}, None, 'grove')
        self.assertIn('.outcome>article[hidden]{display:block!important;visibility:hidden;pointer-events:none}', out)
        self.assertIn('figcaption>span[hidden]:not(:empty)', out)
        self.assertIn('.outcome article[hidden]{break-inside:avoid;display:grid!important', out)
        self.assertIn('.decision figcaption{display:none}', out)
        self.assertIn('grid-area:1/1', out)

    def test_theme_tone_follows_paper_not_name(self):
        with tempfile.TemporaryDirectory() as folder:
            f = Path(folder) / '外部 色票.json'
            f.write_text(json.dumps({'themes':{'pulse':{'paper':'#FFFEEE'},'grove':{'paper':'#202733'}}}),encoding='utf8')
            _, _, options = build.style_options(f, 'grove')
            self.assertRegex(options, 'value="pulse"[^>]*data-tone="light"')
            self.assertRegex(options, 'value="grove"[^>]*data-tone="dark"')
            self.assertRegex(options, 'value="night"[^>]*data-tone="dark"')

    def test_reusable_briefs_explain_illustrations_and_layout(self):
        config = build.style_config()
        for k, note in build.load(build.ASSETS/'style-notes.json').items():
            text = design.brief(k, config['themes'][k], note, config['typography'])
            self.assertIn('自製插圖', text)
            self.assertIn('最長', text)
            self.assertIn('系統截圖保持原色', text)
            self.assertIn('暗底', text)
            self.assertIn('diagonal', text)
            self.assertIn('低彩度', text)
            self.assertIn('短標題', text)
            self.assertIn('保留完整標題', text)
            self.assertIn('表格預設全寬', text)
            self.assertIn('輔助', text)
            self.assertIn('透明留白', text)


if __name__ == '__main__':
    unittest.main()
