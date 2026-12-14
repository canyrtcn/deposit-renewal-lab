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
  const qa=async(key)=>{
    select("toolPicker",key);$("sendChat").click();await until(()=>!job,"response");
    const turn=thread.items.at(-1);
    assert(turn.result?.tool===key,key+" "+JSON.stringify(turn).slice(0,280));check();
    return turn.result;
  };
  try{
    await until(()=>current&&curveData?.cross,"analytics");
    const id=current.id;
    if(mode.endsWith("-en")||mode==="mobile-review"){
      $("prefs").click();select("theme","light");select("language","en");$("preferences").close();
      assert($("studioTitle").innerText==="Model Studio","en");
    }
    assert($("toolPicker").options.length===11,"catalog");
    for(const key of ["cross","heat","cap","cost"]){
      document.querySelector('[data-chart="'+key+'"]').click();check();
      assert($("insights").querySelector(({cross:".labLine",heat:".labHeat",cap:".labMeter",cost:".labLine"})[key]),key);
    }
    assert(matchMedia("(prefers-reduced-motion: reduce)").matches&&getComputedStyle(document.querySelector(".labLine")).animationName==="traceLine","motion");
    $("learnMode").click();assert(document.querySelectorAll("#insights li").length===4,"learning");
    check();report.charts=5;
    if(["analytics","mobile-learn"].includes(mode)){
      document.querySelector('[data-chart="'+(mode==="analytics"?"cross":"heat")+'"]').click();
      $("insights").scrollIntoView({block:"center"});
    }else{
      $("learnMode").click();$("studioNav").click();
      await until(()=>$("labPreview")?.querySelector(".labLine"),"studio");check();
      const prev=$("labPreview").textContent;
      type("lab-expression","share.__class__");
      await until(()=>$("labStatus").classList.contains("warn"),"AST block");
      assert($("labSubmit").disabled,"unsafe");
      type("lab-expression","share + alpha");type("lab-alpha","0.01");
      await until(()=>$("labPreview").querySelector(".labLine"),"preview");
      assert($("labPreview").textContent!==prev&&current.id===id,"immutable preview");
      assert($("labEquation").querySelectorAll("[title]").length>=3,"variable tips");check();
      $("lab-tab-policy").click();
      type("lab-jointFactor","6");
      await until(()=>$("labStatus").classList.contains("warn"),"policy block");
      type("lab-jointFactor","1");await until(()=>!$("labSubmit").disabled,"policy ok");check();
      $("lab-tab-edit").click();await until(()=>!$("labSubmit").disabled,"return");
      report.guards="AST + policy";
      if(mode!=="studio"&&mode!=="mobile-studio"){
        $("lab-tab-data").click();await until(()=>!$("labSubmit").disabled,"data");check();
        $("labExample").click();
        await until(()=>labState.history?.dates===30&&!$("labSubmit").disabled,"history");
        $("labSubmit").click();await until(()=>labDraft&&$("labPreview").querySelector(".approval"),"model");
        assert(labDraft.allowed&&labDraft.spec.family==="logistic"&&current.id===id,"model choice");
        report.charts=7;report.mae=labDraft.analysis.proposed.mae;
        const buttons=$("labPreview").querySelector(".approval");
        assert(buttons.querySelector('[data-action="approve"]').disabled,"approval lock");
        buttons.querySelector('[data-action="compare"]').click();
        await until(()=>buttons.querySelector(".labChanges"),"comparison");check();
        if(mode!=="calibration-en"){
          modal.close();await sleep(60);$("chatNav").click();
          for(const k of ["inspect_portfolio","analyze_market","calibrate_model","backtest_model","generate_report","propose_equation"])await qa(k);
          report.newTools=6;
          const last=$("chatLog").lastElementChild;
          assert(last.querySelector(".approval")&&last.querySelector(".labLine")&&last.querySelector("details"),"chat cards");
          if(mode==="versions"){
            last.querySelector(".approval input").click();
            last.querySelector('[data-action="approve"]').click();
            await until(()=>current.id!==id&&current.saved_utc,"approved");
            $("studioNav").click();await until(()=>$("lab-tab-log")&&labState?.revision===1,"v1");
            $("lab-tab-log").click();await until(()=>$("labRestoreCheck"),"restore");
            $("labRestoreCheck").click();$("labRollback").click();
            await until(()=>current.id===id&&current.saved_utc,"rolled back");
            $("studioNav").click();await until(()=>labState?.revision===2&&$("lab-tab-log"),"v2");
            $("lab-tab-log").click();await until(()=>$("labRollback"),"log");report.rollback="v2 = v0";
          }else{
            $("chatLog").scrollTop=mode==="mobile-review"?$("chatLog").scrollHeight:last.offsetTop-$("chatLog").offsetTop;
          }
        }
      }
    }
    await sleep(500);
    for(const a of document.getAnimations())if(a.effect.getTiming().iterations!==Infinity)a.finish();
    await sleep(100);check();report.ok=true;
  }catch(e){report.error=String(e);report.stack=e.stack?.slice(0,180);}
  out.textContent=JSON.stringify(report);parent.document.body.append(out);
})();
