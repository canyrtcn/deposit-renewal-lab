"use strict";
// A review is bound to exactly one server-issued record and one set of controls.
let reviewTurn=0, pendingApproval=null;

function clearReview() {
  reviewTurn++;
  if(pendingApproval)api("stresses/dismiss",{draft_id:pendingApproval.draft_id}).then(refreshAudit).catch(()=>{
    message("error","Taslağın kapatıldığı doğrulanamadı. Karar geçmişini kontrol edin.");
  });
  pendingApproval=null;
  $("reviewControls").disabled=!current;
  $("ask").disabled=false;
  $("reviewResult").hidden=$("draft").hidden=true;
  $("approve").disabled=true;
  $("confirmDraft").checked=false;
  $("parentRecord").hidden=!current?.source.derivation;
  $("reviewAudit").parentElement.open=false;
  $("reviewAudit").replaceChildren();
  $("reviewFacts").replaceChildren();
  $("diff").replaceChildren();
  $("reviewWarnings").replaceChildren();
  put("reviewSummary","");
  put("reviewMode","Yerel şablon");
  message("reviewMessage");
}
function chooseQuestion(){
  clearReview();
  if(!current)return;
  const q=$("question").value;
  const {base,stresses}=current.decision.results;
  $("reviewOptions").hidden=!["draft","capacity","stress"].includes(q);
  $("reviewOfferLabel").hidden=q!=="capacity";
  put("ask",q==="draft"?"Taslağı hazırla":"Açıkla");
  const options=q==="stress"?stresses:[base,...stresses];
  const views=$("reviewScenario");
  views.replaceChildren(...options.map(s=>new Option(names[s.id],s.id)));
  if(q!=="capacity" && stresses.length){
    views.value=current.decision.inputs.required[0]||stresses[0].id;
  }
  if(q==="capacity"){
    const select=$("reviewOffer");
    select.replaceChildren(...base.outcomes.map(r=>new Option(r.offer.id+" · "+pct(r.offer.rate),r.offer.id)));
    select.value=current.decision.results.base_choice.selected||base.outcomes[0].offer.id;
  }
}
function setupReview(){
  const parent=current.source.derivation;
  const ids=["premium","choice","cross","capacity","stress","draft"].filter(id=>
    !(id==="stress" && !current.decision.results.stresses.length) && !(id==="draft" && parent));
  $("question").replaceChildren(...ids.map(id=>new Option(config.questions[id],id)));
  $("providerLabel").hidden=!config.provider_enabled || current.id!==config.provider_example;
  $("provider").checked=false;
  $("question").onchange=chooseQuestion;
  for(const id of ["reviewOffer","reviewScenario","provider"])$(id).onchange=clearReview;
  $("ask").onclick=askReview;
  $("discard").onclick=()=>{clearReview();message("reviewMessage","Taslak kapatıldı. Karar değişmedi.");};
  $("confirmDraft").onchange=()=>{$("approve").disabled=!pendingApproval||!$("confirmDraft").checked;};
  $("approve").onclick=approveReview;
  $("parentRecord").onclick=async()=>{
    const turn=reviewTurn;
    try{
      const saved=await api("decisions/"+parent.parent_id);
      if(turn===reviewTurn)openSaved(saved);
    }catch(e){if(turn===reviewTurn)message("reviewMessage",e.message);}
  };
  chooseQuestion();
}
async function askReview(){
  if(!current)return;
  clearReview();
  const turn=reviewTurn, question=$("question").value;
  const body={question,preview_id:current.id,saved:!!current.saved_utc,use_provider:$("provider").checked};
  if(!$("reviewOptions").hidden)body.scenario=$("reviewScenario").value;
  if(question==="capacity")body.offer=$("reviewOffer").value;
  $("ask").disabled=true;
  $("provider").checked=false;
  message("reviewMessage","Kanıtlar denetleniyor…");
  try{
    const answer=await api("explain",body);
    if(turn!==reviewTurn || !current || current.id!==answer.audit.record_id)return;
    const a=answer.audit;
    put("reviewMode",a.fallback?"Yerel şablona dönüldü":({local:"Yerel şablon",provider:"Doğrulandı",cache:"Önbellek"})[a.mode]);
    message("reviewMessage",answer.reason_text);
    put("reviewSummary",answer.summary);
    $("reviewFacts").replaceChildren(...answer.facts.map(f=>{
      const item=el("li"); item.dataset.evidence=f.id;
      item.append(el("h3",f.title),el("p",f.text));return item;
    }));
    $("reviewWarnings").replaceChildren(...answer.warnings.map(w=>el("li",w.text)));
    const fields=[["Kanıt sırası",a.evidence.join(" · ")],["Uyarılar",a.warnings.join(" · ")],
      ["Şema ve istem",a.schema+" · "+a.prompt],["Model",a.model==="none"?"Yok":a.model],
      ["Bağdaştırıcı çağrısı",String(a.calls)],["Giriş / çıkış tokenı",(a.input_tokens??"Bilinmiyor")+" / "+(a.output_tokens??"Bilinmiyor")],
      ["Kalan çağrı / oturum bütçesi",a.calls_remaining+" / "+a.calls_limit],
      ["Giriş / çıkış üst sınırı",a.limits.input_tokens+" / "+a.limits.output_tokens+" token"],
      ["İnceleme süresi",display.format(a.review_ms)+" ms"],
      ["Denetim",auditStatus(a)],["İnceleme politikası",a.review_policy],
      ["Yöntem · kurum",a.method+" · "+a.institution+" v"+a.policy_version],
      ["Girdi SHA-256",a.input_sha256],["Sonuç SHA-256",a.result_sha256],
      ["Kaynak SHA-256",a.source_sha256],["Olay SHA-256",a.event_sha256],
      ["Karar SHA-256",a.decision_sha256],["Kayıt",a.record_id]];
    for(const [k,v] of fields)labelValue($("reviewAudit"),k,v);
    if(answer.draft){
      labelValue($("diff"),names[answer.draft.from]+" · mevcut kapasite",money(answer.draft.before));
      labelValue($("diff"),"Ek stres · yeni kapasite",money(answer.draft.after));
      pendingApproval={preview_id:a.record_id,draft_id:answer.draft_id,diff_sha256:a.diff_sha256};
      $("draft").hidden=false;
    }
    $("reviewResult").hidden=false;
    refreshAudit();
  }catch(e){if(turn===reviewTurn)message("reviewMessage",e.message);}
  finally{if(turn===reviewTurn)$("ask").disabled=false;}
}
async function approveReview(){
  if(!pendingApproval || !$("confirmDraft").checked || pendingApproval.preview_id!==current?.id)return;
  const turn=reviewTurn, body={...pendingApproval,confirmed:true};
  pendingApproval=null;
  $("approve").disabled=true;
  $("confirmDraft").checked=false;
  message("reviewMessage","Onaylanan ek stres hesaplanıyor…");
  try{
    const record=await api("stresses/approve",body);
    if(turn!==reviewTurn)return;
    openSaved(record);
    message("notice","Ek stres ayrı kaydedildi. İlk karar korundu.");
    $("report").scrollIntoView({block:"start"});
  }catch(e){
    if(turn===reviewTurn){clearReview();message("reviewMessage",e.message+" Kayıtları kontrol edin.");}
  }
}
