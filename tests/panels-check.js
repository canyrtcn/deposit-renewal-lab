"use strict";
(async()=>{
 const screen=new URL(parent.location.href).searchParams.get("mode");
 const q={mode:screen,width:innerWidth,overflow:0};
 const out=parent.document.createElement("output");out.id="qa-result";out.hidden=true;
 const sleep=t=>new Promise(resolve=>setTimeout(resolve,t));
 const assert=(yes,text)=>{if(!yes)throw Error(text);};
 async function wait(cond,msg){for(let i=0;i<300;i++){if(cond())return;await sleep(20);}throw Error(msg);}
 const select=(id,v)=>{$(id).value=v;$(id).dispatchEvent(new Event("change",{bubbles:true}));};
 const check=()=>{
   for(const e of [root,...document.querySelectorAll("dialog[open],#cliArea,.studioGrid,#chatLog,#insights")]){
     if(!e.clientWidth)continue;
     q.overflow=Math.max(q.overflow,e.scrollWidth-e.clientWidth);
     assert(!q.overflow,"overflow "+(e.id||e.className)+" "+e.scrollWidth+"/"+e.clientWidth);
   }
 };
 try{
   await wait(()=>current&&curveData,"ready");const id=current.id;
   $("save").click();await wait(()=>current.saved_utc,"saved");
   for(const lang of ["en","tr"]){
     $("prefs").click();select("language",lang);select("theme",lang==="tr"?"dark":"light");
     assert(root.lang===lang,"language");check();
     $("providerTab").click();await wait(()=>$("cliArea").children.length>1,"bridges");
     $("cliBox").open=true;check();
     const secret=$("cliSecret");secret.value="qa-cli-isolation-812";$("preferences").close();
     await wait(()=>!$("cliSecret")&&!secret.value,"key cleared");
     assert(!JSON.stringify(localStorage).includes("qa-cli-isolation-812"),"localStorage");
     for(const [button,dialog] of [["history","historyDialog"],["connect","importDialog"],["studioNav","studioDialog"]]){
       $(button).click();await wait(()=>$(dialog).open,button);
       if(button==="studioNav")await wait(()=>$("labPreview")?.childElementCount>0,"preview");
       if(button==="history")await wait(()=>$("recent").querySelector("button"),"history");
       await sleep(70);check();$(dialog).close();await sleep(80);
     }
     $("chatNav").click();check();$("home").click();check();
     assert(id===current.id,"economics");
   }
   q.views="home,chat,studio,data,history,settings,CLI";q.lang="tr/en";
   if(screen==="data-mobile")$("connect").click();
   if(screen==="history")$("history").click();
   if(screen.startsWith("cli")){
     $("prefs").click();
     if(screen.endsWith("mobile")){select("language","en");select("theme","light");}
     $("providerTab").click();await wait(()=>$("cliSecret"),"CLI");
     $("cliBox").open=true;$("cliBox").scrollIntoView({block:"start"});
     assert($("cliArea").textContent.includes(en?"unverified":"doğrulanmadı"),"truth");
   }
   await sleep(600);for(const a of document.getAnimations())if(a.effect.getTiming().iterations!==Infinity)a.finish();
   check();q.ok=true;
 }catch(e){q.error=String(e);q.stack=e.stack?.slice(0,190);}
 out.textContent=JSON.stringify(q);parent.document.body.append(out);
})();
