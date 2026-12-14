(async () => {
  const get = id => document.getElementById(id);
  const assert = (ok, name) => { if (!ok) throw new Error(name); };
  const wait = async (ok, name) => {
    const deadline = performance.now() + 15000;
    while(performance.now() < deadline){
      if(ok())return;
      await new Promise(done=>setTimeout(done,4));
    }
    throw Error(name+" / "+get("error").textContent+" / "+get("importError").textContent);
  };
  const click = id => get(id).click();
  const value = id => get(id).textContent;
  const bounds = elem=>elem.getBoundingClientRect();
  const fresh = () => !get("report").classList.contains("pending");
  const choose = (id, option) => {
    get(id).value=option;
    get(id).dispatchEvent(new Event("change",{bubbles:true}));
  };
  const ask = async () => {
    click("ask");
    await wait(()=>!get("reviewResult").hidden,"explanation");
    assert(document.documentElement.scrollWidth===document.documentElement.clientWidth,"review overflow");
  };
  const attachMarket = async (raw,when) => {
    click("marketOpen");
    const data=new DataTransfer();
    data.items.add(new File([raw],"context.csv",{type:"text/csv"}));
    get("marketFile").files=data.files;
    get("marketAsOf").value=when;
    assert(get("marketDialog").scrollWidth===get("marketDialog").clientWidth,"market dialog overflow");
    click("marketApply");
    await wait(()=>!get("marketDialog").open||!get("marketError").hidden,"market");
    assert(get("marketError").hidden,"market import "+value("marketError"));
    await wait(()=>!get("marketFile").value && !get("marketInput").disabled,"market cleanup");
  };
  const result={width:innerWidth};
  try {
    await wait(()=>current&&$("language").value==="en","English default");
    $("language").value="tr";$("language").dispatchEvent(new Event("change"));
    await wait(()=>value("baseChoice")==="%38","initial");
    result.overflow=document.documentElement.scrollWidth-document.documentElement.clientWidth;
    result.columns=bounds(get("report")).right<=bounds(document.querySelector("aside")).left?2:1;
    result.initial=[value("baseChoice"),value("protectedChoice"),value("premium")];
    assert(result.initial.join("/")==="%38/%40/96.438,36 TL","choices");
    assert(get("offers").children.length===3 && !get("save").disabled,"rows");
    const exportTarget=()=>{
      const saved=HTMLAnchorElement.prototype.click;
      let target;
      HTMLAnchorElement.prototype.click=function(){target=this;};
      try {click("download");} finally {HTMLAnchorElement.prototype.click=saved;}
      assert(target?.download.endsWith(".json"),"host export name");
      return target;
    };
    assert(exportTarget().protocol==="blob:","preview file");
    const write=Storage.prototype.setItem;
    try {
      Storage.prototype.setItem=()=>{throw new Error("disabled");};
      assert(!await host.writeMappings([]),"storage unavailable");
    } finally {Storage.prototype.setItem=write;}
    await ask();
    assert(value("reviewFacts").includes("%112") && value("reviewFacts").includes("%56") &&
      value("reviewFacts").includes("10.000.000,00 TL") && value("reviewMode")==="Yerel şablon","thresholds");
    assert(get("reviewFacts").childElementCount===7,"evidence count");
    choose("question","stress");
    assert(get("providerLabel").hidden===(innerWidth!==1440),"operator policy");
    if(innerWidth===1440)click("provider");
    await ask();
    if(innerWidth===1440)assert(value("reviewMode")==="Yerel şablona dönüldü" &&
      value("reviewMessage").includes("kesildi"),"fallback reason");
    else assert(value("reviewMode")==="Yerel şablon","offline");
    assert(value("reviewSummary").includes("elendi"),"stress");
    result.mode=value("reviewMode");
    const auditBox=get("reviewAudit").parentElement;
    auditBox.open=true;
    assert(value("reviewAudit").includes("1200 / 250 token") &&
      value("reviewAudit").includes(innerWidth===1440?"2 / 3":"0 / 0") &&
      value("reviewAudit").includes("Sonuç SHA-256"),"quota evidence");
    const overflow=()=>document.documentElement.scrollWidth-document.documentElement.clientWidth;
    result.auditOverflow=overflow();
    assert(!result.auditOverflow,"audit overflow");
    auditBox.open=false;
    get("stressCompare").open=true;
    assert(get("scenarioMatrix").childElementCount===3 && value("scenarioMatrix").includes("Bilgi amaçlı") &&
      value("scenarioMatrix").includes("10.000.000 TL açık") && value("scenarioMatrix").includes("Elendi"),"stress matrix");
    result.stressOverflow=overflow();
    assert(!result.stressOverflow,"stress overflow");
    get("stressCompare").open=false;
    choose("question","capacity");choose("reviewOffer","s1");await ask();
    assert(value("reviewFacts").includes("15.000.000,00 TL"),"offer evidence");
    choose("question","draft");await ask();
    assert(get("approve").disabled && value("diff").includes("20.000.000,00 TL") &&
        value("diff").includes("18.000.000,00 TL"),"draft diff");
    click("discard");
    assert(get("draft").hidden && value("protectedChoice")==="%40","dismiss");
    await ask();
    click("confirmDraft");click("approve");
    await wait(()=>!get("parentRecord").hidden && value("notice").includes("ayrı kaydedildi"),"approved");
    assert(value("protectedChoice")==="Seçim yok" && get("tabs").children.length===4,"new run");
    assert(get("scenarioMatrix").childElementCount===4 && value("evidence").includes("Taslak olayı SHA-256"),"lineage");
    get("auditPanel").open=true;
    await wait(()=>value("auditState").includes("1 olay doğrulandı") && value("auditEvents").includes("onaylandı"),"approved log");
    get("auditEvents").querySelector("details").open=true;
    result.historyOverflow=overflow();
    assert(value("auditEvents").includes("Fark SHA-256") && !result.historyOverflow,"child history");
    click("parentRecord");
    await wait(()=>value("protectedChoice")==="%40" && get("parentRecord").hidden,"old decision");
    assert(!get("auditPanel").open && !value("auditEvents"),"history reset");
    get("auditPanel").open=true;
    await wait(()=>get("auditEvents").childElementCount===5 && !get("auditPager").hidden,"audit paging");
    assert(value("auditEvents").includes("Onaylı taslak") && value("auditEvents").includes("Türev karar"),"reverse link");
    get("auditPager").lastElementChild.click();
    await wait(()=>get("auditEvents").childElementCount>0 && value("auditPager").includes("Sayfa 2"),"next history");
    get("auditPanel").open=false;
    result.audit="quota, stress matrix, approval, paging, isolation";
    await ask();
    assert(value("reviewFacts").includes("%56"),"saved review");
    result.review="thresholds, stress, diff, discard, approve, restore";
    click("reset");await wait(()=>fresh() && !get("settings").disabled,"editable");
    get("tabs").children[1].click();
    assert(value("view").includes("Birleşik"),"tab");
    get("profile").value="B";
    for(const event of ["input","change"])get("profile").dispatchEvent(new Event(event,{bubbles:true}));
    assert(get("save").disabled && get("download").disabled,"stale guard");
    assert(get("reviewControls").disabled && get("reviewResult").hidden,"stale explanation");
    click("run");
    await wait(()=>fresh() && value("baseChoice")==="%40","profile B");
    assert(value("protectedChoice")==="Seçim yok","B stress");
    click("reset");
    await wait(()=>fresh() && value("baseChoice")==="%38","reset");
    click("s-severe");click("run");
    await wait(()=>fresh() && value("protectedChoice")==="Seçim yok","severe");
    click("reset");
    await wait(()=>fresh() && value("protectedChoice")==="%40","reset 2");
    click("save");
    await wait(()=>value("notice").includes("SQLite"),"save");
    click("history");
    await wait(()=>get("recent").querySelector("button"),"history");
    get("recent").querySelector("button").click();
    await wait(()=>get("settings").disabled && !get("historyDialog").open,"read-only");
    assert(get("save").disabled && !get("download").disabled,"export available");
    const file=exportTarget();
    assert(file.origin===location.origin && file.pathname.endsWith("/export"),"saved file");
    const downloaded=await (await fetch(file.href)).json();
    assert(downloaded.id===current.id,"export identity");
    result.host="preview, saved export, no storage";
    result.saveHistory=true;
    click("reset");
    await wait(fresh,"reset 3");
    click("connect");
    document.querySelector('[data-kind="paste"]').click();
    click("pasteExample"); click("inspect");
    await wait(()=>!get("mapping").hidden,"map");
    result.dialogOverflow=get("importDialog").scrollWidth-get("importDialog").clientWidth;
    assert(!result.dialogOverflow,"dialog overflow");
    click("apply");
    await wait(()=>!get("importError").hidden,"confirmation error");
    click("dataOk");click("remember");get("presetName").value="QA";click("apply");
    await wait(()=>!get("importDialog").open && value("sourceTag")==="JSON","apply");
    assert(localStorage.getItem("drl.mappings.v1").includes("QA"),"saved mapping");
    result.mapping=true;
    await wait(()=>!get("paste").value,"dialog cleanup");
    click("connect");
    const records=["group,principal,offer,rate,retention"];
    for(let i=0;i<30;i++)for(let j=0;j<12;j++)records.push("g"+i+",100,a"+j+",0.38,0.8");
    const files=new DataTransfer();
    files.items.add(new File([records.join("\n")],"qa.csv",{type:"text/csv"}));
    get("file").files=files.files; get("delimiter").value=","; click("inspect");
    await wait(()=>!get("mapping").hidden && value("rowCount").includes("360"),"csv");
    click("dataOk"); click("apply");
    await wait(()=>!get("importDialog").open && value("sourceTag")==="CSV","apply csv");
    const count=()=>get("offers").childElementCount;
    result.first=count();
    get("offerPages").lastElementChild.click();
    result.last=count();
    assert(result.first===10 && result.last===2 && value("evidence").includes("Grup sayısı30"),"paging");
    if(innerWidth===1440){
      click("connect");
      const parts=["group,principal,offer,rate,retention\n"];
      for(let b=0;b<40;b++){
        let chunk="";
        for(let i=b*1000;i<(b+1)*1000;i++){
          for(let j=0;j<3;j++)chunk+="g"+i+",2500,a"+j+",0.38,0.8\n";
        }
        parts.push(chunk);
      }
      const large=new DataTransfer();
      large.items.add(new File(parts,"large.csv",{type:"text/csv"}));
      get("file").files=large.files; get("delimiter").value=","; click("inspect");
      await wait(()=>!get("mapping").hidden && value("rowCount").includes("120000"),"large CSV");
      click("dataOk");click("apply");
      await wait(()=>!get("importDialog").open && value("evidence").includes("Grup sayısı40000"),"large summary");
      assert(count()===3 && value("total").includes("100.000.000"),"summary DOM");
      result.large=[120000,40000,count()];
      await ask();
      assert(get("providerLabel").hidden && get("reviewFacts").childElementCount<=4,"large review");
      result.largeEvidence=get("reviewFacts").childElementCount;
      assert(value("evidence").includes("Kaynak sürümü") && value("reviewAudit").includes("Kaynak SHA-256"),"large trace");
    }
    click("reset"); await wait(()=>fresh() && value("sourceTag")==="Örnek veri","restore");
    const csv=await (await fetch("/test-market.csv")).text();
    click("marketOpen");
    choose("marketCode","BIST.TLREF");
    assert(get("marketMethod").options[1].disabled,"file-only TLREF");
    choose("marketCode","TP.TRYTAS.MT02");
    click("marketApply");
    await wait(()=>!get("marketError").hidden,"market missing file");
    assert(value("marketError").includes("CSV") && value("baseChoice")==="%38","market input rejected");
    get("marketDialog").close();
    await attachMarket(csv.split("\n").slice(0,2).join("\n"),"2026-12-12T10:00");
    assert(value("marketState").includes("Kapalı") && !value("marketNumbers").includes("bp") &&
        value("baseChoice")==="%38","stale market");
    await attachMarket(csv,"2026-12-10T14:29");
    assert(value("marketNumbers").includes("%44,9") && !value("marketNumbers").includes("%45,1"),"look ahead");
    await attachMarket(csv,"2026-12-10T14:30");
    assert(value("marketNumbers").includes("revizyon 1") && value("marketNumbers").includes("+32,57 bp"),"first release");
    await attachMarket(csv,"2026-12-12T10:00");
    assert(value("marketNumbers").includes("+22,57 bp") && value("marketNumbers").includes("revizyon 2")
      && value("marketState").includes("Sentetik") && value("marketTrace").includes("2026-12-11"),"market evidence");
    assert(get("providerLabel").hidden && value("baseChoice")==="%38","local market only");
    get("marketTrace").parentElement.open=true;
    assert(document.documentElement.scrollWidth===document.documentElement.clientWidth,"trace overflow");
    get("marketTrace").parentElement.open=false;
    await ask();
    assert(value("reviewFacts").includes("+22,57 bp") && value("reviewWarnings").includes("bileşik"),"market review");
    click("save");
    await wait(()=>value("notice").includes("SQLite"),"market save");
    assert(value("marketNumbers").includes("+22,57 bp"),"saved context");
    click("marketClear");await wait(()=>fresh() && value("marketState").includes("Kapalı"),"market remove");
    assert(!value("marketNumbers") && value("baseChoice")==="%38","independent result");
    await attachMarket(csv,"2026-12-12T10:00");
    result.market="stale closed, as_of, rev2, +22.57bp, AI, save, clear";
    await ask();
    window.scrollTo(0,0);
    // Report browser/system-added resources separately. Application API calls stay local.
    const external=performance.getEntriesByType("resource").filter(r=>/^https?:/.test(r.name)
      && new URL(r.name).origin!==location.origin);
    result.external=external.map(r=>[r.initiatorType,new URL(r.name).origin]);
    assert(!external.some(r=>r.initiatorType==="fetch"),"external fetch");
    result.ok=true;
  }catch(err){result.error=String(err);}
  const node=document.createElement("output");
  node.id="qa-result"; node.hidden=true; node.textContent=JSON.stringify(result);
  window.parent.document.body.append(node);
})();
