"use strict";
// The wire format and user data always stay in their original language.
const uiKey="drl.appearance.1";
let prefs={};
try{ prefs=JSON.parse(localStorage.getItem(uiKey))||{}; }catch {}
const launchParams=new URLSearchParams(location.hash.slice(1));
if(launchParams.has("launch")){
  prefs={lang:launchParams.get("lang")==="tr"?"tr":"en",theme:launchParams.get("theme")==="dark"?"dark":"light",
    quiet:launchParams.get("motion")==="quiet",learn:!!prefs.learn};
  try{localStorage.setItem(uiKey,JSON.stringify(prefs));}catch{}
  window.history.replaceState(null,"",location.pathname);
}
const root=document.documentElement;
let en=prefs.lang!=="tr";
const tr=(turkish,english)=>en?english:turkish;
function appearance(){
  root.lang=tr("tr","en");
  root.dataset.theme=prefs.theme==="light"?"light":"dark";
  root.dataset.motion=prefs.quiet?"quiet":"full";
  document.querySelector('meta[name="color-scheme"]').content="only "+root.dataset.theme;
}
appearance();
const phrases=new Map(`Genel bakış|Overview
AI Sohbet|AI Chat
Nasıl kullanılır|How to use
AI ile analiz et|Analyze with AI
Asistan|Assistant
Veri bağla|Connect data
Kayıtlar|Decisions
Yerel oturum|Local session
Ayarlar|Settings
Çalışma alanı|Workspace
Mevduat yenileme|Deposit renewal
Örnek veri|Sample data
Varsayımlar|Assumptions
JSON indir|Export JSON
Kararı kaydet|Save decision
Baz seçimi|Base offer
Stresleri geçen seçim|Protected offer
Ek koruma maliyeti|Protection premium
Fonlama akışı|Funding flow
Görüntülenen senaryo|Current scenario
Piyasa karşılaştırması|Market comparison
Kaldır|Remove
Seri bağla|Connect series
Kapalı · Seri seçilmedi.|Off · No series selected.
Kapalı · Hesap bekleniyor.|Off · Waiting for calculation.
Kaynak ve yayım geçmişi|Source and release history
Karar açıklaması|Decision rationale
Yerel şablon|Local template
Yerel şablon seçildi.|The local template is active.
Sağlayıcının kanıt sırası doğrulandı. Hesap ve metin yerelde üretildi.|Evidence order verified. Calculations and wording were produced locally.
Daha önce doğrulanmış kanıt sırası kullanıldı.|Using the previously verified evidence order.
Sağlayıcı bağlı değil veya dış deneme kapalı.|Provider unavailable or external review disabled.
Yalnızca onaylı sentetik örnek dış denemeye açık.|External review is restricted to the approved synthetic example.
İnceleme yetkisi dış deneme için yeterli değil.|Role does not allow external review.
Çağrı veya token bütçesi yetersiz.|Insufficient call or token budget.
Sağlayıcı erişim bilgisi eksik.|Provider credentials missing.
Sağlayıcı kotası tükendi.|Provider quota exhausted.
Sağlayıcı zaman aşımına uğradı.|Provider timed out.
Sağlayıcı bağlantısı kesildi.|Provider disconnected.
Bağdaştırıcı çalıştırılamadı.|Adapter failed.
Önceki sağlayıcı çağrısı sürüyor.|Previous call still in progress.
Bağdaştırıcı tüketim sınırlarını garanti edemiyor.|Adapter cannot enforce usage limits.
Yanıt, kararın kanıt ve uyarı sözleşmesiyle eşleşmedi.|Response failed evidence and warning checks.
Doğrulandı|Verified
Önbellek|Cache
Piyasa bağlamı|Market context
Önizleme değişti veya süresi doldu. Yeniden hesaplayın.|Preview changed or expired. Recalculate.
İnceleme bağlamı değişti. Yeniden sorun.|Context changed. Ask again.
Sıfır kapasite daha fazla azaltılamaz.|Zero capacity cannot be reduced further.
Geçersiz UTF-8 JSON.|Invalid UTF-8 JSON.
Piyasa CSV başlıkları eksik, fazla veya tekrarlı.|Check for missing, extra or duplicate market CSV headers.
İstek şeması geçersiz. Eksik, bilinmeyen veya hatalı türde alan var.|Invalid request. Check missing, unknown or mistyped fields.
Kayıt bulunamadı. Geçmişten tekrar açın.|Record not found. Reopen it from history.
Veri kümesi ve sütun eşlemesi gereklidir.|Provide a dataset and column mapping.
İşlem tamamlanamadı. Yerel yapılandırmayı kontrol edin.|Could not complete the operation. Check the local configuration.
JSON dosyası oluşturulamadı. Kayıt korundu.|Could not create the JSON file. The record is safe.
Taslağın kapatıldığı doğrulanamadı. Karar geçmişini kontrol edin.|Draft dismissal could not be verified. Check the decision history.
Analiz sorusu|Review question
Açıkla|Explain
Taslağı hazırla|Prepare draft
Senaryo|Scenario
Teklif|Offer
Bu soru için onaylı sentetik örnekte sağlayıcı sıralamasını dene|Try provider ordering on the approved synthetic example
Değişikliği inceledim. İlk kararın korunmasını ve yeni kararın ayrı kaydedilmesini onaylıyorum.|I have reviewed the change. Keep the original decision and save the new one separately.
Onayla ve kaydet|Approve and save
Vazgeç|Discard
Kanıt kimlikleri ve denetim izi|Evidence IDs and audit trail
İlk kararı aç|Open original decision
Teklif karşılaştırması|Offer comparison
AI ile incele|Ask AI
Yenilenen|Renewed
İkame|Replacement
Açık|Gap
Fonlama dağılımı|Funding mix
İkame ihtiyacı|Funding need
Dönem maliyeti|Term cost
Durum|Status
Fonlama koşulları|Funding terms
Stresleri karşılaştır|Compare stresses
Veri kaynağı ve karar izi|Data and decision trace
Denetim geçmişi|Audit history
Sıfırla|Reset
Kurum profili|Institution profile
Kurum A · v1|Institution A · v1
Kurum B · v1|Institution B · v1
Kurum B · v2|Institution B · v2
Özel profil|Custom profile
Valör|Value date
Vade sonu|Maturity
Baz ikame faizi (%)|Base funding rate (%)
Zorunlu stresler|Required stresses
Stres koşullarını düzenle|Edit stress assumptions
Yalnız mevcut TRY anapara, ortak valör ve vade, yıllık brüt basit faiz.|Existing TRY principal only, same dates and gross annual simple interest.
İkame, yenileme sonrası aynı valörde belirtilen sabit faizle çekilebilir.|Replacement funds can be drawn after renewal on the same date at the fixed rate.
Yeniden hesapla|Recalculate
ACT/365F · Tutarlar TL cinsindedir.|ACT/365F · Amounts in TRY.
Koşullu senaryo analizi. Yenileme payları varsayımdır. Müşteriye teklif gönderilmez.|Conditional scenario analysis. Renewal shares are assumptions. No offers are sent to customers.
Piyasa serisi bağla|Connect market series
Kapat|Close
Karar tarihindeki son yayımlanmış gözlemi kullanın. Piyasa serisi teklif sıralamasını değiştirmez.|Use the latest observation published by the decision time. The series does not affect ranking.
Seri|Series
Kaynak|Source
CSV arşivi|CSV archive
Karar anı (Türkiye saati)|Decision time (Türkiye)
İlk gözlem|First observation
Son gözlem|Last observation
Yayım arşivi · CSV, noktalı virgül, en çok 1 MiB|Release ledger · semicolon CSV, up to 1 MiB
Seriyi doğrula ve uygula|Validate and apply
Eşlemeleri dışa aktar|Export mappings
Dosya|File
JSON metni|Paste JSON
Kayıtlı bağlantı|Registered source
Her satır bir grup ve teklif çiftini temsil eder. Grup anaparası tekliflerde aynı olmalı. Kişisel bilgi, parola veya token eklemeyin.|Use one row per group and offer. Keep each group’s principal constant across offers. Exclude personal information, passwords and tokens.
CSV, JSON, Excel (.xlsx) veya Parquet · en çok 32 MiB ve 500.000 satır|CSV, JSON, Excel (.xlsx) or Parquet · up to 32 MiB and 500,000 rows
CSV ayracı|CSV delimiter
Noktalı virgül|Semicolon
Virgül|Comma
Sekme|Tab
JSON dizisi · büyük verileri dosyadan okuyun|JSON array · use file import for large datasets
Örnek JSON yerleştir|Insert sample JSON
Veri tarihi|As of
Sütunları oku|Inspect columns
Eşleme profili|Mapping profile
Metinlerde sayı biçimi|Number format in text
Türkçe · 1.234,56|Turkish · 1.234,56
İngilizce · 1,234.56|English · 1,234.56
Sayısal Excel hücrelerinde saklanan değeri kullanın. Örneğin %38 hücresi 0,38 saklıyorsa ondalık seçin. Stres eşlemesi isteğe bağlıdır.|Use the stored Excel value. Choose decimal if 38% is stored as 0.38. Stress mapping is optional.
Yalnızca eşlemeyi bu tarayıcıda sakla|Save the mapping in this browser
Yeni eşleme adı|New mapping name
Veri mevcut TRY anaparasını içeriyor. Valör ve vade ortak, oranlar yıllık brüt basit. İkame, yenileme sonrası aynı valörde belirtilen sabit faizle çekilebilir.|Existing TRY principal with shared value date and maturity. Rates are gross annual simple. Funding can be drawn after renewal at the stated fixed rate.
Eşlemeyi uygula|Apply mapping
Kayıtlı kararlar|Saved decisions
Yeni sohbet|New chat
Sohbet geçmişi|Chat history
Sohbeti genişlet|Expand chat
Sağlayıcı ve model|Provider and model
AI bağlantıları|AI connections
Mesaj|Message
Portföy hakkında bir soru sor…|Ask about this portfolio…
Gönder|Send
Durdur|Stop
Görünüm|Appearance
Dil / Language|Language / Dil
Tema|Theme
Koyu|Dark
Hareketi azalt|Reduce motion
Bu cihazda uygulama efektleri sistem ayarlarından bağımsız çalışır. Dil seçimi hesaplamayı veya dosyanın sayı biçimini değiştirmez.|Effects run independently of system settings. Language does not change calculations or the number format of imported files.
Sağlayıcı|Provider
ChatGPT ile devam et|Continue with ChatGPT
Bağlantıyı unut|Forget connection
Resmî giriş sayfasını aç|Open official sign-in page
Model kimliği|Model ID
API adresi|API base URL
API anahtarı|API key
Çağrı bütçesi|Call budget
Zaman aşımı (sn)|Timeout (s)
Yanıt token sınırı|Output token limit
Tahmini ücret · USD / 1 milyon token|Estimated cost · USD per million tokens
Giriş|Input
Çıkış|Output
Bağlantı testi en çok 3 çağrı yapar. Sağlayıcı ücret alabilir.|The connection check makes up to 3 calls. Provider charges may apply.
Oturuma ekle|Add to session
Bağlantıyı test et|Test connection
Baz|Base
Birleşik|Joint
Ağır|Severe
Ek stres|Extra stress
Birleşik stres|Joint stress
Ağır stres|Severe stress
Kurum kodu|Institution ID
Sürüm|Version
Kapasite (TL)|Capacity (TRY)
En az yenileme (%)|Minimum renewal (%)
Alt faiz (%)|Rate floor (%)
Üst faiz (%)|Rate ceiling (%)
Faiz adımı (puan)|Rate step (pp)
İkame (%)|Replacement (%)
Stres sütunu eşlenmedi.|No stress column mapped.
Girdiler değişti. Önceki sonuçları yenilemek için yeniden hesaplayın.|Inputs changed. Recalculate to update your results.
Veri eksik|Missing data
Seçim yok|No selection
Uygun baz teklifi yok|No eligible base offer
Ortak uygun teklif yok|No common eligible offer
Önceki|Previous
Sonraki|Next
İkame faizi|Replacement rate
Kapasite|Capacity
Etkin alt sınır|Effective minimum
En az yenilenecek|Minimum renewal
Tam karşılandı|Fully funded
Fonlama eksik|Funding gap
Elendi|Rejected
Stres seçimi|Protected
Uygun|Eligible
Zorunlu|Required
Bilgi amaçlı|Informational
Gösterilen teklifler bu senaryonun koşullarını karşılıyor.|The displayed offers meet this scenario’s conditions.
Zorunlu stres seçilmedi|No required stress
Veri sınıfı|Data class
Sentetik|Synthetic
Kullanıcı verisi|User data
Yöntem|Method
Kurum|Institution
Kaynak tarihi|Source date
Okuma zamanı (UTC)|Read time (UTC)
Satır sayısı|Rows
Grup sayısı|Groups
Hesap girdisi|Calculation input
Teklif ve senaryo bazında toplam yenilenen tutar|Total renewed by offer and scenario
Grup ayrıntıları|Group details
Portföy düzeyinde model|Portfolio-level model
Kalibrasyon|Calibration
Varsayım|Assumption
Gerçekleşme|Realized
Kaynak SHA-256|Source SHA-256
Girdi SHA-256|Input SHA-256
Karar SHA-256|Decision SHA-256
Kayıt kimliği|Record ID
Kaydedildi (UTC)|Saved (UTC)
Eşleme|Mapping
İlk karar|Original decision
Karar yerel SQLite deposuna kaydedildi.|Decision saved to local SQLite.
Kayıtlı karar · Salt okunur. Yeni analiz için Sıfırla düğmesini kullanın.|Read-only decision. Use Reset for a new analysis.
Henüz bir karar kaydetmediniz.|No saved decisions yet.
Grup|Group
Anapara (TL)|Principal (TRY)
Teklif kodu|Offer ID
Teklif faizi|Offer rate
Baz yenileme|Base renewal
Türkçe · yüzde|Turkish · percent
Standart · ondalık|Standard · decimal
Kullanma|Skip
Seçin|Choose
Ondalık|Decimal
Yüzde|Percent
Kaynak okunuyor ve sütunlar denetleniyor…|Checking source and columns…
Teklifler doğrulanıyor ve tutarlar hesaplanıyor…|Validating offers and calculating amounts…
Veri eşlendi. Kurum profilini ve senaryo ayarlarını kaydetmeden önce kontrol edin.|Mapped. Review the profile and scenarios before saving.
Veri eşlendi. Yerel depolama kullanılamadığı için eşleme profili saklanamadı.|Data mapped. Local storage is unavailable, so the mapping could not be saved.
Eşlemeyi yerel çalışma alanında sakla|Save mapping in the local workspace
Yalnızca sunucuda tanımlanmış salt okunur kaynaklar.|Only read-only connections registered on the server.
Tanımlı kaynak yok. Sunucuyu --sources seçeneği ve yerel TOML dosyasıyla başlatın.|No sources registered. Start with --sources and a local TOML file.
Daha pahalı teklif ne zaman gerekli olur?|When is a higher offer necessary?
Hangi teklif seçildi?|Which offer was selected?
İkame faizi hangi düzeyde başabaş olur?|At what replacement rate do costs break even?
Kapasite yeterli mi?|Is capacity sufficient?
Baz teklif stresten geçiyor mu?|Does the base offer pass stress?
Yeni stres taslağı hazırla|Draft a new stress
Yeni zorunlu stres|New required stress
İkame başabaşı|Funding break-even
Yenileme eşiği|Renewal threshold
Kapasite sınırı|Capacity limit
Ortak seçim|Protected selection
Kanıtlar denetleniyor…|Verifying evidence…
Taslak kapatıldı. Karar değişmedi.|Draft dismissed. Decision unchanged.
Onaylanan ek stres hesaplanıyor…|Calculating the approved stress…
Ek stres ayrı kaydedildi. İlk karar korundu.|Extra stress saved separately. Original retained.
Kanıt sırası|Evidence order
Uyarılar|Warnings
Şema ve istem|Schema and prompt
Yok|None
Bağdaştırıcı çağrısı|Adapter calls
Giriş / çıkış tokenı|Input / output tokens
Kalan çağrı / oturum bütçesi|Remaining calls / session budget
Giriş / çıkış üst sınırı|Input / output limits
İnceleme süresi|Review time
Denetim|Audit
İnceleme politikası|Review policy
Yöntem · kurum|Method · institution
Olay SHA-256|Event SHA-256
Kayıt|Record
Karar incelemesi|Decision review
Ek stres onaylandı|Extra stress approved
Taslak kapatıldı|Draft dismissed
Taslak geçersiz kılındı|Draft superseded
Taslağın süresi doldu|Draft expired
Eski yanıt reddedildi|Stale reply rejected
Önizleme|Preview
Kaydedildi|Saved
İlk karar korundu|Original retained
Yanıt doğrulandı|Response verified
Yerel şablona dönüldü|Local fallback
Eski yanıt|Stale reply
İşlem doğrulandı|Action verified
İşlem|Action
Hesap süresi|Calculation time
Sonuç SHA-256|Result SHA-256
Politika SHA-256|Policy SHA-256
Kaynak sürümü|Source version
Piyasa serisi|Market series
Piyasa revizyonu|Market revision
Taslak olayı SHA-256|Draft event SHA-256
Kayıt denetimi SHA-256|Record audit SHA-256
Denetim zinciri kontrol ediliyor…|Checking the audit chain…
Onaylı taslak|Approved draft
İşlem zamanı|Event time
İstem|Prompt
Çağrı|Calls
Süre|Elapsed
Kalan çağrı|Calls left
Türev karar|Derived decision
Taslak SHA-256|Draft SHA-256
Fark SHA-256|Change SHA-256
Beyan edilen arşiv|Declared archive
Yalnız son revize veri|Latest vintage only
Teklif eksi piyasa|Offer minus market
Seri adı|Series name
Seçilen sürümün kaynağı|Selected vintage source
CSV yayım arşivi|CSV release ledger
EVDS ile eşleşti|Matched EVDS
Yayım kaynağı|Release source
Karar anı|Decision time
Fiilî yayım|Actual publication
Doğrulanmış yayım seçilmedi|No verified publication
Kullanılabilirlik|Available from
Edinme (UTC)|Acquired (UTC)
Birim ve dönem|Unit and tenor
Katalog|Catalog
Normalleştirme|Normalization
Karşılaştırma|Comparison
Kaynak adresi|Source URL
Dönüştürülmüş seri SHA-256|Normalized series SHA-256
Yayım arşivi SHA-256|Release ledger SHA-256
EVDS erişim izni reddedildi.|EVDS denied access. Check server key permissions.
EVDS üst verisi SHA-256|EVDS metadata SHA-256
Dosya veya yanıt SHA-256|File or response SHA-256
Ham gözlem|Raw observation
Dönüştürülmüş gözlem|Normalized observation
Bağlam SHA-256|Context SHA-256
Tek seri yükleyin. Kod, ad, birim, frekans ve revizyonlar doğrulanır. Örnek dosya examples/market.tr.csv.|Upload one series. Code, name, unit, frequency and revisions are checked. Example file examples/market.tr.csv.
Anahtar yalnız sunucudaki EVDS_API_KEY değişkeninden okunur. Yayım CSV’si olmadan tarihsel karşılaştırma kapalı kalır.|The key comes from EVDS_API_KEY on the server. A release ledger CSV is required for historical comparisons.
Seri ve yayım geçmişi denetleniyor…|Checking series and release history…
Senaryo kaynağı veya girdileri değişti. Önizlemeyi yeniden oluşturun.|Scenario source or inputs changed. Recreate the preview.
Ayarlar için binlik ayraçsız sayı girin.|Use numbers without thousands separators.
Vade sonu valör tarihinden sonra olmalıdır.|Maturity must be later than the value date.
Profil, faiz aralığı, pozitif fiyat adımı ve tutar sınırlarını kontrol edin.|Check the profile, rate range, positive pricing step and amount limits.
Piyasa CSV dosyası seçin.|Choose a market CSV file.
Anapara ve ikame koşullarını doğrulayın.|Confirm the principal and funding terms.
Eşlenmeyen sütunları inceleyin.|Review unmapped columns.
Kullanılmayan bir eşleme adı girin.|Choose a unique mapping name.
1 bayt ile 32 MiB arasında bir dosya veya JSON seçin.|Choose a file or JSON between 1 byte and 32 MiB.`.split("\n").map(pair=>pair.split("|")));

