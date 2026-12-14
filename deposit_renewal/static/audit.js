"use strict";
let auditTurn = 0;
const auditLabels = {
  explain:"Karar incelemesi", approved:"Ek stres onaylandı", dismissed:"Taslak kapatıldı",
  superseded:"Taslak geçersiz kılındı", expired:"Taslağın süresi doldu",
  discarded_stale:"Eski yanıt reddedildi", preview:"Önizleme", save:"Kaydedildi",
  save_with_approval:"İlk karar korundu", approve_stress:"Ek stres onaylandı"
};
function auditStatus(a) {
  return ({validated:"Yanıt doğrulandı", fallback:"Yerel şablona dönüldü", local:"Yerel şablon",
    stale:"Eski yanıt", verified:"İşlem doğrulandı"})[a.validation] || a.validation;
}
function resetAudit(data) {
  auditTurn++;
  $("auditPanel").open = false;
  $("auditPanel").hidden = !data?.saved_utc;
  $("auditPanel").ontoggle = refreshAudit;
  $("auditEvents").replaceChildren();
  $("auditPager").hidden = true;
  $("stressCompare").open = false;
  $("scenarioMatrix").replaceChildren();
  if (!data) {
    $("evidence").replaceChildren();
    $("evidence").parentElement.open = false;
    $("stressCompare").hidden = true;
    return;
  }
  const a = data.audit;
  if (a) {
    const source = a.source_versions;
    for (const [name,val] of [
      ["İşlem",auditLabels[a.human_action]], ["Hesap süresi",display.format(a.elapsed_ms)+" ms"],
      ["Sonuç SHA-256",a.result_sha256], ["Politika SHA-256",a.profile_sha256],
      ["Kaynak sürümü",source.version || source.content_sha256],
      ["Piyasa serisi",source.market?.code], ["Piyasa revizyonu",source.market?.revision],
      ["Taslak olayı SHA-256",a.proposal_sha256], ["Kayıt denetimi SHA-256",data.audit_seal]
    ]) if (val) labelValue($("evidence"),name,val);
  } else labelValue($("evidence"),"Denetim","Eski sürüm · Kayıt zamanı doğrulanamıyor.");
  const {inputs,results:r}=data.decision;
  $("stressCompare").hidden=!r.stresses.length;
  const ref=r.base_choice.selected;
  put("stressReference",ref ? "Baz teklif "+ref+" için kapasite ve uygunluk" : "Uygun baz teklif yok.");
  for (const s of [r.base,...r.stresses]) {
    const row=s.outcomes.find(o=>o.offer.id===ref);
    const mandatory=s.id==="base" || inputs.required.includes(s.id);
    const li=el("li"), text=el("div");
    text.append(el("b",names[s.id]),el("small",mandatory?"Zorunlu":"Bilgi amaçlı"));
    const status=!row?"Seçim yok":row.violations.length?"Elendi":"Uygun";
    li.append(text,el("span",amount(s.capacity)),el("span",status,"badge "+(status==="Uygun"?"chosen":"blocked")));
    if (row?.violations.length) {
      const info=row.violations.map(k=>reasons[k]).join(", ");
      li.append(el("small",info+(Number(row.uncovered)>0?" · "+amount(row.uncovered)+" açık":"")));
    }
    $("scenarioMatrix").append(li);
  }
}
function refreshAudit() {
  if ($("auditPanel").open && current?.saved_utc) auditPage(0);
}
async function auditPage(page) {
  const turn=++auditTurn, key=current.id, size=5;
  const active=()=>turn===auditTurn && current?.id===key && $("auditPanel").open;
  $("auditEvents").replaceChildren();
  $("auditPager").hidden=true;
  put("auditState","Denetim zinciri kontrol ediliyor…");
  try {
    const log=await api("decisions/"+key+"/audit?limit="+size+"&offset="+page*size);
    if (!active() || key!==log.record_id) return;
    put("auditState",log.verified+" olay doğrulandı."+(log.legacy_unverified?
      " Önceki sürümden "+log.legacy_unverified+" olay zincir dışında.":""));
    const fragment=document.createDocumentFragment();
    for (const e of log.events) {
      const item=el("li"), details=el("details"), dl=el("dl");
      const child=log.approved_children[e.event_id];
      const title=(child?"Onaylı taslak":auditLabels[e.event])+(e.intent?" · "+config.questions[e.intent]:"");
      details.append(el("summary",title));
      for(const [k,v] of [
        ["İşlem zamanı",new Date(e.at_utc).toLocaleString("tr-TR")], ["Denetim",auditStatus(e)],
        ["Kurum",e.institution+" · v"+e.policy_version], ["İnceleme politikası",e.review_policy],
        ["Model",!e.model || e.model==="none"?"Yok":e.model], ["İstem",e.prompt],
        ["Çağrı",String(e.calls)], ["Giriş / çıkış tokenı",(e.input_tokens??"Bilinmiyor")+" / "+(e.output_tokens??"Bilinmiyor")],
        ["Süre",display.format(e.review_ms??e.elapsed_ms)+" ms"],["Kalan çağrı",String(e.calls_remaining)],
        ["Türev karar",child],["Taslak SHA-256",e.proposal_sha256],["Fark SHA-256",e.diff_sha256],["Olay SHA-256",e.event_sha256]
      ]) if(v) labelValue(dl,k,v);
      details.append(dl);
      item.append(details);
      fragment.append(item);
    }
    $("auditEvents").append(fragment);
    pager("auditPager",page,(page+1)*size<log.verified,auditPage);
  } catch (e) {
    if (active()) put("auditState",e.message);
  }
}
