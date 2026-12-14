"use strict";
const brands={openai:"OpenAI",chatgpt:"ChatGPT",anthropic:"Anthropic",gemini:"Google Gemini",
  go:"OpenCode Go",ollama:"Ollama",lmstudio:"LM Studio",custom:"OpenAI Compatible"};
const errors={
  no_change:["Değişiklik yapılmadı. Bir işlemi iptal ettiğinizi anladım.","No changes made. The request appears to cancel an action."],
  no_undo:["Bu önizlemede geri alınacak adım yok.","There is no previous step for this preview."],
  balance:["Yenilenen ve ikame tutarlarının toplamı anaparaya eşit olmalı.","Renewed and replacement amounts must add up to principal."],
  shares:["Yeni teklifler için yenilenen tutarı veya payı belirtin.","Specify a renewal amount or share for new offers."],
  ambiguous:["Değerleri ayıramadım. Örneğin “anapara 200 milyon, yenileme %60, teklifler %35 %38 %40” yazın.","Ambiguous values. Try “principal 200 million, retention 60%, offers 35% 38% 40%”."],
  invalid_input:["Tarih, teklif veya stres koşulları geçersiz. Önceki sonuç korundu.","Invalid dates, quotes or stress assumptions. Previous result kept."],
  market_fetch:["Resmî kaynak doğrulanamadı. Önceki seri ve karar korundu.","Official source unavailable or unverified. Previous series and decision kept."],
  evds_auth:["EVDS erişimi reddetti. Sunucudaki anahtarın yetkisini kontrol edin.","EVDS denied access. Check the permissions on the server key."],
  evds_key:["EVDS_API_KEY sunucuda bulunamadı. Resmî mevduat verisi için anahtar gerekir. Denemek için “Örnek piyasa serisini bağla” yazın.","EVDS_API_KEY is missing on the server. Try “Connect sample market series” for an explicitly synthetic comparison."],
  series:["Yalnızca katalogdaki EVDS serilerini veya TCMB repo serisini bağlayabilirsiniz.","Use a supported EVDS code or TCMB repo series."],
  local_only:["Bu araç yerel olarak çalıştırıldı.","This action ran locally."],
  vault:["Windows anahtar deposu kullanılamadı. Anahtarı yeniden girin.","Windows credential storage unavailable. Re-enter the key."],
  policy:["Teklif, kapasite veya zorunlu stres kurum kurallarıyla uyumsuz.","Rate, capacity or required stress conflicts with institutional policy."],
  range:["Oranları, vade gününü ve stres katsayısını kontrol edin.","Check rates, tenor and stress multiplier."],
  duplicate:["Teklif oranları birbirinden farklı olmalı.","Offer rates must be distinct."],
  dependency:["AI modülü için HTTPX, giriş için PyJWT ve cryptography gerekir.","HTTPX is required for AI, PyJWT and cryptography for sign-in."],
  offline:["Çevrimdışı modda dış erişim kapalı.","Network access disabled in offline mode."],
  login:["ChatGPT oturumunu ve plan iznini doğrulayın.","Check the ChatGPT session and plan consent."],
  timeout:["Yanıt süresi aşıldı.","Response timed out."],denied:["Erişim reddedildi.","Access denied."],
  go_session:["Go oturum kimliğini reddetti. Yeni bir sohbet açın.","Go rejected the session ID. Start a new conversation."],
  go_choice:["Model bu araç seçimi biçimini reddetti. Model listesini yenileyin.","The model rejected this tool selection mode. Refresh the model list."],
  go_tools:["Model bu protokolde araç çağrısı desteklemiyor.","This model does not support tools on this protocol."],
  go_protocol:["Model ve API biçimi uyuşmuyor. Model listesini yenileyin.","Model and API protocol do not match. Refresh the model list."],
  go_schema:["Sağlayıcı yapılandırılmış çıktı biçimini reddetti.","The provider rejected the structured output format."],
  provider:["Sağlayıcı bu isteği kabul etmedi.","Request rejected by provider."],
  connection:["Bağlantı kurulamadı veya kesildi.","Connection failed or interrupted."],
  quota:["Sağlayıcı kotası veya hız sınırı doldu.","Provider quota or rate limit reached."],
  budget:["Çağrı bütçesi bitti.","Call budget exhausted."],busy:["Bağlantı kullanımda.","Connection busy."],
  key:["API anahtarını kontrol edin.","Check your API key."],
  limit:["Yanıt sınırı aşıldı.","Output limit exceeded."],
  address:["HTTPS adresi kullanın. HTTP yalnızca yerel bağlantılar içindir.","Use HTTPS. HTTP is restricted to loopback."],
  text_only:["Model araç çağırmak yerine metin yazdı.","The model returned text instead of calling a tool."],
  missing_tool:["Model bir araç çağrısı döndürmedi.","The model returned no tool call."],
  mixed_output:["Model, araç çağrısına serbest metin ekledi.","The model mixed free text with a tool call."],
  unknown_tool:["Model izin verilmeyen bir araç istedi.","The model requested an unknown tool."],
  bad_arguments:["Modelin senaryo parametresi geçersiz.","The model sent invalid scenario arguments."],
  numeric:["Örnek hesap beklenen sonuçla eşleşmedi.","The sample did not match the reference."],
  invalid:["Yanıt doğrulanamadı.","Response validation failed."],
  stale:["Karar değişti veya süresi doldu. Yeniden hesaplayın.","Decision changed or expired. Recalculate."],
  question:["Yerel modda teklifleri, başabaş faizini veya kapasiteyi sorabilirsiniz.","In local mode, ask about offers, break-even or capacity."],
  private:["Kurum verisi için yalnızca yerel hesaplama açık.","User data is restricted to local tools."],
  sensitive:["Hassas olabilecek mesaj gönderilmedi.","Potentially sensitive message withheld."],
  amount:["Yeni kapasiteyi tek bir TL tutarı olarak yazın.","Enter a single new capacity amount in TRY."],
  capacity:["Deneme kapasitesi kurum sınırını aşamaz.","Test capacity cannot exceed the policy cap."],
  mismatch:["Model farklı bir araç veya senaryo seçti. Hesapta yalnız doğrulanan girdiler kullanıldı.","The model chose another tool or scenario. Only validated inputs were used."],
  scenario:["Bu karar için senaryo mevcut değil.","Scenario unavailable for this decision."],
  pair:["Başabaş için iki uygun baz teklifi gerekiyor.","Break-even requires two eligible base offers."],
  incomplete:["Yanıt yarım kaldı.","Stream incomplete."],ok:["Doğrulandı","Verified"],
  stopped:["Yanıt durduruldu.","Stopped."],skipped:["Çalıştırılmadı","Not run"]
};
const errText=key=>tr(...(Object.hasOwn(errors,key)?errors[key]:["Ayarları ve model kimliğini kontrol edin.","Check settings and model ID."]));
const connections=new Map(),threads=[];
let statusAI,thread,job,dirty=true,poll,testReport;
const uid=()=>crypto.randomUUID().replaceAll("-","");
function startThread(){
  thread={id:uid(),key:current?.id,items:[]};
  threads.unshift(thread);
  if(threads.length>20)threads.pop();
  $("prompt").value="";$("threads").hidden=true;
  renderChat();
}
function showUsage(){
  const c=connections.get($("aiSource").value);
  const restricted=current?.source.classification!=="synthetic"||current?.source.profile_origin;
  const cli=c&&["agy","claude_cli"].includes(c.provider);
  const masked=c&&!cli&&!current?.source.profile_origin&&["sample","demo"].includes(current?.source.origin_kind)&&current.source.kind==="worksheet";
  put("chatMode",masked?tr("Yalnız komut alanları","Command fields only"):c&&!restricted?(cli?tr("Sınırlı CLI görevi","Restricted CLI task"):tr("Mesaj ve önceki tur","Message + previous turn")):tr("Yerel hesaplama","Local tools"));
  put("usage",!c?tr("Dış çağrı yok · 0 token · $0","No external calls · 0 tokens · $0"):
    callCount(c)+tr(" çağrı · "," calls · ")+(c.unknown?tr("token bilinmiyor","tokens unknown"):c.tokens+tr(" token"," tokens"))+
    (c.usd===null?tr(" · Ücret bilinmiyor"," · Cost unknown"):" · ≈ $"+uiNumber(c.usd,5)));
}
function updateSources(value=$("aiSource").value){
  const list=$("aiSource");
  list.replaceChildren(new Option(tr("Yerel araçlar · Çevrimdışı","Local tools · Offline"),""));
  for(const [key,c] of connections)list.add(new Option(brands[key]+" · "+c.model,key));
  list.add(new Option(tr("Model bağla…","Connect model…"),"+"));
  list.value=connections.has(value)?value:"";
  showUsage();
}
function stateAI(text="",fail=false){
  put("aiState",text);$("aiState").classList.toggle("warn",fail);
}
function drawTests(){
  $("testResults").replaceChildren();
  if(!testReport)return;
  for(const [name,title] of [["chat",tr("Sohbet","Chat")],["tool",tr("Araç","Tool")],["schema",tr("JSON şeması","JSON schema")]]){
    const block=el("div");
    const code=testReport[name]||"skipped";
    block.append(el("strong",title),el("small",errText(code),code==="ok"?"success":"warn"));
    $("testResults").append(block);
  }
}
const callCount=c=>c.limit?c.used+"/"+c.limit:String(c.used);
let listTicket=0;
const fixedCatalog=k=>["go","openai","gemini","anthropic","ollama","lmstudio"].includes(k);
async function loadModels(){
  const provider=$("backend").value;
  if(!fixedCatalog(provider)||!statusAI||statusAI.offline)return;
  const ticket=++listTicket,models=$("remoteModels");
  const old=models.value||connections.get(provider)?.model;
  if(provider==="go"){$("otherModels").replaceChildren();drawGo();}
  testReport=null;drawTests();
  models.replaceChildren(new Option(tr("Yükleniyor…","Loading…"),""));
  try{
    const typed=provider==="go"?"":$("aiKey").value;
    const {models:list,preferred}=await api("ai/models",{provider,key:typed,stored:!!(!typed&&!$("aiKey").value&&statusAI.saved?.includes(provider))});
    if(ticket!==listTicket)return;
    models.replaceChildren(...list.map(m=>new Option(m,m)));
    if(old==="@stored"&&preferred&&!list.includes(preferred))models.add(new Option(preferred,preferred));
    const first=provider==="go"?list.find(name=>!name.includes("contributor")):null;
    models.value=list.includes(old)?old:preferred||first||list[0];
    const c=connections.get(provider);
    if(c){
      c.models=[...models.options].map(o=>o.value);
      delete c.checks;delete c.report;
      if(c.model!==models.value)dirty=true;
    }
    listChoices();
    stateAI(tr("Listelenen model sayısı ","Models listed ")+list.length+tr(" · Erişim ayrıca sınanır."," · Access needs a separate test."));
  }catch(e){
    if(ticket!==listTicket)return;
    if(old==="@stored")models.replaceChildren(new Option(tr("Son kullanılan modeli geri yükle","Restore last model"),"@stored"));
    else models.replaceChildren(new Option(tr("Liste alınamadı","List unavailable"),""));
    stateAI(errText(e.message),true);
  }
}
$("reloadModels").onclick=loadModels;
$("remoteModels").onchange=()=>{
  listChoices();$("aiModel").value="";dirty=true;
  testReport=null;drawTests();drawGo();stateAI();
};
$("aiEndpoint").oninput=()=>{if(["ollama","lmstudio"].includes($("backend").value)){
  listTicket++;$("remoteModels").replaceChildren();$("modelChoices").hidden=$("reloadModels").hidden=true;
}};
$("aiKey").onchange=()=>{
  if(["openai","gemini","anthropic"].includes($("backend").value)&&$("aiKey").value)loadModels();
};
function selectBackend(event){
  ++listTicket;
  const key=$("backend").value,c=connections.get(key),oauth=key==="chatgpt";
  $("goTests").hidden=key!=="go";
  put("goExplain",tr("Seçili modelin başabaş ve stres araçlarını iki sentetik soruyla sınayın. Model başına en fazla 2 ücretli çağrı yapılır. Sağlayıcının veri kullanım koşullarını kontrol edin.","Check break-even and stress routing with two synthetic questions. Up to 2 billable calls per model. Check the provider’s data policy."));
  put("goTitle",tr("Başka modellerle karşılaştır","Compare with other models"));
  const stored=statusAI.saved?.includes(key);
  $("keyBox").hidden=!statusAI.vault||!["go","openai","gemini","anthropic"].includes(key);
  $("forgetKey").hidden=!stored;
  put("forgetKey",tr("Kayıtlı anahtarı sil","Delete saved key"));
  put("keyHelp",tr("Bu Windows hesabında şifreli sakla","Encrypt for this Windows account"));
  put("testGo",tr("Seçilenleri sına","Test selection"));
  drawGo(c?.checks);
  $("apiFields").hidden=oauth;$("oauth").hidden=!oauth;
  $("aiKey").placeholder=stored?tr("Kayıtlı anahtar kullanılacak","Will use saved key"):c&&["go","openai","anthropic","gemini"].includes(key)?tr("Oturum anahtarı kayıtlı","Key available in memory"):"";
  $("aiKey").value="";$("aiModel").value=fixedCatalog(key)?"":c?.model||"";
  $("aiEndpoint").value=c?.endpoint||statusAI.providers[key]||"";
  $("aiEndpoint").readOnly=!["custom","ollama","lmstudio"].includes(key);
  const fixed=fixedCatalog(key);
  $("endpointLabel").hidden=$("aiEndpoint").readOnly;
  $("modelChoices").hidden=$("reloadModels").hidden=!fixed;
  $("manualModel").hidden=fixed&&!["ollama","lmstudio"].includes(key);
  put("limitsTitle",tr("İsteğe bağlı sınırlar · Boş bırakırsanız kapalı","Optional limits · Leave blank to disable"));
  window.deskHint?.($("aiOptions").querySelector("summary"),"limits");
  put("modelsTitle",tr("Model","Model"));
  put("reloadModels",tr("Listeyi yenile","Refresh models"));
  $("remoteModels").replaceChildren(new Option(c?.model||tr("Model listesini alın","Load model list"),c?.model||""));
  if(event&&!c&&!stored&&["go","ollama","lmstudio"].includes(key))loadModels();
  if(stored&&!c){
    $("remoteModels").replaceChildren(new Option(tr("Son kullanılan modeli geri yükle","Restore last model"),"@stored"));
    if(event&&key==="go")loadModels();
  }
  if(c?.models?.length){
    $("remoteModels").replaceChildren(...c.models.map(m=>new Option(m,m)));$("remoteModels").value=c.model;
  }
  listChoices();
  $("aiModel").placeholder=({openai:"gpt-4.1-mini",gemini:"gemini-2.5-flash",go:"kimi-k3",anthropic:"claude-sonnet-4-6"})[key]||tr("Sunucudaki model adı","Model name on server");
  $("aiEndpoint").placeholder="https://…/v1";
  for(const [id,val] of Object.entries({aiTime:c?.timeout??"",aiLimit:c?.output??"",aiCalls:c?.limit??"",unitIn:c?.price_in??"",unitOut:c?.price_out??""}))$(id).value=val;
  $("catalog").replaceChildren(...statusAI.models.map(m=>new Option(m.name,m.slug)));
  if(c&&oauth)$("catalog").value=c.model;
  $("signin").hidden=statusAI.signed;$("signout").hidden=!statusAI.signed;
  $("authLink").hidden=true;
  $("authLink").removeAttribute("href");
  $("dropAI").disabled=!c;
  $("useAI").disabled=$("testAI").disabled=oauth&&!statusAI.signed;
  put("aiPolicy",statusAI.offline?errText("offline"):
    tr("Hesaplamalarda yalnızca işlem ve senaryo bilgisi iletilir. Örnek veride eğitim sorusu ve önceki konuşmadan bir bölüm modele gidebilir. Gizli bilgi yazmayın. Dosyalar yerel kalır.",
       "For calculations we share operation and scenario details. On sample data, educational questions and one previous exchange may be sent. Never include private information. Files stay local."));
  put("connectHelp",oauth?tr("Plan izni gerekir. Yanıt sınırı uygulamada denetlenir. Sağlayıcı tarafındaki tüketimi durdurmayabilir.","Plan consent required. Local output checks cannot cap provider-side usage."):
    stored?tr("Son modeli kullanın veya listeyi yenileyin. Silme işlemi bu sağlayıcının oturumunu kapatır.","Use the last model or reload the list. Deleting the key disconnects this provider."):
    key==="go"?tr("Go kodlama ajanları için tasarlanmıştır. Yalnız kullanımınıza izin verilen modelleri bağlayın.","Go targets coding agents. Connect only models permitted for your use."):
    ["ollama","lmstudio"].includes(key)?tr("Çalışan yerel sunucu gerekir. Kimlik doğrulama kapalıysa anahtar boş kalabilir.","Requires a running local server. Leave the key blank if authentication is off."):
    tr("Anahtarı girip bir model seçin. Özel sunucularda adres ve model gerekir.","Enter a key and select a model. Custom servers require an address and model ID."));
  testReport=c?.report;drawTests();dirty=!c;
  stateAI(c?tr("Oturuma eklendi · ","Added to session · ")+callCount(c):"");
}
async function loadConnections(){
  try{
    $("cliArea").replaceChildren();
    statusAI=await api("ai/status");
    if(!$("preferences").open)return;
    window.renderBridges?.();
    $("aiFields").disabled=statusAI.offline;
    $("backend").value=statusAI.providers[$("aiSource").value]!==undefined?$("aiSource").value:$("backend").value||"openai";
    selectBackend();
  }catch(e){stateAI(errText(e.message),true);}
}
for(const [k,v] of Object.entries(brands))$("backend").add(new Option(v,k));
Object.assign(brands,{agy:"Antigravity ACP",claude_cli:"Claude Code"});
$("backend").onchange=selectBackend;
$("aiFields").oninput=e=>{if(e.target.id!=="backend"&&!e.target.closest("#otherModels")){dirty=true;testReport=null;drawTests();drawGo();stateAI();}};
$("preferences").addEventListener("close",()=>{
  ++listTicket; $("aiKey").value="";
  $("authLink").removeAttribute("href");
  clearInterval(poll);
});
$("aiSource").onchange=()=>{
  if($("aiSource").value==="+"){$("aiSource").value="";preferences(true);}
  api("ai/active",{handle:connections.get($("aiSource").value)?.handle||""}).catch(()=>{});
  showUsage();
};
async function connectAI(test){
  const provider=$("backend").value;
  $("aiFields").disabled=true;
  try{
    let c=connections.get(provider);
    if(dirty||!c){
      if(!$("modelChoices").hidden&&!$("remoteModels").value&&($("manualModel").hidden||!$("aiModel").value)){
        await loadModels();
        if(!$("remoteModels").value)return;
      }
      const model=(provider==="chatgpt"?$("catalog").value:
        (!$("manualModel").hidden&&$("aiModel").value)||$("remoteModels").value).trim();
      if(!model)throw Error("settings");
      const settings={provider,model,endpoint:$("aiEndpoint").value.trim(),timeout:+$("aiTime").value||null,
        output:+$("aiLimit").value||null,calls:+$("aiCalls").value||null,price_in:$("unitIn").value.replace(",","."),
        price_out:$("unitOut").value.replace(",",".")};
      const reuse=c&&!$("aiKey").value&&["go","openai","anthropic","gemini"].includes(provider)?{reuse:c.handle}:{};
      const vault=!$("keyBox").hidden, remember=vault&&$("keepKey").checked;
      const stored=!!(vault&&statusAI.saved?.includes(provider)&&!$("aiKey").value&&!reuse.reuse);
      if(settings.model==="@stored"){
        if(!stored)throw Error("settings");
        settings.model="";
      }
      const pending=api("ai/configure",{...settings,key:$("aiKey").value,...reuse,stored,remember});
      $("aiKey").value="";
      c={...settings,...await pending,models:[...$("remoteModels").options].map(o=>o.value).filter(x=>x&&x!=="@stored")};connections.set(provider,c);
      statusAI.saved=c.saved||[];$("forgetKey").hidden=!statusAI.saved.includes(provider);
      if($("remoteModels").value==="@stored")$("remoteModels").replaceChildren(new Option(c.model,c.model));
      if(["go","openai","anthropic","gemini"].includes(provider))
        $("aiKey").placeholder=remember||stored?tr("Windows hesabında şifreli","Encrypted for this Windows account"):tr("Yalnız bu oturumda","In session only");
      dirty=false;
    }
    updateSources(provider);$("dropAI").disabled=false;
    if(test==="go"&&provider==="go"){
      const models=[c.model,...Array.from($("otherModels").querySelectorAll("input:checked"),x=>x.value)];
      put("goRows",tr("Seçili modeller sınanıyor…","Testing selected models…"));
      const answer=await api("ai/go-check",{handle:c.handle,models});
      Object.assign(c,answer.stats);c.checks=answer.rows;c.checks.total=models.length*2;drawGo(c.checks);showUsage();
    }else if(test){
      stateAI(tr("3 yetenek sınanıyor…","Checking 3 capabilities…"));
      const result=await api("ai/test",{handle:c.handle});
      Object.assign(c,result.stats);c.report=testReport={...result.results,...result.details};drawTests();showUsage();
    }
    const failed=test==="go"?c.checks.some(row=>!row.numeric):
      test&&["chat","tool","schema"].some(name=>testReport[name]!=="ok");
    stateAI((failed?tr("Bazı denetimler geçmedi · ","Some checks failed · "):
      tr("Oturumda · ","In session · "))+brands[provider]+" · "+callCount(c),!!failed);
    if(test&&$("preferences").open)
      $(test==="go"?"goRows":"testResults").scrollIntoView({block:"nearest",behavior:"instant"});
  }catch(e){
    if(test==="go")drawGo();
    stateAI(errText(e.message),true);
    if($("preferences").open)$("aiState").scrollIntoView({block:"nearest",behavior:"instant"});
  }finally{$("aiFields").disabled=false;}
}
function listChoices(){
  const choices=$("otherModels");choices.replaceChildren();
  if($("backend").value!=="go")return;
  const selected=$("remoteModels").value;
  if(!selected||selected==="@stored")return;
  for(const o of $("remoteModels").options){
    if(!o.value||o.value==="@stored"||o.value===selected)continue;
    const label=el("label",null,"check"),check=el("input");
    check.type="checkbox";check.value=o.value;
    check.onchange=()=>{const full=choices.querySelectorAll(":checked").length>=2;
      for(const b of choices.querySelectorAll("input"))b.disabled=full&&!b.checked;};
    label.append(check,o.value);choices.append(label);
  }
  if(!choices.children.length)choices.append(el("p",tr("Önce listeyi yenileyin.","Reload the list first.")));
}
$("forgetKey").onclick=async()=>{
  const provider=$("backend").value;
  try{
    const answer=await api("ai/forget-key",{provider});
    statusAI.saved=answer.saved;connections.delete(provider);updateSources();selectBackend();
    stateAI(tr("Anahtar silindi.","Key removed."));
  }catch(e){stateAI(errText(e.message),true);}
};
function drawGo(rows){
  const out=$("goRows");out.replaceChildren();
  if(!rows)return;
  out.append(el("strong",tr("Doğru araç ve yerel sonuç","Correct tool and local result")+" · "+rows.filter(r=>r.numeric).length+"/"+rows.total));
  for(const r of rows){
    const line=el("div");
    const ref=r.tool==="find_break_even"?rateLabel(.56):tr("2 milyon TL açık","2m TRY gap");
    line.append(el("b",r.model),el("small",toolTitles()[r.tool]+" · "+(r.numeric?ref:errText(r.status))+" · "+r.ms+" ms"+(r.tokens==null?"":" · "+r.tokens+tr(" token"," tokens")),r.numeric?"success":"warn"));
    out.append(line);
  }
  if(rows.length<rows.total)out.append(el("small",tr("Sınama erken durdu. Kalan çağrılar yapılmadı.","Test stopped early. Remaining calls skipped.")));
}
$("testGo").onclick=()=>connectAI("go");
$("useAI").onclick=()=>connectAI(false);
$("testAI").onclick=()=>connectAI(true);
$("dropAI").onclick=async()=>{
  const key=$("backend").value;
  try{
    await api("ai/disconnect",{handle:connections.get(key).handle});
    connections.delete(key);updateSources();selectBackend();
  }catch(e){stateAI(errText(e.message),true);}
};
$("signin").onclick=async()=>{
  try{
    clearInterval(poll);
    const result=await api("ai/signin",{});
    const link=$("authLink");link.href=result.url;link.hidden=false;
    stateAI(tr("Giriş bağlantısı 5 dakika geçerli.","Sign-in link valid for 5 minutes."));
    poll=setInterval(async()=>{
      try{
        statusAI=await api("ai/status");
        if(statusAI.pending)return;
        clearInterval(poll);
        connections.delete("chatgpt");updateSources();
        if($("backend").value==="chatgpt")selectBackend();
        if(!statusAI.signed)stateAI(errText("login"),true);
      }catch{clearInterval(poll);}
    },2000);
  }catch(e){stateAI(errText(e.message),true);}
};
$("signout").onclick=async()=>{
  await api("ai/signout",{});connections.delete("chatgpt");updateSources();await loadConnections();
};

