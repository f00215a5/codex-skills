"""Editable illustrations are opt-in. Geometry, labels and original art stay portable."""
from pathlib import Path
import sys, unittest, tempfile, base64, re, json
from copy import deepcopy
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import build
import artwork

ART = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 520 260">'
       '<path d="M210 180H450" stroke="#16294A" data-stroke="link"/>'
       '<text x="280" y="145" fill="#16294A" data-fill="caption">A 25%</text>'
       '<rect x="180" y="200" width="200" height="58" fill="#FFFFFF"/>'
       '<text x="190" y="240" fill="#16294A">B 75%</text></svg>')

class ArtworkTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve()
        (self.base/'a.svg').write_text(ART,encoding='utf8')
        self.spec=dict(editable=True,light={},dark=dict(colors=dict(caption='ink',link='muted')))
        self.page=dict(image='a.svg',alt='A 25%, B 75%',reviewed=True,image_role='diagram',
                       svg_theme=self.spec,clear_corner=True,zoom=False,title='Partition',lead='Two parts',
                       say='25 and 75',visual='Partitions',cue='Compare',operate=0,wait=0)
        self.deck=dict(title='Demo',label='Art',slides=[self.page],example=True,layout_default='auto')

    def render(self, themes=('paper','night'), config=None):
        images=build.check(self.deck,self.base)
        return build.audience_html(self.deck,images,config,themes[0],playback=dict(themes=themes))

    def test_scoped_roles_and_private_fields(self):
        doc=self.render()
        source=base64.b64decode(re.search('srcset="data:image/svg\\+xml;base64,([^"]+)',doc)[1]).decode()
        self.assertIn('fill="#F1F8F8">A 25%',source)
        self.assertIn('fill="#16294A">B 75%',source)
        self.assertIn('stroke="#B8CBDC"',source)
        self.assertNotIn('data-fill',source)
        self.assertNotIn('a.svg',doc)
        self.assertNotIn('data-stroke',source)
        self.assertIn('data-themes="night"',doc)

    def test_theme_selection_and_deduplication(self):
        self.assertNotIn('<source ',self.render(['paper']))
        self.assertEqual(self.render(['night']).count('<source '),1)
        custom=self.base/'palette.json'
        custom.write_text(json.dumps(dict(themes={'brand':build.style_config()['themes']['night']})),encoding='utf8')
        self.assertIn('data-themes="brand night"',self.render(['brand','night'],custom))
        self.spec['theme:brand']={}
        self.assertNotIn('data-themes="brand',self.render(['brand','night'],custom))

    def test_invalid_scheme_unsupported_inputs(self):
        for patch in [dict(editable=False),dict(dark={'colors':{'caption':'url(x)'}}),
                      dict(foo={}),dict(fallback='red'),dict(dark={'image':'a.svg'}),
                      dict(dark={'colors':{'missing':'ink'}}),dict(dark={'colors':{'link':'#123'}})]:
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                self.page['svg_theme']=dict(self.spec,**patch)
                self.render()
        self.page['svg_theme']=self.spec
        for change in [dict(reviewed=False),dict(image_role='auto'),dict(image_role='screenshot'),
                       dict(image='x.png'),dict(image='../a.svg')]:
            with self.assertRaises(ValueError):
                build.check_slide(dict(self.page,**change),self.base)
        with self.assertRaises(ValueError):
            build.check_slide(self.page,self.base,blank=True)

    def test_preflight_and_panel(self):
        self.spec['dark']['colors']['caption']='paper'
        doc=self.render()
        self.assertNotIn('<source ',doc)
        self.assertIn('&quot;night&quot;:&quot;#FFFFFF&quot;',doc)
        self.spec['dark']=dict(colors={'caption':{'color':'#142644','against':'#FEFEFE'}},backdrop='#FEFEFE')
        self.assertIn('<source ',self.render())
        del self.spec['dark']
        self.assertIn('&quot;night&quot;:&quot;#FFFFFF&quot;',self.render())

    def test_redraw_review_validation_and_unused_assets(self):
        self.spec['dark']=dict(image='b.svg',reviewed=True)
        self.assertNotIn('<source ',self.render(['paper']))
        good=ART.replace('M210 180H450','M190 190H460')
        f=self.base/'b.svg'
        f.write_text(good,encoding='utf8')
        self.assertIn('<source ',self.render())
        for bad in [good.replace('75%','70%'),good.replace('520','500'),
                    good.replace('data-fill','onload'),good.replace('</svg>','<script/></svg>'),
                    good.replace('</svg>','<image href="a.png"/></svg>')]:
            f.write_text(bad,encoding='utf8')
            with self.assertRaises(ValueError):self.render()
        self.spec['dark']['image']='../b.svg'
        with self.assertRaises(ValueError):self.render()

    def test_does_not_mutate_or_relax_default_path(self):
        orig=deepcopy(self.deck)
        self.render()
        self.assertEqual(self.deck,orig)
        with self.assertRaises(ValueError):build.clean_svg(ART.encode())
        images=build.check(self.deck,self.base)
        self.assertIn('page-01.svg',build.audience_md(self.deck,images))
        self.assertIn(b'#16294A',artwork.base_image(images[1]))
        self.assertNotIn(b'data-fill',artwork.base_image(images[1]))
        d=ART.replace(' data-fill="caption"','').replace(' data-stroke="link"','')
        (self.base/'a.svg').write_text(d,encoding='utf8')
        del self.page['svg_theme']
        self.assertNotIn('<source ',self.render())

if __name__=='__main__':
    unittest.main()
