"use strict";
(async()=>{
 const mode=new URL(parent.location.href).searchParams.get("mode");
 const out=parent.document.createElement("output");out.id="qa-result";out.hidden=true;
 const qa={mode,width:innerWidth,overflow:0,dots:0,roundError:0};
 const assert=(v,m)=>{if(!v)throw Error(m);};
 const wait=ms=>new Promise(r=>setTimeout(r,ms));
 const finish=()=>document.getAnimations().forEach(a=>{if(a.effect.getTiming().iterations!==Infinity)a.finish();});
 const check=()=>{
  finish();
  for(const el of document.querySelectorAll("html,.nav,.workspace,#report,#analysisDesk,#quickLook,#insights,.flow,#chartStrip,#rail,dialog[open],.labFrame")){
   if(!el.clientWidth)continue;
   qa.overflow=Math.max(qa.overflow,el.scrollWidth-el.clientWidth);
   assert(qa.overflow===0,"overflow "+(el.id||el.className)+" "+qa.overflow);
  }
  const dots=[...document.querySelectorAll(".plotSurface circle")].filter(n=>n.getBoundingClientRect().width);
  for(const circle of dots){
   const {width,height}=circle.getBoundingClientRect();
   qa.roundError=Math.max(qa.roundError,Math.abs(width-height));
   assert(width>4&&Math.abs(width-height)<0.03,"ellipse "+width+"x"+height);
  }
  qa.dots+=dots.length;
 };
 const change=(id,val)=>{$(id).value=val;$(id).dispatchEvent(new Event("change",{bubbles:true}));};
 try{
   for(let i=0;i<260&&!curveData?.cross;i++)await wait(35);
   assert(curveData?.cross,"initial");
   const rid=current.id;
   const lang=mode.includes("-tr")?"tr":"en";
   const target=mode.includes("dark")?"dark":"light";
   for(const theme of ["light","dark",target]){
    $("prefs").click();change("language",lang);change("theme",theme);
    $("preferences").close();await themeQueue;check();
    const expected=theme==="dark"?"rgb(16, 26, 25)":"rgb(243, 245, 242)";
    const panel=theme==="dark"?"rgb(24, 36, 34)":"rgb(255, 255, 255)";
    assert(getComputedStyle(document.body).backgroundColor===expected&&getComputedStyle($("analysisDesk")).backgroundColor===panel,"palette");
    assert(getComputedStyle(root).colorScheme.includes(theme)&&$("theme").value===theme,"sync");
   }
   assert(current.id===rid,"theme changed economics");
   $("themeSwitch").click();await themeQueue;assert(root.dataset.theme!==target,"quick switch");
   $("themeSwitch").click();await themeQueue;assert(root.dataset.theme===target,"quick restore");
   const point=i=>document.querySelectorAll("#insights .plotSurface circle")[i];
   point(1).dispatchEvent(new MouseEvent("click"));check();
   assert($("flowChoice").children[2].getAttribute("aria-pressed")==="true","chart to flow");
   point(0).dispatchEvent(new KeyboardEvent("keydown",{key:"Enter"}));
   assert($("flowChoice").children[1].getAttribute("aria-pressed")==="true","keyboard");
   $("summaryStory").querySelector("button").click();check();
   assert(active==="joint"&&$("flowChart").querySelectorAll("g").length===3&&$("flowNote").classList.contains("warn"),"inspect gap");
   assert(document.querySelector(".fundedOne")&&!document.querySelector(".labFrame"),"one funded offer");
   if(!mode.includes("stress"))$("summaryStory").querySelector("button").click();
   for(const key of ["cross","cost"]){document.querySelector('[data-chart="'+key+'"]').click();check();}
   if(mode.includes("cross"))document.querySelector('[data-chart="cross"]').click();
   assert(qa.dots>=10&&current.id===rid,"coverage");
   window.scrollTo({left:0,top:0,behavior:"instant"});await wait(350);check();
   if(innerWidth<720)$("analysisDesk").scrollIntoView({block:"start",behavior:"instant"});
   qa.ok=true;
 }catch(e){qa.error=String(e);qa.stack=e.stack?.slice(0,200);}
 out.textContent=JSON.stringify(qa);parent.document.body.append(out);
})();