function financeCard(v){
  const card=el("section",undefined,"financeCard");
  const field=(name,text)=>{const row=el("div");row.append(el("span",name),el("b",text));card.append(row);};
  if(v.cross){
    const x=v.cross;
    field(tr("Karşılaştırma","Comparison"),rateLabel(x.first)+" / "+rateLabel(x.second));
    field(tr("Başabaş ikame faizi","Break-even funding rate"),x.kind==="single"?rateLabel(x.rate):
      x.kind==="parallel"?tr("Kesişim yok","No crossover"):tr("Her oran","All rates"));
    if(x.kind==="single")card.append(el("p",tr(
      "Bu oran, iki teklifin toplam faiz maliyetini eşitleyen yıllık ikame faizidir. Müşteriye önerilen faiz değildir.",
      "This is the annual replacement rate at which the two offers cost the same. It is not a customer quote.")));
    if(x.kind==="single"&&+x.shares[0]!==+x.shares[1]){
      const low=+x.shares[0]<+x.shares[1]?x.first:x.second;
      const high=low===x.first?x.second:x.first;
      card.append(el("p",tr("İkame faizi bu eşiğin altında kalırsa "+rateLabel(low)+", üstüne çıkarsa "+rateLabel(high)+" daha ucuz. Çünkü daha fazla tutar yenilendiğinde dışarıdan daha az borç alınır.",
        "Below the threshold, "+rateLabel(low)+" costs less. Above it, "+rateLabel(high)+" costs less because more renewal means less replacement borrowing.")));
    }
    card.append(el("p",tr("Baz senaryoda yenileme payları sabit tutulur.","Assumes fixed renewal shares in the base scenario.")));
    if(x.shares&&x.kind==="single"){
      const steps=el("details",undefined,"crossSteps");
      const [a,b]=x.shares.map(rateLabel);
      steps.append(el("summary",tr("Bu oran nasıl bulundu?","How was this calculated?")),
        el("p",tr("Her teklif için yenilenen paya teklif faizini, kalan paya ikame faizini uygularız. İki teklifin vadesi aynı olduğu için vade çarpanı sadeleşir.",
          "The renewed share pays the offer rate and the rest pays the replacement rate. The term factor cancels because both offers use the same dates.")),
        el("p",tr("Yenilenen paylar ","Renewal shares ")+a+" / "+b),
        el("code","("+b+" × "+rateLabel(x.second)+" − "+a+" × "+rateLabel(x.first)+") ÷ ("+b+" − "+a+") ≈ "+rateLabel(x.rate)),
        el("small",tr("Gösterim yuvarlanır. Hesap yerel ondalık değerleri kullanır.","Displayed values are rounded. The engine uses local decimal values.")));
      card.append(steps);
    }
  }else{
    field(tr("Baz teklifi","Base offer"),rateLabel(v.base));
    field(tr("Korunan teklif","Protected offer"),rateLabel(v.protected));
    if(v.tool==="compare_offers"){
      field(tr("Ek koruma maliyeti","Protection premium"),cashLabel(v.premium));
      card.append(el("p",!v.protected?tr("Hiçbir teklif tüm zorunlu koşulları karşılamıyor.","No offer meets every required condition."):
        v.base===v.protected?tr("Baz teklif zorunlu stresleri de geçiyor. Ek maliyet yok.","The base offer passes the required stresses. No premium is needed."):
        tr("Baz teklif zorunlu streslerde elendi. Fark, iki teklifin baz koşullardaki maliyetleri arasındadır.","The base offer fails a required stress. The premium compares both costs under base conditions.")));
    }else{
      field(tr("Senaryo","Scenario"),viewName(v.scenario)+" · "+(v.required?tr("Zorunlu","Required"):tr("Bilgi amaçlı","Informational")));
      field(tr("İkame kapasitesi","Replacement capacity"),cashLabel(v.capacity));
      field(tr("En az yenileme","Minimum renewal"),rateLabel(v.minimum));
      for(const r of v.rows)field(rateLabel(r.rate),r.eligible?tr("Uygun","Eligible"):Number(r.gap)>0?
        cashLabel(r.gap)+tr(" açık"," gap"):tr("Elendi","Rejected"));
      if(!v.protected&&v.required)card.append(el("p",tr("Ortak seçim yok. Kapasite ve yenileme alt sınırlarını birlikte kontrol edin.","No common choice. Check capacity and the minimum renewal share together.")));
      if(v.count>v.rows.length)card.append(el("small",v.rows.length+" / "+v.count));
    }
  }
  card.append(el("small",tr("Varsayımsal analiz · Karar değişmedi","Scenario only · Decision unchanged")));
  return card;
}
const toolTitles=()=>({preview_scenario:tr("Senaryoyu hesapla","Price scenario"),fetch_market:tr("Seriyi doğrula","Check market series"),workspace_action:tr("Çalışma alanı","Workspace"),provider:tr("Model isteği","Model request"),compare_offers:tr("Teklifleri karşılaştır","Compare offers"),
  check_constraints:tr("Kapasiteyi denetle","Check capacity"),run_stress:tr("Stresi hesapla","Run stress"),
  find_break_even:tr("Başabaş hesabı","Break-even calculation"),
  inspect_portfolio:tr("Portföyü incele","Inspect portfolio"),analyze_market:tr("Piyasayı incele","Analyze market"),
  calibrate_model:tr("Modeli kalibre et","Calibrate model"),backtest_model:tr("Geriye dönük test","Backtest model"),
  propose_equation:tr("Denklem öner","Propose equation"),generate_report:tr("Rapor hazırla","Generate report")});
