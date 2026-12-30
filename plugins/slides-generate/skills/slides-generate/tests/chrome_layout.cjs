// Optional developer check: node tests/chrome_layout.cjs <Chrome executable> <deck.html> [...]
// Playwright is needed only for this test. No network, user profile or browser fallback.
'use strict';
const {chromium}=require('playwright');
const {pathToFileURL}=require('node:url');
const {resolve}=require('node:path');
const assert=require('node:assert/strict');
const {auditCorners}=require('./contrast.cjs');

async function measure({theme,reading}) {
  const doc=document.documentElement, by=id=>document.getElementById(id);
  const settle=()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
  const select=(id,value)=>{by(id).value=value;by(id).dispatchEvent(new Event('change'))};
  select('theme',theme);
  by(reading?'read':'project').click();
  if(reading){
    by('reset').click();
    while(!by('larger').disabled && +doc.dataset.size<reading)by('larger').click();
  }
  await document.fonts.ready;
  const seen=e=>!!e && e.getClientRects().length && getComputedStyle(e).visibility!=='hidden';
  const box=e=>{const q=e.getBoundingClientRect();return [q.x+scrollX,q.y+scrollY,q.width,q.height]};
  const issues=[],layouts=[];
  let shift=0,checks=0;
  for (const [i,s] of [...document.querySelectorAll('main > section')].entries()){
    select('jump',i+1);
    await settle();
    const illustration=s.querySelector('figure[data-art]');
    if(illustration){
      const img=illustration.querySelector('img');
      await img.decode();
      await settle();
      const expected=[...illustration.querySelectorAll('source')].find(source=>
        source.dataset.themes.split(' ').includes(theme));
      if(img.currentSrc!==(expected?.srcset||img.src))
        issues.push([theme,reading,i+1,'wrong artwork']);
    }
    const buttons=[...s.querySelectorAll('button[aria-pressed]')].filter(seen);
    const {request,source,candidate,basis,layout,reason}=s.dataset;
    const split=s.querySelector('.split');
    const diag=s.querySelector('.diagonal');
    const grid=node=>node&&getComputedStyle(node).display==='grid';
    const actual=s.querySelector('.cover')?'cover':grid(split)?'split':grid(diag)&&!diag.hasAttribute('data-natural')?'diagonal':'standard';
    if(layout && (actual!==layout || !reason))issues.push([theme,reading,i+1,'layout record',layout,actual]);
    const art=illustration?.querySelector('img');
    layouts.push({page:i+1,request,source,candidate,basis,actual,reason,...(art?{
      artwork:art.currentSrc===art.src?'base':'variant',imageWidth:Math.round(art.getBoundingClientRect().width)
    }:{})});
    if(diag){
      const compact=reading || innerWidth<1150;
      const intro=diag.querySelector('.intro').getBoundingClientRect();
      const subject=diag.querySelector('.subject').getBoundingClientRect();
      const image=diag.querySelector('img'), art=image?.getBoundingClientRect();
      const enabled=!compact&&!diag.hasAttribute('data-natural');
      if(subject.top+1<intro.bottom){
        const marked=diag.querySelector('.picture.vector[data-clear-corner]');
        if(!enabled||!marked||!image)
          issues.push([theme,reading,i+1,'overlap']);
      }
      if(enabled && image){
        diag.dataset.natural='';
        const full=image.getBoundingClientRect().width;
        diag.removeAttribute('data-natural');
        if(art.width<full*1.05 || art.right>diag.getBoundingClientRect().right+1)
          issues.push([theme,reading,i+1,'no usable enlargement']);
      }
      if(compact&&Math.abs(subject.left-intro.left)>1)issues.push([theme,reading,i+1,'reading order']);
      if(!compact&&!diag.hasAttribute('data-natural')&&subject.left<=intro.left)issues.push([theme,reading,i+1,'missing diagonal']);
    }
    const targets=[s.querySelector('h2'),...buttons];
    const start=targets.map(box);
    const sequence=buttons.length?[...buttons,buttons[0]]:[null];
    for (const [j,b] of sequence.entries()){
      const before=[scrollX,scrollY];
      if(b){b.focus({preventScroll:true});b.click();await settle()}
      checks++;
      const fail=kind=>issues.push([theme,reading,i+1,j+1,kind]);
      if(b && (document.activeElement!==b || b.getAttribute('aria-pressed')!=='true'))fail('focus/selection');
      if(Math.abs(scrollY-before[1])>1||Math.abs(scrollX-before[0])>1)fail('scroll');
      const delta=Math.max(...targets.flatMap((e,n)=>box(e).map((v,k)=>Math.abs(v-start[n][k]))));
      shift=Math.max(delta,shift);
      if(delta>1)fail('shift '+delta);
      if(doc.scrollWidth>innerWidth+1||(!reading && doc.scrollHeight>innerHeight+1))fail('overflow');
      if([...s.querySelectorAll('[hidden]')].some(seen))fail('inactive text');
      if(b && s.querySelector('.outcome')){
        const current=[...s.querySelectorAll('article')].filter(seen);
        if(current.length!==1||current[0].querySelector('.state').textContent!==b.textContent)fail('wrong result');
      }
      if(b && s.querySelector('.decision figcaption')){
        const notes=[...s.querySelectorAll('figcaption > span')];
        if(notes.some((x,n)=>x.hidden===(n===buttons.indexOf(b))))fail('wrong detail');
      }
    }
  }
  return {checks,shift,issues,layouts};
}
async function run(){
  const [executablePath,...args]=process.argv.slice(2);
  const detailed=args.includes('--layouts'),files=args.filter(a=>a!=='--layouts');
  assert(executablePath && files.length,'Provide Google Chrome executable and generated deck paths');
  const browser=await chromium.launch({executablePath,headless:true,args:['--disable-background-networking']});
  try{
    const issues=[];
    for(const file of files){
      const p=await browser.newPage({offline:true});
      p.on('pageerror',err=>issues.push(err.message));
      p.on('request',r=>{if(/^https?:/.test(r.url()))issues.push('remote resource')});
      await p.goto(pathToFileURL(resolve(file)).href);
      if(await p.isVisible("#setup")){
        await p.click("#scope input[value=multi]");
        for(const box of await p.locator("#theme-choices input").all())await box.check();
        await p.click("#apply");
      }
      const themes=await p.locator('#theme option').evaluateAll(a=>a.map(e=>e.value));
      assert(themes.length && await p.locator('main > section').count(),'No slides or themes');
      let checks=0,shift=0;
      const views=[],warnings=[],contrast=[];
      for(const [width,height] of [[1280,720],[1366,768],[1920,1080]]){
        await p.setViewportSize({width,height});
        for(const theme of themes){
          for(const reading of width===1280?[0,125,200]:[0]){
            const r=await p.evaluate(measure,{theme,reading});
            for(const result of await auditCorners(p)){
              contrast.push({theme,width,reading,...result});
              for(const issue of result.issues)issues.push([file,width,theme,reading,result.page,issue]);
            }
            if(detailed && !reading){
              views.push({theme,width,height,pages:r.layouts});
              const others=r.layouts.filter(o=>['split','diagonal'].includes(o.candidate));
              if(others.length && r.layouts.every(o=>['cover','standard'].includes(o.actual)))
                warnings.push({theme,width,review:others.map(o=>o.page),
                  message:others.every(o=>o.request==='auto')?'候選頁試排後均保留全寬，請核對原因。':'內頁全寬，請核對指定方式與閱讀需求。'});
            }
            checks+=r.checks;
            shift=Math.max(shift,r.shift);
            issues.push(...r.issues.map(v=>[file,width,...v]));
          }
        }
      }
      console.log(JSON.stringify({file,checks,shift,contrastChecks:contrast.length,chrome:browser.version(),...(detailed?{views,warnings,contrast}:{})}));
      await p.close();
    }
    assert(!issues.length,JSON.stringify(issues.slice(0,10)));
  }finally{await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1});
