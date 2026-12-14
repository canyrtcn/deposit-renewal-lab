"use strict";
const historyLabel=h=>(h.kind==="synthetic"?tr("Sentetik","Synthetic"):tr("Gerçekleşme","Realized"))+" · "+h.dates+tr(" tarih"," dates");
const consumed=new Set();
function observeResult(v){
  if(v.record===current?.id&&v.analysis){labAnalysis=v.analysis;showCharts();}
}
function changes(diff){
  const n=el("div",undefined,"labChanges");
  const keys={funding:tr("İkame","Funding"),capacity:tr("Kapasite","Capacity"),step:tr("Adım","Step"),
    min_rate:tr("Alt faiz","Floor"),max_rate:tr("Üst faiz","Ceiling"),min_retention:tr("Alt pay","Min share"),
    equation:tr("Denklem","Equation"),family:tr("Model","Model"),alpha:"α",beta:"β",rate:tr("Faiz","Rate"),
    share:tr("Pay","Share"),factor:tr("Katsayı","Factor"),required:tr("Zorunlu","Required"),
    horizon:tr("Ufuk","Horizon"),lookback:tr("Eğitim","Lookback"),holdout:tr("Test","Test")};
  function visit(a,b,path=""){
    for(const [k,v] of Object.entries(a)){
      if(typeof v==="object")visit(v,b[k],v.id||names[k]&&viewName(k)||path);
      else if(v!==b[k]){
        const format=x=>typeof x==="boolean"?(x?tr("Evet","Yes"):tr("Hayır","No")):k==="family"?familyLabel(x):
          ["funding","min_rate","max_rate","min_retention","rate","step","share"].includes(k)?rateLabel(x):
          k==="capacity"?cashLabel(x):k==="equation"?x:String(x).replace(".",tr(",","."));
        n.append(labRow((path?path+" · ":"")+(keys[k]||k),format(v)+" → "+format(b[k])));
      }
    }
  }
  visit(diff.before,diff.after);
  if(!n.childElementCount)n.append(el("p",tr("Parametre değişmedi.","No parameter changes.")));
  return n;
}
async function labAction(data,action,target,feedback){
  const say=t=>{if(feedback)feedback.textContent=t;else labMessage(t);};
  try{
    if(data.record!==current?.id||consumed.has(data.draft))throw Error("stale");
    const answer=await api("studio/action",{...labRef(),revision:data.revision,draft:data.draft||"",action,target,
      confirmed:action==="approve"||action==="rollback"});
    if(action==="compare"){
      feedback.replaceChildren(changes(answer),labRow(tr("Korunan teklif","Protected offer"),
        rateLabel(labChoice(answer.view)?.offer.rate)+" → "+rateLabel(labChoice(data.view)?.offer.rate)),
        labRow(tr("Dönem maliyeti","Term cost"),cashLabel(labChoice(answer.view)?.period_cost)+" → "+cashLabel(labChoice(data.view)?.period_cost)));
      return;
    }
    if(data.draft)consumed.add(data.draft);
    labDraft=null;
    if(action==="edit")return openStudio("edit",null,answer.spec);
    if(action==="reject"){
      if($("studioDialog").open)await openStudio(labPage);else renderChat();
      return;
    }
    const saved=await api("decisions/"+answer.decision);
    $("studioDialog").close();openSaved(saved);setView(false);
  }catch(e){say(labError(e));}
}
function approval(v){
  const box=labBlock(tr("İnsan onayı","Human review"),"approval");
  if(consumed.has(v.draft)||current?.id!==v.record){box.append(el("small",tr("Taslak kapandı.","Draft closed.")));return box;}
  const feedback=el("div",undefined,"labFeedback"),buttons=el("div",undefined,"labActions");
  for(const [act,title] of [["compare",tr("Karşılaştır","Compare")],["edit",tr("Düzenle","Edit")],["reject",tr("Reddet","Reject")]]){
    const b=labButton(title,()=>labAction(v,act,undefined,feedback));b.dataset.action=act;buttons.append(b);
  }
  box.append(buttons,feedback);
  if(v.conditions_only)box.append(el("p",tr("Yalnız koşullar değişiyor. Yenileme modeli korunuyor.","Only conditions change. The renewal model stays fixed.")));
  if(v.simulation_only)box.append(el("p",tr("Sentetik geçmiş kurum kararına uygulanamaz.","Synthetic history cannot be applied to an institutional decision."),"warn"));
  if(v.allowed){
    const label=el("label",tr("Bu taslağın yeni sürüm olarak kaydını onaylıyorum.","I approve saving this draft as a new version."),"check");
    const tick=el("input");tick.type="checkbox";label.prepend(tick);
    const apply=labButton(tr("Onayla","Approve"),()=>{if(tick.checked){apply.disabled=true;labAction(v,"approve",undefined,feedback);}},"primary");
    apply.disabled=true;apply.dataset.action="approve";tick.onchange=()=>{apply.disabled=!tick.checked;};
    box.append(label,apply);
  }
  return box;
}
function toolCard(v){
  const shell=el("div",undefined,"toolPanel"),fresh=current?.id===v.record;
  if(v.before){
    shell.append(el("h3",tr("Katsayı değişimi","Coefficient adjustment")),equationBox(v.spec),
      changes({before:v.before,after:v.spec}),labRow(tr("Korunan teklif","Protected offer"),rateLabel(labChoice(v.view)?.offer.rate)));
    if(v.analysis)shell.append(analysisChart(v.analysis));
    shell.append(approval(v));
  }else if(v.analysis){
    const a=v.analysis;
    shell.append(el("h3",toolTitles()[v.tool]),el("small",historyLabel(a.history)+" · "+a.history.sha256.slice(0,10)),
      equationBox(v.spec),labRow("α / β",uiNumber(v.spec.alpha,5)+" / "+uiNumber(v.spec.beta,5)),
      analysisChart(a),el("p",labTip()),labRow(tr("Korunan teklif","Protected offer"),rateLabel(labChoice(v.view)?.offer.rate)));
    if(v.draft)shell.append(approval(v));
    else if(fresh)shell.append(labButton(tr("Denklem öner","Propose equation"),()=>send(toolTitles().propose_equation)));
  }else if(v.portfolio||v.market){
    shell.append(el("h3",toolTitles()[v.tool]));
    if(v.portfolio){
      const p=v.portfolio;
      shell.append(labRow(tr("Anapara","Principal"),cashLabel(p.total)),
        labRow(tr("Grup / Teklif","Groups / Offers"),p.groups+" / "+p.offers),
        labRow(tr("Eksik pay / Bazda elenen","Missing shares / Base exclusions"),p.missing+" / "+p.blocked),
        el("small",p.start+" → "+p.end));
    }
    if(v.market){
      const m=v.market;
      if(m.live_context){
        const t=m.live_context;
        shell.append(labRow(m.code,rateLabel(t.percent/100)),el("small",t.day+" · "+(t.stale?tr("Eski gözlem","Stale observation"):tr("Yalnız bağlam","Context only"))));
      }
      if(m.active){
        shell.append(labRow(m.code,rateLabel(+m.value_percent/100)),
          labRow(tr("Bileşik eşdeğer","Annual equivalent"),rateLabel(m.effective)),
          labRow(tr("Fark","Spread"),uiNumber(m.bp)+tr(" bp"," bp")),
          el("small",m.observed_on+" · "+m.published_at+" · Rev "+m.revision));
        shell.append(el("p",tr("Aynı vadeyi aynı koşullarla yenilediğimizi varsayarak basit teklifi yıllık bileşiğe çevirdim. Pozitif fark piyasanın üzerinde kaldığımızı gösterir.",
          "The offer is annualized assuming repeated renewal on the same terms. A positive spread means the offer is above the market average.")));
      }else shell.append(el("p",tr("Piyasa karşılaştırması kapalı. Uygun yayım ve faiz türünü piyasa panelinde kontrol edin.",
        "Comparison off. Check release time and rate type in the market panel.")));
    }
    if(v.report){
      for(const s of v.report.scenarios)shell.append(labRow(viewName(s.id),s.eligible+"/"+s.offers+tr(" uygun"," eligible")));
      shell.append(labButton(tr("JSON raporu indir","Download JSON report"),()=>host.exportReport(v),"primary"));
    }
  }else shell.append(financeCard(v));
  if(v.rows&&v.tool!=="analyze_market"){
    const table=el("table"),data=el("details",undefined,"labHeat");
    data.append(el("summary",tr("Teklif tablosu","Offer table")+" · "+viewName(v.scenario)+" · "+v.rows.length+"/"+v.count));
    const headings=el("tr");
    for(const title of [tr("Teklif","Offer"),tr("İhtiyaç","Need"),tr("Açık","Gap"),tr("Maliyet","Cost")])headings.append(el("th",title));
    table.append(headings);
    for(const r of v.rows){
      const row=el("tr");
      row.append(el("td",(r.eligible?"✓ ":"× ")+rateLabel(r.rate),r.eligible?"pass":"fail"),el("td",cashLabel(r.need)),
        el("td",cashLabel(r.gap)),el("td",cashLabel(r.cost)));
      table.append(row);
    }
    data.append(table);shell.append(data);
    if(v.tool==="run_stress"||v.tool==="check_constraints"){
      fundingBars(shell,v);
    }else if(v.tool==="find_break_even"&&fresh&&curveData?.cross)shell.append(crossing(current.decision.results,curveData.cross));
    else shell.append(costChart(v.rows.map(r=>({offer:r,period_cost:r.cost}))));
  }
  const proof=el("details");proof.append(el("summary",tr("Kanıt ve kaynak","Evidence & source")),el("code","ID · "+v.record),el("code","SHA-256 · "+v.source_sha256));
  if(v.analysis)proof.append(el("code","CSV · "+v.history));
  const jump=node=>{setView(false);node.scrollIntoView({block:"center"});};
  if(fresh)proof.append(labButton(tr("Karar izini aç","Open decision trace"),()=>{const e=$("evidence").parentElement;e.open=true;jump(e);}));
  shell.append(proof);
  if(fresh){
    const actions=el("div",undefined,"labActions");
    actions.append(labButton(tr("Yeni senaryo oluştur","New scenario"),()=>openStudio("policy")),
      labButton(tr("Grafikte göster","Show chart"),()=>{
        if(v.before){
    shell.append(el("h3",tr("Katsayı değişimi","Coefficient adjustment")),equationBox(v.spec),
      changes({before:v.before,after:v.spec}),labRow(tr("Korunan teklif","Protected offer"),rateLabel(labChoice(v.view)?.offer.rate)));
    if(v.analysis)shell.append(analysisChart(v.analysis));
    shell.append(approval(v));
  }else if(v.analysis){labAnalysis=v.analysis;chartKey="model";}
        else if(v.tool==="run_stress"){
          const clone=el("div",undefined,"capChart");
          clone.append(labRow(viewName(v.scenario),cashLabel(v.capacity)));
          fundingBars(clone,v);
          showCharts();$("insights").append(el("h3",tr("Sohbet senaryosu","Chat scenario")),clone);jump($("insights"));return;
        }else if(v.tool==="analyze_market"){jump(document.querySelector(".market"));return;}
        else chartKey=v.cross?"cross":v.tool==="check_constraints"?"cap":"cost";
        if(v.scenario&&v.scenario!==active)scenarioView(v.scenario);
        showCharts();jump($("insights"));
      }),labButton(tr("Varsayımları incele","Review assumptions"),()=>openStudio("edit")));
    if(!v.report)actions.append(labButton(tr("Rapor hazırla","Generate report"),()=>send(toolTitles().generate_report)));
    shell.append(actions);
  }
  return shell;
}
