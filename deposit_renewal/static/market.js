"use strict";
let marketSelection=null, marketTurn=0;
const vintageNames={synthetic:"Sentetik",archive:"Beyan edilen arşiv",latest_only:"Yalnız son revize veri"};
function renderMarket(data,req){
  const m=data?.source.market;
  $("marketOpen").disabled=!req;
  $("marketClear").hidden=!marketSelection;
  $("marketValues").hidden=!m;
  $("marketNumbers").replaceChildren();
  $("marketTrace").replaceChildren();
  if(!m){
    put("marketState",data?"Kapalı · Seri seçilmedi.":"Kapalı · Hesap bekleniyor.");
    return;
  }
  put("marketState",(m.active?"Açık":"Kapalı")+" · "+(vintageNames[m.vintage]||"Veri yok")+" · "+m.code+" · "+m.reason);
  if(m.live_context){
    const v=m.live_context;
    labelValue($("marketNumbers"),v.stale?tr("Eski gözlem","Stale observation"):tr("Yalnız bağlam","Context only"),v.day+" · "+rateLabel(v.percent/100));
    labelValue($("marketNumbers"),tr("Alınma zamanı","Retrieved"),v.acquired);
  }
  if(m.observed_on){
    labelValue($("marketNumbers"),"Piyasa · "+(m.rate_type==="compound"?"bileşik":"basit"),"%"+m.value_percent.replace(".",","));
    if(m.active){
      labelValue($("marketNumbers"),m.offer+" · yıllık bileşik eşdeğer","%"+m.effective_display);
      labelValue($("marketNumbers"),"Teklif eksi piyasa",m.bp_display+" bp");
    }
    labelValue($("marketNumbers"),"Gözlem · revizyon "+m.revision,dateTR(m.observed_on));
  }
  put("marketWarning",m.warning);
  const fields=[["Kaynak",m.kind?m.owner+" · "+m.kind.toUpperCase():null],["Seri adı",m.name],
    ["Seçilen sürümün kaynağı",m.point_origin==="csv_ledger"?"CSV yayım arşivi":m.point_origin==="evds"?"EVDS ile eşleşti":null],
    ["Yayım kaynağı",m.release_origin==="csv_ledger"?"CSV yayım arşivi":null],
    ["Karar anı",m.as_of],["Fiilî yayım",m.published_at||"Doğrulanmış yayım seçilmedi"],
    ["Kullanılabilirlik",m.available_at],["Edinme (UTC)",m.acquired_utc],
    ["Birim ve dönem",m.unit?m.currency+" · "+m.unit+" · "+m.frequency+" · "+m.tenor:null],
    ["Katalog",m.catalog],["Normalleştirme",m.normalization],["Karşılaştırma",m.comparison_rule],["Kaynak adresi",m.url],
    ["Dönüştürülmüş seri SHA-256",m.normalized_sha256],["Yayım arşivi SHA-256",m.ledger_sha256],
    ["EVDS üst verisi SHA-256",m.metadata_sha256],
    ["Dosya veya yanıt SHA-256",m.raw_sha256],["Ham gözlem",m.raw_id],
    ["Dönüştürülmüş gözlem",m.normalized_id],["Bağlam SHA-256",m.context_sha256]];
  for(const [k,v] of fields)if(v)labelValue($("marketTrace"),k,v);
}
function marketOptions(){
  const code=$("marketCode").value, spec=config.market_series[code];
  const supported=!config.offline && code.startsWith("TP.");
  $("marketMethod").options[1].disabled=!supported;
  if(!supported)$("marketMethod").value="csv";
  const live=$("marketMethod").value==="evds";
  $("marketDates").hidden=!live;
  put("seriesDescription",spec.name+" · "+(spec.comparable?"Yıllık bileşik":"Yalnız bağlam"));
  put("marketHelp",live?"Anahtar yalnız sunucudaki EVDS_API_KEY değişkeninden okunur. Yayım CSV’si olmadan tarihsel karşılaştırma kapalı kalır.":
    "Tek seri yükleyin. Kod, ad, birim, frekans ve revizyonlar doğrulanır. Örnek dosya examples/market.tr.csv.");
  message("marketError");
}
function clearMarketDialog(){
  if($("marketDialog").open)return;
  marketTurn++;
  $("marketFile").value="";
  $("marketInput").disabled=false;
  message("marketBusy");message("marketError");
}
function initMarket(){
  const code=$("marketCode");
  for(const id of ["TP.TRYTAS.MT02",...Object.keys(config.market_series).filter(k=>k!=="TP.TRYTAS.MT02")]){
    code.add(new Option(id,id));
  }
  code.onchange=$("marketMethod").onchange=marketOptions;
  $("marketOpen").onclick=()=>{
    if(!current||!requestData)return;
    const nowTR=new Date(Date.now()+10800000).toISOString().slice(0,16);
    const start=$("start").value;
    $("marketAsOf").value=marketSelection?.as_of.slice(0,16)||(start<nowTR.slice(0,10)?start+"T00:00":nowTR);
    $("marketEnd").value=$("marketAsOf").value.slice(0,10);
    $("marketStart").value=new Date(Date.parse($("marketEnd").value)-28*86400000).toISOString().slice(0,10);
    if(marketSelection)code.value=marketSelection.code;
    $("marketMethod").value="csv";
    marketOptions();
    $("marketDialog").showModal();
  };
  $("marketDialog").onclose=clearMarketDialog;
  $("marketClear").onclick=()=>{marketSelection=null;stale();calculate();};
  $("marketApply").onclick=applyMarket;
}
async function applyMarket(){
  const turn=++marketTurn, previous=generation, req=requestData;
  const valid=()=>turn===marketTurn && previous===generation && $("marketDialog").open;
  try{
    const file=$("marketFile").files[0], code=$("marketCode").value;
    const live=$("marketMethod").value==="evds", localTime=$("marketAsOf").value;
    if(!localTime)throw Error("Karar anını Türkiye saatiyle belirtin.");
    if(!live&&!file)throw Error("Piyasa CSV dosyası seçin.");
    if(file && (!file.size || file.size>1048576))throw Error("Dosya boş veya 1 MiB sınırını aşıyor.");
    $("marketInput").disabled=true;
    message("marketError");message("marketBusy","Seri ve yayım geçmişi denetleniyor…");
    let meta=file?await api("market/file?"+new URLSearchParams({code}),file):null;
    if(!valid())return;
    if(live)meta=await api("market/evds",{code,start:$("marketStart").value,end:$("marketEnd").value,ledger:meta?.dataset||null});
    if(!valid())return;
    const next={...req,market:{dataset:meta.dataset,code,as_of:localTime+"+03:00"}};
    const record=await api("evaluate",next);
    if(!valid())return;
    generation++; show(record,next); message("error");message("notice");
    $("marketDialog").close();
    clearMarketDialog();
  }catch(e){
    if(valid())message("marketError",e.message+" Yeni seri uygulanmadı. Önceki analiz korundu.");
  }finally{
    if(turn===marketTurn){$("marketInput").disabled=false;message("marketBusy");}
  }
}
