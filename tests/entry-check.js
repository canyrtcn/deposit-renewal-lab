"use strict";
(async()=>{
  const out=parent.document.createElement("output");out.id="qa-result";out.hidden=true;
  const mode=new URL(parent.location.href).searchParams.get("mode"),report={mode,width:innerWidth};
  try{
    for(let i=0;i<300&&(!current||!curveData);i++)await new Promise(resolve=>setTimeout(resolve,25));
    if(!current||!en||root.dataset.theme!=="light"||location.hash||!config.offline)throw Error("routing");
    if($("demoBadge")||document.body.classList.contains("fullscreen"))throw Error("launch");
    if($("baseChoice").textContent!=="38%")throw Error("example");
    $("howOpen").click();
    if(!$("howDialog").open||$("howDialog").querySelectorAll(".link").length!==5)throw Error("help");
    if(mode==="workspace-entry")$("howDialog").close();
    const s=await api("ai/status");
    if(!s.offline||Object.keys(s.bridges).length)throw Error("provider access");
    await new Promise(resolve=>setTimeout(resolve,400));
    for(const a of document.getAnimations())if(a.effect.getTiming().iterations!==Infinity)a.finish();
    report.overflow=root.scrollWidth-root.clientWidth;
    report.ok=report.overflow===0;report.offline=true;
  }catch(e){report.error=String(e);}
  out.textContent=JSON.stringify(report);parent.document.body.append(out);
})();
