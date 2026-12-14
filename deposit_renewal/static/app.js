"use strict";
const $ = id => document.getElementById(id);
const el = (tag, text, cls) => {
  const x = document.createElement(tag);
  if (text !== undefined) x.textContent = text;
  if (cls) x.className = cls;
  return x;
};
const put = (id, text) => { $(id).textContent = text; };
function message(id, text = "") {
  put(id, text);
  $(id).hidden = !text;
}
const formatMoney = new Intl.NumberFormat("tr-TR", {minimumFractionDigits: 2, maximumFractionDigits: 2});
const display = new Intl.NumberFormat("tr-TR", {maximumFractionDigits: 4});
const money = n => n === null ? "—" : formatMoney.format(n) + " TL";
const amount = n => display.format(n) + " TL";
const pct = n => "%" + display.format(Number(n) * 100);
const dateTR = text => text.split("-").reverse().join(".");
const names = {base: "Baz", joint: "Birleşik", severe: "Ağır", review: "Ek stres"};
const reasons = {insufficient_capacity:"İkame kapasitesi yetersiz", below_min_retention:"Yenileme eşiğinin altında",
  rate_out_of_bounds:"Profilin faiz sınırı dışında", off_grid:"Faiz adımına uymuyor", missing_retention:"Yenileme eksik"};
const sources = {worksheet:"Senaryo",sample:"Örnek veri",csv:"CSV",json:"JSON",xlsx:"Excel",parquet:"Parquet",sqlite:"SQLite",rest:"REST",
  postgresql:"PostgreSQL",mssql:"MSSQL",oracle:"Oracle"};
const policyFields = {institution:"Kurum kodu",version:"Sürüm",capacity:"Kapasite (TL)",min_retention:"En az yenileme (%)",
  min_rate:"Alt faiz (%)",max_rate:"Üst faiz (%)",step:"Faiz adımı (puan)"};
const sourceName=source=>source.kind==="worksheet"?tr("Senaryo","Scenario"):source.classification==="synthetic"?sources.sample:sources[source.kind];
let config, current, requestData, dataset = "sample", mapping = null, active = "base", generation = 0;

