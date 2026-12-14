"use strict";
(async()=>{
  const mode=new URL(parent.location.href).searchParams.get("mode");
  const out=parent.document.createElement("output");out.id="qa-result";out.hidden=true;
  const report={mode,width:innerWidth,overflow:0},modal=$("studioDialog");
  const assert=(ok,msg)=>{if(!ok)throw Error(msg);};
  const sleep=ms=>new Promise(r=>setTimeout(r,ms));
  async function until(fn,msg){
    for(let i=0;i<270;i++){if(fn())return;await sleep(25);}
    throw Error(msg+" "+($("labStatus")?.innerText||""));
  }
  const select=(id,v)=>{$(id).value=v;$(id).dispatchEvent(new Event("change",{bubbles:true}));};
  const type=(id,v)=>{$(id).value=v;$(id).dispatchEvent(new Event("input",{bubbles:true}));};
  const check=()=>{
    for(const node of document.querySelectorAll("html,dialog[open],#insights,.labPreview,.labBlock,.toolPanel,.labFrame,#chatLog,.approval")){
      if(node.clientWidth){
        report.overflow=Math.max(report.overflow,node.scrollWidth-node.clientWidth);
        assert(!report.overflow,"width "+(node.id||node.className)+" "+node.scrollWidth+"/"+node.clientWidth);
      }
    }
  };
  try{
    await until(()=>current&&curveData?.cross,"load");
    const id=current.id,trMode=mode.endsWith("-tr");
    $("prefs").click();select("language",trMode?"tr":"en");select("theme",trMode?"dark":"light");$("preferences").close();
    await sleep(450);
    for(const a of document.body.getAnimations())a.finish();
    const canvas=trMode?"rgb(16, 26, 25)":"rgb(243, 245, 242)";
    assert(getComputedStyle(document.body).backgroundColor===canvas,"theme "+getComputedStyle(document.body).backgroundColor);
    $("studioNav").click();await until(()=>$("labPreview")?.querySelector(".labLine"),"studio");
    assert(getComputedStyle(modal).backgroundColor===canvas&&modal.textContent.includes("Σ"),"studio color and legend");
    check();modal.close();
    for(const key of ["gap","loss","heat"]){
      const tab=document.querySelector('[data-chart="'+key+'"]');tab.click();check();
      if(key==="loss"){
        const prior=$("insights").querySelector(".capChart h3").textContent;
        $("flowChoice").lastElementChild.click();
        assert(prior!==$("insights").querySelector(".capChart h3").textContent,"loss chart update");
        $("flowChoice").children[1].click();
      }
      const hint=document.querySelector('[data-chart="'+key+'"]').nextElementSibling;
      hint.focus();
      assert($("hintBubble").matches(":popover-open")&&$("hintBubble").textContent.length>25,"context");
      hint.blur();
    }
    $("methods").click();check();assert($("resource").querySelectorAll("code").length>=5,"method");$("resource").close();
    $("reports").click();check();
    const exported={},original=URL.createObjectURL;
    URL.createObjectURL=blob=>{exported[blob.type.split(";")[0]]=blob;return original.call(URL,blob);};
    HTMLAnchorElement.prototype.click=function(){};
    document.querySelectorAll("[data-export]").forEach(b=>b.click());
    const csv=await exported["text/csv"].text(),json=JSON.parse(await exported["application/json"].text()),html=await exported["text/html"].text();
    assert(json.rows.length===9&&csv.trim().split("\n").length===10&&csv.includes("TermCostTRY"),"table");
    assert(json.rows[1].TermCostTRY===current.decision.results.base.outcomes[1].period_cost&&json.decision===current.decision.decision_sha256,"parity");
    assert(html.includes(json.decision)&&!html.includes("<script")&&html.includes("<table>"),"html");
    select("reportScope","joint");document.querySelector('[data-export="json"]').click();
    assert(JSON.parse(await exported["application/json"].text()).rows.length===3,"scope");
    report.exports="HTML/CSV/JSON 9/3";$("resource").close();
    $("openQuick").click();
    await until(()=>$("quickOutput").dataset.state==="ok","quick");check();
    type("q-exit","60");await until(()=>$("quickOutput").dataset.state==="ok","edit");
    assert($("q-retention").value==="40","linked");type("q-exit","70");
    await until(()=>$("quickOutput").dataset.state==="ok","recalc");
    assert($("quickOutput").textContent.includes(trMode?"3.761.095,89":"3,761,095.89"),"manual parity "+$("quickOutput").innerText);
    report.manual="70/30";
    if(!mode.startsWith("quick")){
      $("resource").close();$("chatNav").click();
      await send("Set alpha=0.01 beta=0.98");
      assert(thread.items.at(-1).result?.spec?.beta==="0.98"&&$("chatLog").querySelector(".approval")&&id===current.id,"draft "+JSON.stringify(thread.items.at(-1)).slice(0,220));
      report.approval=true;check();
      if(mode.startsWith("power"))$("reports").click();
      if(mode==="impact-tr"){setView(false);document.querySelector('[data-chart="loss"]').click();$("insights").scrollIntoView({block:"center"});}
      if(mode.startsWith("catalog")){
        $("aiSettings").click();await until(()=>statusAI,"settings");select("backend","go");
        await until(()=>$("remoteModels").options.length===2,"catalog");
        assert($("endpointLabel").hidden&&$("manualModel").hidden&&!$("aiOptions").open,"simplified");
        assert(![$("aiCalls"),$("aiTime"),$("aiLimit")].some(n=>n.value),"off");
        select("remoteModels","sandbox-model");type("aiKey","local-probe-value");
        $("testAI").click();await until(()=>!$("aiFields").disabled,"probe");
        assert(connections.get("go")?.model==="sandbox-model"&&testReport?.schema==="ok","probe "+$("aiState").textContent);
        assert(!JSON.stringify(localStorage).includes("local-probe-value")&&!$("aiKey").value,"secret");
        select("remoteModels","sandbox-chat");
        assert(!$("testResults").children.length,"stale results");
        $("testAI").click();await until(()=>!$("aiFields").disabled,"native probe");
        assert(testReport?.chat==="ok"&&testReport.tool==="go_choice"&&testReport.schema==="ok","safe 400");
        assert($("aiState").classList.contains("warn")&&
          $("testResults").textContent.includes(mode==="catalog-tr"?"araç seçimi":"tool selection"),"localized reason");
        assert(!document.body.innerText.includes("private-marker"),"error leakage");
        const box=$("testResults").getBoundingClientRect(),panel=$("preferences").getBoundingClientRect();
        assert(box.top>=panel.top-1&&box.bottom<=panel.bottom+1,"result cards visible");
        report.models="2 mock models, 6 probes, sanitized HTTP 400";
      }
    }
    await sleep(500);
    for(const a of document.getAnimations())if(a.effect.getTiming().iterations!==Infinity)a.finish();
    await sleep(100);check();report.ok=true;
  }catch(e){report.error=String(e);report.stack=e.stack?.slice(0,180);}
  out.textContent=JSON.stringify(report);parent.document.body.append(out);
})();
