// Trial-only interface. Never read or write a user's profile or a project.
(() => {
  const settings = el("settings");
  const layout = el("layout"), status = el("actual");
  const labels = {cover:"封面", standard:"全寬", split:"分欄", diagonal:"對角"};
  const switches = {keep_selection:el("keep_selection"), keyboard:el("keyboard"), progress:el("progress-toggle")};
  const keys = Object.keys(switches);
  const pagesWithLayout = pages.filter(s => s.dataset.candidate !== "cover");
  const startLayout = pagesWithLayout[0].dataset.request;
  layout.value = startLayout;

  const themeMenu = el("theme");
  const catalog = Array.from(themeMenu.options, option => option.cloneNode(true));
  const names = new Map(catalog.map(o=>[o.value,o.textContent]));
  const editor = el("setup");
  const help = el("layout-guide");
  const releaseID = new RegExp("^(?:" + releasePattern + ")$");
  const stamp = {version:setup.version, plugin_version:setup.plugin_version};
  let committed = {...setup};
  function snapshot(){
    return {...stamp, ...committed, theme:themeMenu.value, mode:reading?"reading":"projection", size:scales[scale],
            layout_default:layout.value, ...behavior};
  }
  const initial = snapshot();
  const describe = () => "本頁為" + (labels[pages[page-1].dataset.layout] || "全寬");
  function currentLabel(){
    const desc=describe();
    if(status.textContent!==desc)status.textContent=desc;
    status.dataset.view=pages[page-1].dataset.layout;
    el("layout-now").textContent = desc+"。"+(page===1?"請翻到內頁比較兩種排法。":reading?"閱讀模式會將說明和內容依序往下排列。":innerWidth<1150?"目前視窗較窄，改用全寬方便閱讀。":"視窗或文字大小改變時，會依可用空間重新安排。");
  }
  el("layout-help").onclick=()=>{currentLabel();help.showModal()};
  el("close-guide").onclick=()=>help.close();
  function refresh(){
    currentLabel();
    const name = el("theme").selectedOptions[0].textContent;
    const mode = reading ? "閱讀 "+scales[scale]+"%" : "投影模式";
    el("summary").textContent = [name, mode, layout.selectedOptions[0].textContent].join(" · ");
    el("progress").hidden = !behavior.progress;
    for(const k of keys) switches[k].checked = behavior[k];
  }
  function chooseLayout(value){
    layout.value = value;
    for(const s of pagesWithLayout){
      s.dataset.request = value;
      const box = s.firstElementChild;
      if(s.dataset.candidate === "standard") continue;
      box.className = value === "auto" ? s.dataset.candidate : "";
      box.removeAttribute("data-natural");
      for(const key of ["--row-pad","--row-air","--image-w","--image-gap"]) box.style.removeProperty(key);
    }
    arrangePage();
    refresh();
  }
  const observer = new MutationObserver(currentLabel);
  pages.forEach(s => observer.observe(s, {attributes:true, attributeFilter:["hidden","data-layout"]}));
  layout.onchange = () => chooseLayout(layout.value);
  el("start").onclick = () => go(2);
  el("preferences").onclick = () => {
    refresh();
    el("feedback").textContent = "";
    settings.showModal();
  };
  el("done").onclick = () => settings.close();
  for (const k of keys) switches[k].onchange = () => {
    behavior[k] = switches[k].checked;
    el("feedback").textContent = "";
    refresh();
  };

  function verify(obj){
    if(obj && obj.version===1 && Object.keys(obj).length===8 && !["first_run","themes","icon","plugin_version"].some(k=>Object.hasOwn(obj,k))){
      obj={...obj,...stamp,first_run:false,themes:[...names.keys()],icon:"arrow"};
    } else if(obj && obj.version===2 && !Object.hasOwn(obj,"plugin_version")){
      obj={...obj,...stamp};
    }
    const fields = Object.keys(initial);
    if(obj && Number.isInteger(obj.version) && obj.version>stamp.version)
      throw Error("設定檔格式較新，請更新試播模板。原設定已保留。");
    if(!obj || typeof obj !== "object" || Array.isArray(obj) || obj.version !== stamp.version ||
       typeof obj.plugin_version!=="string" || obj.plugin_version.length>128 || !releaseID.test(obj.plugin_version) ||
       typeof obj.first_run!=="boolean" || !Array.isArray(obj.themes) ||
       new Set(obj.themes).size!==obj.themes.length || !obj.themes.includes(obj.theme) ||
       !obj.themes.every(t=>names.has(t)) || !validIcon(obj.icon) ||
       fields.length !== Object.keys(obj).length || !fields.every(k => Object.hasOwn(obj,k)) ||
       !keys.every(k => typeof obj[k] === "boolean") || !scales.includes(obj.size) ||
       !["projection","reading"].includes(obj.mode) || !["auto","standard"].includes(obj.layout_default))
      throw Error("請選擇試播匯出的 playback.json，原設定已保留。");
    return obj;
  }
  function apply(obj){
    obj=verify(obj);
    committed={first_run:obj.first_run,themes:[...obj.themes],icon:obj.icon};
    themeMenu.replaceChildren(...obj.themes.map(k=>catalog.find(o=>o.value===k).cloneNode(true)));
    el("theme-switch").hidden=obj.themes.length===1;
    renderMark(obj.icon);
    for(const k of keys) behavior[k]=obj[k];
    el("theme").value=obj.theme;
    reading=obj.mode==="reading";
    scale=scales.indexOf(obj.size);
    updateTheme();
    updateMode();
    chooseLayout(obj.layout_default);
  }
  el("restore").onclick=()=>{
    apply(initial);
    el("feedback").textContent="已還原這份模板開啟時的播放設定。";
  };
  el("export-file").onclick=()=>{
    const blob = new Blob([JSON.stringify(snapshot(),null,2)+"\n"],{type:"application/json"});
    const link = document.createElement("a");
    link.href=URL.createObjectURL(blob);
    link.download="playback.json";
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(()=>URL.revokeObjectURL(link.href),2000);
    el("feedback").textContent="已要求下載 playback.json。下次可匯入這份設定。";
  };
  el("import-file").onclick=()=>el("source-file").click();
  el("source-file").onchange=async event=>{
    const file=event.target.files[0];
    event.target.value="";
    if(!file)return;
    const fromSetup=editor.open;
    try {
      if(file.size>147456) throw Error("設定檔超過 144 KB，原設定已保留。");
      const raw=await file.text();
      const obj=JSON.parse(raw);
      // The format is flat with a single string list. Reject duplicate fields.
      const fields=raw.match(/"(?:[^"\\]|\\.)*"\s*:/g) || [];
      if(!obj || fields.length!==Object.keys(obj).length)
        throw Error("請檢查設定欄位是否重複，原設定已保留。");
      const clean=verify(obj);
      if(clean.icon.startsWith("data:"))clean.icon=await checkEmbeddedIcon(clean.icon);
      if(fromSetup?!editor.open:!settings.open)return;
      apply(clean);
      if(editor.open)editor.close();
      if(clean.first_run){
        if(settings.open)settings.close();
        openSetup();
      } else {
        el("feedback").textContent="已套用設定。關閉這個視窗即可繼續試播。";
      }
    } catch(err) {
      el(editor.open?"setup-message":"feedback").textContent=err instanceof SyntaxError ? "設定檔格式有誤，原設定已保留。" : err.message;
    }
  };
  const inputs=[...document.querySelectorAll("#theme-choices input")];
  const picker=el("preferred-theme");
  const marks=new Map([...el("marks").querySelectorAll("[data-mark]")].map(n=>[n.dataset.mark,n]));
  function selected(){
    const checked=inputs.filter(n=>n.checked).map(n=>n.value);
    return [...committed.themes.filter(key=>checked.includes(key)),
            ...checked.filter(key=>!committed.themes.includes(key))];
  }
  const single=()=>el("scope").querySelector("input:checked").value==="single";
  let stagedIcon="arrow", busy=false;
  const pngError="圖示無效。請在模板中重新選擇 PNG，原設定已保留。";
  function validIcon(icon){
    return marks.has(icon) || (typeof icon==="string" && icon.length<=131072 &&
      /^data:image\/png;base64,[A-Za-z0-9+/]+={0,2}$/.test(icon));
  }
  async function checkEmbeddedIcon(data){
    const header=atob(data.split(",")[1].slice(0,32));
    if(!header.startsWith("\x89PNG\r\n\x1a\n")||header.slice(16,24)!=="\0\0\0\x60\0\0\0\x60")throw Error(pngError);
    const image=new Image();
    image.src=data;
    try{await image.decode()}catch{throw Error(pngError)}
    if(image.naturalWidth!==96||image.naturalHeight!==96)throw Error(pngError);
    const canvas=document.createElement("canvas");canvas.width=canvas.height=96;
    canvas.getContext("2d").drawImage(image,0,0);
    return canvas.toDataURL("image/png");
  }
  function renderMark(icon){
    const button=el("brand-button");
    button.hidden=icon==="none";
    button.replaceChildren();
    if(button.hidden)return;
    if(marks.has(icon))button.append(marks.get(icon).querySelector("svg").cloneNode(true));
    else {
      const img=new Image(28,28);
      img.src=icon;img.alt="";
      button.append(img);
    }
  }
  function stageMark(icon){
    stagedIcon=icon;
    marks.forEach((b,k)=>b.setAttribute("aria-pressed",String(icon===k)));
    const custom=el("custom"),img=custom.querySelector("img");
    custom.setAttribute("aria-pressed",String(!marks.has(icon)));
    img.hidden=marks.has(icon);
    if(!img.hidden)img.src=icon;
    el("setup-message").textContent="";
  }
  marks.forEach((b,k)=>b.onclick=()=>stageMark(k));
  el("custom").onclick=()=>el("png-file").click();
  el("png-file").onchange=async event=>{
    const file=event.target.files[0];
    event.target.value="";
    if(!file)return;
    busy=true;
    assess();
    let bitmap;
    try{
      if(file.size>2097152)throw Error("PNG 請小於 2 MB。");
      const header=new DataView(await file.slice(0,24).arrayBuffer());
      if(header.byteLength!==24 || header.getUint32(0)!==0x89504e47 || header.getUint32(4)!==0x0d0a1a0a ||
         header.getUint32(12)!==0x49484452 || Math.max(header.getUint32(16),header.getUint32(20))>4096)
        throw Error(pngError);
      bitmap=await createImageBitmap(file);
      const canvas=document.createElement("canvas");canvas.width=canvas.height=96;
      const ratio=96/Math.max(bitmap.width,bitmap.height),w=bitmap.width*ratio,h=bitmap.height*ratio;
      canvas.getContext("2d").drawImage(bitmap,(96-w)/2,(96-h)/2,w,h);
      if(editor.open)stageMark(canvas.toDataURL("image/png"));
    } catch {
      el("setup-message").textContent="請選擇 2 MB 以內、寬高不超過 4096 像素的 PNG。";
    } finally{bitmap?.close();busy=false;assess()}
  };
  function assess(){
    const count=selected().length;
    const valid=single()?count===1:count>=2;
    el("apply").disabled=busy||!valid;
    el("setup-playback").disabled=busy||!valid;
    el("chosen-count").textContent=valid?"已選 "+count+" 款":count?"請再選一款主題":"請選擇至少兩款主題";
    el("chosen-count").classList.toggle("invalid",!valid);
  }
  function syncChoices(prefer){
    const list=selected();
    picker.replaceChildren(...list.map(k=>new Option(names.get(k),k)));
    if(list.includes(prefer))picker.value=prefer;
    el("initial-theme").hidden=single()||!list.length;
    assess();
  }
  function setChoices(values, prefer){
    // Changing a checked box into a radio clears its peers. Set all types first.
    const one=single();
    for(const box of inputs){
      box.checked=false;
      box.type=one?"radio":"checkbox";
      box.name="palette";
    }
    for(const box of inputs)box.checked=values.includes(box.value);
    syncChoices(prefer);
  }
  el("scope").onchange=()=>{
    const prefer=picker.value || themeMenu.value;
    setChoices(single()?[prefer]:selected(),prefer);
  };
  el("theme-choices").onchange=()=>syncChoices(picker.value);
  function explain(visible){
    el("intro-help").hidden=!visible;
    el("explain").textContent=visible?"收起說明":"說明與常用指令";
    el("explain").setAttribute("aria-expanded",String(visible));
  }
  el("explain").onclick=()=>explain(el("intro-help").hidden);
  function openSetup(){
    const first=committed.first_run;
    el("setup-title").textContent=first?"初次設定簡報":"調整簡報設定";
    explain(first);
    const useSingle=committed.themes.length===1;
    el("scope").querySelector(useSingle?"[value=single]":"[value=multi]").checked=true;
    stageMark(committed.icon);
    setChoices(committed.themes,themeMenu.value);
    el("setup-playback").hidden=first;
    editor.showModal();
    editor.scrollTop=0;
  }
  el("customize").onclick=el("brand-button").onclick=openSetup;
  el("edit-design").onclick=()=>{settings.close();openSetup()};
  el("cancel-setup").onclick=()=>editor.close();
  el("setup-import").onclick=()=>el("source-file").click();
  function commitDesign(playback){
    if(el("apply").disabled)return;
    apply({...snapshot(),first_run:false,themes:selected(),theme:picker.value,icon:stagedIcon});
    editor.close();
    fitTable();
    if(playback)el("preferences").click();
  }
  el("apply").onclick=()=>commitDesign(false);
  el("setup-playback").onclick=()=>commitDesign(true);
  editor.onclose=()=>{if(!editor.open)fitTable()};
  apply(initial);
  if(committed.first_run || openSettings)openSetup();
})();
