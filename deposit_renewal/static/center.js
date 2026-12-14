"use strict";
const $=id=>document.getElementById(id),root=document.documentElement,tr=(a,b)=>root.lang==="en"?b:a;
const element=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;};
const paths={
 workspace:"M3 3h8v10H3zM15 3h6v5h-6zM15 12h6v9h-6zM3 17h8v4H3z",
 institution:"M2 9l10-6 10 6zM5 12v6m7-6v6m7-6v6M3 21h18",
 research:"M3 3v18h18M6 15l5-6 4 3 6-8M16 4h5v5",
 theme:"M21 13A9 9 0 0 1 11 3a9 9 0 1 0 10 10Z",
 motion:"M2 12h4l3-8 5 16 3-8h5", quit:"M12 2v10M6 5a9 9 0 1 0 12 0",
 arrow:"M3 12h17m-6-6 6 6-6 6",backup:"M4 13v7h16v-7M12 3v12m-5-5 5 5 5-5",
 check:"M3 3v6h6M4 8a9 9 0 1 1-1 7",diagnose:"M3 4h18v16H3zM5 12h3l2-4 4 8 2-4h3"
};
function svg(tag,attrs,parent){
  const n=document.createElementNS("http://www.w3.org/2000/svg",tag);
  for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);
  if(parent)parent.append(n);return n;
}
function ico(key){
  const icon=svg("svg",{viewBox:"0 0 24 24","aria-hidden":"true"});
  svg("path",{d:paths[key]},icon);return icon;
}
let token=location.hash.slice(1);
try{
  if(token)sessionStorage.setItem("drl.control",token);
  else token=sessionStorage.getItem("drl.control")||"";
}catch{}
history.replaceState(null,"",location.pathname);
let mode="workspace",statusData={},catalogData={},busy=false,plan=null,report=null,reportURL;
const prefsKey="drl.center.v2";
try{
  const p=JSON.parse(localStorage.getItem(prefsKey)||"{}");
  root.lang=p.lang==="tr"?"tr":"en";root.dataset.theme=p.light===false?"dark":"light";
  root.dataset.motion=p.quiet?"quiet":"full";
}catch{}
function modes(){
  return {
    workspace:[tr("Çalışma alanı","Workspace"),tr("Mevduat yenileme","Deposit renewal"),
      tr("Tekliflerin maliyetini, fonlama açığını ve stres sonuçlarını aynı kararda inceleyin.","Compare renewal offers and see whether replacement funding covers withdrawals under stress."),tr("Çalışma alanını aç","Open workspace")],
    institution:[tr("Kurum","Institution"),tr("Kurum ayarları","Institution setup"),
      tr("Kayıtlı bir profil, salt okunur kaynak ve eşleme seçin. Veriyi çalışma alanında inceleyip doğrulayın.","Choose a profile, read-only source and mapping. Review and confirm the data in your workspace."),tr("Kurumu aç","Open institution")],
    research:[tr("Araştırma","Research"),tr("Faiz geçişkenliği","Rate pass-through"),
      tr("Mevduat ve politika faizinin geçmişini ayrı bir deneyde inceleyin. Çalışma, yenileme kararını değiştirmez.","Study deposit and policy rate history in an isolated experiment. Renewal decisions stay unchanged."),tr("Deneyi çalıştır","Run study")]
  };
}
async function api(action,body={}){
  const res=await fetch("/control/"+action,{method:"POST",mode:"same-origin",redirect:"error",
    headers:{"Content-Type":"application/json","X-Control":token},body:JSON.stringify(body)});
  const result=await res.json();
  if(!res.ok||result.error)throw Error(result.error||action);
  return result;
}
function say(text,bad=false){$("message").textContent=text;$("message").className=bad?"bad":"";}
function failure(k){
  const generic=tr("İşlem tamamlanamadı. Girdileri ve tanılamayı kontrol edin.","Action failed. Check inputs and diagnostics.");
  return ({
    expired:tr("Oturum sona erdi. Başlatıcıyı yeniden açın.","Session expired. Reopen the launcher."),
    busy:tr("Bir işlem sürüyor.","An operation is running."),
    size:tr("Dosya boyutu izin verilen sınırı aştı.","File exceeds the allowed size."),
    research:tr("Araştırma durdu. NumPy, CSV biçimi ve kesim tarihini kontrol edin.","Study stopped. Check NumPy, CSV format and cutoff."),
    check:tr("Yayım veya imza doğrulanamadı. Sürüm değişmedi.","Release or signature unavailable. Version unchanged."),
    install:tr("Güncelleme tamamlanamadı. Tanılamayı ve yedeği denetleyin.","Update failed. Check diagnostics and backup."),
    import:tr("Ayar dosyasını, biçimi ve ad çakışmalarını denetleyin.","Check the settings file, format and duplicate names.")
  })[k]||generic;
}
function button(id,caption,fn){
  const n=element("button",caption);n.id=id;n.onclick=fn;return n;
}
function field(parent,id,label,values,initial){
  const box=element("label",label),n=element(Array.isArray(values)?"select":"input");n.id=id;
  if(Array.isArray(values))for(const x of values)n.add(new Option(...(Array.isArray(x)?x:[x,x])));
  else n.type=values;
  if(initial!=null)n.value=initial;
  box.append(n);parent.append(box);return n;
}
function settings(){
  const box=$("configure");box.replaceChildren();box.hidden=!["institution","research"].includes(mode);
  if(box.hidden)return;
  const fields=element("div",undefined,"fields");box.append(fields);
  if(mode==="institution"){
    const c=catalogData,last=c.last||{};
    field(fields,"profile",tr("Kurum profili","Profile"),c.profiles||["A"],last.profile||"A");
    field(fields,"source",tr("Veri kaynağı","Source"),[[tr("Dosya veya JSON","File or JSON"),""],...(c.aliases||[])],last.source||"");
    field(fields,"mapping",tr("Eşleme","Mapping"),[[tr("Otomatik","Automatic"),""],...(c.mappings||[])],last.mapping||"");
    field(fields,"port",tr("Port · 0 otomatik","Port · 0 automatic"),"number",0);
    const extra=element("details"),row=element("div",undefined,"fields");
    extra.append(element("summary",tr("Profil ve bağlantı dosyaları","Profile and connection files")),row);
    field(row,"kind",tr("Ayar türü","Settings file"),["profiles.json","mappings.json","sources.toml"]);
    field(row,"inputFile",tr("Dosya · 64 KiB","File · 64 KiB"),"file");
    const ok=element("label",tr("İçe aktarmayı onaylıyorum. sources.toml mevcut bağlantı listesini değiştirir.",
      "Approve import. sources.toml replaces the configured sources."),"check"),tick=element("input");
    tick.type="checkbox";ok.prepend(tick);
    const add=button("import",tr("İçe aktar","Import"),()=>perform("import"));
    add.disabled=true;tick.onchange=()=>{add.disabled=!tick.checked;};
    extra.append(ok,add);box.append(extra);
    const tools=element("div",undefined,"flex");tools.append(button("apiOnly",tr("Yalnız yerel API","Local API only"),()=>perform("api")));box.append(tools);
  }else{
    const source=field(fields,"studyInput",tr("Veri seti","Dataset"),[[tr("Paket içindeki TCMB örneği","Bundled CBRT sample"),"example"],[tr("Kendi CSV serilerim","My CSV series"),"csv"]]);
    const custom=element("div",undefined,"fields");custom.hidden=true;box.append(custom);
    source.onchange=()=>{custom.hidden=source.value!=="csv";};
    field(custom,"deposit",tr("Mevduat CSV","Deposit CSV"),"file");field(custom,"repo",tr("Politika CSV","Policy CSV"),"file");
    field(custom,"code",tr("Seri","Series"),["TP.TRYTAS.MT02","TP.TRY.MT02"]);
    field(custom,"through",tr("Son cuma","Last Friday"),"date","2026-12-04");
    field(custom,"as_of",tr("Kesim zamanı","As of"),"text","2026-12-12T23:10:31+03:00");
    box.append(element("p",tr("Örnek, son revizyonları içeren bir kesittir. Gerçek zamanlı tahmin başarısı ölçmez.",
      "The sample uses revised observations. It cannot measure live forecast accuracy.")));
  }
}
function instructions(){
  $("how").textContent=tr("Nasıl kullanılır","How to use");
  const steps=mode==="research"?[
    ["Veriyi seçin","Select a series","Paket içindeki TCMB örneğini veya iki haftalık CSV serisini kullanın.","Use the supplied CBRT data or two weekly CSV files."],
    ["Yayım zamanını kontrol edin","Check release times","Yalnız son sürüm varsa sonuç geçmişe dönüktür.","Latest-only observations support retrospective comparisons only."],
    ["Hataları karşılaştırın","Compare errors","Düşük MAE daha küçük ortalama mutlak hatayı gösterir.","Lower MAE means smaller absolute errors on average."]]:
    mode==="institution"?[
    ["Profili seçin","Choose a profile","Kurum limitlerini kontrol edin.","Review the applicable funding limits."],
    ["Kaynağı eşleyin","Map the source","Faiz biçimini, para birimini ve tarihleri doğrulayın.","Check rate units, currency and dates."],
    ["Veriyi inceleyin","Review the data","Kaynak yalnız çalışma alanında onayınızla okunur.","Start the read explicitly in the workspace."]]:[
    ["Veriyi kontrol edin","Review inputs","Örnek veriyle başlayın veya Veri bağla ile portföyünüzü seçin.","Start with the sample or select your portfolio in Connect data."],
    ["Teklifleri karşılaştırın","Compare offers","Birleşik stresi seçin. Kapasiteyi aşan teklifte açığı inceleyin.","Select Joint stress to see which offers leave a funding gap."],
    ["Kararı kaydedin","Save the decision","Aynı ekranda asistana bir soru sorun. Varsayımları kontrol edip kaydedin.","Ask a question beside the figures. Check assumptions before saving."]];
  $("steps").replaceChildren(...steps.map(([t,e,d,x])=>{
    const row=element("li");row.append(element("b",tr(t,e)),element("p",tr(d,x)));return row;
  }));
}
function statusView(){
  const s=statusData,live=!!s.url,active=modes()[s.mode]?.[0]||"API";
  const items=[[tr("Bağlantı","Connection"),live?tr("Yerel hizmet açık","Local service running"):tr("Durduruldu","Stopped")],
    [tr("Seçili model","Selected model"),s.active||(live?tr("Yerel finans motoru","Local finance engine"):"—")],
    [tr("Etkin mod","Active mode"),live?active:"—"],[tr("Sürüm","Version"),s.version?"v"+s.version:"—"]];
  $("health").replaceChildren(...items.map(([title,val],i)=>{
    const block=element("section",undefined,!i&&live?"online":"");block.append(element("small",title),element("b",val));return block;
  }));
  const link=$("reopen");link.hidden=!live;
  if(live){
    link.href=s.url+"/#"+new URLSearchParams({launch:s.mode,lang:root.lang,theme:root.dataset.theme,motion:root.dataset.motion});
    link.textContent=s.mode==="api"?s.url:tr("Etkin alanı aç","Open active workspace");
  }else link.removeAttribute("href");
  $("launch").hidden= !s.version||live||s.restart;
  $("launch").disabled=busy;
  $("stop").hidden=!live&&!(busy&&mode==="research");
  $("stop").textContent=busy?tr("İptal et","Cancel"):tr("Hizmeti durdur","Stop service");
  for(const k of ["check","backup","import","apiOnly","diagnose","quit","native"]){
    if($(k))$(k).disabled=(k==="import"&&!$("configure").querySelector("input[type=checkbox]").checked)||
      busy||(live||!!s.restart)&&!["diagnose","quit"].includes(k);
  }
  for(const btn of $("modes").children)btn.disabled=busy||live;
  $("fine").textContent=s.restart?tr("Güncelleme hazır. Çıkıp yeniden açın.","Update ready. Quit and reopen."):
    tr("Mod değiştirmek ve yedek almak için hizmeti durdurun. Kontrol merkezi kapatılırsa hizmet yaklaşık üç dakika sonra durur.",
       "Stop the service to switch modes or back up. Closing this center stops the service after about three minutes.");
}
function draw(){
  document.querySelector('meta[name="color-scheme"]').content="only "+root.dataset.theme;
  $("lang").value=root.lang;document.title=tr("Kontrol Merkezi","Control Center")+" · Deposit Renewal Lab";
  for(const [id,label] of [["theme",tr("Temayı değiştir","Switch theme")],["motion",tr("Hareketi azalt","Reduce motion")],["quit",tr("Çıkış","Quit")]]){
    const b=$(id);b.replaceChildren(ico(id));b.title=label;b.setAttribute("aria-label",label);
    if(id==="theme"){
      b.append(root.dataset.theme==="dark"?tr("Koyu","Dark"):tr("Açık","Light"));
      b.title=root.dataset.theme==="dark"?tr("Açık temaya geç","Switch to light mode"):tr("Koyu temaya geç","Switch to dark mode");
    }
    if(id==="quit")b.append(label);else b.setAttribute("aria-pressed",String(id==="theme"?root.dataset.theme==="light":root.dataset.motion==="quiet"));
  }
  const all=modes(),[,title,intro,cta]=all[mode];
  $("modes").replaceChildren(...Object.entries(all).map(([id,[label]])=>{
    const b=button("go-"+id,label,()=>{mode=id;$("result").hidden=true;say("");draw();});
    b.prepend(ico(id));b.setAttribute("aria-pressed",String(id===mode));return b;
  }));
  $("headline").textContent=title;$("intro").textContent=intro;$("launch").replaceChildren(cta,ico("arrow"));
  instructions();
  window.refreshDesk?.();
  $("operations").textContent=tr("Bakım ve güvenlik","Maintenance");
  $("ops").replaceChildren(...[["diagnose",tr("Tanılama","Diagnostics")],["backup",tr("Yedek al","Back up")],["check",tr("Güncellemeleri denetle","Check updates")]].map(([id,t])=>{
    const b=button(id,t,()=>perform(id));b.prepend(ico(id));return b;
  }));
  if(statusData.native_available)$("ops").append(button("native",tr("Klasik pencere","Classic window"),()=>perform("native")));
  settings();statusView();
}
function readout(title,value){
  const row=element("div",undefined,"readout");row.append(element("span",title),element("b",value));$("result").append(row);
}
function panel(title){
  $("result").hidden=false;$("result").replaceChildren(element("h2",title));
}
function study(data){
  report=data;
  panel(tr("Araştırma sonuçları","Research results"));
  readout(data.card.y.code+" / "+data.card.x.code,data.card.start+" → "+data.card.through);
  const retrospective=data.forecast.status==="blocked_latest_only";
  const score=(retrospective?data.retrospective:data.forecast)?.scores?.all;
  $("result").append(element("p",retrospective?tr("Revize veriyle geriye dönük karşılaştırma. Canlı sınama kapalı.",
    "Retrospective comparison with revised data. Live validation disabled."):tr("Yayım zamanına göre ileri yürüyen sınama.","Walk-forward test by release time.")));
  if(score?.status==="ok"){
    const list=["last","mean4","change"],max=Math.max(...list.map(k=>score[k].mae));
    list.forEach((k,i)=>{
      readout([tr("Son değer","Last observation"),tr("Dört haftalık ortalama","Four-week mean"),tr("Değişim modeli","Change regression")][i],
        "MAE "+score[k].mae.toLocaleString(root.lang,{maximumFractionDigits:2})+" bp");
      const bar=svg("svg",{class:"score"},$("result"));
      svg("rect",{width:(max?100*score[k].mae/max:0)+"%",height:10,rx:5,fill:i===2?"var(--cyan)":"var(--blue)"},bar);
    });
  }
  const download=element("a",tr("Deney kartını indir · JSON","Download study · JSON"));
  if(reportURL)URL.revokeObjectURL(reportURL);
  reportURL=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
  download.href=reportURL;download.download="study.json";$("result").append(download);
}
async function fileData(id,max){
  const file=$(id).files[0];if(!file||file.size>max)throw Error("size");
  const bytes=new Uint8Array(await file.arrayBuffer());let text="";
  for(let i=0;i<bytes.length;i+=4096)text+=String.fromCharCode(...bytes.subarray(i,i+4096));
  return btoa(text);
}
async function perform(action){
  if(busy)return;
  busy=true;statusView();say(tr("İşleniyor…","Working…"));$("result").hidden=true;
  try{
    const input={};
    if(action==="api"||action==="start"){
      input.mode=action==="api"?"api":mode;
      if(mode==="institution")for(const k of ["profile","mapping","source","port"])input[k]=$(k).value;
      action="start";
    }else if(action==="import"){
      input.name=$("kind").value;input.data=await fileData("inputFile",65536);input.confirmed=true;
    }else if(action==="research"&&$("studyInput").value==="csv"){
      for(const k of ["deposit","repo"])input[k]=await fileData(k,1048576);
      for(const k of ["code","through","as_of"])input[k]=$(k).value;
    }else if(action==="install"){
      input.sha256=plan.sha256;input.confirmed=true;
    }
    if(action==="start")await saving;
    const r=await api(action,input);say("");
    if(action==="native"){
      clearInterval(pulse);sessionStorage.removeItem("drl.control");
      $("shell").replaceChildren(element("h1",tr("Klasik pencereye geçildi.","Switched to the classic window.")));return;
    }
    if(["start","stop","quit"].includes(action)){
      statusData=r;statusView();
      if(action==="start"&&r.mode!=="api"){
        $("reopen").click();
        say(tr("Yeni sekme açılmazsa Etkin alanı aç düğmesini kullanın.","If the tab did not open, choose Open active workspace."));
      }
      if(action==="quit"){try{sessionStorage.removeItem("drl.control");}catch{}clearInterval(pulse);$("shell").replaceChildren(element("h1",tr("Hizmet kapatıldı. Bu sekmeyi kapatabilirsiniz.","Service stopped. You can close this tab.")));return;}
    }else if(action==="import"){catalogData=r;settings();say(tr("Ayarlar kaydedildi.","Settings saved."));}
    else if(action==="backup"){panel(tr("Yedek doğrulandı","Backup verified"));readout(tr("Klasör","Folder"),r.path);}
    else if(action==="diagnose"){
      panel(tr("Tanılama","Diagnostics"));
      readout(r.platform,"Python "+r.python+" · SQLite "+r.sqlite);
      readout(tr("Kayıtlı kararlar","Saved decisions"),r.records);
      readout(tr("Boş alan","Free space"),r.free_mib.toLocaleString(root.lang)+" MiB");
      readout(tr("Kurulu modüller","Installed modules"),Object.keys(r.modules).filter(k=>r.modules[k]).join(", ")||"—");
    }else if(action==="research")study(r);
    else if(action==="check"){
      plan=r;
      if(!r.version)say(tr("Sürüm güncel.","Up to date."));
      else{
        panel(tr("İmza doğrulandı","Signature verified")+" · v"+r.version);
        readout("SHA-256",r.sha256);readout(tr("Gerekli alan","Space required"),Math.ceil(r.bytes/1048576)+" MiB");
        $("result").append(button("install",tr("Yedekle ve yükle","Back up and install"),()=>perform("install")));
      }
    }else if(action==="install")statusData=await api("status");
    if(!$("result").hidden)$("result").scrollIntoView({block:"nearest"});
  }catch(e){say(failure(e.message),true);}
  finally{busy=false;if($("health"))statusView();}
}
$("quit").onclick=()=>perform("quit");
$("launch").onclick=()=>perform(mode==="research"?"research":"start");
$("stop").onclick=()=>busy?api("cancel").catch(()=>{}):perform("stop");
let saving=Promise.resolve(),styleVersion=0;
function restoreTheme(p){
  if(!p?.theme)return;
  root.lang=p.lang;root.dataset.theme=p.theme;root.dataset.motion=p.motion;
}
function appearance(){
  const choice={lang:root.lang,theme:root.dataset.theme,motion:root.dataset.motion};
  styleVersion++;
  saving=saving.then(()=>api("appearance",choice)).catch(()=>{});
  try{localStorage.setItem(prefsKey,JSON.stringify({lang:root.lang,light:root.dataset.theme==="light",quiet:root.dataset.motion==="quiet"}));}catch{}
  const show=report&&mode==="research"&&!$("result").hidden;
  $("result").hidden=true;say("");draw();if(show)study(report);
}
$("lang").onchange=()=>{root.lang=$("lang").value;appearance();};
$("theme").onclick=()=>{root.dataset.theme=root.dataset.theme==="dark"?"light":"dark";appearance();};
$("motion").onclick=()=>{root.dataset.motion=root.dataset.motion==="quiet"?"full":"quiet";appearance();};
async function refresh(first=false){
  if(busy)return;
  try{
    const state=await api("status");
    if(busy)return;
    statusData=state;
    if(first&&state.mode)mode=state.mode==="api"?"institution":state.mode;
    if(first&&!styleVersion)restoreTheme(state.appearance);
    if(first){catalogData=await api("catalog");draw();}else statusView();
  }catch(e){if(first)say(failure(e.message),true);}
}
draw();refresh(true);const pulse=setInterval(refresh,15000);

window.addEventListener("focus",async()=>{
 if(!statusData.service||busy)return;
 const before=styleVersion;
 await saving;
 try{
  const next=(await api("status")).appearance;
  if(before===styleVersion&&next?.theme&&(next.theme!==root.dataset.theme||next.lang!==root.lang||next.motion!==root.dataset.motion)){
   restoreTheme(next);draw();
  }
 }catch{}
});
