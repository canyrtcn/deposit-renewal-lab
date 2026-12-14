"use strict";
Object.assign(errors,{
  formula:["İfade geçersiz. Yalnız gösterilen değişkenler, ondalık sabitler ve işlemler kullanılabilir.","Use only the listed variables, decimal constants and operators."],
  range:["Yenileme her senaryoda %0–100 olmalı. Katsayı sınırı ±1000.","Every scenario must predict 0–100% renewal. Coefficient bound ±1000."],
  policy:["Faiz adımını, kurum sınırlarını, stres katsayısını ve kapasiteyi kontrol edin.","Check rate grid, institution limits, shock factor and capacity."],
  duplicate:["Aynı faiz iki kez girilemez.","Offer rates must be unique."],
  history:["CSV biçimini, benzersiz tarih–faiz çiftlerini ve gerçekleşen tutarları kontrol edin.","Check CSV format, unique date–rate pairs and realized amounts."],
  synthetic:["Örnek dosya sentetik olarak işaretlenmeli.","Mark the example file as synthetic."],
  future:["Bilgi tarihi karar kesiminden ve bugünden önce olmalı.","Observation must be known before the decision cutoff and today."],
  nohistory:["Önce bu karar için geçmiş yenileme verisi yükleyin.","First load renewal history for this decision."],
  few:["Daha çok tarih yükleyin veya test süresini kısaltın. İlk eğitim için en az 3 tarih gerekir.","Load more dates or shorten the test. First training needs at least 3 dates."],
  rank:["Lojistik uyum kararsız veya yetersiz. En az 8 eğitim tarihi ve 3 farklı faiz gerekir.","Logistic fit unstable or insufficient. Requires 8 training dates and 3 distinct rates."],
  integrity:["Kayıt bütünlüğü doğrulanamadı.","Record integrity check failed."],
  archived:["Önce güncel model kararını açın.","Open the active model decision first."],
  confirmation:["Onay veya hata iyileşmesi eksik.","Confirmation or error improvement missing."],
  badfields:["Ondalık biçimini, tahmin penceresini ve alan sınırlarını kontrol edin.","Check decimal inputs, forecast window and field limits."],
  scope:["Teklif veya stres kimliği karar ile eşleşmiyor.","Offer or shock ID does not match this decision."],
  incomplete:["Eksik teklif veya yarıda kalan yanıt. Veriyi kontrol edin.","Incomplete offers or interrupted response. Check the data."]
});
let labState,labSpec,labPage="edit",labTimer,labSeq=0,labFamily="auto",labDraft;
const labRef=()=>({preview_id:current.id,saved:!!current.saved_utc});
const labError=e=>errText(Object.hasOwn(errors,e.message)?e.message:"badfields");
function updateStudioRef(){
  labSeq++;clearTimeout(labTimer);
  labState=labAnalysis=labSpec=curveData=labDraft=null;labFamily="auto";
  $("studioNav").disabled=!current;
  if(current){
    const id=current.id;
    api("analytics",labRef()).then(v=>{if(current?.id===id){curveData=v;showCharts();}}).catch(()=>{});
  }
  showCharts();
}
function studioChat(){
  return labSpec?{window:labSpec.window,family:labFamily}:{};
}
function refreshLab(){
  put("studioTitle",tr("Model Atölyesi","Model Studio"));
  put("learnLabel",tr("Öğrenme modu","Learning mode"));
  const picker=$("toolPicker");
  picker.replaceChildren(new Option(tr("Finansal araç seç · 10","Choose a financial tool · 10"),""));
  for(const [k,name] of Object.entries(toolTitles()))if(!["provider","workspace_action","preview_scenario","fetch_market"].includes(k))picker.add(new Option(name,k));
  picker.setAttribute("aria-label",picker.options[0].text);
  showCharts();
}
$("toolPicker").onchange=()=>{
  const k=$("toolPicker").value;$("toolPicker").value="";
  if(!k)return;
  $("prompt").value=k==="run_stress"?tr("Kapasite 18 milyon TL olursa?","What if capacity is 18 million TRY?"):toolTitles()[k];
  $("prompt").focus();
};
function labBlock(title,cls="labBlock"){
  const n=el("section",undefined,cls);if(title)n.append(el("h3",title));return n;
}
function labGroup(...items){
  const g=el("div",undefined,"labGrid");g.append(...items);return g;
}
function labField(obj,key,label,kind,id=key,hint){
  const n=el("label",label),input=el("input");
  const keys={rate:"offer",share:"retention",min_retention:"floor",min_rate:"bounds",max_rate:"bounds",required:"policy"};
  window.deskHint?.(n,keys[key]||key,hint);
  input.id="lab-"+id;
  if(kind==="bool"){
    input.type="checkbox";input.checked=obj[key];n.className="check";n.prepend(input);
  }else{
    input.value=kind==="pct"?inputPercent(obj[key]):String(obj[key]).replace(".",tr(",","."));
    input.inputMode=kind==="int"?"numeric":"decimal";
    n.append(input);
  }
  input.oninput=()=>{
    const text=input.value.trim().replace(",",".");
    try{
      obj[key]=kind==="bool"?input.checked:kind==="pct"?decimal(text,true):kind==="int"?Number(text):text;
    }catch{obj[key]="";}
    if(["alpha","beta"].includes(key))labSpec.family="manual";
    schedulePreview();
  };
  return n;
}
const labVariables=()=>({
  share:["s",tr("Teklifin varsayılan yenileme payı. %80 için 0.80","Assumed renewal share. Use 0.80 for 80%")],
  rate:["r",tr("Yıllık basit teklif faizi. %38 için 0.38","Annual simple offer rate. Use 0.38 for 38%")],
  alpha:["α",tr("Sabit terim. Ağırlıklı modelde ortalama pay.","Intercept. Mean share in the weighted model.")],
  beta:["β",tr("Çarptığı pay veya faiz değiştikçe tahminin nasıl tepki vereceğini belirler.","Multiplier of the share or rate used in this equation.")],
  sigmoid:["σ",tr("1 / (1 + e⁻ˣ) ile 0–1 aralığına taşır.","Maps to 0–1 using 1 / (1 + e⁻ˣ).")]
});
function equationBox(spec){
  const n=el("div",undefined,"equation"),map=labVariables();
  const y=el("span","ŷ = ");y.tabIndex=0;y.title=tr("Tahmin edilen yenileme payı","Predicted renewal share");n.append(y);
  for(const token of spec.equation.split(/([a-z]+)/)){
    if(Object.hasOwn(map,token)){
      const t=el("span",map[token][0]);t.title=map[token][1];t.tabIndex=0;n.append(t);
    }else n.append(document.createTextNode(token.replaceAll("*"," × ").replaceAll("/"," ÷ ")));
  }
  return n;
}
function assumptions(){
  const s=labSpec,area=el("div"),eq=labBlock(tr("Yenileme denklemi","Renewal equation"));
  const display=el("div");display.id="labEquation";display.append(equationBox(s));
  const field=el("input");field.id="lab-expression";field.value=s.equation;field.maxLength=180;
  field.setAttribute("aria-label",tr("Denklem","Equation"));
  field.oninput=()=>{s.equation=field.value;s.family="manual";display.firstElementChild.replaceWith(equationBox(s));schedulePreview();};
  const presets=el("div",undefined,"labActions");
  for(const [label,code] of [[tr("Manuel","Manual"),"share"],[tr("Sabit","Constant"),"alpha"],[tr("Doğrusal","Linear"),"alpha + beta * rate"],[tr("Lojistik","Logistic"),"sigmoid(alpha + beta * rate)"]]){
    presets.append(labButton(label,()=>{field.value=code;field.oninput();}));
  }
  const help=el("details");help.append(el("summary",tr("Değişkenler ve işlemler","Variables and operations")));
  for(const [key,[symbol,hint]] of Object.entries(labVariables()))help.append(labRow(key+" · "+symbol,hint));
  help.append(el("p",tr("İzinli işlemler  + − * / ( ) ve sigmoid. Ondalık noktası kullanın. share içermeyen denklem teklif paylarını geçersiz kılar.",
    "Allowed operators  + − * / ( ) and sigmoid. Use a decimal point. Expressions without share replace the offer assumptions.")));
  help.append(labRow("ŷ",tr("Tahmin edilen yenileme payı","Predicted renewal share")),
    labRow("Σ / σ",tr("Toplam / lojistik dönüşüm","Sum / logistic transform")),
    labRow("R = P × ŷ",tr("Yenilenen tutar = anapara × pay","Renewed amount = principal × share")),
    labRow("+  −  *  /  ( )",tr("Topla, çıkar, çarp, böl, önce parantezi hesapla","Add, subtract, multiply, divide, evaluate brackets first")));
  if(prefs.learn)help.open=true;
  display.append(el("small",tr("ŷ Tahmin   ·   s Pay   ·   r Faiz   ·   α Sabit   ·   β Çarpan   ·   σ Lojistik","ŷ Estimate   ·   s Share   ·   r Rate   ·   α Intercept   ·   β Multiplier   ·   σ Logistic")));
  help.append(labButton(tr("Asistanla katsayı taslağı aç","Draft coefficients in chat"),()=>{
    $("studioDialog").close();$("chatNav").click();$("prompt").value=tr("Alfa=0,01 beta=0,98","Set alpha=0.01 beta=0.98");$("prompt").focus();
  }));
  eq.append(presets,display,field,labGroup(labField(s,"alpha",tr("Sabit · α","Intercept · α"),"decimal","alpha",labVariables().alpha[1]),
    labField(s,"beta",tr("Katsayı · β","Slope · β"),"decimal","beta",labVariables().beta[1])),help);
  const offers=labBlock(tr("Teklifler","Offers"));
  s.offers.forEach((o,i)=>offers.append(labGroup(labField(o,"rate",o.id+" · "+tr("Faiz %","Rate %"),"pct","rate"+i),
    labField(o,"share",tr("Yenileme %","Renewal %"),"pct","share"+i))));
  area.append(eq,offers);return area;
}
function limits(){
  const s=labSpec,p=s.policy;
  const all=el("div"),n=labBlock(tr("Kurum politikası","Institution policy")+" · "+p.institution+" / "+p.version);
  n.append(el("p",tr("Asıl profilin sınırları yalnızca daraltılabilir. Stres kapasitesi yeni tavanı aşamaz.","Only tighter limits are allowed. Stress capacity must fit the new cap.")),
    labGroup(labField(s,"funding",tr("İkame faizi %","Funding rate %"),"pct"),labField(p,"capacity",tr("Kapasite TL","Capacity TRY"))),
    labGroup(labField(p,"min_retention",tr("En az yenileme %","Minimum renewal %"),"pct"),labField(p,"step",tr("Faiz adımı (puan)","Rate step (pp)"),"pct")),
    labGroup(labField(p,"min_rate",tr("Alt faiz %","Rate floor %"),"pct"),labField(p,"max_rate",tr("Üst faiz %","Rate ceiling %"),"pct")));
  all.append(n);
  for(const [id,c] of Object.entries(s.shocks)){
    const block=labBlock(viewName(id)),check=labField(c,"required",tr("Zorunlu","Required"),"bool",id+"Required");
    check.firstChild.disabled=current.decision.inputs.required.includes(id);
    block.append(labGroup(labField(c,"funding",tr("İkame faizi %","Funding rate %"),"pct",id+"Funding"),
      labField(c,"capacity",tr("Kapasite TL","Capacity TRY"),"decimal",id+"Capacity")),
      labGroup(labField(c,"factor",tr("Stres katsayısı","Stress factor"),"decimal",id+"Factor",tr("Bazdan sapma × 0–5","Original change × 0–5")),check),
      el("small",tr("1 özgün şoku korur. 2, yenileme payındaki değişimi iki katına çıkarır.","1 keeps the original shock. 2 doubles the change in renewal share.")));
    all.append(block);
  }
  return all;
}
function dataPane(){
  const all=el("div"),h=labState.history,load=labBlock(tr("Gerçekleşmiş yenilemeler","Realized renewals"));
  const check=el("label",tr("Bu dosya doğrulanmış gerçekleşmeleri içeriyor.","This file contains verified realized outcomes."),"check");
  const valid=el("input");valid.id="labVerified";valid.type="checkbox";check.prepend(valid);
  const file=el("input");file.type="file";file.id="labFile";file.accept=".csv";file.disabled=true;
  const choose=labButton(tr("Gerçekleşme CSV dosyası seç","Choose realized CSV"),()=>file.click());
  file.hidden=true;choose.disabled=true;
  valid.onchange=()=>{choose.disabled=file.disabled=!valid.checked;};
  file.onchange=()=>{if(valid.checked&&file.files[0])loadHistory(file.files[0],"realized");};
  load.append(el("p",tr("Her satır bir tarih ve bir teklif faizi. Tarih, sonucun bilindiği ilk gün olmalı. Kimlik bilgisi eklemeyin.",
    "One row per date and rate. Use the first date the outcome was known. Exclude personal identifiers.")),
    el("code",tr("Tarih;VadesiDolan;Yenilenen;TeklifFaizi","date,matured,renewed,offered_rate")),
    el("code",tr("2025-04-30;100000;82000;%38,5","2025-04-30,100000,82000,0.385")),
    el("small",tr("UTF-8 CSV · 2 MiB · 10.000 satır · Bellekte 30 dk","UTF-8 CSV · 2 MiB · 10,000 rows · 30 min in memory")),check,file,choose);
  const sampleHistory=labButton(tr("Sentetik geçmiş ile dene","Try synthetic history"),()=>loadHistory(null,"synthetic"));sampleHistory.id="labExample";
  load.append(sampleHistory);
  if(h)load.append(labRow(h.kind==="synthetic"?tr("Sentetik","Synthetic"):tr("Gerçekleşme","Realized"),h.dates+tr(" tarih"," dates")+" · "+h.sha256.slice(0,10)),el("small",h.start+" → "+h.end));
  const config=labBlock(tr("İleri yürüyen test","Walk-forward test"));
  const sel=el("select");sel.id="labFamily";sel.setAttribute("aria-label",tr("Model ailesi","Model family"));
  for(const k of ["auto","weighted","logistic"])sel.add(new Option(k==="auto"?tr("En düşük MAE","Lowest MAE"):familyLabel(k),k));
  sel.value=labFamily;sel.onchange=()=>{labFamily=sel.value;schedulePreview();};
  const w=labSpec.window;
  config.append(sel,labGroup(labField(w,"horizon",tr("Ufuk · 1–12","Horizon · 1–12"),"int","horizon",tr("Kaç tarih ileri?","How many dates ahead?")),
    labField(w,"lookback",tr("Eğitim · 8–250","Lookback · 8–250"),"int","lookback",tr("En çok kaç eski tarih kullanılır?","Maximum prior dates used to fit"))),
    labGroup(labField(w,"holdout",tr("Test tarihi sayısı · 2–24","Test dates · 2–24"),"int"),
      labField(w,"gap_days",tr("Ek gecikme · gün","Extra lag · days"),"int","gap_days",
        tr("Ufuk kesiminden önce ayrıca dışlanan takvim günü sayısı (0–365).","Calendar days excluded before the forecast origin (0–365)."))),
    el("p",tr("Dönemler benzersiz gözlem tarihleridir. Ağırlıklı model toplam yenilenen tutarı vadesi dolan tutara böler. Lojistik model bu payı faizle ilişkilendirir.",
      "Periods are distinct observation dates. Weighted renewal divides total renewed by total matured. Logistic regression relates that share to the rate.")),
    el("small",labTip()),el("p",tr("Kalibrasyon etkin sürümü temel alır. Kaydedilmemiş elle düzenlemeler teste girmez.","Calibration starts from the active version. Unsaved manual edits are excluded.")));
  all.append(load,config);return all;
}
function timeline(){
  const box=labBlock(tr("Karar sürümleri","Decision versions")),v=labState.versions;
  const choose=el("select");choose.id="labTarget";choose.setAttribute("aria-label",tr("Geri yüklenecek sürüm","Version to restore"));
  for(const item of [{revision:0,decision:labState.root,family:"manual"},...v]){
    const name="v"+item.revision+" · "+familyLabel(item.family);
    const line=labRow(name,item.decision.slice(0,10),item.at||item.decision);
    if(v.length)line.append(labButton(tr("Kararı aç","Open decision"),async()=>{
      try{
        const record=await api("decisions/"+item.decision);
        $("studioDialog").close();openSaved(record);setView(false);
      }catch(e){labMessage(labError(e));}
    }));
    box.append(line);
    if(item.revision<labState.revision)choose.add(new Option(name,item.revision));
  }
  if(v.length){
    const c=el("label",tr("Seçtiğim sürüme dönüşü onaylıyorum.","I confirm restoring the selected version."),"check"),x=el("input");
    x.type="checkbox";x.id="labRestoreCheck";c.prepend(x);
    const back=labButton(tr("Geri yükle","Restore"),()=>labAction({revision:labState.revision,record:current.id},"rollback",+choose.value));
    back.id="labRollback";back.disabled=true;x.onchange=()=>{back.disabled=!x.checked;};choose.onchange=()=>{x.checked=false;back.disabled=true;};
    box.append(choose,c,back);
  }
  box.append(el("h3",tr("Son işlemler","Recent activity")));
  const captions={approve:tr("Onay","Approved"),proposal:tr("Öneri","Proposal"),history:tr("Veri","Data"),rollback:tr("Geri alma","Restored"),
    tool:tr("Araç","Tool"),compare:tr("Karşılaştırma","Compared"),edit:tr("Düzenleme","Edited"),reject:tr("Ret","Rejected")};
  for(const e of labState.events){
    const row=el("details");row.append(el("summary","#"+e.seq+" · "+captions[e.action]+" · "+(toolTitles()[e.tool]||e.family&&familyLabel(e.family)||"v"+(e.revision||0))),
      el("small",e.at+" · "+e.model),el("code",e.history||e.source||"—"),el("code",e.draft||e.decision||""));
    box.append(row);
  }
  box.append(el("code","SHA-256 · "+(labState.seal||"—")));return box;
}
function drawLab(){
  const modal=$("studioDialog"),top=el("div",undefined,"labHead"),tabs=el("div",undefined,"labActions");
  const title=el("h2",tr("Model Atölyesi","Model Studio"));title.id="labTitle";
  top.append(title,el("b","v"+labState.revision+"  ·  "+current.id.slice(0,8),"labTag"),
    labButton(tr("Kapat","Close"),()=>modal.close()));
  for(const [key,text] of Object.entries({edit:tr("Denklem ve teklifler","Equation & offers"),policy:tr("Politika ve stres","Policy & stress"),data:tr("Kalibrasyon","Calibration"),log:tr("Sürümler","Versions")})){
    const b=labButton(text,async()=>{if(key==="log"){try{labState=await api("studio/state",labRef());}catch(e){return labMessage(labError(e));}}
      labPage=key;drawLab();},labPage===key?"picked":"");b.id="lab-tab-"+key;tabs.append(b);
  }
  const header=el("div",undefined,"labHeader");header.append(top,tabs);
  const grid=el("div",undefined,"studioGrid"),right=el("section",undefined,"labPreview");right.id="labPreview";
  const left=({edit:assumptions,policy:limits,data:dataPane,log:timeline})[labPage]();
  left.className="labInputs";grid.append(left,right);
  const status=el("div",undefined,"labStatus");status.id="labStatus";status.setAttribute("role","status");
  const apply=labButton(labPage==="data"?tr("Test et ve öner","Test & propose"):tr("Taslak oluştur","Create draft"),()=>runLab(labPage==="data"?"analyze":"manual"),"primary");
  apply.id="labSubmit";apply.hidden=labPage==="log";
  const bar=el("div",undefined,"labFooter");bar.append(status,apply);
  modal.replaceChildren(header,grid,bar);modal.scrollTop=0;
  if(labDraft)previewCard(labDraft);else schedulePreview(true);
}
function labMessage(text,bad=true){
  if(!$("labStatus"))return;
  $("labStatus").classList.toggle("warn",bad);put("labStatus",text);
}
async function openStudio(page="edit",draft=null,edit=null){
  if(!current)return;
  const dialog=$("studioDialog"),id=current.id;
  clearTimeout(labTimer);labSeq++;
  if(!dialog.open)dialog.showModal();
  dialog.replaceChildren(el("p",tr("Karar okunuyor…","Reading decision…"),"labBlock"));
  try{
    labState=await api("studio/state",labRef());
    if(id!==current?.id||!dialog.open)return;
    if(labState.active!==id){
      dialog.replaceChildren(el("p",errText("archived"),"labBlock"),labButton(tr("Güncel kararı aç","Open active decision"),async()=>{
        openSaved(await api("decisions/"+labState.active));openStudio(page);
      }),labButton(tr("Kapat","Close"),()=>dialog.close()));return;
    }
    labSpec=structuredClone(edit||labState.spec);labPage=page;labDraft=draft;
    if(edit)labSpec.family="manual";
    drawLab();
  }catch(e){
    dialog.replaceChildren(el("p",labError(e),"labBlock"),labButton(tr("Kapat","Close"),()=>dialog.close()));
  }
}
function schedulePreview(instant=false){
  labDraft=null;clearTimeout(labTimer);labSeq++;
  $("labSubmit").disabled=true;
  $("labPreview").replaceChildren();
  labMessage(tr("Önizleme hesaplanıyor…","Updating preview…"),false);
  if(instant)runLab("preview");else labTimer=setTimeout(()=>runLab("preview"),240);
}
async function loadHistory(file,kind){
  const id=current.id,ref=labRef();
  const seq=++labSeq;clearTimeout(labTimer);
  $("labSubmit").disabled=true;
  labMessage(tr("Veri doğrulanıyor…","Validating data…"),false);
  try{
    if(file?.size>2097152)throw Error("history");
    const raw=file||new Blob([(await api("studio/example")).csv]);
    const h=await api("studio/history?"+new URLSearchParams({...ref,confirmed:true,kind}),raw);
    if(id!==current?.id||seq!==labSeq)return;
    labState.history=h;labDraft=labAnalysis=null;showCharts();drawLab();
  }catch(e){labMessage(labError(e));}
}
async function runLab(op){
  const seq=++labSeq;
  const payload={...labRef(),revision:labState.revision,history_id:labState.history?.sha256||""};
  if(op==="analyze")Object.assign(payload,{window:labSpec.window,family:labFamily});
  else payload.spec=labSpec;
  $("labSubmit").disabled=true;
  try{
    const data=await api("studio/"+op,payload);
    if(seq!==labSeq||!$("studioDialog").open)return;
    if(data.draft)labDraft=data;
    if(data.analysis){labAnalysis=data.analysis;showCharts();}
    previewCard(data);
    if(data.draft&&innerWidth<800)$("labPreview").scrollIntoView({block:"start"});
  }catch(e){
    if(seq!==labSeq)return;
    $("labPreview").replaceChildren(el("p",labError(e),"warn"));labMessage(labError(e));
    $("labSubmit").disabled=op==="preview"&&labPage!=="data";
  }
}
function previewCard(data){
  const v=data.view,n=$("labPreview"),win=labChoice(v);
  n.replaceChildren();
  const head=el("div",undefined,"labHead");
  head.append(el("h3",data.draft?tr("Önerilen sürüm","Proposed version"):tr("Canlı önizleme","Live preview")),el("b",familyLabel(data.spec.family),"labTag"));
  n.append(head);
  if(data.analysis){
    n.append(equationBox(data.spec),labRow("α / β",uiNumber(data.spec.alpha,5)+" / "+uiNumber(data.spec.beta,5)),analysisChart(data.analysis));
  }
  n.append(labRow(tr("Baz teklifi","Base offer"),rateLabel(labChoice(v,"base_choice")?.offer.rate)),
    labRow(tr("Korunan teklif","Protected offer"),rateLabel(win?.offer.rate),tr("Tüm zorunlu kontrolleri geçen en düşük baz maliyet","Lowest base cost passing all required checks")),
    labRow(tr("Dönem maliyeti","Term cost"),cashLabel(win?.period_cost)));
  if(data.draft)n.append(approval(data));
  n.append(costChart(v.base.outcomes),heatChart(v),learning(v.base,win,v.curves.days));
  if(data.draft)n.append(el("code","SHA-256 · "+data.seal));
  labMessage((labState.history?historyLabel(labState.history):tr("Varsayım · Geçmiş test yok","Assumption · No historical test"))+
    tr(" · Portföy düzeyinde. Onaya kadar değişmez."," · Portfolio level. Unchanged until approval."),false);
  $("labSubmit").disabled=!!data.draft;
}
$("studioDialog").onclose=()=>{clearTimeout(labTimer);labSeq++;};
$("studioNav").onclick=()=>openStudio();
refreshLab();updateStudioRef();
