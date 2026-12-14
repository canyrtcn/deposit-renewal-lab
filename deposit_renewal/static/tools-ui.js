"use strict";
(()=>{
const {tag,button,show,row,cash}=window.deskUI;
function reportData(record,scope){
 const d=record.decision,v=d.results,t=d.inputs.renewal_term;
 const rows=[];
 for(const s of [v.base,...v.stresses]){
  if(scope!=="all"&&s.id!==scope)continue;
  s.outcomes.forEach((o,i)=>{
   const num=n=>n==null?null:/^-?[0-9]+(?:\.[0-9]+)?$/.test(String(n))?String(n):null;
   rows.push({
    Scenario:["base","joint","severe","review"].includes(s.id)?s.id:"other",
    Required:+(s.id==="base"||d.inputs.required.includes(s.id)),OfferNumber:i+1,
    OfferRate:num(o.offer.rate),RenewalShare:num(o.share),FundingRate:num(s.funding_rate),
    PrincipalTRY:num(s.total),RetainedTRY:num(o.retained),NeedTRY:num(o.need),CapacityTRY:num(s.capacity),
    GapTRY:num(o.uncovered),TermCostTRY:num(o.period_cost),ScenarioEligible:+(!o.violations.length&&o.share!=null),
    BaseChoice:+(v.base_choice.selected===o.offer.id),ProtectedChoice:+(v.protected_choice.selected===o.offer.id)
   });
  });
 }
 return {decision:d.decision_sha256,start:t.start,end:t.end,rows};
}
function powerCSV(data){
 const cols=Object.keys(data.rows[0]),dates=[data.start,data.end].map(d=>/^\d{4}-\d\d-\d\d$/.test(d)?d:"");
 const key=/^[a-f0-9]{64}$/.test(data.decision)?data.decision:"";
 return "\uFEFF"+[["DecisionSHA256","StartDate","EndDate",...cols],...data.rows.map(r=>[key,...dates,...cols.map(c=>r[c])])].map(x=>x.join(",")).join("\r\n")+"\r\n";
}
function printable(data){
 const page=document.implementation.createHTMLDocument(tr("Yenileme raporu","Renewal report"));
 page.documentElement.lang=root.lang;
 const meta=tag("meta");meta.setAttribute("charset","utf-8");page.head.prepend(meta);
 const policy=tag("meta");policy.httpEquiv="Content-Security-Policy";policy.content="default-src 'none';style-src 'unsafe-inline'";page.head.append(policy);
 page.head.append(tag("style","body{font:14px/1.5 system-ui;color:#132e26;margin:4%}h1{border-bottom:3px solid #146852}table{border-collapse:collapse;width:100%}td,th{text-align:right;padding:6px;border-bottom:1px solid #b7cdc3}th{background:#e7f1eb}tr{break-inside:avoid}small{overflow-wrap:anywhere}@page{size:landscape}"));
 page.body.append(tag("h1","Deposit Renewal Lab · "+page.title),tag("p",data.start+" → "+data.end+" · TRY · ACT/365F"),tag("small","SHA-256  "+data.decision));
 page.body.append(tag("p",tr("Aynı teklifin her koşuldaki tutarını ayrı okuyun. Senaryoları toplamayın. Boş maliyet, eksik giriş veya fonlama açığı anlamına gelir.","Read each scenario separately. Do not sum alternatives. A missing cost indicates incomplete inputs or a funding gap.")));
 let scenario,table;
 for(const r of data.rows){
  if(scenario!==r.Scenario){
   scenario=r.Scenario;
   page.body.append(tag("h2",viewName(scenario)+" · "+(r.Required?tr("Zorunlu","Required"):tr("Bilgi amaçlı","Informational"))));
   page.body.append(tag("p",tr("Anapara ","Principal ")+cash(r.PrincipalTRY)+tr(" · İkame faizi "," · Funding rate ")+rateLabel(r.FundingRate)+tr(" · Kapasite "," · Capacity ")+cash(r.CapacityTRY)));
   table=tag("table");const head=tag("tr");
   for(const title of [tr("Teklif","Offer"),tr("Pay","Share"),tr("Kalan","Retained"),tr("İkame","Need"),tr("Açık","Gap"),tr("Maliyet","Term cost"),tr("Uygun","Eligible"),tr("Seçim","Selection")])head.append(tag("th",title));
   table.append(head);page.body.append(table);
  }
  const line=tag("tr");
  for(const text of [rateLabel(r.OfferRate),rateLabel(r.RenewalShare),cash(r.RetainedTRY),cash(r.NeedTRY),cash(r.GapTRY),cash(r.TermCostTRY),r.ScenarioEligible?"✓":"—",
    [r.BaseChoice?tr("Baz","Base"):"",r.ProtectedChoice?tr("Korumalı","Protected"):""].filter(Boolean).join(" / ")])line.append(tag("td",text));
  table.append(line);
 }
 page.body.append(tag("p",tr("Korumalı seçim tüm zorunlu koşulları geçer. Maliyet = (kalan × teklif faizi + ihtiyaç × ikame faizi) × gün / 365. Sonuçlar varsayımlara bağlıdır.","Protected selection passes all mandatory scenarios. Cost = (retained × offer rate + need × replacement rate) × days / 365. Results depend on assumptions.")));
 return "<!doctype html>"+page.documentElement.outerHTML;
}
window.openReports=()=>{
 const box=show(tr("Raporlar ve Power BI","Reports & Power BI")),record=current;
 if(!record||$("report").classList.contains("pending")){box.append(tag("p",tr("Önce hesaplamayı güncelleyin.","Update the calculation first.")));return;}
 const select=tag("select"),label=tag("label",tr("Rapor kapsamı","Report scope")),body=tag("div"),v=record.decision.results;
 select.id="reportScope";select.add(new Option(tr("Tüm senaryolar","All scenarios"),"all"));
 for(const s of [v.base,...v.stresses])select.add(new Option(viewName(s.id),s.id));
 label.append(select);box.append(label,body);
 function preview(){
  const data=reportData(record,select.value),actions=tag("div",null,"exportButtons");
  body.replaceChildren(row(tr("Senaryo × teklif · Satır","Scenario × offer · Rows"),String(data.rows.length)),
   row(tr("Fonlama açığı olan satır","Rows with a funding gap"),String(data.rows.filter(x=>+x.GapTRY>0).length)),
   row(tr("Dönem","Term"),data.start+" → "+data.end),tag("small","SHA-256  "+data.decision));
  for(const [ext,label,mime,build] of [["html",tr("Yazdırılabilir HTML","Printable HTML"),"text/html",printable],["csv","Power BI · CSV","text/csv",powerCSV],["json",tr("Özet JSON","Summary JSON"),"application/json",d=>JSON.stringify(d,null,2)]]){
   const btn=button(label,()=>host.exportFile("renewal-"+data.decision.slice(0,10)+"-"+select.value+"."+ext,build(data),mime+";charset=utf-8"),ext==="html"?"primary":"");
   btn.dataset.export=ext;actions.append(btn);
  }
  body.append(actions);
 }
 select.onchange=preview;preview();
 box.append(tag("p",tr("HTML raporunu tarayıcıda açıp PDF olarak yazdırabilirsiniz. Dosyalar yalnızca toplu karar tutarlarını içerir. Kurum dışına paylaşmadan önce kontrol edin.","Open the HTML report in a browser to print to PDF. Exports include aggregate decision amounts. Review them before sharing.")),
 tag("h3","Power BI Desktop"),tag("p",tr("Veri al → Metin/CSV → UTF-8 → Virgül. Dönüştür adımında İngilizce (ABD) ile sayıya çevirin. Rate ve Share sütunlarını yüzde biçiminde gösterin. Scenario ve OfferNumber ile süzün. Alternatif tekliflerin anaparalarını toplamayın.","Get data → Text/CSV → UTF-8 → Comma. Convert numeric fields using English (US) locale. Format Rate and Share as percentages. Filter by Scenario and OfferNumber. Never sum principal across alternative offers.")));
};
})();
