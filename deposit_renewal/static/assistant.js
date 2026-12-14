"use strict";
// Bind actions to their starting preview, never a saved row or an arbitrary DOM selector.
const trialTrail=[];
function showAssistantView(view){
  if(view==="studio")return openStudio();
  if(["cost","cross","heat","cap","gap","loss"].includes(view)){
    chartKey=view;showCharts();
    document.querySelector('[data-chart="'+view+'"]')?.scrollIntoView({block:"center"});
  }else if(["base","joint","severe"].includes(view))scenarioView(view);
  else if(["tr","en","light","dark","learn"].includes(view)){
    if(view==="learn")$("learnMode").checked=!$("learnMode").checked;
    else $(["tr","en"].includes(view)?"language":"theme").value=view;
    setAppearance(true);
  }else if(["reports","methods","connect","openQuick","history","prefs","aiSettings","howOpen","marketOpen"].includes(view)){
    $(view).click();
  }else throw Error("ambiguous");
}
async function applyAssistant(turn,initial,serial,before,operation){
  const ev=turn.command, undo=ev.view==="undo";
  const check=()=>{
    if(current?.id!==initial||generation!==serial||operation?.signal.aborted)throw Error("stale");
  };
  check();
  if(ev.tool==="workspace_action"&&!undo){
    delete turn.command;delete turn.retry;
    await showAssistantView(ev.view);
    turn.note=["Görünümü güncelledim. Karar değişmedi.","Updated the view. The decision is unchanged."];
    return;
  }
  const prev=trialTrail.at(-1);
  if(undo&&prev?.to!==initial)throw Error("no_undo");
  const req=undo?prev.req:ev.request;
  const result=await api("evaluate",req);
  check();
  if(result.id!==(undo?prev.from:ev.preview))throw Error("stale");
  delete turn.command;delete turn.retry;
  if(undo)trialTrail.pop();
  else if(initial!==result.id){
    if(prev?.to!==initial)trialTrail.length=0;
    trialTrail.push({from:initial,to:result.id,req:before,view:active});
    if(trialTrail.length>12)trialTrail.shift();
  }
  generation++;
  dataset=req.dataset;mapping=req.mapping||null;
  loadSettings(req);thread.key=result.id;
  show(result,req);
  message("notice");message("error");
  const view=undo?prev.view:ev.view;
  if(view==="base"||(["joint","severe"].includes(view)&&req.stresses[view]))scenarioView(view);
  if(undo)turn.note=["Önceki varsayımları geri yükledim.","Restored the previous assumptions."];
  else if(ev.tool==="fetch_market"){
    const m=result.source.market;
    turn.note=m.active?[m.code+" bağlandı. Teklif farkı "+m.bp_display+" baz puan.",m.code+" connected. Offer spread is "+m.bp_display+" bp."]:
      [m.code+" alındı. Karşılaştırma kapalı. "+m.reason,m.code+" retrieved. Comparison disabled ("+m.status+")."];
  }else{
    const r=result.decision.results, rows=r.base.outcomes, gaps=rows.filter(x=>+x.uncovered>0);
    const rate=rows.find(x=>x.offer.id===r.protected_choice.selected)?.offer.rate;
    const first=gaps[0],same=first&&gaps.length===rows.length&&rows.every(r=>r.uncovered===first.uncovered);
    const minimum=result.decision.inputs.profile.min_retention;
    const low=rows.every(r=>r.violations.includes("below_min_retention"));
    turn.note=["Ana ekran güncellendi. ","Dashboard updated. "].map((start,i)=>{
      const t=(a,b)=>i?b:a;
      const value=x=>new Intl.NumberFormat(i?"en-US":"tr-TR").format(x)+t(" TL"," TRY");
      let note=start;
      if(same)note+=t("Her teklifte "+value(first.need)+" gerekiyor. Kapasite "+value(first.funded)+" olduğu için "+value(first.uncovered)+" açık kalıyor. ",
        "Each offer needs "+value(first.need)+". Available funding covers "+value(first.funded)+", leaving a "+value(first.uncovered)+" gap. ");
      else if(gaps.length)note+=t(gaps.length+" teklifte ikame kapasitesi yetersiz. ",gaps.length+" offer(s) exceed replacement capacity. ");
      if(low)note+=t("Hiçbiri kurumun %"+(+minimum*100)+" yenileme sınırına ulaşmıyor. ","All fall short of the "+(+minimum*100)+"% renewal floor. ");
      note+=rate?t("Tüm zorunlu koşulları geçen en düşük maliyetli teklif %"+uiNumber(+rate*100,2)+".","Lowest cost passing all required conditions is "+uiNumber(+rate*100,2)+"%."):
        t("Zorunlu koşulları geçen teklif yok.","No offer passes all required checks.");
      return note+t(" Önizleme kaydedilmedi."," Unsaved preview.");
    });
  }
}
function renderTrial(){
  const box=$("trialView"), s=current?.source, trail=trialTrail.at(-1);
  const canUndo=!!requestData&&!!trail&&trail.to===current?.id;
  box.replaceChildren();box.hidden=!current||(!canUndo&&!s?.full_funding_estimates);
  if(box.hidden)return;
  const top=el("div",undefined,"trialHeading");
  top.append(el("h2",current.saved_utc?tr("Senaryo kaydı","Saved scenario"):tr("Senaryo önizlemesi","Scenario preview")));
  if(canUndo)top.append(labButton(tr("Geri al","Undo"),async()=>{
    if(job)return;
    try{await applyAssistant({command:{view:"undo"}},current.id,generation,requestData);}
    catch(e){message("error",errText(e.message));}
  }));
  box.append(top);
  const est=s.full_funding_estimates;
  if(est&&!s.studio){
    const rows=current.decision.results.base.outcomes;
    const gap=rows.some(r=>+r.uncovered>0);
    const term=current.decision.inputs.renewal_term;
    box.append(el("p",tr("Baz · ","Base · ")+term.start+" → "+term.end+tr(" · İkame faizi "," · Funding rate ")+rateLabel(current.decision.inputs.base.funding_rate)));
    if(gap)box.append(el("p",tr("Açık olan satırlarda maliyet, ikame ihtiyacının tamamı aynı faizle bulunabilseydi ödenecek tutardır. Bu tutar karar hesabına girmez.","Rows with a gap assume all missing funds could be borrowed at the same rate. These illustrative costs are excluded from the decision."),"trialAlert"));
    const grid=el("div",undefined,"trialGrid");
    const labels=[tr("Teklif","Offer"),tr("Yenilenen","Renewed"),tr("İkame","Replacement"),tr("Açık","Gap"),tr("Dönem maliyeti","Term cost")];
    for(const h of labels)grid.append(el("small",h));
    for(const r of rows){
      const ref=est.find(v=>+v.rate===+r.offer.rate);
      const values=[rateLabel(r.offer.rate),miniCash(r.retained),miniCash(r.need),miniCash(r.uncovered),
        (r.period_cost==null?"* ":"")+cashLabel(r.period_cost??ref?.cost)];
      values.forEach((v,i)=>{
        const cell=el("div",v,i===3&&+r.uncovered>0?"trialAlert":"");cell.dataset.label=labels[i];grid.append(cell);
      });
    }
    box.append(grid);
    const explanation=el("details",undefined,"trialCalc");
    explanation.append(el("summary",tr("Maliyet nasıl oluştu?","How is the cost calculated?")));
    for(const q of est){
      explanation.append(el("p",rateLabel(q.rate)+" · "+tr("Yenileme ","Renewal ")+cashLabel(q.renewal_cost)+
        tr(" + ikame "," + replacement ")+cashLabel(q.funding_cost)+tr(" · Ağırlıklı yıllık oran "," · Annual blended rate ")+rateLabel(q.annual_rate)));
    }
    explanation.append(el("small",tr("Her tutarı kendi yıllık basit faizi ve vade günüyle çarpıp 365’e bölüyoruz. Toplamı en sonda yuvarladığımız için satırda bir kuruş fark olabilir.",
      "Each amount is multiplied by its simple annual rate and days, then divided by 365. Rounding the sum at the end can cause a one-cent difference.")));
    box.append(explanation);
    if(gap)box.append(el("small",tr("* Tam fonlama varsayımı. İhlaller teklif tablosunda.","* Assumes full funding. See the offer table for violations.")));
  }
  if(s.market)box.append(el("p",s.market.code+" · "+(s.market.active?s.market.bp_display+" bp":tr("Karşılaştırma kapalı","Comparison off"))));
}