const fragments=new Map(`Baz için ikame üst sınırı|Base funding limit
Baz · mevcut kapasite|Base · current capacity
Ek stres · yeni kapasite|Additional stress · new capacity
Taslak SHA-256|Draft SHA-256
için ACT/365F yıllık bileşik eşdeğer|ACT/365F effective equivalent
Piyasa %|Market %
Teklif eksi piyasa|Offer minus market
yıllık bileşik|annual compound
yıllık basit|annual simple
sentetik|synthetic
beyan edilen arşiv|declared archive
son revize seri|latest series
kaynak yok|source missing
Eski sürüm ve yayım bilgisi CSV arşivinden alındı.|Earlier vintage and release time from the CSV ledger.
Yayım bilgisi CSV arşivinden alındı.|Release time from the CSV ledger.
Gözlem |Observation\x20
, yayım |, release\x20
, revizyon |, revision\x20
Yayım saati bilinmediğinden izleyen gün esas alındı.|Unknown release time. The next day was used.
Yıllık bileşik piyasa ortalaması farklı vadeleri ve müşteri gruplarını içerir. Teklif için aynı koşullarda tekrar yatırım varsayılır. Karar maliyeti basit kalır.|The annual compound benchmark mixes maturities and customer groups. Reinvestment at the same terms is assumed. Decision costs use simple interest.
Kaynak eksik veya veri oturumu sona erdi.|Source missing or session expired.
Karar anında yayımlanmış gözlem yok.|No observation published by the decision time.
Fiilî yayım bilgisi eksik. Tarihsel kullanım kapalı.|No verified release time. Historical comparison disabled.
Yalnız son revize veri var. Tarihsel karşılaştırma kapalı.|Latest revision only. Historical comparison disabled.
Gözlem güncellik sınırını aştı.|Observation too old.
Bu seri yalnız bağlam içindir. Mevduat teklifiyle baz puan farkı hesaplanmaz.|Context only. No spread is calculated.
Vade bir aydan uzun ve üç aya kadar olan dilimde değil.|Term outside the one to three month bucket.
Baz teklifin yıllık bileşik eşdeğeri ile piyasa karşılaştırılıyor.|Comparing the annual effective base offer with the market.
3 Aya Kadar Vadeli (TL Tasarruf Mevduatı, Akım, %)|TRY savings deposits up to three months (flow, %)
3 Aya Kadar Vadeli (TL Mevduat, Akım, %)|TRY deposits up to three months (flow, %)
TCMB Ağırlıklı Ortalama Fonlama Maliyeti|CBRT weighted average funding cost
Bir Hafta Vadeli Repo İhale Faiz Oranı|One-week repo rate
Türk Lirası Gecelik Referans Faiz Oranı|TRY overnight reference rate
Yenileme payları varsayımdır. Sonuç müşteri teklifi değildir.|Renewal shares are assumptions. No customer offer is issued.
Baz koşullarda uygun teklif yok.|No eligible base offer.
Uygun baz teklifi yok.|No eligible base offer.
Tüm zorunlu koşulları geçen ortak teklif yok.|No offer meets all required conditions.
Zorunlu stres seçilmedi. Ortak seçim yalnız baz koşullarına dayanıyor.|No mandatory stress. Only base conditions apply.
Baz seçiminden daha yüksek faizli bir alternatif yok.|No higher rate alternative.
Ekonomik eşik uygulanabilir yenileme aralığının dışında.|Economic threshold outside feasible renewal range.
Açığı olan teklifte tam dönem maliyeti hesaplanamaz.|A funding gap prevents full term pricing.
İki uygun teklif olmadan sabit paylarla başabaş kıyası yapılamaz.|Break-even requires two feasible offers at fixed shares.
Bilgi amaçlı stres ortak seçimi kısıtlamaz.|Informational stresses do not constrain the selection.
Bu bir taslaktır. Henüz yeni bir sonuç hesaplanmadı.|Draft only. No new decision has been calculated.
Başabaş faizi desteklenen %0–%100 aralığının dışında.|Break-even rate outside the supported range of 0–100%.
Baz seçimi tüm zorunlu koşulları sağlıyor. Daha pahalı bir teklife gerek yok.|The base offer meets all mandatory conditions. No higher offer is needed.
Ek stresi inceleyin ve yalnızca uygun bulursanız onaylayın.|Review the additional stress before approving it.
İncelenen teklif bu senaryonun tüm koşullarını sağlıyor.|The offer meets all conditions in this scenario.
İncelenen teklif bu senaryoda en az bir koşulu ihlal ediyor.|The offer violates at least one condition in this scenario.
en düşük uygun baz maliyetini verir|has the lowest feasible base cost
Dönem maliyeti|Term cost
zorunlu koşulları karşılıyor|passes all mandatory conditions
Baz seçimine göre ek maliyet|Extra cost vs. base
için ikame üst sınırı|funding limit
için kapasite ve uygunluk|capacity and eligibility
için yenileme payları sabitken maliyetler|at fixed shares, costs match at
ikame faizinde eşitlenir|replacement rate
Bu eşik uygulanabilir aralığın dışında.|This threshold is infeasible.
için paylar eşit ve maliyetler farklı. Kesişim yok.|have equal shares and different costs. No crossover.
her ikame faizinde eşit maliyetlidir.|have equal costs at all funding rates.
stresinde eleniyor|fails stress
Tüm koşulları geçen en düşük baz maliyetli teklif|Lowest-cost offer meeting every condition
Baz seçim|Base offer
ortak seçim|protected offer
Karşılaştırılan teklif|Compared offer
İkame ihtiyacı|Funding need
Karşılanamayan tutar|Unfunded amount
ikame açığı|funding gap
yenileme eşiği|renewal threshold
faiz sınırı|rate limit
faiz adımı|rate increment
eksik yenileme|missing retention
asgari yenileme|minimum retention
 yenilenmeli| must renew
 elendi| rejected
 bu streste | in this stress is\x20
 uygun.| eligible.
kapasite|capacity
mevcut kapasite|current capacity
Ek stres · yeni kapasite|New stress · revised capacity
iyileşme|improvement
yaklaşık |approximately\x20
Bilgi amaçlı|Informational
bilgi amaçlı|informational
 zorunlu stres · Baz maliyet farkı| required stress · base cost difference
zorunlu|required
Yıllık bileşik|Annual compound
Yalnız bağlam|Context only
Yalnız son revize veri|Latest vintage only
Beyan edilen arşiv|Declared archive
Sentetik|Synthetic
Gözlem · revizyon |Observation · revision\x20
yıllık bileşik eşdeğer|annual effective equivalent
Piyasa · |Market ·\x20
bileşik|compound
basit|simple
Kapalı · |Off ·\x20
Açık · |On ·\x20
Veri yok|Unavailable
Veri satırı |Data row\x20
Sayfa |Page\x20
Anapara |Principal\x20
Kapasite |Capacity\x20
En az |At least\x20
 yenileme| renewal
 Faiz | Rate\x20
 yıllık| annual
 açık| gap
İkame |Replacement\x20
Yenilenen |Renewed\x20
Açık |Gap\x20
 gün · | days ·\x20
Baz teklif |Base offer\x20
Baz · |Base ·\x20
Birleşik|Joint
Ağır|Severe
Ek stres|Extra stress
Zorunlu|Required
ikame kapasitesi yetersiz|insufficient funding
yenileme eşiğinin altında|below minimum retention
profilin faiz sınırı dışında|outside rate bounds
faiz adımına uymuyor|invalid rate increment
yenileme eksik|missing retention
İkame kapasitesi yetersiz|Insufficient funding
Yenileme eşiğinin altında|Below minimum retention
Profilin faiz sınırı dışında|Outside rate bounds
Faiz adımına uymuyor|Invalid rate increment
Yenileme eksik|Missing retention
 satır · | rows ·\x20
 sütun| columns
Bu sütunları hariç tut|Exclude these columns
Geçerli ayarlar|Current settings
Baz ikame |Base funding\x20
Koşulları uygulamadan sonra değiştirebilirsiniz.|Edit conditions after applying.
Örnek veri|Sample data
 olay doğrulandı.| events verified.
 sürücü yok| missing driver
Bilinmiyor|Unknown
Yeni seri uygulanmadı. Önceki analiz korundu.|Series not applied. Previous analysis retained.`.split("\n").map(s=>s.split("|")).sort((a,b)=>b[0].length-a[0].length));
const phrasePattern=new RegExp(Array.from(fragments.keys(),s=>s.replace(/[.*+?^$()|[\]\\]/g,"\\$&")).join("|"),"g");
function english(s,parent){
  if(parent.closest("#theme") && s==="Açık")return "Light";
  if(parent.id==="premium")return s.replace(/[.,]/g,c=>c==="."?",":".");
  if(s==="TL" && parent.closest("#premium"))return "TRY";
  if(phrases.has(s))return phrases.get(s);
  if(!s||!parent.closest("main,dialog")||parent.closest("#alias, #paste, #fields option, #prompt"))return s;
  if(parent.closest(".error")){
    const err=s.split(" Yeni seri")[0];
    if(phrases.has(err))return phrases.get(err);
    if(/CSV|JSON|satır|sütun|dosya/i.test(err))return "Check the CSV or JSON file, column mapping, encoding and number format.";
    if(/tarih|tarih|vade|zaman/i.test(err))return "Check the selected dates and publication time.";
    if(/kaynak|sunucu|bağlantı/i.test(err))return "Source unavailable. Check the connection and configuration.";
    return "Unable to complete the request. Check the inputs and try again.";
  }
  if(/^[a-f0-9]{32,}$|^https?:|^\{/.test(s))return s;
  if(parent.closest("#reviewFacts,#reviewSummary")){
    s=s.replace(/^(.+?) ve (.+?) için yenileme payları sabitken maliyetler (.+?) ikame faizinde eşitlenir\./,"At fixed renewal shares, $1 and $2 cost the same at a funding rate of $3.")
       .replace(/Bu oranın (üstünde|altında) (.+?), (.+?) teklifinden daha az maliyetlidir\./,(_,side,b,a)=>
         (side==="üstünde"?"Above":"Below")+" that rate, "+b+" costs less than "+a+".")
       .replace(/^(.+?) ikame faizinde (.+?) için (.+?) maliyetini aşmayan yenileme payı (en az|en çok|her uygun pay|hiçbir pay)([^.]*)\./,
          (_,r,b,a,dir,bound)=>"At "+r+" replacement interest, "+b+" matches or beats "+a+" with "+
          ({"en az":"at least","en çok":"at most","her uygun pay":"any eligible share","hiçbir pay":"no viable share"}[dir])+bound+" renewal.")
       .replace(/^(.+?) senaryosunun kullanılabilir ikame kapasitesi %10 azaltılacak. İkame faizi (.+?) ve yenileme payları korunacak. Mevcut koşullar kalacak\./,
          (_,scenario,rate)=>"Reduce "+(phrases.get(scenario)||scenario)+" capacity by 10%. Keep the "+rate+" replacement rate, renewal shares and current conditions.")
       .replace(/(.+?) (Birleşik|Ağır|Ek stres)( ve (?:Birleşik|Ağır|Ek stres))* stresinde eleniyor\./,"$1 fails the $2$3 stress.")
       .replaceAll(" ve "," and ").replaceAll("Piyasa ","Market ");
  }
  return s.replace(/(\d{2})\.(\d{2})\.(\d{4})/g,"$3-$2-$1")
    .replace(/(\d[\d.,]*) TL\b/g,(_,v)=>v.replace(/[.,]/g,c=>c==="."?",":".")+" TRY")
    .replace(/%(-?\d+(?:,\d+)?)/g,(_,v)=>v.replace(",",".")+"%")
    .replace(/(\d+),(\d+) (ms|bp)/g,"$1.$2 $3")
    .replace(phrasePattern,m=>fragments.get(m))
    .replaceAll(" ve "," and ");
}
// Keep original strings per DOM node. Never translate API payloads, field values or model prose.
const originals=new WeakMap();
function localize(node){
  const parent=node.parentElement;
  if(!parent || !node.nodeValue?.trim() || parent.closest("script,svg,#summaryStory,.signalPlot,#chartStrip,#scenarioRead,#themeSwitch,#resource,#deskActions,#legal,.hint,#howDialog,#copilot,#flowChart,.flowFoot,#aiState,#testResults,#aiPolicy,#connectHelp,#catalog,#backend,#fields option,#alias,#studioDialog,#insights,#studioTitle,#learnLabel,#cliBox"))return;
  const source=originals.get(node)??node.nodeValue;
  if(!originals.has(node)) originals.set(node,source);
  const clean=source.trim();
  const value=en?source.replace(clean,()=>english(clean,parent)):source;
  if(node.nodeValue!==value)node.nodeValue=value;
}
function translateTree(container){
  if(container.nodeType===3)return localize(container);
  if(container.nodeType!==1)return;
  const walker=document.createTreeWalker(container,NodeFilter.SHOW_TEXT);
  while(walker.nextNode())localize(walker.currentNode);
}
function syncLanguage(){
  document.title=tr("Mevduat yenileme","Deposit renewal")+" · Deposit Renewal Lab";
  translateTree(document.body);
  for(const key of ["placeholder","aria-label","data-label","title"]){
    for(const node of document.querySelectorAll("["+key+"]")){
      const cache="data-tr-"+key;
      if(!node.hasAttribute(cache)) node.setAttribute(cache,node.getAttribute(key));
      const original=node.getAttribute(cache);
      node.setAttribute(key,tr(original,english(original,node)));
    }
  }
}
new MutationObserver(records=>{
  if(en)for(const r of records)for(const n of r.addedNodes){
    translateTree(n);
    if(n.nodeType===1)for(const el of n.querySelectorAll("[data-label],[title]")){
      const k=el.hasAttribute("title")?"title":"data-label",raw=el.getAttribute(k);
      el.setAttribute("data-tr-"+k,raw);el.setAttribute(k,english(raw,el));
    }
  }
}).observe(document.body,{childList:true,subtree:true});
syncLanguage();
