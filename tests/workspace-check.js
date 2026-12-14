"use strict";
(async()=>{
  const mode=new URL(parent.location.href).searchParams.get("mode");
  const out=parent.document.createElement("output");
  out.id="qa-result";out.hidden=true;
  const report={mode,width:innerWidth};
  const assert=(ok,msg)=>{if(!ok)throw Error(msg);};
  const sleep=ms=>new Promise(r=>setTimeout(r,ms));
  async function until(test,reason){
    for(let i=0;i<300;i++){if(test())return;await sleep(25);}
    throw Error(reason);
  }
  const select=(id,v)=>{$(id).value=v;$(id).dispatchEvent(new Event("change",{bubbles:true}));};
  function check(){
    const n=document.documentElement;
    report.overflow=Math.max(report.overflow||0,n.scrollWidth-n.clientWidth);
    for(const d of document.querySelectorAll("dialog[open]"))assert(d.scrollWidth===d.clientWidth,"dialog overflow");
    assert(!report.overflow,"overflow");
  }
  try{
    await until(()=>current&&$("flowChart").querySelector("svg"),"initial");
    const original=current.id;
    assert(root.dataset.theme==="dark" && en,"default");
    report.reduced=matchMedia("(prefers-reduced-motion: reduce)").matches;
    const motion=()=>getComputedStyle(document.getElementById("flowChart").querySelector("svg")).animationName;
    assert(report.reduced&&motion()==="reveal","motion");
    check();
    $("prefs").click();
    select("language","tr");assert($("baseChoice").textContent==="%38","TR");
    select("theme","light");select("language","en");
    assert($("premium").textContent==="96,438.36 TRY"&&$("baseChoice").textContent==="38%"&&
      $("flowChart").textContent.includes("Renewed")&&current.id===original,"locale "+$("premium").textContent);
    assert($("language").value==="en"&&root.dataset.theme==="light","appearance state");
    $("flowChoice").firstElementChild.click();
    assert($("flowChart").textContent.includes("Shortfall")&&$("flowChart").textContent.includes("15m TRY"),"flow gap");
    $("flowChoice").children[1].click();
    assert(!$("flowChart").textContent.includes("Shortfall"),"flow restored");
    $("quiet").click();assert(motion()==="none","quiet");$("quiet").click();check();
    assert(motion()==="reveal","restore");
    assert($("theme").selectedOptions[0].text==="Light","light theme");
    $("providerTab").click();
    await until(()=>$("aiEndpoint").value,"connections");
    assert($("backend").options.length===8,"providers");check();
    report.connectionOptions=$("backend").options.length;
    if(mode==="settings"){
      select("backend","custom");
      $("aiEndpoint").value="http://127.0.0.1:9123/v1";
      $("aiModel").value="fixture";$("aiKey").value="local-probe-value";
      $("testAI").click();
      await until(()=>$("testResults").children.length===3,"probe "+$("aiState").textContent);
      assert($("testResults").querySelectorAll(".success").length===3 && !$("aiKey").value &&
        !JSON.stringify(localStorage).includes("local-probe-value"),"probe results");
      $("preferences").close();
      $("prompt").value="Compare offers";$("sendChat").click();
      await until(()=>!job&&thread.items.length,"provider tool");
      const item=thread.items[0];
      assert(!item.fallback&&!item.error&&item.result?.premium==="96438.36"&&
        item.done?.stats.used===4&&item.done.stats.tokens===48,"provider tool result");
      report.provider="mock 3/3 + live local Decimal tool";
      $("aiSettings").click();
      await until(()=>$("testResults").querySelectorAll(".success").length===3,"test history");
    }else{
      $("preferences").close();
      if(mode==="light"){
        const end=$("end").value;
        $("end").value=$("start").value;
        $("end").dispatchEvent(new Event("input",{bubbles:true}));
        $("run").click();
        await until(()=>!$("error").hidden,"error feedback");
        assert($("error").textContent.includes("Maturity"),"English error "+$("error").textContent);
        $("end").value=end;$("run").click();
        await until(()=>current&&$("error").hidden,"restore after error");
        report.localizedError=true;
        const handle=await api("ai/configure",{provider:"custom",endpoint:"http://127.0.0.1:9123/v1",model:"stream-check"});
        connections.set("custom",handle);updateSources("custom");
        let partial=false;
        const listener=new MutationObserver(()=>{
          if($("chatLog").textContent.includes("13 characters")&&job){
            partial=true;listener.disconnect();$("stopChat").click();
          }
        });
        listener.observe($("chatLog"),{subtree:true,childList:true});
        $("prompt").value="slow example";$("sendChat").click();
        await until(()=>!job,"cancel");
        assert(partial&&$("chatLog").textContent.includes("Stopped.")&&!$("chatLog").textContent.includes("One sentence.")&&!$("chatLog").textContent.includes("Never shown"),"stopped "+$("chatLog").textContent);
        report.stream="progress + abort, unverified text withheld";
        await api("ai/disconnect",{handle:handle.handle});connections.clear();updateSources();startThread();
      }
      $("ask").click();
      await until(()=>!$("reviewResult").hidden,"review");
      assert($("reviewFacts").textContent.includes("56%"),"review locale");
      assert(!$("reviewFacts").textContent.match(/[ıİğĞçÇşŞüÜöÖ]/),"translation "+$("reviewFacts").textContent);
      clearReview();
      $("prefs").click();
      if(mode!=="light"){select("language","tr");select("theme","dark");}
      $("preferences").close();
      assert(current.id===original,"same hash");
      if(mode!=="light")assert($("premium").textContent==="96.438,36 TL"&&root.dataset.theme==="dark","back to TR");
      report.hash=original.slice(0,12);
      if(mode==="chat"||mode==="mobile-chat"){
        $("chatNav").click();
        $("follow").lastChild.click();
        await until(()=>!job&&thread.items.length,"chat");
        const result=thread.items[0].result;
        assert(result?.protected===null && result.rows[2].gap==="2000000.00","stress "+JSON.stringify(thread.items[0]));
        report.gap=result.rows[2].gap;
        $("newChat").click();$("chatHistory").click();
        $("threads").lastChild.click();
        assert($("chatLog").textContent.includes("2.000.000,00"),"history");
      }
    }
    // Headless virtual time does not advance compositor animations consistently.
    // Wait until layout is committed, then capture the final state of finite transitions.
    await sleep(800);
    for(const a of document.getAnimations())if(a.effect.getTiming().iterations!==Infinity)a.finish();
    await sleep(80);
    check();report.ok=true;
  }catch(e){report.error=String(e)+" "+$("error").textContent+" "+$("aiState").textContent;}
  out.textContent=JSON.stringify(report);
  parent.document.body.append(out);
})();
