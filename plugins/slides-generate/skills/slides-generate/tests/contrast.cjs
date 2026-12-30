// Sample the rendered backdrop, independently of the player's layout decision.
// Use Chrome to decode the PNGs so the check needs only Playwright.
'use strict';
async function checkContrast(p) {
  const section=p.locator('main > section:not([hidden])');
  const geometry=await section.evaluate(async s=>{
    await document.fonts.ready;
    await Promise.all([...s.querySelectorAll('img')].map(img=>img.decode()));
    const subject=s.querySelector('.subject');
    const gap=Math.ceil(parseFloat(getComputedStyle(s).fontSize)*.64);
    const lines=[];
    for(const n of s.querySelectorAll('h2,.lead')){
      const r=document.createRange(),css=getComputedStyle(n);
      r.selectNodeContents(n);
      const kind=n.matches('h2')?'title':'lead';
      const large=parseFloat(css.fontSize)>=24 ||
        (parseFloat(css.fontSize)>=56/3 && parseFloat(css.fontWeight)>=700);
      const minimum=kind==='title'&&large?3:4.5;
      for(const rect of r.getClientRects()){
        if(!rect.width || !rect.height)continue;
        lines.push({kind,minimum,color:css.webkitTextFillColor||css.color,
          l:Math.floor(rect.left+scrollX),r:Math.ceil(rect.right+scrollX),
          t:Math.floor(rect.top+scrollY),b:Math.ceil(rect.bottom+scrollY)});
      }
    }
    if(!lines.some(line=>line.kind==='title') || !lines.some(line=>line.kind==='lead'))
      throw Error('Missing measurable heading or lead');
    const y=Math.max(0,Math.min(...lines.map(line=>line.t))-gap);
    const end=Math.max(...lines.map(line=>line.b))+gap;
    const clip={x:0,y,width:document.documentElement.clientWidth,
      height:Math.min(document.documentElement.scrollHeight,end)-y};
    const overlap=subject && subject.getBoundingClientRect().top+scrollY<end-1;
    return {lines,clip,gap,overlap:!!overlap};
  });
  const snap=async style=>(await p.screenshot({
    clip:geometry.clip,scale:'css',style,animations:'disabled'
  })).toString('base64');
  const hide='main > section :is(h2,.lead){visibility:hidden!important}';
  const bg=await snap(hide);
  const plain=geometry.overlap?await snap(hide+' main > section .subject{visibility:hidden!important}'):null;
  return p.evaluate(async ({bg,plain,geometry})=>{
    const {lines,clip,gap}=geometry;
    const canvas=document.createElement('canvas');
    canvas.width=clip.width;canvas.height=clip.height;
    const c=canvas.getContext('2d',{willReadFrequently:true});
    async function pixels(data){
      const img=new Image();img.src='data:image/png;base64,'+data;
      await img.decode();
      if(img.width!==canvas.width||img.height!==canvas.height)throw Error('Capture dimensions changed');
      c.drawImage(img,0,0);
      return c.getImageData(0,0,img.width,img.height).data;
    }
    const panel=await pixels(bg),bare=plain?await pixels(plain):null;
    const linear=Array.from({length:256},(_,i)=>{
      const v=i/255;
      return v<=.04045?v/12.92:((v+.055)/1.055)**2.4;
    });
    const light=(data,i)=>.2126*linear[data[i]]+.7152*linear[data[i+1]]+.0722*linear[data[i+2]];
    const ratios={},issues=[];
    for(const {kind,minimum,color,l,r,t,b} of lines){
      c.clearRect(0,0,1,1);c.fillStyle=color;c.fillRect(0,0,1,1);
      const fg=c.getImageData(0,0,1,1).data;
      if(fg[3]!==255)issues.push(kind+' needs manual check for translucent text');
      const ink=light(fg,0);
      let min=Infinity,paint=false;
      for(let y=Math.max(clip.y,t-gap);y<Math.min(clip.y+clip.height,b+gap);y++){
        for(let x=Math.max(0,l-gap);x<Math.min(clip.width,r+gap);x++){
          const i=((y-clip.y)*clip.width+x)*4;
          if(bare && (panel[i]!==bare[i]||panel[i+1]!==bare[i+1]||panel[i+2]!==bare[i+2]))paint=true;
          if(x<l||x>=r||y<t||y>=b)continue;
          const paper=light(panel,i);
          min=Math.min(min,(Math.max(ink,paper)+.05)/(Math.min(ink,paper)+.05));
        }
      }
      if(paint)issues.push(kind+' shares painted image space');
      if(!Number.isFinite(min)||min<minimum)issues.push(kind+' contrast '+min.toFixed(2)+' below '+minimum);
      ratios[kind]=Math.min(ratios[kind]??Infinity,+min.toFixed(2));
    }
    return {ratios,issues};
  },{bg,plain,geometry});
}

async function auditCorners(p) {
  const marked=await p.locator('main > section').evaluateAll(slides=>
    slides.flatMap((s,i)=>s.querySelector('[data-clear-corner]')?[i+1]:[]));
  const results=[];
  for(const page of marked){
    await p.selectOption('#jump',String(page));
    results.push({page,...await checkContrast(p)});
  }
  return results;
}
module.exports={checkContrast,auditCorners};
