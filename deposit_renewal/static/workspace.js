"use strict";
const uiNumber=(value,places=2)=>new Intl.NumberFormat(tr("tr-TR","en-US"),
  {minimumFractionDigits:places,maximumFractionDigits:places}).format(value);
const rateLabel=n=>n==null?tr("Seçim yok","No selection"):new Intl.NumberFormat(tr("tr-TR","en-US"),
  {style:"percent",maximumFractionDigits:5}).format(n);
const cashLabel=n=>n==null?"—":uiNumber(n)+tr(" TL"," TRY");
const viewName=k=>tr(names[k],phrases.get(names[k]));
const icon=name=>{
  const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
  const use=document.createElementNS(svg.namespaceURI,"use");
  use.setAttribute("href","#i-"+name);svg.append(use);return svg;
};
function setView(full){
  document.body.classList.toggle("fullscreen",full);
  $("chatNav").classList.toggle("current",full);
  $("home").classList.toggle("current",!full);
  $("expandChat").replaceChildren(icon(full?"close":"expand"));
  $("expandChat").setAttribute("aria-label",full?tr("Genel bakış","Overview"):tr("Sohbeti genişlet","Expand chat"));
  window.scrollTo(0,0);
  if(full)$("prompt").focus({preventScroll:true});
}
const homeAction=$("home").onclick;
$("home").onclick=()=>{if(document.body.classList.contains("fullscreen"))setView(false);else homeAction();};
$("chatNav").onclick=()=>{
  $("copilot").scrollIntoView({block:"center",behavior:prefs.quiet?"auto":"smooth"});
  $("prompt").focus({preventScroll:true});
};
$("howOpen").onclick=()=>{
  const dialog=$("howDialog");
  const head=el("div",undefined,"modalhead");
  const close=el("button",tr("Kapat","Close"));close.onclick=()=>dialog.close();
  head.append(el("h2",tr("Nasıl kullanılır","How to use")),close);
  const body=el("div",undefined,"modalbody");
  const rows=[
   ["Veriyi doğrulayın","Check the data","Örnek veriler varsayımdır. Veri bağla üzerinden dosyanızı seçin. Faizi ve para birimini doğrulayın. Varsayımlar bölümünde vade, kapasite ve kurum limitlerini kontrol edin.","Sample figures are assumptions. In Connect data, map a file and check rate units and currency. Review the term, funding capacity and policy limits in Assumptions.","connect"],
   ["Karşılaştırın","Compare funding","Baz, olağan koşullarda en düşük maliyetli uygun tekliftir. Birleşik stres, birden çok olumsuz değişimi birlikte uygular. Açık varsa teklif elenir. Ek koruma maliyeti iki seçimin baz koşullardaki farkıdır.","Base selects the cheapest feasible offer. Joint stress changes several assumptions together. An unfunded gap disqualifies the offer. Protection premium is the extra base cost of the stress-tested choice.","tabs"],
   ["Asistana sorun","Ask the assistant","Teklifleri karşılaştır ile başlayın. Asistan bu karara bağlıdır. Tutarları yerel araçlar hesaplar. Harici sağlayıcı eklemek için Ayarlar bölümünü kullanın.","Choose Compare offers in the assistant. It works on this decision. Local tools calculate the figures. External providers are optional and configured in Settings.","chatNav"],
   ["Modeli sınayın","Validate the model","Model Atölyesi’nde gerçekleşen tutarları yükleyin. Daha sonraki dönemlerde hatayı karşılaştırın. Değişiklikleri uygulamadan önce eski ve yeni sonuçları inceleyin.","Use Model Studio to load realized renewals. Compare errors on later dates. Inspect the old and proposed outcomes before approving a change.","studioNav"],
   ["Kaydedin ve inceleyin","Save and review","Kararı kaydet ile yerel bir kayıt oluşturun. Kayıtlar üzerinden yeniden açabilir veya JSON indir ile dışa aktarabilirsiniz.","Save decision creates a local record. Open Decisions to revisit it, or use Download JSON for a portable copy.","history"]];
  for(const [i,[t,e,dt,de,id]] of rows.entries()){
    const b=el("button",String(i+1).padStart(2,"0")+"   "+tr(t,e),"link");
    b.onclick=()=>{dialog.close();if(id==="tabs")$(id).scrollIntoView({block:"center"});else $(id).click();};
    body.append(b,el("p",tr(dt,de)));
  }
  dialog.replaceChildren(head,body);dialog.showModal();
};
function assistantLabel(){put("assistantTitle",tr("Karar asistanı","Decision assistant"));}
assistantLabel();
$("expandChat").onclick=()=>setView(!document.body.classList.contains("fullscreen"));
$("editInputs").onclick=()=>{
  $("parameters").scrollIntoView({block:"center",behavior:prefs.quiet?"auto":"smooth"});
  $("profile").focus({preventScroll:true});
};
function preferences(ai){
  $("appearance").hidden=ai;$("connections").hidden=!ai;
  $("appearanceTab").setAttribute("aria-pressed",String(!ai));
  $("providerTab").setAttribute("aria-pressed",String(ai));
  if(!$("preferences").open)$("preferences").showModal();
  if(ai)window.loadConnections?.();
}
$("prefs").onclick=$("appearanceTab").onclick=()=>preferences(false);
$("aiSettings").onclick=$("providerTab").onclick=()=>preferences(true);
$("language").value=root.lang;
$("theme").value=root.dataset.theme;
$("quiet").checked=!!prefs.quiet;
$("learnMode").checked=!!prefs.learn;
let themeQueue=Promise.resolve(),changesMade=0;
function themeControl(){
  const dark=root.dataset.theme==="dark", b=$("themeSwitch");
  b.replaceChildren(icon(dark?"sun":"moon"),el("span",dark?tr("Açık tema","Light mode"):tr("Koyu tema","Dark mode")));
  b.title=dark?tr("Açık temaya geç","Switch to light mode"):tr("Koyu temaya geç","Switch to dark mode");
  b.setAttribute("aria-label",b.title);
  b.setAttribute("aria-pressed",String(dark));
}
themeControl();
$("themeSwitch").onclick=()=>{
  $("theme").value=root.dataset.theme==="dark"?"light":"dark";
  $("theme").dispatchEvent(new Event("change",{bubbles:true}));
};
function setAppearance(event){
  if(event){
    changesMade++;
    const choice={lang:$("language").value,theme:$("theme").value,motion:$("quiet").checked?"quiet":"full"};
    themeQueue=themeQueue.then(()=>api("appearance",choice)).catch(()=>{});
  }
  prefs={lang:$("language").value,theme:$("theme").value,quiet:$("quiet").checked,learn:$("learnMode").checked};
  try{localStorage.setItem(uiKey,JSON.stringify(prefs));}catch{}
  en=prefs.lang==="en";appearance();syncLanguage();themeControl();assistantLabel();window.refreshDesk?.();
  for(const n of document.querySelectorAll('#settings [inputmode="decimal"]')){
    if(/^\d+[.,]\d+$/.test(n.value))n.value=n.value.replace(/[.,]/,tr(",","."));
  }
  if(current)flowView(viewData,selectedOffer);
  window.translateChat?.();
  window.renderTrial?.();
  window.refreshLab?.();
}
for(const id of ["language","theme","quiet","learnMode"])$(id).onchange=setAppearance;