function decimal(text, percent = false) {
  const raw = text.trim().replace(",", ".");
  if (!/^[0-9]+(?:\.[0-9]+)?$/.test(raw)) throw Error("Ayarlar için binlik ayraçsız sayı girin.");
  if (!percent) return raw;
  const [i,f = ""] = raw.split(".");
  const digits = i.padStart(3, "0");
  return digits.slice(0,-2) + "." + digits.slice(-2) + f;
}
function inputPercent(value) {
  const [i,f=""] = String(value).split(".");
  const head = String(Number(i + f.padEnd(2, "0").slice(0,2)));
  const tail = f.slice(2).replace(/0+$/, "");
  return head + (tail ? tr(",",".") + tail : "");
}
function field(parent, id, label, value, numeric=true) {
  const l = el("label", label), inp = el("input");
  inp.id = id; inp.value = value;
  if (numeric) inp.inputMode = "decimal";
  l.append(inp); parent.append(l);
}
function setPolicy(profile) {
  const custom = $("profile").value === "custom";
  $("policy").hidden = !custom;
  $("profileInfo").hidden = custom;
  put("profileInfo", "Kapasite " + amount(profile.capacity) + " · En az " + pct(profile.min_retention) +
      " yenileme · Faiz " + pct(profile.min_rate) + "–" + pct(profile.max_rate));
  $("policy").replaceChildren();
  let pair;
  Object.entries(policyFields).forEach(([k, title],i) => {
    if (i % 2 === 0) { pair = el("div",undefined,"two"); $("policy").append(pair); }
    field(pair, "p-" + k, title, i <= 2 ? profile[k] : inputPercent(profile[k]), i >= 2);
  });
}
function setStresses(stresses) {
  $("stressOptions").replaceChildren();
  $("stressInputs").replaceChildren();
  $("stressDetails").hidden = !Object.keys(stresses).length;
  if ($("stressDetails").hidden) put("stressOptions","Stres sütunu eşlenmedi.");
  for (const [key,s] of Object.entries(stresses)) {
    const label = el("label", undefined,"check"), check = el("input");
    check.type = "checkbox"; check.id = "s-" + key; check.checked = s.required;
    label.append(check, key==="review"?names[key]:names[key] + " stres");
    $("stressOptions").append(label);
    const pair = el("div",undefined,"two");
    field(pair, "r-" + key, "İkame (%)", inputPercent(s.funding_rate));
    field(pair, "c-" + key, "Kapasite (TL)", s.available);
    $("stressInputs").append(el("h3",names[key]),pair);
  }
}
function loadSettings(req) {
  $("profile").value = req.profile;
  setPolicy(req.custom || config.profiles[req.profile]);
  for (const key of ["start","end"]) $(key).value = req[key];
  $("funding").value = inputPercent(req.funding_rate);
  setStresses(req.stresses);
  $("confirm").hidden = req.dataset===config.initial_request.dataset;
  $("termsOk").checked = req.confirmed_try_simple;
  $("fundingOk").checked = req.draw_after_renewal && req.rate_locked;
}
function conditions() {
  const profile = $("profile").value;
  const req = {dataset, mapping, profile, start:$("start").value, end:$("end").value,
    funding_rate:decimal($("funding").value,true), stresses:{},
    confirmed_try_simple:$("termsOk").checked, rate_locked:$("fundingOk").checked,
    draw_after_renewal:$("fundingOk").checked};
  if (profile === "custom") {
    req.custom = {};
    Object.keys(policyFields).forEach((key,i) => {
      const raw = $("p-" + key).value;
      req.custom[key] = i < 2 ? raw : decimal(raw, i > 2);
    });
  }
  for (const key of ["joint","severe"]) {
    if (!$("s-" + key)) continue;
    req.stresses[key] = {required:$("s-" + key).checked, funding_rate:decimal($("r-" + key).value,true),
      available:decimal($("c-" + key).value)};
  }
  if(requestData?.worksheet&&requestData.dataset===dataset)req.worksheet=requestData.worksheet;
  if (marketSelection) req.market=marketSelection;
  return req;
}
function stale() {
  generation++;
  current = null;
  window.decisionChanged?.();
  resetAudit(null);
  renderMarket(null,null);
  clearReview();
  $("report").classList.add("pending");
  $("save").disabled = $("download").disabled = true;
  message("error");
  message("notice","Girdiler değişti. Önceki sonuçları yenilemek için yeniden hesaplayın.");
}
function labelValue(parent, name, value) {
  const pair = el("div");
  pair.append(el("dt",name),el("dd",value));
  parent.append(pair);
}
function summaryChoice(key, choice, data) {
  const row = data.base.outcomes.find(x => x.offer.id === choice.selected);
  put(key + "Choice", row ? pct(row.offer.rate) : (choice.status === "incomplete" ? "Veri eksik" : "Seçim yok"));
  $(key + "Choice").classList.toggle("compact", !row);
  put(key + "Note",row ? row.offer.id + " · " + pct(row.share) + " yenileme" :
    (key === "base" ? "Uygun baz teklifi yok" : "Ortak uygun teklif yok"));
}
function distribution(row,total) {
  const wrapper = el("div",undefined,"bar gap");
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns,"svg");
  svg.setAttribute("viewBox","0 0 100 12"); svg.setAttribute("preserveAspectRatio","none");
  let x = 0;
  for (const [value,color] of [[row.retained,"#002fa7"],[row.funded,"#adc1f4"]]) {
    const rect = document.createElementNS(ns,"rect"), width = Number(value)/Number(total)*100;
    for (const [a,v] of Object.entries({x,width,height:12,fill:color})) rect.setAttribute(a,v);
    svg.append(rect); x += width;
  }
  wrapper.title = "Yenilenen " + money(row.retained) + " · İkame " + money(row.funded) + " · Açık " + money(row.uncovered);
  wrapper.append(svg);
  return wrapper;
}
const PAGE = 10;
function pager(id,page,more,go) {
  const box=$(id), prev=el("button","Önceki"), next=el("button","Sonraki");
  box.hidden=!page&&!more;
  prev.disabled=!page; next.disabled=!more;
  prev.onclick=()=>go(page-1); next.onclick=()=>go(page+1);
  box.replaceChildren(prev,el("span","Sayfa "+(page+1)),next);
}
function scenarioView(key,page=0) {
  if (!current) return;
  active = key;
  const d = current.decision, results = d.results;
  const views = [results.base,...results.stresses];
  const s = views.find(x=>x.id === key);
  $("tabs").replaceChildren();
  views.forEach(v => {
    const b = el("button",names[v.id]);
    b.setAttribute("aria-pressed", String(key === v.id));
    b.onclick = () => scenarioView(v.id);
    $("tabs").append(b);
  });
  put("view", names[key] + " · " + (key==="base" || d.inputs.required.includes(key) ? "Zorunlu" : "Bilgi amaçlı"));
  put("total","Anapara " + amount(s.total));
  $("constraints").replaceChildren();
  for (const [title,value] of [["İkame faizi",pct(s.funding_rate)],["Kapasite",amount(s.capacity)],
    ["Etkin alt sınır",pct(s.min_share)],["En az yenilenecek",amount(s.min_retained)]]) {
    labelValue($("constraints"),title,value);
  }
  $("constraints").querySelectorAll("dt").forEach((n,i)=>window.deskHint?.(n,["funding","capacity","floor","min"][i]));
  const rows=document.createDocumentFragment();
  const winner = key === "base" ? results.base_choice.selected : results.protected_choice.selected;
  let rejected = [];
  for (const row of s.outcomes.slice(page*PAGE,(page+1)*PAGE)) {
    const tr = el("tr"), blocked = row.violations.length, chosen = !blocked && row.offer.id === winner;
    const offer = el("td",pct(row.offer.rate));
    offer.append(el("small",row.offer.id));
    const bar = el("td"); bar.append(distribution(row,s.total),el("small",pct(row.share)+" yenileme"));
    const need = el("td", amount(row.need));
    need.dataset.label="İkame ihtiyacı"; need.append(el("small", Number(row.uncovered)>0 ? amount(row.uncovered)+" açık" : "Tam karşılandı"));
    const cost = el("td",money(row.period_cost));
    cost.dataset.label="Dönem maliyeti"; cost.append(el("small", row.period_cost === null ? "Fonlama eksik" : pct(row.annual_simple_rate)+" yıllık"));
    const status = el("td");
    const label = blocked ? "Elendi" : chosen ? (key === "base" ? "Baz seçimi" : "Stres seçimi") : "Uygun";
    status.append(el("span",label,"badge " + (blocked?"blocked":chosen?"chosen":"")));
    if (blocked) rejected.push(row.offer.id + " · " + row.violations.map(k => reasons[k]).join(", ").toLocaleLowerCase("tr"));
    tr.append(offer,bar,need,cost,status);
    rows.append(tr);
  }
  $("offers").replaceChildren(rows);
  pager("offerPages",page,(page+1)*PAGE<s.outcomes.length,p=>scenarioView(key,p));
  window.flowView?.(s,winner);
  window.showCharts?.();
  put("reason", rejected.join(". ") || "Gösterilen teklifler bu senaryonun koşullarını karşılıyor.");
}
function show(data,req) {
  current = data; requestData = req;
  marketSelection=req?.market||null;
  renderMarket(data,req);
  setupReview();
  $("report").classList.remove("pending");
  $("settings").disabled = !req;
  $("download").disabled = false;
  $("save").disabled = !!data.saved_utc;
  const d=data.decision, r=d.results, t=d.inputs.renewal_term;
  const days = (Date.parse(t.end)-Date.parse(t.start))/86400000;
  put("termText",dateTR(t.start)+" – "+dateTR(t.end)+" · "+days+" gün · TRY");
  put("sourceTag",sourceName(data.source)+(data.source.alias ? " · "+data.source.alias : ""));
  summaryChoice("base",r.base_choice,r);
  summaryChoice("protected",r.protected_choice,r);
  put("premium",r.protection_cost === null ? "—" : formatMoney.format(r.protection_cost));
  if (r.protection_cost !== null) $("premium").append(el("small"," TL"));
  const count = d.inputs.required.length;
  put("premiumNote",count ? count+" zorunlu stres · Baz maliyet farkı" : "Zorunlu stres seçilmedi");
  $("evidence").replaceChildren();
  const source = data.source;
  const fields = [["Kaynak",sourceName(source) + (source.alias ? " · "+source.alias : "")],
    ["Veri sınıfı",source.classification==="synthetic"?"Sentetik":"Kullanıcı verisi"],
    ["Yöntem",d.method],["Kurum",d.inputs.profile.institution+" · "+d.inputs.profile.version],
    ["Kaynak tarihi",source.as_of],["Okuma zamanı (UTC)",source.acquired_utc],
    ["Satır sayısı",source.row_count],["Grup sayısı",source.group_count],
    ["Hesap girdisi",source.studio?"Portföy düzeyinde model":source.aggregation==="principal_times_share"?"Teklif ve senaryo bazında toplam yenilenen tutar":"Grup ayrıntıları"],
    ["Kaynak SHA-256",source.content_sha256],
    ["Girdi SHA-256",d.input_sha256],["Karar SHA-256",d.decision_sha256],
    ["Kayıt kimliği",data.id],["Kaydedildi (UTC)",data.saved_utc]];
  for (const [k,v] of fields) if (v) labelValue($("evidence"),k,v);
  if (source.mapping) labelValue($("evidence"),"Eşleme",JSON.stringify(source.mapping));
  if(source.studio){
    const m=source.studio;
    labelValue($("evidence"),"Model","v"+m.revision+" · "+m.method+" · "+m.spec.equation);
    labelValue($("evidence"),"Kalibrasyon",m.kind==="synthetic"?"Sentetik":m.kind==="assumption"?"Varsayım":"Gerçekleşme");
    if(m.history)labelValue($("evidence"),"CSV SHA-256",m.history);
  }
  if (source.derivation) {
    const {parent_id,diff}=source.derivation;
    labelValue($("evidence"),"İlk karar",parent_id);
    labelValue($("evidence"),"Ek stres · "+names[diff.from],money(diff.before)+" → "+money(diff.after));
  }
  resetAudit(data);
  scenarioView("base");
  window.renderTrial?.();
  window.decisionChanged?.();
}
async function calculate() {
  const turn = ++generation;
  try {
    const req=conditions();
    const data = await api("evaluate",req);
    if(turn!==generation)return;
    show(data,req);
    message("error"); message("notice");
  } catch(e) {
    if(turn!==generation)return;
    stale(); message("error",e.message);
  }
}
function reset() {
  requestData=null;dataset=config.initial_request.dataset; mapping=null; marketSelection=null; $("settings").disabled=false;
  loadSettings(config.initial_request); stale(); calculate();
}
$("controls").onsubmit = e=>{e.preventDefault();calculate();};
$("settings").oninput = stale;
$("profile").onchange = ()=>setPolicy(config.profiles[$("profile").value] || config.profiles.A);
$("reset").onclick=reset;
$("home").onclick=()=>{ if ($("settings").disabled) reset(); else window.scrollTo(0,0); };
$("sourceTag").onclick=()=>{ const p=$("evidence").parentElement; p.open=true;p.scrollIntoView({block:"nearest"}); };
$("save").onclick=async()=>{
  if(!current || !requestData)return;
  const turn=++generation;
  $("save").disabled=true;
  try {
    const data=await api("decisions",{request:requestData,preview_id:current.id});
    if(turn!==generation)return;
    show(data,requestData); message("error");message("notice","Karar yerel SQLite deposuna kaydedildi.");
  } catch(e){if(turn===generation){message("error",e.message);$("save").disabled=false;}}
};
$("download").onclick=()=>{
  if(!current)return;
  try {host.exportDecision(current);}
  catch {message("error","JSON dosyası oluşturulamadı. Kayıt korundu.");}
};
function openSaved(record) {
  generation++;
  const i=record.decision.inputs;
  const stresses=Object.fromEntries(i.stresses.map(s=>[s.id,{...s,required:i.required.includes(s.id)}]));
  loadSettings({profile:"custom",custom:i.profile,start:i.renewal_term.start,end:i.renewal_term.end,
    funding_rate:i.base.funding_rate,stresses,dataset:config.initial_request.dataset,confirmed_try_simple:true,draw_after_renewal:true,rate_locked:true});
  show(record,null); message("error");
  message("notice","Kayıtlı karar · Salt okunur. Yeni analiz için Sıfırla düğmesini kullanın.");
}
$("history").onclick=()=>{ $("historyDialog").showModal(); historyPage(0); };
async function historyPage(page){
  const recent=$("recent");
  recent.replaceChildren();
  $("historyPages").hidden=true;
  try{
    const rows=await api("decisions?limit="+(PAGE+1)+"&offset="+page*PAGE);
    pager("historyPages",page,rows.length>PAGE,historyPage);
    if(!rows.length)recent.textContent="Henüz bir karar kaydetmediniz.";
    for(const row of rows.slice(0,PAGE)){
      const btn=el("button",row.profile.institution+" · v"+row.profile.version+" · "+amount(row.total)+" · "+(row.kind==="worksheet"?tr("Senaryo","Scenario"):sources[row.kind]));
      btn.append(el("small",new Date(row.saved_utc).toLocaleString("tr-TR")+" · "+row.id.slice(0,12)));
      btn.onclick=async()=>{
        try{
          const record=await api("decisions/"+row.id);
          $("historyDialog").close();openSaved(record);
        }catch(e){recent.textContent=e.message;}
      };
      recent.append(btn);
    }
  } catch(e){recent.textContent=e.message;}
};
for(const button of document.querySelectorAll("[data-close]"))button.onclick=()=>button.closest("dialog").close();

