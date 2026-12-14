"use strict";
(()=>{
const tag=(type,text,cls)=>{const e=document.createElement(type);if(text!=null)e.textContent=text;if(cls)e.className=cls;return e;};
const button=(text,fn,cls)=>{const b=tag("button",text,cls);b.type="button";b.onclick=fn;return b;};
const center=!!$("shell"), dialog=$("resource");
const fmt=(n,d=2)=>Number(n).toLocaleString(root.lang,{minimumFractionDigits:d,maximumFractionDigits:d});
const cash=n=>n==null?"—":fmt(n)+tr(" TL"," TRY");
const rate=n=>n==null?"—":fmt(n,3)+"%";
const link=(name,url)=>{const a=tag("a",name);a.href=url;a.target="_blank";a.rel="noopener noreferrer";return a;};
function show(title){
 const header=tag("div",null,"resourceHead"),content=tag("div",null,"resourceBody");
 header.append(tag("h2",title),button(tr("Kapat","Close"),()=>dialog.close()));
 dialog.replaceChildren(header,content);if(!dialog.open)dialog.showModal();dialog.scrollTop=0;return content;
}
const quickTitle=()=>tr("Hızlı hesap","Quick calculator");
function methodology(){
 const box=show(tr("Yöntem ve hesaplar","Methodology"));
 for(const [title,equation,body] of [
 [tr("Yenileme ve açık","Renewal and shortfall"),"R = P × s       N = P − R       G = max(0, N − K)",
 tr("P vadesi dolan anapara, s yenilenen pay, R bankada kalan tutardır. N çıkan paranın yerine bulunacak fon, K kullanılabilir kapasite, G kapatılamayan açıktır. 100 milyonun %70’i çıkarsa 30 milyon kalır. 50 milyon kapasiteyle 20 milyon açık kalır.","P is maturing principal, s the share renewed, R the retained amount, N the funding need and K available capacity. G is the unfunded gap. When 70% of 100 million leaves, 30 million remains. With 50 million of capacity, the gap is 20 million.")],
 [tr("Dönem maliyeti","Term cost"),"C = (R × r + N × f) × d / 365",
 tr("r yıllık basit teklif faizi, f yıllık ikame faizi, d gerçek gün sayısıdır. %38 için 0,38 kullanılır. ACT/365F artık yılda da 365’e böler. 30 milyon %38 ve 70 milyon %45 ile 32 gün fonlanırsa maliyet 3.761.095,89 TL olur. Açık varsa tam maliyet hesaplanmaz.","r is the simple annual offer rate, f the replacement rate and d actual days. Enter 38% as 0.38 in the formula. ACT/365F uses 365 even in leap years. Funding 30 million at 38% and 70 million at 45% for 32 days costs TRY 3,761,095.89. A remaining gap prevents full pricing.")],
 [tr("İkame faizi tavanı ve başabaş","Funding ceiling and break-even"),"fₘₐₓ = (P × t − R × r) / N      f* = (R₂r₂ − R₁r₁) / (N₁ − N₂)",
 tr("t hedef yıllık ortalama maliyettir. Hızlı hesap hedefe uyacak en yüksek ikame faizini verir. Başabaş iki farklı teklifi eşitler. Paylar sabit, dönem ve anapara aynı olmalıdır. Payda sıfırsa tek çözüm yoktur. Piyasa tahmini yapılmaz.","t is the target blended annual cost. The calculator gives the highest funding rate that meets it. Break-even compares two offers at fixed renewal shares for the same term and principal. A zero denominator means no unique solution. Neither rate predicts the market.")],
 [tr("Seçim kuralı","Decision rule"),"min C(base)    ·    G = 0    ·    s ≥ sₘᵢₙ",
 tr("Baz seçim, olağan koşullardaki uygun teklifler arasında en düşük maliyeti arar. Korumalı seçim tüm zorunlu stresleri de geçer. Aradaki baz maliyet farkı ek koruma bedelidir. Bilgi amaçlı stres karar dışıdır. Hiçbir teklif uygun olmayabilir.","Base chooses the lowest-cost eligible offer. The protected choice must also pass each required stress. Its extra base cost is the protection premium. Informational stresses do not block an offer. No eligible offer is a valid outcome.")],
 [tr("Model ve doğrulama","Estimation and validation"),"ŝ = σ(α + βr)    ·    σ(z) = 1 / (1 + exp(−z))",
 tr("Manuel pay bir varsayımdır. Ağırlıklı model toplam gerçekleşen yenilemeyi toplam vadeye böler. Lojistik modelde α sabit, β faiz eğimidir. Tarih sırasıyla ileri yürüyen sınamada MAE mutlak hataların tutar ağırlıklı ortalamasıdır. Düşük hata nedensellik kanıtı değildir. Katsayı değişimleri onay bekler.","Manual shares are assumptions. A weighted estimate divides total realized renewals by total maturities. Logistic α is an intercept and β the rate slope. Walk-forward testing trains on earlier dates. MAE averages absolute errors by volume. Low error does not establish causality. Coefficient changes need approval.")],
 [tr("Piyasa, araştırma ve iz","Market, research and trace"),"i = (1 + r × d/365)^(365/d) − 1    ·    1 bp = 0.01 pp",
 tr("Basit faiz yıllık bileşik eşdeğere çevrilir. Karar anında bilinen yayımlar kullanılır. Haftalık geçişkenlik, faiz değişimlerinin eş zamanlı ve dört gecikmeli ilişkisini inceler. HAC standart hataları bağımlılığı hesaba katar. Bu araştırma teklif seçmez. Hesaplar yerel ve ondalıktır. Kaydetme, özet ve sürüm bilgisi üretir.","Compare like rates using an annual effective equivalent and releases known at the decision time. The weekly study relates changes through four lags with HAC uncertainty estimates. It cannot select an offer. Local decimal calculations, hashes and saved revisions support review.")]]){
 const section=tag("section");section.append(tag("h3",title),tag("code",equation),tag("p",body));box.append(section);
 }
}
const draft={principal:"100000000",days:"32",retention:"30",offer:"38",funding:"45",target:"42",capacity:"70000000"};
let ticket=0,lastManual;
const fieldNames=()=>({principal:tr("Anapara · TL","Principal · TRY"),days:tr("Vade · gün","Term · days"),retention:tr("Yenilenen pay · %","Renewed share · %"),exit:tr("Çıkan pay · %","Withdrawn share · %"),offer:tr("Yıllık teklif · %","Annual offer · %"),funding:tr("Yıllık ikame · %","Replacement rate · %"),capacity:tr("İkame kapasitesi · TL","Funding capacity · TRY"),target:tr("Hedef yıllık maliyet · %","Target annual cost · %")});
function parse(value){
 const text=value.trim(), turkish=root.lang==="tr";
 const pattern=turkish?/^(?:\d+|\d{1,3}(?:\.\d{3})+)(?:,\d{1,6})?$/:/^(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{1,6})?$/;
 if(!pattern.test(text))return "";
 return turkish?text.replaceAll(".","").replace(",","."):text.replaceAll(",","");
}
const decimalText=s=>root.lang==="tr"?s.replace(".",","):s;
function donut(parent,num,label,sub){
 const ns="http://www.w3.org/2000/svg",g=tag("div",null,"dial"),svg=document.createElementNS(ns,"svg");
 svg.setAttribute("viewBox","0 0 140 140");svg.setAttribute("aria-hidden","true");
 for(let i=0;i<2;i++){
  const ring=document.createElementNS(ns,"circle");
  for(const [k,v] of Object.entries({cx:70,cy:70,r:58,"stroke-width":12,fill:"none",pathLength:100,stroke:i?"var(--bar1)":"var(--bar2)","stroke-dasharray":i?num+" "+(100-num):"100 0",transform:"rotate(-90 70 70)"}))ring.setAttribute(k,v);
  svg.append(ring);
 }
 g.append(svg,tag("strong",label),tag("small",sub));parent.append(g);
}
function row(k,v,cls=""){
 const line=tag("div",null,"moneyRow "+cls);line.append(tag("span",k),tag("b",v));return line;
}
const helpText={
 compare:["Satırları yan yana okuyun. En düşük teklif faizi, daha çok fon gerektiriyorsa en ucuz çözüm olmayabilir.","Compare rows. A lower rate can cost more if it forces you to replace more withdrawals."],
 profile:["Kurumun faiz aralığı, adımı, asgari yenileme payı ve ikame limitini belirler.","Sets the institution’s rate range, increment, minimum renewal share and funding capacity."],
 start:["Paranın yenilendiği ve faiz işlemeye başladığı gün.","Settlement date when the renewal begins earning interest."],
 end:["Vadenin bittiği gün. Valör ile arasındaki fark maliyet hesabındaki gün sayısıdır.","Maturity date. The difference from settlement determines the interest period."],
 step:["İki izinli faiz arasındaki adım. 0,5 puan, örneğin %38 ile %38,5 arasındaki farktır.","Spacing of admissible rates. A 0.5 point step separates 38% from 38.5%."],
 bounds:["Kurumun izin verdiği en düşük ve en yüksek teklif faizleri.","Lower and upper bounds on offer rates allowed by this policy."],
 horizon:["Tahmin ile ölçüm arasındaki gözlem sayısı. Daha uzun ufuk daha ileri tarihleri test eder.","Observations separating the forecast origin and the outcome."],
 holdout:["Eğitime ayrılmayan ve geçmişten geleceğe testte kullanılan son tarih sayısı.","Number of final dates reserved for forward evaluation."],
 lookback:["Her eğitimde kullanılabilecek geçmiş tarih sayısı.","Number of preceding dates available at each training cutoff."],
 trace:["Kaynağı, yöntemi ve özet değerlerini kontrol edin. Farklı özet, değişen bir girdiye veya sonuca işaret eder.","Check source, method and hashes. Changed hashes indicate changed inputs or results."],
 limits:["Boş bırakırsanız uygulama çağrı sayısı, süre veya çıktı bütçesi koymaz. Sağlayıcının sınır ve ücretleri devam eder.","Blank fields disable app budgets for calls, time and output. Provider limits and charges still apply."],
 principal:["Bugün vadesi biten toplam mevduat. Çıkış ve yenileme bunun üzerinden hesaplanır.","Maturing deposit balance. Both withdrawals and renewals are shares of this amount."],
 days:["Valör ile vade sonu arasındaki gerçek gün sayısı. Yıllık oran gün/365 ile döneme çevrilir.","Actual days from settlement to maturity. Annual rates are scaled by days/365."],
 retention:["Bankada kalan pay. %30 girerseniz %70 için yeni kaynak gerekir.","Share that stays. A 30% renewal leaves 70% to replace."],
 exit:["Geri çekilen anapara yüzdesi. Kalan pay otomatik hesaplanır.","Percentage withdrawn. The renewal share updates automatically."],
 offer:["Bankanın yenilenen kısma ödeyeceği yıllık basit faiz.","Simple annual interest paid on the renewed portion."],
 funding:["Çıkan paranın yerine bulunan fonun yıllık basit faizidir. Bu oran yükseldikçe düşük yenileme daha pahalı olur.","Annual simple rate paid to replace withdrawals. A higher rate makes low retention more expensive."],
 capacity:["Bulunabilecek en yüksek ikame tutarı. İhtiyaç bunu aşarsa tam maliyet hesaplanamaz.","Most replacement funding available. A gap leaves full cost unknown."],
 target:["Toplam anapara için belirlediğiniz yıllık ortalama faiz tavanı. Buna göre ikame faizinin üst sınırı bulunur.","Your maximum blended annual rate. It determines how much you can pay for replacement funding."],
 base:["Normal koşullarda kısıtları geçen teklifler arasında en düşük dönem maliyetini verir.","Lowest term cost among eligible offers under normal assumptions."],
 protected:["Tüm zorunlu streslerden geçenler arasından baz maliyeti en düşük olan teklif.","Lowest base cost among offers passing every required stress."],
 premium:["Korumalı ve baz seçimlerin normal koşullardaki maliyet farkı. Stresin zararı değildir.","Extra base cost paid for the protected choice. It does not measure a stress loss."],
 flow:["Teklif veya senaryo seçin. Vadesi dolan paranın ne kadarının kaldığını ve ne kadarının ikame edildiğini karşılaştırın.","Choose a scenario and offer to compare retained and replaced balances."],
 cost:["Her teklifin tam fonlanan dönem maliyetini karşılaştırır. Uygunluğu ayrıca kontrol edin.","Compares full funding costs across offers. Check eligibility separately."],
 heat:["Satırlar teklifler, sütunlar senaryolardır. ✓ tüm koşullar sağlandı, × en az bir kısıt ihlali var. Hücrede yenilenen payı görürsünüz.","Rows are offers and columns are scenarios. ✓ passes all constraints, × fails at least one. The number is the renewal share."],
 cross:["İki teklifin dönem maliyetini eşitleyen ikame faizidir. Geçişin iki yanında ucuz teklif değişebilir.","Replacement rate where two offers cost the same. The cheaper offer can change across that point."],
 cap:["İkame ihtiyacının limitin ne kadarını tükettiğini gösterir. Aşan kısım açıktır.","Shows how much of the funding limit is needed. Excess is an uncovered gap."],
 gap:["Her teklif için tüm senaryolardaki en büyük fonlama açığını bulur. Bilgi amaçlı stresler de dahildir.","Largest funding gap for each offer across all scenarios, including informational stress."],
 loss:["Seçili teklifin her stres altında baza göre kaybettiği yenileme tutarı. Eksi değer daha çok yenileme demektir.","Drop in retained principal versus base for the selected offer. Negative values mean higher retention."],
 model:["Modeli yalnız eski tarihlerle kurup sonraki gerçekleşmelerle karşılaştırır. Düşük MAE daha iyidir.","Fits on earlier data and checks later outcomes. Lower mean absolute error is better."],
 market:["Aynı faiz bazına çevrilmiş, karar anında yayımlanmış veriyle karşılaştırır. Sıralamayı değiştirmez.","Compares like-for-like rates published by decision time. This does not change rankings."],
 review:["Kararın nedenlerini hesaplanan kanıtlarla açıklar. Yeni stresler onay bekler.","Explains the decision from computed evidence. New stress runs require confirmation."],
 chat:["Önce yerel araçları kullanın. Örnek komut “Alfa=0,01 beta=0,98”. Onay vermeden katsayılar değişmez.","Start with local tools. Try “Set alpha=0.01 beta=0.98”. Approval is required to change coefficients."],
 floor:["Politika ve kapasite koşullarını birlikte karşılayan en düşük yenileme payı.","Lowest renewal share satisfying both policy and capacity."],
 min:["Kapasite ve pay sınırlarını geçmek için tutulması gereken anapara.","Principal needed to pass capacity and minimum share constraints."],
 policy:["Zorunlu senaryo başarısızsa teklif seçilmez. Bilgi amaçlı senaryo sadece raporlanır.","A failed mandatory scenario blocks selection. Informational scenarios are reported only."],
};
const bubble=tag("div");bubble.id="hintBubble";bubble.setAttribute("popover","manual");bubble.setAttribute("role","tooltip");document.body.append(bubble);
let owner;
function hide(){if(bubble.matches(":popover-open"))bubble.hidePopover();owner=null;}
function hint(parent,key,description){
 if(!parent||(!description&&!helpText[key]))return;
 const message=()=>description||tr(...helpText[key]);
 const existing=parent.querySelector(".hint");if(existing){existing.setAttribute("aria-label",message());return;}
 const h=tag("span","?","hint");h.tabIndex=0;h.setAttribute("role","button");h.setAttribute("aria-label",message());
 function open(){
  bubble.textContent=message();owner=h;bubble.showPopover();
  const r=h.getBoundingClientRect(),b=bubble.getBoundingClientRect();
  bubble.style.left=Math.max(6,Math.min(r.left-24,innerWidth-b.width-12))+"px";
  bubble.style.top=Math.max(5,r.bottom+b.height+12>innerHeight?r.top-b.height-8:r.bottom+8)+"px";
 }
 h.onfocus=h.onmouseenter=open;h.onmouseleave=h.onblur=()=>{if(owner===h)hide();};
 h.onclick=e=>{e.stopPropagation();e.preventDefault();open();};
 h.onkeydown=e=>{if(["Enter"," "].includes(e.key)){e.preventDefault();open();}};
 parent.append(h);
}
window.deskHint=hint;
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&owner){e.preventDefault();hide();}});
document.addEventListener("scroll",hide,true);
document.addEventListener("pointerdown",e=>{if(e.target!==owner)hide();});
function quick(){
 const box=show(quickTitle()),grid=tag("div",null,"quickGrid"),fields=tag("div",null,"quickFields"),output=tag("div",null,"quickOutput");
 output.id="quickOutput";output.setAttribute("aria-live","polite");
 box.append(tag("p",tr("Dosya gerekmez. Yıllık yüzdeleri girin. Bu hesap ayrı çalışır ve karar kaydını değiştirmez.","No file needed. Enter annual rates as percentages. These figures are separate from the current decision.")),grid);
 grid.append(fields,output);
 let debounce;
 async function update(seq){
  const values={};
  for(const k of Object.keys(draft)){
   const n=$("q-"+k);if(!n)return;
   values[k]=parse(n.value);
  }
  try{
   if(!parse($("q-exit").value)||!Object.values(values).every(Boolean))throw Error();
   const r=await api("quick",values);
   if(seq!==ticket)return;
   Object.assign(draft,values);if(center){lastManual=r;refresh();}output.replaceChildren();output.dataset.state="ok";
   donut(output,+values.retention,fmt(values.retention,1)+"%",tr("Yenilenen","Renewed"));
   const pairs=[[tr("Kalan","Retained"),cash(r.retained)],[tr("İkame ihtiyacı","Funding need"),cash(r.need)],[tr("Karşılanan","Covered"),cash(r.covered)],[tr("Açık","Gap"),cash(r.gap),+r.gap?"bad":""],[tr("Yenileme faizi","Renewal interest"),cash(r.renewal)],[tr("İkame faizi tutarı","Replacement interest"),cash(r.replacement)],[tr("Dönem maliyeti","Term cost"),cash(r.total),"emphasis"],[tr("Yıllık ortalama","Blended annual"),rate(r.blended)],[tr("İkame faizi tavanı","Funding ceiling"),rate(r.ceiling),"emphasis"],[tr("+100 bp ek maliyet","+100 bp extra cost"),cash(r.sensitivity)]];
   output.append(...pairs.map(p=>row(...p)),tag("small",+r.gap?tr("Kapasite yetersiz. Açığın maliyeti bilinmiyor.","Capacity exceeded. The gap is unpriced."):!+r.need?tr("Tam yenileme. İkame gerekmiyor.","Fully renewed. No replacement needed."):+r.ceiling<0?tr("Sıfır ikame faiziyle bile hedef aşılıyor.","Even a zero replacement rate exceeds the target."):tr("Tavan, hedef maliyetin izin verdiği en yüksek ikame faizidir.","Ceiling is the highest replacement rate consistent with your target.")));
  }catch{if(seq===ticket){output.dataset.state="invalid";output.replaceChildren(tag("p",tr("Girdileri kontrol edin. Tutar pozitif, paylar ve faizler %0–100, vade 1–3660 tam gün olmalı.","Check inputs. Use positive principal, 0–100% shares and rates, and 1–3660 whole days."),"bad"));}}
 }
 for(const [k,name] of Object.entries(fieldNames())){
  const label=tag("label"),caption=tag("span",name),n=tag("input");n.id="q-"+k;n.inputMode="decimal";n.maxLength=28;
  n.value=decimalText(k==="exit"?String(100-Number(draft.retention)):draft[k]);
  n.oninput=()=>{
   if(k==="exit"||k==="retention"){
    const v=parse(n.value);
    $("q-"+(k==="exit"?"retention":"exit")).value=v&&+v<=100?decimalText(String((100000000-Math.round(+v*1e6))/1e6)):"";
   }
   const seq=++ticket;clearTimeout(debounce);output.dataset.state="pending";output.textContent=tr("Hesaplanıyor…","Calculating…");
   debounce=setTimeout(()=>update(seq),140);
  };
  hint(caption,k);label.append(caption,n);fields.append(label);
 }
 fields.append(button(tr("Formülleri göster","View formulas"),methodology,"link"));
 update(++ticket);
}
function refresh(){
 const legal=$("legal");
 const methods=()=>button(tr("Metodoloji","Methodology"),methodology,"plainLink");
 legal.replaceChildren(methods(),link("© 2026 canyrtcn","https://github.com/canyrtcn"),link("Apache-2.0","/license"),link("GitHub","https://github.com/canyrtcn/deposit-renewal-lab"));
 const start=button(quickTitle(),quick,"quickLaunch");start.id="openQuick";
 if(center){
  const box=$("mini");box.replaceChildren();
  if(mode==="workspace"){
   const head=tag("div",null,"miniHead"),data=tag("div",null,"miniData");
   head.append(tag("b",tr("Fonlama dağılımı","Funding mix")),tag("small",tr("Örnek · 32 gün","Sample · 32 days")));
   donut(data,80,"80%",tr("Yenilenen","Renewed"));
   const list=tag("div");
   list.append(row(tr("Anapara","Principal"),tr("100 mn TL","100m TRY")),row(tr("Yenilenen","Renewed"),tr("80 mn TL","80m TRY")),row(tr("İkame","Replacement"),tr("20 mn TL","20m TRY")));
   if(lastManual){
    head.lastChild.textContent=tr("Manuel · ","Manual · ")+draft.days+tr(" gün"," days");
    data.replaceChildren();
    donut(data,+draft.retention,fmt(draft.retention,1)+"%",tr("Yenilenen","Renewed"));
    list.replaceChildren(row(tr("Anapara","Principal"),cash(draft.principal)),row(tr("Yenilenen","Renewed"),cash(lastManual.retained)),row(tr("İkame","Replacement"),cash(lastManual.need)));
   }
   data.append(list);box.append(head,data,start);
  }
  box.hidden=mode!=="workspace";
  $("hero").parentElement.classList.toggle("wide",box.hidden);
 }else{
  const reports=button(tr("Raporlar ve Power BI","Reports & Power BI"),()=>window.openReports());reports.id="reports";
  const method=methods();method.id="methods";
  start.prepend(icon("calc"));method.prepend(icon("book"));reports.prepend(icon("bars"));
  $("deskActions").replaceChildren(start,method,reports);
  document.querySelectorAll(".summary h2").forEach((n,i)=>hint(n,["base","protected","premium"][i]));
  for(const [selector,k] of [[".flow h2","flow"],[".compare h2","compare"],[".details h2","cap"],["#parameters h2","profile"],["#settings h3","policy"],["#report>.evidence summary","trace"],["#auditPanel summary","trace"],["#aiOptions summary","limits"],["#marketTitle","market"],["#reviewTitle","review"],[".chatTop h2","chat"],["#stressCompare summary","policy"]])hint(document.querySelector(selector),k);
  for(const k of ["profile","funding","start","end"]){
   const l=$(k)?.parentElement;if(!l)continue;
   if(!l.querySelector(".hint")){const t=tag("span");l.prepend(t);t.append(t.nextSibling);}
   hint(l.firstElementChild,k);
  }
 }
}
window.refreshDesk=refresh;
window.deskUI={tag,button,show,row,cash,methodology};
refresh();
})();