let viewData,selectedOffer;
function graphEl(name,attrs,parent){
  const n=document.createElementNS("http://www.w3.org/2000/svg",name);
  for(const [key,val] of Object.entries(attrs))n.setAttribute(key,val);
  parent.append(n);return n;
}
// Tie the conclusion directly to the scenario and the exact rejected offer.
function explainChoice(){
 const {results:v,inputs}=current.decision;
 const base=v.base.outcomes.find(o=>o.offer.id===v.base_choice.selected);
 const safe=v.base.outcomes.find(o=>o.offer.id===v.protected_choice.selected);
 const blocked=v.stresses.filter(x=>inputs.required.includes(x.id)).find(x=>
   base&&x.outcomes.some(o=>o.offer.id===base.offer.id&&o.violations.length));
 const host=$("summaryStory");
 let line,inspect;
 if(!base){
   line=tr("Baz koşullarda seçilebilecek teklif yok. Eksik verileri ve kısıtları inceleyin.","No base offer can be selected. Review missing inputs and constraints.");
 }else if(blocked){
   const hit=blocked.outcomes.find(o=>o.offer.id===base.offer.id);
   const loss=+hit.uncovered>0?miniCash(hit.uncovered):null;
   line=viewName(blocked.id)+" · "+(loss?
     tr(rateLabel(base.offer.rate)+" teklifte "+loss+" açık kalıyor.", "At "+rateLabel(base.offer.rate)+", funding falls short by "+loss+"."):
     tr(rateLabel(base.offer.rate)+" teklif koşulları karşılamıyor.", "The "+rateLabel(base.offer.rate)+" offer fails the constraints."));
   if(!safe)line+=tr(" Tüm zorunlu koşulları geçen teklif yok."," No offer passes all required conditions.");
   inspect=()=>{scenarioView(blocked.id);flowView(blocked,base.offer.id);};
 }else if(safe){
   line=inputs.required.length?tr("Baz teklif zorunlu stresleri de geçiyor.","The base offer also passes the required stresses."):
    tr("Zorunlu stres seçilmedi. Seçimi yalnızca baz koşullar belirliyor.","No stress is mandatory. Selection uses base conditions alone.");
 }else line=tr("Ortak seçim yapılamadı. Verileri ve kısıtları kontrol edin.","No common selection. Review data and limits.");
 const reviewing=blocked&&active===blocked.id&&selectedOffer===base.offer.id;
 const inspectButton=el("button",inspect?tr("Açığı incele","Inspect stress"):tr("Stres haritası","Stress map"));
 if(blocked&&!(+blocked.outcomes.find(o=>o.offer.id===base.offer.id).uncovered>0))
   inspectButton.textContent=tr("Stresi incele","Inspect stress");
 if(reviewing)inspectButton.textContent=tr("Baza dön","Back to base");
 inspectButton.append(icon("arrow"));
 inspectButton.onclick=()=>{
   if(reviewing)scenarioView("base");else if(inspect)inspect();else{chartKey="heat";showCharts();}
   $(inspect?"analysisDesk":"insights").scrollIntoView({block:"nearest",behavior:prefs.quiet?"auto":"smooth"});
 };
 host.replaceChildren(icon("scale"),el("span",line),inspectButton);
}
function ribbonChart(chart,s,row,short){
 const items=[[row.retained,tr("Yenilenen","Renewed"),"var(--bar1)"],
   [row.funded,tr("İkame fon","Replacement"),"var(--bar2)"],
   [row.uncovered,tr("Fonlama açığı","Shortfall"),"var(--hot)"]].filter(([n],i)=>i<2||+n>0);
 const panel=el("div",undefined,"flowSplit");
 const svg=graphEl("svg",{viewBox:"0 0 270 160",preserveAspectRatio:"none",role:"img",
   "aria-label":tr("Anaparanın dağılımı","Principal allocation")},panel);
 const legend=el("div",undefined,"flowLabels");
 let y=29,offset=0;
 const gap=52/(items.length-1);
 for(const [i,[value,label,color]] of items.entries()){
   const size=+s.total>0&&value!=null?102*value/s.total:0;
   const dest=3+offset+i*gap;
   const node=el("div",undefined,"part part"+i);
   const msg=value==null?"—":cashLabel(value);
   node.append(el("span",label),el("b",value==null?"—":short(value)),el("small",value==null?"—":rateLabel(value/s.total)));
   node.title=msg;
   if(size>0){
     const group=graphEl("g",{fill:color},svg);
     graphEl("title",{},group).textContent=label+" · "+msg;
     graphEl("path",{d:"M8 "+y+" C116 "+y+" 154 "+dest+" 262 "+dest+
       " v"+size+" C154 "+(dest+size)+" 116 "+(y+size)+" 8 "+(y+size)+"Z","fill-opacity":.5},group);
     for(const [x,top] of [[0,y],[262,dest]])graphEl("rect",{x,y:top,width:8,height:size,rx:1.5},group);
     node.tabIndex=0;
     node.onfocus=node.onmouseenter=group.onmouseenter=()=>{group.classList.add("lit");node.classList.add("lit");};
     node.onblur=node.onmouseleave=group.onmouseleave=()=>{group.classList.remove("lit");node.classList.remove("lit");};
   }
   legend.append(node);offset+=size;y+=size;
 }
 panel.append(legend);
 chart.append(panel);
 if(row.retained==null){panel.hidden=true;chart.append(el("p",tr("Yenileme payı eksik.","Missing renewal share."),"warn"));}
 const meter=el("div",undefined,"room"),text=el("div");
 text.append(el("span",tr("İkame ihtiyacı / Kapasite","Funding need / Capacity")),el("b",(row.need==null?"—":short(row.need))+" / "+short(s.capacity)));
 meter.append(text);
 const bar=el("div",undefined,"roomTrack"),fill=el("div");
 fill.style.width=(row.need==null?0:+s.capacity>0?Math.min(100,row.need/s.capacity*100):+row.need?100:0)+"%";
 bar.append(fill);meter.classList.toggle("overLimit",+row.uncovered>0);meter.append(bar);
 chart.append(meter);
}
function flowView(s,offer){
  if(!s)return;
  viewData=s;
  const row=s.outcomes.find(x=>x.offer.id===offer)||s.outcomes[0];
  selectedOffer=row.offer.id;
  const chart=$("flowChart"), total=el("div",undefined,"flowTotal");
  const short=n=>Number(n)>=1e6?new Intl.NumberFormat(tr("tr-TR","en-US"),{maximumFractionDigits:3}).format(n/1e6)+tr(" mn TL","m TRY"):cashLabel(n);
  total.append(el("span",tr("Vadesi dolan tutar","Maturing principal")),el("strong",short(s.total)),el("small",viewName(s.id)+" · "+rateLabel(row.offer.rate)+tr(" teklif"," offer")));
  chart.replaceChildren(total);
  ribbonChart(chart,s,row,short);
  explainChoice();
  const required=s.id==="base"||current.decision.inputs.required.includes(s.id);
  $("scenarioRead").replaceChildren(el("span",required?tr("Zorunlu","Required"):tr("Bilgi amaçlı","Informational")),
    el("span",tr("İkame faizi ","Funding rate ")+rateLabel(s.funding_rate)),
    el("span",tr("En az yenileme ","Min. renewal ")+rateLabel(s.min_share)));
  $("flowChoice").replaceChildren();
  if(s.outcomes.length>5){
    const picker=el("select");
    picker.setAttribute("aria-label",tr("Teklif","Offer"));
    for(const x of s.outcomes)picker.add(new Option(rateLabel(x.offer.rate)+" · "+x.offer.id,x.offer.id));
    picker.value=selectedOffer;picker.onchange=()=>flowView(s,picker.value);
    $("flowChoice").append(picker);
  }else for(const x of s.outcomes){
    const b=el("button",rateLabel(x.offer.rate));
    b.setAttribute("aria-pressed",String(selectedOffer===x.offer.id));
    b.onclick=()=>flowView(s,x.offer.id);$("flowChoice").append(b);
  }
  put("flowNote",row.violations.length?tr("Elendi · ","Rejected · ")+row.violations.map(v=>en?fragments.get(reasons[v]):reasons[v]).join(", "):
    tr("Kalan kapasite ","Capacity left ")+short(row.headroom));
  $("flowNote").classList.toggle("warn",!!row.violations.length);
  if(prefs.learn||["loss","cost"].includes(window.activeChart?.()))window.showCharts?.();
}
if(current)scenarioView(active);

async function reflectTheme(){
 const at=changesMade;
 try{
  await themeQueue;
  const v=await api("appearance");
  if(at!==changesMade||!v.theme||document.querySelector("dialog[open]"))return;
  if(root.lang!==v.lang||root.dataset.theme!==v.theme||root.dataset.motion!==v.motion){
   $("language").value=v.lang;$("theme").value=v.theme;$("quiet").checked=v.motion==="quiet";setAppearance();
  }
 }catch{}
}
if(!launchParams.has("launch"))reflectTheme();
window.addEventListener("focus",reflectTheme);

// A single set of actions stays reachable when the layout changes.
const wideDesk=matchMedia("(min-width:1280px)");
function positionTools(){
  if(wideDesk.matches)document.querySelector(".navEnd").before($("deskActions"));
  else document.querySelector(".heading").after($("deskActions"));
}
wideDesk.addEventListener("change",positionTools);
positionTools();