const labels={group:"Grup",principal:"Anapara (TL)",offer:"Teklif kodu",rate:"Teklif faizi",
  retention:"Baz yenileme",joint:"Birleşik stres",severe:"Ağır stres"};
const trNames={group:"Grup",principal:"Anapara",offer:"Teklif",rate:"Faiz",retention:"Yenileme",joint:"Birleşik",severe:"Ağır"};
const builtins=[
  {name:"Türkçe · yüzde",locale:"tr",columns:trNames,units:{rate:"percent",retention:"percent",joint:"percent",severe:"percent"}},
  {name:"Standart · ondalık",locale:"en",columns:Object.fromEntries(Object.keys(labels).map(k=>[k,k])),units:{}}
];
let mode="file", inspected, presets, counter=0;
function savedProfiles(){
  return host.readMappings();
}
function invalidate(){
  counter++; inspected=null;
  message("activity");
  $("mapping").hidden=true; $("inspect").disabled=false; $("apply").disabled=false;
  $("dataOk").checked=false;
  message("importError");
}
function changeMode(value) {
  mode=value; invalidate();
  for(const b of $("sourceTabs").children){
    $(b.dataset.kind+"Panel").hidden=b.dataset.kind!==mode;
    b.setAttribute("aria-pressed", String(b.dataset.kind===mode));
  }
  $("inspect").disabled=mode==="registered" && !$("alias").value;
}
$("connect").onclick=()=>{
  if(!config)return;
  $("exportMappings").hidden=!savedProfiles().length;
  if($("settings").disabled) reset();
  changeMode("file");
  $("importDialog").showModal();
};
function clearImport(){
  if($("importDialog").open)return;
  invalidate();
  $("file").value=""; $("paste").value=""; $("fields").replaceChildren();
  $("remember").checked=false;$("presetName").hidden=true;$("presetName").value="";
}
$("importDialog").onclose=clearImport;
for (const b of $("sourceTabs").children)b.onclick=()=>changeMode(b.dataset.kind);
for (const id of ["file","paste","delimiter","alias","asOf"]) $(id).oninput=invalidate;
$("file").onchange=()=>{$("delimiterLabel").hidden=!$("file").value.toLowerCase().endsWith(".csv");};
$("pasteExample").onclick=()=>{
  invalidate();
  $("paste").value=JSON.stringify(config.sample,null,2);
};
function extras() {
  const mapped=new Set(Object.keys(labels).map(k=>$("col-"+k).value));
  return inspected.columns.filter(n=>!mapped.has(n));
}
function renderUnused() {
  $("unused").replaceChildren();
  const extra=extras();
  if(extra.length){
    const l=el("label",undefined,"check"), cb=el("input");
    cb.type="checkbox";cb.id="ignore";
    l.append(cb,"Bu sütunları hariç tut · "+extra.join(", "));
    $("unused").append(l);
  }
}
function renderMapping() {
  const p=presets[Number($("preset").value)];
  $("locale").value=p.locale;
  $("fields").replaceChildren();
  for(const [key,name] of Object.entries(labels)){
    const div=el("div",undefined,"field");
    const label=el("label",name), select=el("select");
    select.id="col-"+key;label.htmlFor=select.id;
    select.add(new Option(["joint","severe"].includes(key)?"Kullanma":"Seçin",""));
    for(const col of inspected.columns)select.add(new Option(col,col));
    select.value=inspected.columns.includes(p.columns[key])?p.columns[key]:"";
    select.onchange=renderUnused;
    div.append(label,select);
    if(["rate","retention","joint","severe"].includes(key)){
      const unit=el("select");unit.id="unit-"+key;unit.setAttribute("aria-label",name+" birimi");
      unit.add(new Option("Ondalık","fraction"));unit.add(new Option("Yüzde","percent"));
      unit.value=p.units[key]||"fraction";div.append(unit);
    }
    $("fields").append(div);
  }
  renderUnused();
}
$("preset").onchange=renderMapping;
$("remember").onchange=()=>{$("presetName").hidden=!$("remember").checked;};
function importFailure(e){
  message("importError",e.message);
  $("importError").scrollIntoView({block:"nearest"});
}
$("inspect").onclick=async()=>{
  invalidate();const turn=counter;
  $("inspect").disabled=true;
  message("activity","Kaynak okunuyor ve sütunlar denetleniyor…");
  try{
    let result;
    if(mode==="registered"){
      result=await api("sources/read",{alias:$("alias").value,as_of:$("asOf").value});
    }else{
      const file=mode==="paste"?new Blob([$("paste").value]):$("file").files[0];
      if(!file || !file.size || file.size>33554432)throw Error("1 bayt ile 32 MiB arasında bir dosya veya JSON seçin.");
      const format=mode==="paste"?"json":file.name.split(".").pop().toLowerCase();
      const delimiter=$("delimiter").value==="tab"?"\t":$("delimiter").value;
      result=await api("sources/file?"+new URLSearchParams(format==="csv"?{format,delimiter}:{format}),file);
    }
    if(turn!==counter)return;
    inspected=result;
    presets=[...builtins,...savedProfiles()];
    $("preset").replaceChildren();
    presets.forEach((p,i)=>$("preset").add(new Option(p.name,String(i))));
    $("preset").value=result.columns.includes("Grup")?"0":"1";
    const preferred=presets.findIndex(p=>p.name===config.selection?.mapping);
    if(preferred>=0)$("preset").value=String(preferred);
    $("exportMappings").hidden=!savedProfiles().length;
    put("rowCount",result.source.row_count+" satır · "+result.columns.length+" sütun");
    put("importTerms","Geçerli ayarlar · "+$("profile").selectedOptions[0].text+" · "+$("start").value+
      " / "+$("end").value+" · Baz ikame %"+$("funding").value+". Koşulları uygulamadan sonra değiştirebilirsiniz.");
    $("mapping").hidden=false;
    renderMapping();
    $("rowCount").scrollIntoView({block:"nearest"});
  }catch(e){if(turn===counter)importFailure(e);}
  finally{if(turn===counter){$("inspect").disabled=false;message("activity");}}
};
$("apply").onclick=async()=>{
  const turn=counter;
  try{
    if(!inspected)return;
    if(!$("dataOk").checked)throw Error("Anapara ve ikame koşullarını doğrulayın.");
    if($("ignore")&&!$("ignore").checked)throw Error("Eşlenmeyen sütunları inceleyin.");
    const m={locale:$("locale").value,columns:{},units:{},ignored:extras()};
    for(const k of Object.keys(labels)){
      const name=$("col-"+k).value;
      if(!name)continue;
      m.columns[k]=name;
      if($("unit-"+k))m.units[k]=$("unit-"+k).value;
    }
    const name=$("presetName").value.trim();
    if($("remember").checked&&(!name||presets.some(p=>p.name===name)))throw Error("Kullanılmayan bir eşleme adı girin.");
    const req=conditions();
    req.dataset=inspected.dataset; req.mapping=m;
    // A new file always replaces the whole previous scenario and its provenance.
    delete req.worksheet;
    delete req.market;
    req.confirmed_try_simple=req.rate_locked=req.draw_after_renewal=$("dataOk").checked;
    req.stresses=Object.fromEntries(["joint","severe"].filter(k=>m.columns[k]).map(k=>[k,req.stresses[k]||config.initial_request.stresses[k]]));
    $("apply").disabled=true;
    message("importError");
    message("activity","Teklifler doğrulanıyor ve tutarlar hesaplanıyor…");
    $("activity").scrollIntoView({block:"nearest"});
    const result=await api("evaluate",req);
    if(turn!==counter)return;
    let stored=true;
    if($("remember").checked){
      const settings=[...savedProfiles(),{name,...m}];
      stored=await host.writeMappings(settings);
      if(turn!==counter)return;
    }
    generation++; dataset=req.dataset; mapping=m;
    loadSettings(req); show(result,req);
    message("error");message("notice",stored?
      "Veri eşlendi. Kurum profilini ve senaryo ayarlarını kaydetmeden önce kontrol edin.":
      "Veri eşlendi. Yerel depolama kullanılamadığı için eşleme profili saklanamadı.");
    $("importDialog").close();
    clearImport();
  }catch(e){if(turn===counter)importFailure(e);}
  finally{if(turn===counter){$("apply").disabled=false;message("activity");}}
};
async function start(){
  try{
    config=await api("config");
    host.configure(config);
    if(config.mappings)put("saveWhere","Eşlemeyi yerel çalışma alanında sakla");
    $("exportMappings").onclick=host.exportMappings;
    initMarket();
    for(const s of config.sources){
      const option=new Option(s.alias+" · "+sources[s.kind]+(s.enabled?"":" · sürücü yok"),s.alias);
      option.disabled=!s.enabled;$("alias").add(option);
    }
    put("sourceHelp",config.sources.length?"Yalnızca sunucuda tanımlanmış salt okunur kaynaklar.":"Tanımlı kaynak yok. Sunucuyu --sources seçeneği ve yerel TOML dosyasıyla başlatın.");
    $("asOf").value=config.initial_request.start;
    reset();
    if(config.selection?.source){
      $("alias").value=config.selection.source;
      changeMode("registered");
      $("importDialog").showModal();
    }
  }catch(e){message("error",e.message);}
}
start();
