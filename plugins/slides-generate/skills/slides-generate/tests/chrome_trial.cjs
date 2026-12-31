// node tests/chrome_trial.cjs <Google Chrome> <index.html> <new test directory>
// Uses a fresh Chrome profile. No business input or personal settings.
const {chromium} = require("playwright");
const path=require("node:path"), fs=require("node:fs");
const {pathToFileURL}=require("node:url");
const assert=require("node:assert/strict");
const [executablePath, file, dir]=process.argv.slice(2);
const input=JSON.parse(fs.readFileSync(path.join(path.dirname(file),"playback.json"),"utf8"));
const url=pathToFileURL(path.resolve(file)).href;
const report={events:[],errors:[],views:[]};
const log=x=>report.events.push(x);
const check=async()=>{
  fs.mkdirSync(dir);
  const b=await chromium.launch({executablePath,headless:true,args:["--disable-background-networking"]});
  try{
    const ctx=await b.newContext({offline:true,acceptDownloads:true,viewport:{width:1280,height:720}});
    const p=await ctx.newPage();
    report.chrome=b.version();
    p.on("pageerror",e=>report.errors.push(e.message));
    p.on("request",r=>{if(/^https?:/.test(r.url()))report.errors.push(r.url())});
    p.setDefaultTimeout(5000);
    const current=()=>p.locator("main section:visible");
    const goto=async n=>p.selectOption("#jump",String(n));
    const testPage=async n=>assert.equal(await p.inputValue("#jump"),String(n));
    const state=async()=>current().locator('button[aria-pressed="true"]').innerText();
    const load=async()=>{await p.goto(url);await p.evaluate(()=>document.fonts.ready)};
    const download=async name=>{
      const [d]=await Promise.all([p.waitForEvent("download"),p.click("#export-file")]);
      assert.equal(d.suggestedFilename(),"playback.json");
      const out=path.join(dir,name);
      await d.saveAs(out);
      return JSON.parse(fs.readFileSync(out,"utf8"));
    };
    const upload=async text=>{
      const chooser=p.waitForEvent("filechooser");
      await p.evaluate(()=>{document.querySelector("#feedback").textContent=""});
      await p.click("#import-file");
      await (await chooser).setFiles({name:"playback.json",mimeType:"application/json",buffer:Buffer.from(text)});
      await p.waitForFunction(()=>document.querySelector('#feedback').textContent.length>0);
      return p.innerText("#feedback");
    };
    await load();
    assert.equal(await p.isVisible("#setup"), true);
    assert.equal(await p.isVisible("#intro-help"), true);
    assert.equal(await p.isChecked("input[value=single]"), true);
    assert.equal(await p.isChecked('input[name=output][value=ask]'),true);
    assert.equal(await p.isVisible("#output-dir"),false);
    await p.check('input[value=fixed]');
    assert.equal(await p.isVisible("#browse-folder"),false); // offline trial
    assert.equal(await p.isEnabled("#apply"),false);
    await p.fill("#output-dir","relative/folder");
    assert.equal(await p.isEnabled("#apply"),false);
    await p.fill("#output-dir","D:\\簡報\\季度報告");
    assert.equal(await p.isEnabled("#apply"),true);
    assert.ok(await p.locator("#setup").evaluate(d=>d.scrollWidth<=d.clientWidth+1 &&
      document.getElementById("apply").getBoundingClientRect().bottom<=innerHeight));
    await p.click("#apply");
    await p.click("#preferences");
    const fixed=await download("fixed.json");
    assert.equal(fixed.output_mode,"fixed");
    assert.equal(fixed.output_dir,"D:\\簡報\\季度報告");
    assert.match(await p.innerText("#output-summary"),/本機路徑/);
    await p.click("#edit-design");
    await p.check('input[value=new_folder]');
    await p.fill("#output-dir","/Users/demo/Quarterly slides");
    await p.click("#setup-playback");
    const repeated=await download("new_folder.json");
    assert.equal(repeated.output_mode,"new_folder");
    assert.equal(repeated.output_dir,"/Users/demo/Quarterly slides");
    assert.match(await upload(JSON.stringify({...fixed,output_dir:"../invalid"})),/原設定已保留/);
    assert.deepEqual(await download("still-new.json"),repeated);
    await upload(JSON.stringify(fixed));
    await p.click("#edit-design");
    assert.equal(await p.inputValue("#output-dir"),fixed.output_dir);
    await p.check('input[name=output][value=ask]');
    await p.click("#cancel-setup");
    await p.click("#preferences");
    assert.deepEqual(await download("cancel-folder.json"),fixed);
    await p.click("#edit-design");
    await p.check('input[name=output][value=ask]');
    await p.click("#setup-playback");
    assert.deepEqual(await download("ask.json"),{...input,first_run:false});
    log("output folder validation, fixed and new, import, cancel and reset to ask");
    await p.reload();
    await p.click("#explain");assert.equal(await p.isVisible("#intro-help"),false);
    await p.click("#explain");
    await p.click("#cancel-setup");
    await p.click("#customize");assert.equal(await p.isVisible("#intro-help"),true);
    await p.click("#apply");assert.equal(await p.isVisible("#theme-switch"),false);
    await p.click("#preferences");
    assert.deepEqual(await download("single.json"),{...input,first_run:false});
    await p.click("#edit-design");
    assert.equal(await p.isVisible("#intro-help"),false);
    await p.click("#explain");assert.equal(await p.isVisible("#intro-help"),true);
    await p.click("input[value=multi]");
    assert.equal(await p.isEnabled("#apply"),false);
    await p.click(".chip input[value=pulse]");
    await p.click("[data-mark=screen]");
    await p.click("#apply");
    assert.deepEqual(await p.locator("#theme option").evaluateAll(list=>list.map(o=>o.value)),["folio","pulse"]);
    assert.equal(await p.isVisible("#theme-switch"),true);
    await p.click("#layout-help");assert.equal(await p.locator("#layout-guide .mini").count(),3);
    await p.keyboard.press("End");await testPage(1);await p.click("#close-guide");
    log("first run, cancel, save, compact setup, single and multiple themes, layout illustrations");
    await p.click("#start");await testPage(2);
    await p.keyboard.press("ArrowRight");await testPage(3);
    await current().locator(".route button").nth(1).click();
    const waitChoice=await state();
    assert.match(waitChoice,/條件 B/);
    await p.click("#next");await p.click("#prev");assert.equal(await state(),waitChoice);
    await p.selectOption("#theme","pulse");assert.equal(await state(),waitChoice);
    await p.selectOption("#layout","standard");
    assert.equal((await state()).replace(/\s+/g," ").split("下一步")[0].trim(),waitChoice.replace(/\s+/g," ").split("下一步")[0].trim());
    assert.equal(await current().getAttribute("data-layout"),"standard");
    await p.selectOption("#layout","auto");
    await p.click("#read");await p.click("#larger");
    assert.equal(await p.locator("html").getAttribute("data-size"),"150");
    assert.match(await state(),/條件 B/);
    await p.click("#project");await p.click("#full");
    await p.waitForFunction(()=>!!document.fullscreenElement);
    await p.click("#full");await p.waitForFunction(()=>!document.fullscreenElement);
    await testPage(3);assert.equal(await state(),waitChoice);
    log("page, selection, theme, reading, full screen and back");
    await p.keyboard.press("End");await testPage(7);
    await p.keyboard.press("Home");await testPage(1);
    await goto(4);
    await current().locator(".options button").nth(2).click();
    assert.equal(await state(),"選項 C");
    await p.click("#read");await p.selectOption("#layout","standard");
    await p.click("#preferences");await p.keyboard.press("Home");await testPage(4);
    for (const id of ["keep_selection","keyboard","progress-toggle"])await p.click("#"+id);
    const expected={...input,first_run:false,themes:["folio","pulse"],icon:"screen",theme:"pulse",size:150,mode:"reading",layout_default:"standard",keep_selection:false,keyboard:false,progress:false};
    const out=await download("selected.json");
    assert.deepEqual(out,expected);
    assert.equal(out.version,4);
    assert.match(out.plugin_version,/^[0-9]+\.[0-9]+\.[0-9]+/);
    await p.keyboard.press("Escape");
    assert.equal(await p.evaluate(()=>document.activeElement.id),"preferences");
    assert.equal(await p.isVisible("#progress"),false);
    await p.keyboard.press("ArrowRight");await testPage(4);
    await p.click("#next");await p.click("#prev");
    assert.equal(await state(),"選項 A");
    log("export and all three switches off");
    await p.reload();await testPage(1);
    await p.click("#cancel-setup");
    await p.click("#preferences");
    assert.deepEqual(await download("initial.json"),input);
    const ok=await upload(JSON.stringify(out));
    assert.match(ok,/已套用/);
    assert.deepEqual(await download("returned.json"),out);
    assert.equal(await p.inputValue("#theme"),"pulse");
    assert.equal(await p.inputValue("#layout"),"standard");
    await p.click("#done");await p.click("#preferences");
    const {plugin_version:writer,output_dir,output_mode,...v2}=out;
    assert.match(await upload(JSON.stringify({...v2,version:3,plugin_version:"0.4.0"})),/已套用/);
    assert.deepEqual(await download("migrated-v3.json"),out);
    assert.match(await upload(JSON.stringify({...v2,version:2})),/已套用/);
    assert.deepEqual(await download("migrated-v2.json"),out);
    assert.match(await upload(JSON.stringify({...out,plugin_version:"0.4.0-rc.1"})),/已套用/);
    assert.deepEqual(await download("restamped.json"),out);
    log("v2 migration and current writer on re-export");
    for(const [j,raw] of ["{",JSON.stringify({...out,theme:"absent"}),JSON.stringify({...out,progress:1}),
      JSON.stringify({...out,more:"no"}),JSON.stringify(out).replace('"version":4','"version":4,"version":4'),
      JSON.stringify({...out,version:5}),JSON.stringify({...out,plugin_version:false}),
      JSON.stringify({...out,version:2}),JSON.stringify(v2),
      "x".repeat(147457),JSON.stringify({...out,first_run:1}),JSON.stringify({...out,themes:[]}),
      JSON.stringify({...out,icon:"file:///some.png"}),JSON.stringify({...out,themes:["pulse","pulse"]})].entries()){
      const text=await upload(raw);
      assert.match(text,/原設定已保留/);
      assert.deepEqual(await download("unchanged"+j+".json"),out);
      await p.click("#done");await p.click("#preferences");
    }
    await p.click("#restore");
    assert.deepEqual(await download("restored.json"),input);
    await p.click("#done");
    log("reload, round trip, fourteen rejected files, restore");
    for (const [w,h] of [[1280,720],[1366,768],[1920,1080]]){
      await p.setViewportSize({width:w,height:h});await p.click("#project");
      for(const value of ["standard","auto"]){
        await p.selectOption("#layout",value);
        for(let n=1;n<=7;n++){
          await goto(n);
          await p.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
          const view=await p.evaluate(()=>{
            const s=document.querySelector("main section:not([hidden])");
            return {vw:innerWidth,page:document.getElementById("jump").value,
              request:s.dataset.request,actual:s.dataset.layout,
              label:document.getElementById("actual").textContent,
              x:document.documentElement.scrollWidth-innerWidth,y:document.documentElement.scrollHeight-innerHeight};
          });
          report.views.push(view);
          const expectedLayout=n===1?"cover":value==="standard"?"standard":n<=4?"split":n===7?"diagonal":"standard";
          const expectedLabel={split:"分欄",cover:"封面",diagonal:"對角",standard:"全寬"}[expectedLayout];
          if(view.x>1||view.y>1||view.actual!==expectedLayout||view.label!=="本頁為"+expectedLabel)report.errors.push(view);
        }
      }
    }
    for(const size of [100,125,150,175,200]){
      await p.click("#read");
      if(await p.isEnabled("#reset")) await p.click("#reset");
      else assert.equal(await p.getAttribute("html","data-size"),"100");
      for(let x=100;x<size;x+=25)await p.click("#larger");
      await goto(6);
      assert.equal(await p.getAttribute("html","data-size"),String(size));
      assert.ok(await p.evaluate(()=>[...document.querySelectorAll("td")].every(td=>td.dataset.label && td.scrollWidth<=td.clientWidth+1)));
    }
    await p.click("#project");await goto(7);await p.locator("#prev").focus();
    await p.keyboard.press("Home");await testPage(1);
    assert.equal(await p.locator("main section").count(),7);
    assert.deepEqual(report.errors,[]);
    log("42 layouts and all five reading sizes");
    await p.reload();
    const importSetup=async config=>{
      const [chooser]=await Promise.all([p.waitForEvent("filechooser"),p.click("#setup-import")]);
      await chooser.setFiles({name:"playback.json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(config))});
      await p.waitForSelector("#setup",{state:"hidden"});
    };
    const {first_run,icon,themes,plugin_version,output_mode:om,output_dir:od,...legacy}=input;
    await importSetup({...legacy,version:1});
    assert.equal(await p.locator("#theme option").count(),7);
    await p.click("#preferences");
    const converted=await download("migrated-v1.json");
    assert.equal(converted.version,4);assert.equal(converted.plugin_version,writer);
    assert.equal(converted.first_run,false);assert.equal(converted.themes.length,7);
    await p.click("#done");
    await p.click("#customize");
    assert.equal(await p.isVisible("#intro-help"),false);
    await p.selectOption("#preferred-theme","pulse");
    await p.click("input[value=single]");
    await p.click("[data-mark=none]");
    await p.click("#apply");
    assert.equal(await p.inputValue("#theme"),"pulse");
    assert.equal(await p.isVisible("#theme-switch"),false);
    assert.equal(await p.isVisible("#brand-button"),false);
    await p.click("#customize");
    const png=await p.evaluate(()=>{
      const c=document.createElement("canvas");c.width=180;c.height=90;
      const g=c.getContext("2d");g.fillStyle="#245895";g.fillRect(12,8,144,60);
      return c.toDataURL().split(",")[1];
    });
    const sendPng=buffer=>p.setInputFiles("#png-file",{name:"local-name.png",mimeType:"image/png",buffer});
    await sendPng(Buffer.from("invalid"));
    await p.waitForFunction(()=>document.querySelector("#setup-message").textContent.includes("PNG"));
    await sendPng(Buffer.from(png,"base64"));
    await p.waitForSelector('#custom[aria-pressed="true"]');
    await p.click("#apply");
    await p.waitForSelector("#brand-button img");
    await p.click("#preferences");
    const custom=await download("custom.json");
    assert.match(custom.icon,/^data:image\/png;base64,/);
    assert.equal(custom.first_run,false);
    assert.deepEqual(custom.themes,["pulse"]);
    assert.ok(!JSON.stringify(custom).includes("local-name"));
    await p.reload(); await importSetup(custom);
    await p.waitForFunction(()=>document.querySelector("#brand-button img")?.naturalWidth===96);
    await p.click("#brand-button");
    assert.equal(await p.isVisible("#intro-help"),false);
    await p.keyboard.press("Escape");
    await p.click("#preferences");
    const [chooser]=await Promise.all([p.waitForEvent("filechooser"),p.click("#import-file")]);
    await chooser.setFiles(path.join(path.dirname(file),"playback.json"));
    await p.waitForSelector("#intro-help");
    assert.deepEqual(report.errors,[]);
    log("legacy, multi to single, hidden mark, invalid and custom PNG, both startup states");
    console.log(report.chrome,report.events,report.errors);
  }finally{
    fs.writeFileSync(path.join(dir,"report.json"),JSON.stringify(report,null,2));
    await b.close();
  }
};
check().catch(e=>{console.error(e);process.exitCode=1});