function renderTurn(turn){
  const box=el("article",undefined,"turn");
  box.append(el("div",turn.question,"userText"),el("small",turn.source||tr("Yerel motor","Local engine"),"source"));
  for(const step of turn.steps)box.append(el("div",toolTitles()[step],"step"));
  if(turn.fallback)box.append(el("p",errText(turn.detail||turn.fallback)+" "+tr("Bu soruda model yanıtı kullanılmadı.","Model response not used for this question."),"warn"));
  if(turn.text){
    box.append(el("p",turn.text,"answer"),el("small",tr("Model açıklaması · Finansal sonuçlar yerel araçlardan gelir.","Model explanation · Financial results come from local tools.")));
  }
  if(turn.note){
    box.append(el("p",tr(...turn.note),"answer"));
    if(turn.steps.includes("preview_scenario"))box.append(el("small",turn.source&&!turn.fallback?
      tr("Model çağrısı doğrulandı · Hesap yerel","Tool call validated · Calculated locally"):
      tr("Yerel komut ve hesap","Local command and calculation")));
  }
  if(turn.result){
    const label=turn.source&&!turn.fallback?
      tr("Araç seçimi doğrulandı · Hesap yerel","Tool selection verified · Calculated locally"):
      tr("Araç seçimi ve hesap yerel","Tool selected and run locally");
    box.append(el("div",label,"calcOrigin"),window.toolCard?.(turn.result)||financeCard(turn.result));
  }
  if(turn.error==="nohistory")box.append(labButton(tr("Geçmiş veriyi bağla","Connect history"),()=>openStudio("data")));
  if(turn.error)box.append(el("p",errText(turn.error),"warn"));
  if(turn.error&&turn.retry&&!turn.waiting&&turn.error!=="stale"&&turn.error!=="no_undo"&&turn.error!=="stopped"&&thread.items.at(-1)===turn)box.append(labButton(
    tr("Önizlemeyi tekrar yükle","Retry preview"),turn.retry));
  if(turn.waiting)box.append(el("div",tr("İşleniyor","Working")+(turn.chars?" · "+turn.chars+tr(" karakter"," characters"):"")+"…","pendingStep"));
  if(turn.done)box.append(el("small",turn.done.ms+" ms · "+turn.done.record.slice(0,10),"stamp"));
  return box;
}
function prompts(){
  const list=[tr("Teklifleri karşılaştır","Compare the offers"),tr("Başabaş faizi nedir?","What is the break-even rate?")];
  if(current?.decision.results.stresses.some(v=>v.id==="joint"))list.push(tr("Birleşik streste kapasite 18 milyon TL olursa?","What if joint stress capacity is 18 million TRY?"));
  else list.push(tr("Kapasite yeterli mi?","Is capacity sufficient?"));
  return list;
}
function renderChat(){
  const log=$("chatLog"),follow=$("follow");
  log.replaceChildren();follow.replaceChildren();
  const old=!current||thread.key!==current.id;
  if(!thread.items.length){
    const intro=el("div",undefined,"intro");
    intro.append(el("h3",tr("Bu kararı inceleyin","Review this decision")),
      el("p",tr("Bir varsayımı değiştirin veya teklifleri karşılaştırın. Sonuçları yerel motor hesaplar. Kaydetme kararı sizde.","Change an assumption or compare offers. The local engine calculates the results. You decide when to save.")));
    if(requestData){
      const help=el("details",undefined,"chatExamples");
      help.append(el("summary",tr("Sohbetten senaryo kurun","Build a scenario in chat")));
      for(const q of [
        tr("Anapara 200 milyon, yenilenen 120 milyon, ikame fon 80 milyon, teklifler %35, %38, %40","Principal 200 million, renewed 120 million, replacement funding 80 million, offers 35%, 38%, 40%"),
        tr("Birleşik stres kapasitesini 18 milyon yap, ağır stres ikame faizi %52","Set joint stress capacity to 18 million, severe stress funding rate 52%"),
        tr("Örnek piyasa serisini bağla","Connect sample market series"),
        tr("TCMB repo serisini indir","Fetch TCMB repo series")]){
        help.append(labButton(q,()=>{$("prompt").value=q;$("prompt").focus();}));
      }
      help.append(el("small",tr("Örnek bir komut seçin, düzenleyip gönderin. İndirme TCMB’ye bağlanır. Önizleme kararınızı kaydetmez.","Choose an example to edit before sending. Fetch connects to TCMB. Previews are not saved.")));
      intro.append(help);
    }
    log.append(intro);
  }else log.append(...thread.items.map(renderTurn));
  if(old)log.append(el("p",errText("stale"),"warn"));
  $("prompt").disabled=$("sendChat").disabled=old;
  if(!old&&!job)for(const text of prompts().filter(t=>t!==thread.items.at(-1)?.question)){
    if(thread.items.at(-1)?.result?.tool==="find_break_even"&&text===prompts()[1])continue;
    const b=el("button",text);
    b.append(icon("arrow"));b.onclick=()=>send(text);follow.append(b);
  }
  if(thread.items.length&&!old){
    const turn=log.querySelector(".turn:last-of-type");
    if(turn)log.scrollTop+=turn.getBoundingClientRect().top-log.getBoundingClientRect().top-12;
  }
  $("threads").replaceChildren(el("h3",tr("Bu oturum","This session")));
  for(const t of threads){
    const b=el("button",t.items[0]?.question||tr("Yeni sohbet","New conversation"));
    b.onclick=()=>{if(job)return;thread=t;$("threads").hidden=true;renderChat();};
    $("threads").append(b);
  }
  showUsage();
}
function pending(value){
  $("sendChat").hidden=value;$("stopChat").hidden=!value;
  for(const id of ["aiSource","newChat","chatHistory","aiSettings"])$(id).disabled=value;
  $("follow").hidden=value;
}
async function send(question){
  if(job||!current||thread.key!==current.id||!question.trim())return;
  const c=connections.get($("aiSource").value);
  const last=thread.items.at(-1)?.result;
  const turn={question,source:c?brands[c.provider]+" · "+c.model:null,steps:[],waiting:true};
  const ref=thread,before=requestData,initial=current.id,serial=generation;
  ref.items.push(turn);if(ref.items.length>30)ref.items.shift();
  const operation=job=new AbortController();
  $("prompt").value="";pending(true);renderChat();
  const log=$("chatLog");
  try{
    await host.stream("ai/chat",{text:question,lang:root.lang,preview_id:current.id,thread:thread.id,
      workspace:before||null,saved:!!current.saved_utc,handle:c?.handle||"",previous:last?.tool||"",scenario:active,...window.studioChat?.()},operation.signal,
      event=>{
        if(operation.signal.aborted||ref!==thread)return;
        switch(event.event){
          case "step":turn.steps.push(event.name);break;
          case "stream":turn.chars=event.chars;break;
          case "text":turn.text=event.text;break;
          case "dashboard":turn.command=event;break;
          case "result":turn.result=event;window.observeResult?.(event);break;
          case "fallback":turn.fallback=event.reason;turn.detail=event.detail;break;
          case "error":turn.error=event.reason;break;
          case "done":turn.done=event;if(c&&event.stats)Object.assign(c,event.stats);break;
        }
        log.lastElementChild.replaceWith(renderTurn(turn));log.scrollTop=log.scrollHeight;
      });
    if(turn.command&&turn.done&&ref===thread&&!operation.signal.aborted){
      turn.retry=async()=>{
        if(job||thread!==ref||ref.items.at(-1)!==turn)return;
        turn.waiting=true;turn.error="";job=new AbortController();pending(true);renderChat();
        try{await applyAssistant(turn,initial,serial,before,job);}
        catch(e){turn.error=job.signal.aborted?"stopped":e.message;}
        finally{turn.waiting=false;job=null;pending(false);renderChat();}
      };
      await applyAssistant(turn,initial,serial,before,operation);
    }
  }catch(e){turn.error=operation.signal.aborted?"stopped":e.message;}
  finally{
    turn.waiting=false;
    if(operation.signal.aborted && c){
      try{Object.assign(c,await api("ai/usage",{handle:c.handle}));}catch{}
    }
    if(operation===job){job=null;pending(false);renderChat();}
  }
}
$("newChat").onclick=startThread;
$("sendChat").onclick=()=>send($("prompt").value);
$("prompt").onkeydown=e=>{if(e.key==="Enter"&&!e.shiftKey&&!e.isComposing){e.preventDefault();$("sendChat").click();}};
$("stopChat").onclick=()=>job?.abort();
$("chatHistory").onclick=()=>{$("threads").hidden=!$("threads").hidden;};
$("askOffers").onclick=()=>{$("copilot").scrollIntoView({block:"center"});$("prompt").value=prompts()[0];$("prompt").focus();};
function decisionChanged(){
  window.updateStudioRef?.();
  if(thread?.key!==current?.id){
    job?.abort();if(!thread?.items.length)threads.shift();startThread();
  }else renderChat();
}
function translateChat(){
  updateSources();renderChat();drawTests();window.chatGripLabels?.();
  if(document.body.classList.contains("fullscreen"))$("expandChat").setAttribute("aria-label",tr("Genel bakış","Overview"));
}
updateSources();startThread();

