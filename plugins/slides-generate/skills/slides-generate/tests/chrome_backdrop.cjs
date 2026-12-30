// Use an audience-only template with the default light theme. No external fixtures.
'use strict';
const {chromium}=require('playwright');
const {resolve}=require('node:path');
const {pathToFileURL}=require('node:url');
const assert=require('node:assert/strict');
const {checkContrast}=require('./contrast.cjs');

async function test(){
  const [executablePath,file]=process.argv.slice(2);
  assert(executablePath && file,'Provide Chrome and --template --audience-only HTML');
  const browser=await chromium.launch({executablePath,headless:true,args:['--disable-background-networking']});
  try{
    const p=await browser.newPage({offline:true,viewport:{width:1280,height:720}});
    await p.goto(pathToFileURL(resolve(file)).href);
    const page=await p.locator('main > section').evaluateAll(list=>1+list.findIndex(s=>s.querySelector('[data-clear-corner]')));
    assert(page,'A transparent illustration is required');
    await p.selectOption('#jump',String(page));
    await p.locator('section:visible .picture img').evaluate(i=>i.decode());
    const cases=[
      ['transparent','',true],
      ['solid','.picture{background:#223248}'],
      ['translucent','.subject{background:rgb(16 25 52 / 60%)}'],
      ['gradient','.picture img{background:linear-gradient(#223248,transparent)}'],
      ['pseudo','.picture::before{position:absolute;content:"";background:#223248;inset:0;z-index:-1}'],
      ['filter','.picture{filter:drop-shadow(-3px -4px 3px #111)}'],
      ['restored','',true]
    ];
    const results=[];
    for(const [name,content,transparent=false] of cases){
      const style=await p.addStyleTag({content:content||'/* transparent */'});
      await p.click('#read');
      await p.click('#project');
      const {layout,reason}=await p.locator('section:visible').evaluate(s=>({...s.dataset}));
      const check=await checkContrast(p);
      results.push({name,layout,reason,...check});
      assert.deepEqual(check.issues,[],name);
      assert.equal(reason==='clear-corner',transparent,name);
      await style.evaluate(s=>s.remove());
    }
    // A real failure must be caught even when the player says "clear-corner".
    await p.addStyleTag({content:'.picture{background:var(--ink)}'});
    const negative=await checkContrast(p);
    assert(negative.issues.some(s=>s.includes('contrast')),'Independent low contrast check did not fire');
    assert(negative.issues.some(s=>s.includes('shares painted')),'Lost the painted-space check');
    console.log(JSON.stringify({chrome:browser.version(),results,expectedFailure:negative}));
  }finally{await browser.close()}
}
test().catch(e=>{console.error(e);process.exitCode=1});
