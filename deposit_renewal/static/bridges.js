"use strict";
Object.assign(errors,{
  cli_missing:["Resmî CLI bulunamadı.","Official CLI not found."],
  cli_access:["CLI yanıt vermedi. Sürüm ve yetkiyi resmî uygulamada denetleyin.","No CLI response. Check version and permissions in the official app."],
  cli_topic:["Bu köprü için bir finansal araç veya desteklenen kavram seçin.","Choose a financial tool or a supported concept for this bridge."]
});
function renderBridges(){
  if(!$("preferences").open||$("connections").hidden)return;
  put("cliTitle",tr("Yerel CLI köprüleri","Local CLI bridges"));
  const box=$("cliArea");box.replaceChildren();
  if(statusAI.offline){box.append(el("p",errText("offline")));return;}
  box.append(el("p",tr("Yalnız sentetik kararlarda, sabit görev tanımı veya kavram adı gönderilir. Araç testi, yerel işlem için JSON önerisini denetler. Test üç çağrıya kadar ücret veya kota kullanabilir.",
    "Only a fixed task or concept name is sent for sample decisions. The tool probe checks a JSON proposal for local execution. Testing may consume up to three paid or metered calls."),"help"));
  for(const id of ["agy","claude_cli"]){
    const info=statusAI.bridges?.[id],agy=id==="agy",c=connections.get(id);
    const block=el("section",undefined,"labBlock"),state=el("p",undefined,"help");
    block.append(labRow(brands[id],info?.installed?tr("Kurulu","Installed"):errText("cli_missing")),
      el("p",agy?tr("Google oturumunu yalnız resmî agy içinde açın. ACP varsayılan modeli kullanır. Dosya, terminal ve izin istekleri reddedilir.",
        "Sign in only through the official agy CLI. ACP uses its default model. File, terminal and permission requests are denied."):
        tr("Kendi Anthropic API anahtarınızla çalışır. Claude.ai abonelik oturumunu kullanmaz. Yerleşik araçlar kapalıdır.",
           "Uses your Anthropic API key. No Claude.ai subscription session. Built-in tools are disabled."),"help"));
    const model=el("input"),key=el("input");
    if(!agy){
      key.type="password";key.autocomplete="off";key.maxLength=2048;key.id="cliSecret";
      key.placeholder=tr("Anthropic API anahtarı","Anthropic API key");
      model.placeholder=tr("Model kimliği","Model ID");model.maxLength=120;model.value=c?.model||"";
      for(const x of [model,key]){x.setAttribute("aria-label",x.placeholder);block.append(x);}
    }
    const confirm=el("label",tr("Dış CLI çağrılarına izin veriyorum.","Allow external CLI calls."),"check"),tick=el("input");
    tick.type="checkbox";confirm.prepend(tick);
    const actions=el("div",undefined,"labActions");
    const add=labButton(tr("Oturuma ekle","Add to session"),async()=>{
      if(!tick.checked)return;
      try{
        add.disabled=true;
        const request=api("ai/bridge",{confirmed:true,provider:id,key:key.value,model:agy?"acp-default":model.value.trim(),
          calls:Math.min(12,Number($("aiCalls").value))||null,timeout:Number($("aiTime").value)||null,output:Number($("aiLimit").value)||null});
        key.value="";
        connections.set(id,await request);updateSources(id);renderBridges();
      }catch(e){state.textContent=errText(e.message);add.disabled=false;}
    });
    add.disabled=true;tick.onchange=()=>{add.disabled=!tick.checked||!info?.installed;};
    const probe=labButton(tr("Bağlantıyı test et","Test connection"),async()=>{
      try{
        probe.disabled=true;state.textContent=tr("Denetleniyor…","Checking…");
        const result=await api("ai/test",{handle:c.handle});
        Object.assign(c,result.stats);c.report=result.results;showUsage();renderBridges();
      }catch(e){state.textContent=errText(e.message);probe.disabled=false;}
    });
    const drop=labButton(tr("Kaldır","Remove"),async()=>{
      try{await api("ai/disconnect",{handle:c.handle});connections.delete(id);updateSources();renderBridges();}
      catch(e){state.textContent=errText(e.message);}
    });
    probe.disabled=drop.disabled=!c;
    state.textContent=c?.report?["chat","tool","schema"].map((k,i)=>[tr("Sohbet","Chat"),tr("Araç","Tool"),"JSON"][i]+" · "+errText(c.report[k]||"skipped")).join(" / "):
      (c?tr("Oturuma eklendi · ","Added to session · "):"")+tr("Canlı bağlantı doğrulanmadı","Live connection unverified");
    actions.append(add,probe,drop);block.append(confirm,actions,state);box.append(block);
  }
}
function clearKeys(){
  $("aiKey").value="";
  if($("cliSecret"))$("cliSecret").value="";
  $("cliArea").replaceChildren();
}
$("preferences").addEventListener("close",clearKeys);
new MutationObserver(()=>{if(!$("preferences").open)clearKeys();}).observe($("preferences"),{attributes:true,attributeFilter:["open"]});
$("preferences").addEventListener("change",e=>{if(e.target.id==="language"&&statusAI)renderBridges();});
