(async()=>{
  const get=id=>document.getElementById(id);
  const assert=(test,label)=>{if(!test)throw Error(label);};
  const wait=async(ok,label)=>{
    const deadline=performance.now()+15000;
    while(performance.now()<deadline){
      if(ok())return;
      await new Promise(done=>setTimeout(done,4));
    }
    throw Error(label);
  };
  const result={width:innerWidth};
  try{
    await wait(()=>current&&$("language").value==="en","English default");
    $("language").value="tr";$("language").dispatchEvent(new Event("change"));
    await wait(()=>get("baseChoice").textContent==="%38","dashboard");
    result.columns=get("report").getBoundingClientRect().right<=document.querySelector("aside").getBoundingClientRect().left?2:1;
    result.overflow=document.documentElement.scrollWidth-document.documentElement.clientWidth;
    if(config.offline){
      get("marketOpen").click();
      assert(get("marketMethod").options[1].disabled,"offline EVDS");
      assert(!config.sources.length,"demo aliases");
      result.demo="offline EVDS disabled";
    }else{
      assert(get("importDialog").open && get("alias").value==="treasury","alias");
      assert(get("profile").value==="custom" && get("p-institution").value==="Örnek","profile");
      assert(!performance.getEntriesByType("resource").some(x=>x.name.includes("/sources/read")),"no auto read");
      document.querySelector('[data-kind="paste"]').click();
      get("pasteExample").click();
      get("inspect").click();
      await wait(()=>!get("mapping").hidden,"import");
      get("remember").click();
      get("presetName").value="Test TR";
      get("dataOk").click();
      get("apply").click();
      await wait(()=>!get("importDialog").open,"apply");
      assert(host.readMappings()[0].name==="Test TR" && !localStorage.getItem("drl.mappings.v1"),"shared");
      const cfg=await api("config");
      assert(cfg.mappings[0].name==="Test TR","persisted");
      result.workspace="profile, alias, explicit read only, persisted mapping";
    }
    let file;
    const embedded=makeHost({
      transport:async(path,opts)=>{
        assert(path==="/api/health" && opts.mode==="same-origin" && opts.redirect==="error","transport");
        return fetch(path,opts);
      },
      deliver:(name,data)=>{file=[name,data];}
    });
    assert((await embedded.request("health")).status==="ok","api");
    let denied=false;
    try{await embedded.request("../outside");}catch{denied=true;}
    assert(denied,"reject non-API");
    embedded.exportDecision({id:"123456789012345"});
    assert(file[0]==="decision-123456789012.json" && file[1].id==="123456789012345","delivery");
    result.host="injected transport and delivery";
    result.ok=true;
  }catch(e){result.error=String(e);}
  const o=document.createElement("output");
  o.id="qa-result";o.hidden=true;o.textContent=JSON.stringify(result);
  window.parent.document.body.append(o);
})();
