"use strict";
(async()=>{
 const screen=new URL(parent.location.href).searchParams.get("mode");
 const qa={mode:screen,width:innerWidth,overflow:0};
 const out=parent.document.createElement("output");out.id="qa-result";out.hidden=true;
 const sleep=ms=>new Promise(r=>setTimeout(r,ms));
 function assert(x,msg){if(!x)throw Error(msg);}
 async function wait(fn,msg){for(let i=0;i<380;i++){if(fn())return;await sleep(24);}throw Error(msg+" "+$("message").textContent);}
 function check(){
   for(const n of [root,$("hero"),$("configure"),$("health"),$("result"),$("modes")]){
     if(n.clientWidth)qa.overflow=Math.max(qa.overflow,n.scrollWidth-n.clientWidth);
     assert(qa.overflow===0,"overflow "+n.id+" "+n.scrollWidth+"/"+n.clientWidth);
   }
 }
 try{
   await wait(()=>statusData.version&&catalogData.profiles,"startup");
   if(["compact","requested","small-frame"].includes(screen)){
     qa.vertical=root.scrollHeight-innerHeight;
     assert(qa.vertical===0,"scroll "+qa.vertical);
     qa.controlsBottom=$("ops").getBoundingClientRect().bottom;
     assert(qa.controlsBottom<=innerHeight,"short window "+qa.controlsBottom);
   }
   const delivered=[];
   HTMLAnchorElement.prototype.click=function(){delivered.push(this.href);};
   if(statusData.appearance?.theme){
     assert(root.lang===statusData.appearance.lang&&root.dataset.theme===statusData.appearance.theme,"restore");
     qa.restored=true;
     if(root.dataset.theme!=="light")$("theme").click();
     $("lang").value="en";$("lang").onchange();
   }
   assert(statusData.version==="1.3.3"&&root.lang==="en"&&!statusData.service,"initial");
   assert(matchMedia("(prefers-reduced-motion:reduce)").matches&&getComputedStyle($("hero")).animationName==="enter","motion");
   $("motion").click();assert(getComputedStyle($("hero")).animationName==="none","motion off");$("motion").click();
   for(const lang of ["tr","en"]){
     $("theme").click();$("lang").value=lang;$("lang").onchange();
     assert(root.dataset.theme===(lang==="en"?"light":"dark"),"theme");
     for(const name of Object.keys(modes())){$("go-"+name).click();check();}
     assert($("headline").textContent===(lang==="en"?"Rate pass-through":"Faiz geçişkenliği"),"locale");
     $("studyInput").value="csv";$("studyInput").onchange();check();
     $("go-workspace").click();
     $("diagnose").click();await wait(()=>!busy&&$("result").textContent.includes("Python"),"diagnose");check();
   }
   assert(getComputedStyle(root).colorScheme.includes("light")&&$("shell").offsetHeight>=innerHeight,"full window");
   await saving;
   assert((await api("status")).appearance.theme==="light","persisted");
   $("openQuick").click();await wait(()=>$("quickOutput")?.dataset.state==="ok","calculator");
   assert($("quickOutput").textContent.includes("70,000,000"),"manual");$("resource").close();
   qa.quick=true;qa.modes=3;qa.lang="tr/en";
   assert(!$("go-assistant")&&!$("go-demo")&&$("steps").children.length===3,"unified");
   $("go-workspace").click();$("launch").click();await wait(()=>!busy&&statusData.service,"start");
   assert(delivered[0].includes("launch=workspace")&&$("check").disabled,"workspace");check();
   $("stop").click();await wait(()=>!busy&&!statusData.service,"stop");
   qa.starts=1;
   if(screen.startsWith("research")){
     $("lang").value="en";$("lang").onchange();
     $("go-research").click();$("launch").click();await wait(()=>!busy&&report,"study");
     assert($("result").querySelectorAll(".score").length===3&&report.forecast.status==="blocked_latest_only","study results");
     qa.research=report.retrospective.scores.all.n;
     check();
     $("theme").click();$("lang").value="tr";$("lang").onchange();
     assert($("result").querySelectorAll(".score").length===3,"study localization");check();
     if(screen==="research"){$("theme").click();$("lang").value="en";$("lang").onchange();}
     else $("result").scrollIntoView({block:"start"});
   }else if(screen==="institution-mobile"){
     $("lang").value="en";$("lang").onchange();$("go-institution").click();
   }else {if(screen==="center-mobile"){$("theme").click();$("lang").value="tr";$("lang").onchange();}$("go-workspace").click();}
   if(!screen.startsWith("research"))window.scrollTo(0,0);
   await sleep(400);for(const a of document.getAnimations())if(a.effect.getTiming().iterations!==Infinity)a.finish();
   check();qa.ok=true;
 }catch(e){qa.error=String(e);qa.stack=e.stack?.slice(0,230);}
 out.textContent=JSON.stringify(qa);parent.document.body.append(out);
})();
