"use strict";
// Geometry is for display only. Values, gaps, rankings and intersections come from Python.
function labButton(text,fn,cls){
  const b=el("button",text,cls);b.type="button";b.onclick=fn;return b;
}
function labRow(name,value,hint){
  const n=el("div",undefined,"labRow");
  n.append(el("span",name),el("b",value));
  if(hint){n.title=hint;n.tabIndex=0;}
  return n;
}
const familyLabel=k=>({manual:tr("Manuel","Manual"),logistic:tr("Lojistik","Logistic"),weighted:tr("Ağırlıklı","Weighted")})[k];
const pp=x=>uiNumber(x,3)+tr(" puan"," pp");
const labTip=()=>tr("Faizle yenilemenin birlikte değişmesi nedensellik kanıtı değildir.","A rate–renewal association does not establish causation.");
const labChoice=(view,key="protected_choice")=>view.base.outcomes.find(r=>r.offer.id===view[key].selected);
const miniCash=x=>new Intl.NumberFormat(tr("tr-TR","en-US"),{notation:"compact",maximumFractionDigits:2}).format(x)+tr(" TL"," TRY");
const labInk=["var(--cyan)","var(--copper)","var(--sky)"];
function plot(rows,series,xText,yText,axis,compact=yText,focus=-1,choose){
  const chart=el("div",undefined,"labPlot");
  if(!rows.length){chart.append(el("p",tr("Gösterilecek tam finansman yok.","No fully funded points.")));return chart;}
  const xs=rows.map(r=>+r[0]),ys=rows.flatMap(r=>r.slice(1).map(Number));
  const span=Math.max(...xs)-Math.min(...xs),lo=Math.min(...ys),hi=Math.max(...ys);
  const X=x=>span?12+376*(x-Math.min(...xs))/span:200;
  const Y=y=>hi===lo?76:138-124*(y-lo)/(hi-lo);
  const top=el("div",undefined,"labLegend");
  series.forEach(s=>top.append(el("span",s)));
  const frame=el("div",undefined,"labFrame"),scale=el("div",undefined,"labScale");
  const ticks=hi===lo?[hi]:[hi,(hi+lo)/2,lo];
  if(hi===lo)frame.classList.add("singleValue");
  const repeated=new Set(ticks.map(compact)).size<ticks.length;
  for(const n of ticks)scale.append(el("span",repeated?yText(n):compact(n)));
  frame.append(scale);
  // Only the path layer stretches. Markers live in the outer CSS pixel viewport.
  const svg=graphEl("svg",{role:"group","aria-label":axis,class:"plotSurface"},frame);
  const paths=graphEl("svg",{viewBox:"0 0 400 152",preserveAspectRatio:"none",class:"pathLayer","aria-hidden":"true"},svg);
  for(const y of hi===lo?[76]:[14,76,138])graphEl("path",{d:"M0 "+y+"h400",stroke:"var(--line)","stroke-dasharray":"3 4","vector-effect":"non-scaling-stroke"},paths);
  const foot=el("div",undefined,"labAxis");
  foot.append(el("span",xText(rows[0][0])),el("b",axis),el("span",xText(rows.at(-1)[0])));
  const read=el("div",undefined,"labRead");
  const marker=graphEl("path",{stroke:"var(--rule)","stroke-dasharray":"3 4","vector-effect":"non-scaling-stroke"},paths);
  const dots=[];
  let last=-1;
  function point(i){
    if(i===last)return;
    last=i;
    dots.forEach(([dot,index])=>dot.classList.toggle("tracking",i===index));
    const row=rows[i],x=X(row[0]);
    marker.setAttribute("d","M"+x+" 0V152");
    read.replaceChildren(el("strong",xText(row[0])),...row.slice(1).map(v=>el("span",yText(v))));
  }
  series.forEach((s,k)=>{
    const d=rows.map((r,i)=>(i?"L":"M")+X(r[0])+" "+Y(r[k+1])).join(" ");
    if(!k)graphEl("path",{d:d+" V150 H"+X(rows[0][0])+" Z",fill:labInk[k],opacity:".09",stroke:"none"},paths);
    graphEl("path",{d,stroke:labInk[k],"stroke-width":2.5,fill:"none","vector-effect":"non-scaling-stroke",class:"labLine",pathLength:1},paths);
    rows.forEach((r,i)=>{
      const dot=graphEl("circle",{cx:X(r[0])/4+"%",cy:Y(r[k+1])*100/152+"%",r:rows.length>35?2.6:4.75,fill:labInk[k],stroke:"var(--panel)","stroke-width":2,tabindex:0},svg);
      graphEl("title",{},dot).textContent=xText(r[0])+" · "+s+" · "+yText(r[k+1]);
      dots.push([dot,i]);
      dot.onfocus=()=>{clearCursor();point(i);};
      if(choose){
        dot.setAttribute("role","button");
        dot.setAttribute("aria-pressed",String(i===focus));
        dot.onclick=()=>choose(i);
        dot.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();choose(i);}};
      }
    });
  });
  // Interpolate only the drawn segments. No executable quote is created.
  const cursors=[];
  function clearCursor(){
    cursors.forEach(node=>node.remove());cursors.length=0;
  }
  svg.onpointermove=e=>{
    const rect=svg.getBoundingClientRect(),x=(e.clientX-rect.x)*400/rect.width;
    const near=xs.reduce((j,n,i)=>Math.abs(x-X(n))<Math.abs(x-X(xs[j]))?i:j,0);
    const i=xs.findIndex(v=>X(v)>x);
    if(!span||i<1||xText!==rateLabel||Math.abs(x-X(xs[near]))<.3){
      clearCursor();point(near);return;
    }
    last=-1;
    const t=(x-X(xs[i-1]))/(X(xs[i])-X(xs[i-1]));
    const lerp=k=>+rows[i-1][k]+t*(rows[i][k]-rows[i-1][k]);
    dots.forEach(([dot])=>dot.classList.remove("tracking"));
    marker.setAttribute("d","M"+x+" 0V152");
    read.replaceChildren(el("strong",xText(lerp(0))));
    series.forEach((label,j)=>{
      const y=lerp(j+1);
      const cursor=cursors[j]??=graphEl("circle",{r:4,fill:labInk[j],stroke:"var(--panel)","stroke-width":1.5,"pointer-events":"none",class:"hoverPoint"},svg);
      cursor.setAttribute("cx",x/4+"%");cursor.setAttribute("cy",Y(y)/1.52+"%");
      read.append(el("span",(series.length>1?label+" · ":"")+"≈ "+yText(y)));
    });
    read.append(el("small",tr("Doğrusal ara değer · teklif değil","Linear estimate · not a quote")));
  };
  svg.onpointerleave=()=>{clearCursor();point(focus>=0?focus:rows.length-1);};
  point(focus>=0?focus:rows.length-1);
  frame.append(foot);chart.append(top,frame,read);return chart;
}
function costChart(rows){
  const priced=rows.filter(r=>r.period_cost!=null).sort((a,b)=>a.offer.rate-b.offer.rate);
  if(priced.length<=1){
    const block=el("div",undefined,"fundedOne");
    const note=priced.length?tr("Sadece "+rateLabel(priced[0].offer.rate)+" teklifte fonlama tam.","Only the "+rateLabel(priced[0].offer.rate)+" offer is fully funded."):
      tr("Tam fonlanan teklif yok.","No offer is fully funded.");
    block.append(el("p",note,"only"),el("p",tr("Eğri için en az iki maliyet gerekir. Açık kalan tekliflerin maliyeti bilinmiyor.","A curve needs two or more prices. Offers with an uncovered gap cannot be fully priced.")));
    for(const r of rows){
      const b=labButton(rateLabel(r.offer.rate),()=>flowView(viewData,r.offer.id),r.period_cost==null?"unpriced":"");
      const amount=r.period_cost!=null?cashLabel(r.period_cost):+r.uncovered>0?tr("Açık ","Gap ")+miniCash(r.uncovered):tr("Eksik veri","Missing data");
      b.append(el("b",amount));b.setAttribute("aria-pressed",String(r.offer.id===selectedOffer));block.append(b);
    }
    return block;
  }
  const values=priced.map(r=>[r.offer.rate,r.period_cost]);
  return plot(values,[tr("Dönem maliyeti","Term cost")],rateLabel,cashLabel,tr("Teklif faizi","Offer rate"),miniCash,
    priced.findIndex(r=>r.offer.id===selectedOffer),i=>{
      flowView(viewData,priced[i].offer.id);
      $("insights").querySelector('circle[aria-pressed="true"]')?.focus({preventScroll:true});
    });
}
function crossing(v,cross){
  const n=el("div");
  if(!cross){
    n.append(el("p",tr("İki uygun teklif ve %0–100 aralığında tek bir kesişim gerekiyor.","Requires two eligible offers and one intersection between 0% and 100%.")));
    return n;
  }
  const names=[cross.first,cross.second].map(id=>rateLabel(v.base.outcomes.find(r=>r.offer.id===id).offer.rate));
  n.append(labRow(tr("Başabaş ikame faizi","Break-even funding rate"),rateLabel(cross.rate)),
    plot(cross.lines,names,rateLabel,cashLabel,tr("İkame faizi","Funding rate"),miniCash,cross.lines.findIndex(r=>r[0]===cross.rate)),
    el("small",tr("Yenileme sabitken iki teklifin dönem maliyeti bu noktada eşitlenir.","The two term costs meet here with renewal shares held fixed.")));
  return n;
}
function labMeter(used,total,alert){
  const n=el("div",undefined,"labMeter");
  const svg=graphEl("svg",{width:"100%",height:9,"aria-hidden":"true"},n);
  graphEl("rect",{width:(+total?Math.min(100,100*used/total):+used?100:0)+"%",height:9,rx:4,fill:alert?"var(--hot)":"var(--cyan)"},svg);
  return n;
}
function fundingBar(need,capacity,maximum){
  const cover=Math.min(+need,+capacity),gap=Math.max(0,+need-cover);
  const bar=labMeter(cover,maximum,false);
  if(gap>0)graphEl("rect",{x:100*cover/maximum+"%",width:100*gap/maximum+"%",height:9,rx:3,fill:"var(--hot)"},bar.firstElementChild);
  bar.title=tr("Karşılanan ","Funded ")+cashLabel(cover)+tr(" · Açık "," · Gap ")+cashLabel(gap);
  return bar;
}
const knownNeed=r=>r.need!=null&&Number.isFinite(+r.need)&&+r.need>=0;
const fundingScale=(rows,capacity)=>Math.max(+capacity,...rows.filter(knownNeed).map(r=>+r.need));
function fundingBars(box,v){
  const maximum=fundingScale(v.rows,v.capacity);
  box.append(el("small",tr("İkame ihtiyacı · Karşılanan ve açık","Replacement need · Funded and shortfall")));
  for(const r of v.rows){
    box.append(labRow(rateLabel(r.rate),knownNeed(r)?cashLabel(r.need):"—"));
    if(knownNeed(r))box.append(fundingBar(r.need,v.capacity,maximum));
  }
}
function capacityChart(s){
  const maximum=fundingScale(s.outcomes,s.capacity);
  const n=el("div",undefined,"capChart");
  n.append(labRow(viewName(s.id)+tr(" · Kapasite"," · Capacity"),cashLabel(s.capacity)));
  for(const r of s.outcomes){
    if(!knownNeed(r)){n.append(labRow(rateLabel(r.offer.rate),"—"));continue;}
    const miss=+r.uncovered>0;
    n.append(labRow(rateLabel(r.offer.rate),cashLabel(r.need)+(miss?tr(" · Açık "," · Gap ")+cashLabel(r.uncovered):""),
      tr("İkame ihtiyacı / kullanılabilir kapasite","Replacement need / available capacity")));
    n.append(fundingBar(r.need,s.capacity,maximum));
  }
  return n;
}
function heatChart(v){
  const n=el("div",undefined,"labHeat"),grid=el("table"),hd=el("tr"),all=[v.base,...v.stresses];
  hd.append(el("th",tr("Faiz","Rate")),...all.map(s=>el("th",viewName(s.id))));
  grid.append(hd);
  for(const o of v.base.outcomes){
    const row=el("tr");row.append(el("th",rateLabel(o.offer.rate)));
    for(const s of all){
      const r=s.outcomes.find(r=>r.offer.id===o.offer.id),bad=r.violations.length>0;
      const cell=el("td",r.share==null?"—":(bad?"× ":"✓ ")+rateLabel(r.share),bad?(+r.uncovered?"fail":"low"):"pass");
      cell.tabIndex=0;cell.title=tr("Açık ","Gap ")+cashLabel(r.uncovered)+tr(" · Alt sınır "," · Floor ")+rateLabel(s.min_share);
      row.append(cell);
    }
    grid.append(row);
  }
  n.append(grid,el("small",tr("Yenileme payı · ✓ Uygun   × Kısıt ihlali   — Eksik","Renewal share · ✓ Eligible   × Constraint failed   — Missing")));
  return n;
}
function learning(s,chosen,days){
  const n=el("div",undefined,"coach");
  if(!prefs.learn)return n;
  const r=chosen||s.outcomes.find(o=>o.share!=null);
  if(!r)return n;
  const list=el("ol");
  for(const step of [
    tr("Vadesi dolan para × kalacak pay","Maturing amount × share staying")+" → "+cashLabel(s.total)+" × "+rateLabel(r.share)+" = "+cashLabel(r.retained),
    tr("Ayrılan tutar için yeni kaynak gerekir","Replace the amount leaving")+" → "+cashLabel(s.total)+" − "+cashLabel(r.retained)+" = "+cashLabel(r.need),
    tr("İhtiyacı kaynak sınırıyla karşılaştır","Compare need with capacity")+" → "+cashLabel(r.need)+" / "+cashLabel(s.capacity),
    r.period_cost!=null?tr("Yenilenen ve ikame edilen tutarların yıllık faiz giderlerini topla","Add interest on retained and replacement balances")+" → ("+miniCash(r.retained)+" × "+rateLabel(r.offer.rate)+" + "+miniCash(r.need)+" × "+rateLabel(s.funding_rate)+") × "+days+"/365 = "+cashLabel(r.period_cost):
      tr("Açık kaldığı için tam fonlama maliyeti hesaplanmaz.","No full funding cost is shown while a gap remains.")
  ])list.append(el("li",step));
  n.append(el("b",tr("Adım adım · ","Step by step · ")+rateLabel(r.offer.rate)),list,
    el("small",tr("Tutarlar ekranda yuvarlanır. Seçim için tüm zorunlu senaryolar geçilmelidir.","Displayed amounts are rounded. Selection requires passing every mandatory scenario.")));
  return n;
}
function analysisChart(a){
  const box=el("div",undefined,"modelChart"),p=a.proposed,points=p.points;
  const compare=[a.active,...a.candidates];
  if(p.family==="manual")compare.push(p);
  const largest=Math.max(...compare.map(m=>+m.mae));
  box.append(el("h3",tr("Tahmin ve gerçekleşme","Forecast vs actual")+" · "+familyLabel(p.family)),
    plot(points.map((q,i)=>[i,q.predicted,q.actual]),[tr("Tahmin","Prediction"),tr("Gerçekleşme","Actual")],
      i=>points[i].date,rateLabel,tr("Test tarihi","Test date")),
    el("h3",tr("Model karşılaştırması","Model comparison")+" · MAE"));
  compare.forEach((m,i)=>{
    const line=labRow((i?"":tr("Mevcut · ","Active · "))+familyLabel(m.family),pp(m.mae),
      tr("Tutar ağırlıklı mutlak hata · Düşük daha iyi","Volume-weighted absolute error · Lower is better"));
    box.append(line,labMeter(m.mae,largest,i===0));
  });
  box.append(labRow("RMSE",pp(p.rmse),tr("Büyük hatalara daha fazla ağırlık verir","Gives more weight to large misses")),
    labRow(tr("Yanlılık","Bias"),pp(p.bias),tr("Tahmin eksi gerçekleşme","Predicted minus actual")));
  if(a.excluded.length)box.append(el("p",errText("rank"),"warn"));
  if(a.outside_rates?.length)box.append(el("p",tr("Geçmiş faiz aralığı dışında kalan teklifler","Offers outside the historical rate range")+
    " ("+rateLabel(a.history.rate_min)+" – "+rateLabel(a.history.rate_max)+") · "+a.outside_rates.join(", "),"warn"));
  for(const [model,name] of [[a.active,tr("Mevcut","Active")],[p,tr("Aday","Candidate")]]){
    if(model.outside_grid)box.append(el("p",name+" · "+model.outside_grid+"/"+model.observed_rows+
      tr(" gözlem teklif aralığı dışında. En yakın uç kullanıldı."," observations outside the offer range. The nearest endpoint was used."),"warn"));
  }
  if(p.family==="manual"||a.active.family==="manual")box.append(el("small",tr("Sabit varsayım sınaması. Sonuçları gördükten sonra ayarlanmış katsayılar için yeni dönemle doğrulayın.",
    "Fixed assumption test. Validate coefficients tuned after seeing the results on a fresh period.")));
  if(a.active.frozen_through)box.append(el("small",tr("Etkin katsayılar sabit · Son inceleme tarihi ","Active coefficients held fixed · Prior data through ")+a.active.frozen_through));
  if(p.matched_rows<p.observed_rows)box.append(labRow(tr("Ortak aralıkta MAE · Mevcut / Aday","Matched MAE · Active / candidate"),
    p.matched_mae==null?"—":pp(a.active.matched_mae)+" / "+pp(p.matched_mae)));
  if(p.fitted_through)box.append(el("small",tr("Son uyumda kullanılan son gün ","Final fit uses data through ")+p.fitted_through));
  const log=el("details");
  log.append(el("summary",tr("Eğitim sonu → Test tarihi","Training cutoff → Test date")));
  for(const q of points)log.append(labRow(q.trained_through+" → "+q.date,rateLabel(q.predicted)+" / "+rateLabel(q.actual)));
  box.append(log,el("p",a.fresh_test===false?tr("Etkin modelin görmediği yeni bir test dönemi gerekli. Onay kapalı.","Use a fresh period after the active model’s history. Approval disabled."):
    a.common_support===false?tr("Ortak aralık en az iki günü ve satırlarla tutarın yarıdan fazlasını kapsamalı. Onay kapalı.","Approval requires two dates and a majority of rows and volume within the shared rate range."):a.improved?tr("Adayın hatası daha düşük. Karar sizde.","The candidate has lower error. Review before applying."):
    tr("Her iki sınamada da iyileşme gerekli. Mevcut model korunuyor.","Both full and matched errors must improve. Keeping the active model."),a.improved?"labGood":"warn"));
  if(prefs.learn)box.append(el("p",tr("Her test gününde yalnız eski tarihlerle yeniden öğreniyoruz. %80 bekleyip %76 görürsek mutlak hata 4 puandır. MAE bu hataların tutara göre ortalamasıdır.",
    "Each test starts from earlier dates only. Expecting 80% and observing 76% gives a four-point absolute error. MAE averages these errors by volume."),"coach"));
  return box;
}
let chartKey="cost",curveData,labAnalysis;
function impactChart(v,loss){
 const box=el("div",undefined,"capChart");
 const all=[v.base,...v.stresses],chosen=v.base.outcomes.find(o=>o.offer.id===selectedOffer)||v.base.outcomes[0];
 const impacts=curveData?.impact;
 if(!impacts)return el("p",tr("Analiz bekleniyor. Gerekirse yeniden hesaplayın.","Waiting for analysis. Recalculate if necessary."));
 const selected=impacts.find(i=>i.offer===chosen.offer.id);
 const points=loss?all.map((s,i)=>[viewName(s.id),selected.loss[i]]):impacts.map((o,i)=>[
  rateLabel(v.base.outcomes[i].offer.rate)+(+o.gap>0?" · "+viewName(o.scenario):""),o.gap]);
 const max=Math.max(0,...points.map(r=>Math.abs(r[1])));
 box.append(el("h3",loss?tr("Yenileme kaybı · ","Retention loss · ")+rateLabel(chosen.offer.rate):tr("En yüksek açık · Tüm senaryolar","Peak funding gap · All scenarios")));
 for(const [k,n] of points){
  box.append(labRow(k,n==null?"—":cashLabel(n)));
  if(n!=null)box.append(labMeter(Math.abs(n),max,n>0));
 }
 box.append(el("small",loss?tr("Teklifi yukarıdaki akıştan değiştirin. Çubuklar mutlak tutarı gösterir.","Change offer in funding flow. Bars show absolute amounts."):tr("Bilgi amaçlı stresler dahil. Eksik veri çizgiyle gösterilir.","Includes informational stresses. A dash indicates incomplete data.")));
 return box;
}
window.activeChart=()=>chartKey;
function showCharts(){
  const box=$("insights");box.replaceChildren();$("chartStrip").replaceChildren();
  if(!current)return;
  const v=current.decision.results,s=[v.base,...v.stresses].find(x=>x.id===active)||v.base;
  const tabs=el("div",undefined,"labActions"),head=el("div",undefined,"labHead");
  head.append(el("h2",tr("Karar analizi","Decision analytics")),labButton(prefs.learn?tr("Öğrenme açık","Learning on"):tr("Öğrenme modu","Learning mode"),()=>$("learnMode").click(),prefs.learn?"picked":""));
  const options={cost:tr("Maliyet eğrisi","Cost curve"),cross:tr("Başabaş","Break-even"),heat:tr("Stres haritası","Stress map"),cap:tr("Kapasite","Capacity"),gap:tr("En yüksek açık","Peak gap"),loss:tr("Yenileme kaybı","Retention loss"),model:tr("Model testi","Model test")};
  for(const [k,title] of Object.entries(options)){
    const b=labButton(title,()=>{chartKey=k;showCharts();},chartKey===k?"picked":"");b.dataset.chart=k;const pair=el("span",undefined,"withHint");pair.append(b);window.deskHint?.(pair,k);tabs.append(pair);
  }
  head.firstChild.textContent=options[chartKey];
  window.deskHint?.(head.firstChild,chartKey);
  tabs.querySelector(".picked")?.setAttribute("aria-pressed","true");
  $("chartStrip").append(tabs);
  box.append(head);
  if(chartKey==="cost"){
    const chart=costChart(s.outcomes);box.append(chart);
    if(!chart.classList.contains("fundedOne")){
      const priced=s.outcomes.some(o=>o.offer.id===selectedOffer&&o.period_cost!=null);
      box.append(el("small",priced?tr("Akışı değiştirmek için bir noktayı seçin. Sadece tam fonlanan teklifler gösterilir.","Select a point to view its funding mix. Only fully funded offers are plotted."):
        tr("Seçilen teklifin tam maliyeti yok. Grafikte yalnız tam fonlanan teklifler var.","The selected offer has no full cost. Only funded alternatives appear here.")));
    }
  }
  if(chartKey==="cross")box.append(crossing(v,curveData?.cross));
  if(["loss","gap"].includes(chartKey))box.append(impactChart(v,chartKey==="loss"));
  if(chartKey==="heat")box.append(heatChart(v));
  if(chartKey==="cap")box.append(capacityChart(s));
  if(chartKey==="model")box.append(labAnalysis?analysisChart(labAnalysis):labButton(tr("Geçmiş veriyi bağla ve test et","Connect history and test"),()=>openStudio("data"),"primary"));
  if(prefs.learn&&chartKey!=="model")box.append(learning(s,s.outcomes.find(r=>r.offer.id===selectedOffer),curveData?.days||"Δt"));
}