// Sizes belong to this browser origin. Never persist the thread or its connection.
(()=>{
  const grid=document.querySelector(".workspace"), box=$("copilot"), log=$("chatLog");
  const wide=matchMedia("(min-width:1031px)"), key="drl.chat-size.1";
  const grips=[$("wGrip"),$("hGrip"),$("bothGrip")];
  let width=0,height=0,drag=null;
  try{
    const saved=JSON.parse(localStorage.getItem(key));
    if(Number.isInteger(saved?.width))width=saved.width;
    if(Number.isInteger(saved?.height))height=saved.height;
  }catch{}
  const clamp=(n,a,b)=>Math.max(a,Math.min(b,Math.round(n)));
  const maxW=()=>Math.max(320,Math.min(860,grid.clientWidth-588));
  function save(){
    try{localStorage.setItem(key,JSON.stringify({width,height}));}catch{}
  }
  function draw(){
    if(width&&wide.matches)grid.style.setProperty("--chat-width",clamp(width,320,maxW())+"px");
    else grid.style.removeProperty("--chat-width");
    if(height)box.style.setProperty("--log-height",clamp(height,140,1500)+"px");
    else box.style.removeProperty("--log-height");
    box.classList.toggle("logSized",!!height);
    const ranges=[[320,maxW(),box.offsetWidth],[140,1500,log.offsetHeight]];
    ranges.forEach(([lo,hi,v],i)=>{
      const g=grips[i];
      g.setAttribute("aria-valuemin",lo);g.setAttribute("aria-valuemax",hi);
      g.setAttribute("aria-valuenow",clamp(v,lo,hi));
    });
  }
  window.chatGripLabels=()=>{
    const labels=[tr("Genişletmek için sola çekin","Drag left to widen"),
      tr("Uzatmak için aşağı çekin","Drag down to extend"),
      tr("Boyutlandırmak için sürükleyin","Drag to resize")];
    grips.forEach((g,i)=>{
      g.title=labels[i]+tr(" · Çift tıklayarak sıfırlayın"," · Double-click to reset");
      if(i<2)g.setAttribute("aria-label",labels[i]+tr(". Ok tuşlarıyla ayarlayın, Enter ile sıfırlayın.",". Use arrow keys to adjust, Enter to reset."));
    });
  };
  function end(g){
    if(!drag||drag.g!==g)return;
    drag=null;box.classList.remove("sizing");save();
  }
  for(const [i,g] of grips.entries()){
    const x=i!==1,y=i!==0;
    const reset=()=>{if(x)width=0;if(y)height=0;draw();save();};
    g.ondblclick=reset;
    g.onpointerdown=e=>{
      if(drag||e.button!==0||!e.isPrimary)return;
      g.setPointerCapture(e.pointerId);
      drag={g,id:e.pointerId,x:e.clientX,y:e.clientY,w:box.offsetWidth,h:log.offsetHeight};
      box.classList.add("sizing");
    };
    g.onpointermove=e=>{
      if(!drag||drag.id!==e.pointerId||drag.g!==g)return;
      if(x)width=clamp(drag.w+drag.x-e.clientX,320,maxW());
      if(y)height=clamp(drag.h+e.clientY-drag.y,140,1500);
      draw();
    };
    g.onlostpointercapture=g.onpointerup=g.onpointercancel=e=>{
      if(drag?.id===e.pointerId)end(g);
    };
    g.onkeydown=e=>{
      if(e.key==="Enter"){reset();return;}
      const delta=(x?{ArrowLeft:1,ArrowRight:-1}:{ArrowUp:-1,ArrowDown:1})[e.key];
      if(!delta&&!["Home","End"].includes(e.key))return;
      e.preventDefault();
      const value=(v,lo,hi)=>e.key==="Home"?lo:e.key==="End"?hi:clamp(v+delta*(e.shiftKey?80:24),lo,hi);
      if(x)width=value(box.offsetWidth,320,maxW());
      if(y)height=value(log.offsetHeight,140,1500);
      draw();save();
    };
  }
  window.addEventListener("resize",draw);
  window.chatGripLabels();draw();
})();
