# Çalışma alanı ve AI bağlantıları

**AI ile analiz et** aynı sayfadaki karar asistanına odaklanır. Açık kararı korur.
İsteğe bağlı [ACP ve Claude Code bağlantıları](bridges.md) Ayarlar → AI bağlantıları → Yerel CLI köprüleri içindedir.
Kaynak klasöründen doğrudan `py -3.12 -B -X utf8 -m deposit_renewal.server --port 8765`
komutuyla yerel hizmeti çalıştırın. Tarayıcıda `http://127.0.0.1:8765/` adresini açın.
Bu doğrudan komut kontrol merkezini atlar.

## Hesapla tanışın

1. **Genel bakış → Fonlama akışı** bölümünde %38 teklifini seçin.
   Örnek portföyde 100 milyon TL'nin 80 milyonu yenilenir, 20 milyonu ikame edilir.
   Grafiğin altındaki teklif seçimi yalnızca görselleştirmeyi değiştirir.
2. **Karar asistanı** içinde “Birleşik streste kapasite 18 milyon TL olursa?” diye sorun.
   Yeni koşul altında en az %82 yenileme gerekir. %40 teklif %80 yenilediğinden
   2 milyon TL açık kalır. Bu deneme kararı kaydetmez veya kurum limitini değiştirmez.
3. **Ayarlar → Görünüm** bölümünde dili, temayı ve hareketi seçin.
   Türkçe ve İngilizce biçimler aynı karar kaydını gösterir. İçe aktarma sayı
   biçimini dosyanın kendi formatına göre ayrıca seçin.

## Senaryoyu sohbetten değiştirin

**Sohbetten senaryo kurun** bölümündeki örnekler düzenlenebilir. Modeller ve
yerel komutlar aynı hesap yolunu kullanır. Başlangıçtaki portföyü açın ve
şu komutu gönderin.

> Anapara 200 milyon, yenilenen 120 milyon, ikame fon 80 milyon, teklifler %35, %38, %40

Bu komut üç teklifte de 120 milyon TL yenilendiğini varsayar. Müşteri
davranışını tahmin etmez. Kalan 80 milyonun tamamını %45 ile bulabildiğinizi
varsayarsanız 32 günde %35 teklif için (120 milyon × 0,35 + 80 milyon × 0,45)
× 32 / 365 = 6.838.356,16 TL çıkar. Kurum A sadece 25 milyon TL bulabildiği
için 55 milyon TL açık kalır. %60 yenileme de %75 alt sınırını geçemez.
Yıldızlı maliyetler seçimde kullanılmaz. **Maliyet nasıl oluştu?** satırı
yenileme ve ikame faiz giderlerini ayırır.

| Amaç | Yazabileceğiniz mesaj |
|---|---|
| Tarih, süre ve kurum | Kurum B, valör 15.12.2026, vade 45 gün, ikame faizi %42 |
| Bir teklifi değiştir | %38 teklifi %39 yap |
| Ayrı yenileme payları | S1 yenileme %65, S2 yenileme %85, S3 yenileme %95 |
| İki farklı stres | Birleşik stres kapasitesini 18 milyon yap, ağır stres ikame faizi %52 |
| Fark uygula | Birleşik stres kapasitesini 2 milyon düşür, ağır stres ikame faizini 50 baz puan artır |
| Stres varsayımı | Ağır stres yenileme %40, ağır stres zorunlu olsun |
| Görünüm | Stres haritasını göster |
| Geri dön | Geri al |

**Varsayımlar** bölümünden stres faizini, kapasitesini ve zorunluluğunu
elle değiştirebilirsiniz. Zorunlu stresin ihlali korunan teklifi eler.
Bilgi amaçlı stres, olası açığı gösterir. Sohbet, zorunlu stresi devre dışı
bırakamaz. Katsayı, o anki baz ve stres yenileme payları arasındaki farkı
çarpar. Güncel paylar baz alınır. Aynı komutu iki kez vermek iki değişikliktir.

“Birleşik streste kapasite 18 milyon TL olursa?” sorusu sohbet içinde kalır.
“Birleşik stres kapasitesini 18 milyon yap” komutu önizlemeyi günceller.
“Ağır stres zorunlu mu?” mevcut durumu gösterir. “Ağır stres zorunlu olsun”
ise önizlemeyi değiştirir. Tekliflerin sırasını değiştirirseniz her oran kendi
yenileme ve stres paylarını taşır. Yeni bir teklif listesi için yenileme
varsayımını belirtin. Tek bir oranı güncellemek için “%38 teklifi %39 yap” yazın.
Yeni dosya yüklendiğinde önceki senaryonun tutarları dosyaya aktarılmaz.
Sayı biçimi belirsizse tutarı ayraç kullanmadan yazın.

Yeni dağılım portföy toplamındadır. Grup bazlı gerçekleşme gibi yorumlamayın.
Belirtilmeyen stres payları için mevcut baz ve stres farkını koruruz.
Önizleme, kaynak kaydı ve dosyayı değiştirmez. **Geri al** aynı sekmede son
12 adımı tutar. Veri oturumunun süresi dolarsa kaynak tekrar gerekebilir.
**Kaydet** ve model onayı kullanıcıdadır. Sohbet serbest kod çalıştırmaz.

Başabaş ve maliyet eğrilerinde imleci iki teklif arasında gezdirin. ≈ işareti
komşu noktalar arasında doğrusal ara değeri gösterir. O faize özel müşteri
tepkisi veya onaylanmış bir fiyat hesaplanmış olmaz.

### Piyasa bağlantısı

- “Örnek piyasa serisini bağla” açıkça sentetik olan yerel yayım arşivini kullanır.
- “TCMB repo serisini indir” sabit resmî tabloya HTTPS isteği gönderir.
  Politika faizi yalnızca bağlam sağlar.
- “EVDS TP.TRYTAS.MT02 indir” sunucudaki EVDS_API_KEY ile katalog ve
  gözlemleri alır. Anahtarı sohbete yazmayın. “Piyasayla karşılaştır”
  mevcut seri durumunu ve varsa aynı bazdaki farkı açıklar.
- Doğrulanmış yayım ve revizyon arşivi yoksa güncel gözlem ayrı gösterilir.
  Geçmişte biliniyormuş gibi puan farkı üretilmez. Bağlantı hatasında son
  ekran korunur. Örnek seri kendiliğinden devreye girmez.

### Anahtar ve model sınırı

Windows’ta OpenCode Go, OpenAI, Anthropic ve Gemini için **Bu Windows hesabında
şifreli sakla** seçeneği açık gelir. Anahtar ve son model, sağlayıcıya bağlı
DPAPI korumasıyla uygulama veri dizinindeki credentials bölümünde tutulur.
Eski sürüm bellekteki anahtarları geri getiremez. Bir kez girin. Sonraki
açılışta aynı sağlayıcıyı seçip **Oturuma ekle** düğmesiyle devam edin.
**Kayıtlı anahtarı sil** şifreli kopyayı siler ve bağlantıyı kapatır.
Kutuyu boş bırakmak önceki kopyayı silmez. Bu dosyalar yedeğe, karar
kaydına, kurulum paketine veya tarayıcı depolamasına eklenmez. Aynı Windows
hesabıyla çalışan diğer yazılımlar karşısında ek bir yalıtım garantisi yoktur.
Özel adresler ve diğer işletim sistemleri için anahtar oturumla sınırlıdır.

Örnek verideki değişim komutunda uygulama sayıları kendisi okur.
Desteklenen bir API modeline izinli araç ve ilgili alan adları gönderilir.
Modelin eklediği değerler, farklı bir senaryo veya serbest metin kabul
edilmez. Hatalı model yanıtı atıldığında açıkça çözümlenmiş komutu yerel
araç çalıştırabilir. Kurum dosyaları ve özel profiller yerel kalır.

## İsteğe bağlı sağlayıcı

**OpenCode Go** seçildiğinde uygulama model listesini otomatik getirir.
Listeden modeli seçin veya önerilen seçimi bırakın. Anahtarı girip **Oturuma ekle**
ile devam edin. Listede bulunmak hesap yetkisini doğrulamaz. [Sınırlar ve örnekler](desk.md)


**Ayarlar → AI bağlantıları** bölümünde bir sağlayıcı seçin. Özel bağlantıya
yalnız güvendiğiniz OpenAI uyumlu API'nin temel adresini girin. Sunucu
`/chat/completions` yolunu ekler. HTTPS kullanın. HTTP yalnızca aynı cihazda
kabul edilir. Ollama ve LM Studio için çalışan bir yerel model sunucusu gerekir.
Uygulama model indirmez. Bağlantılar için projedeki isteğe bağlı `ai` bileşenleri
HTTPX ve ChatGPT yetkilendirmesinde PyJWT ile cryptography kullanılır.

- **Oturuma ekle** bağlantıyı seçer. Çağrı, zaman ve çıktı sınırları isteğe bağlıdır.
- **Bağlantıyı test et** en çok üç ücretli olabilecek yapay istekle sohbeti,
  araç seçimini ve JSON şemasını ayrı ayrı denetler. Kritik bağlantı hatasında
  kalan istekler gönderilmez. Bir özelliğin başarısı diğerlerini garanti etmez.
- ChatGPT için **ChatGPT ile devam et** ve ardından resmî giriş bağlantısını
  kullanın. Kullanıcı izni ve uygun plan gerekir. Giriş sonrası listeden model seçin.
  Erişim ve yenileme belirteçleri sunucu belleğinde kalır. Diskte yalnız sunucu
  kimliği, istemci kimliği ve hesabın özet değeri bulunur. **Bağlantıyı unut**
  yerel kaydı kaldırır. Sağlayıcıdaki yetkiyi hesap ayarlarından yönetebilirsiniz.
- Sohbette **Yerel araçlar** seçildiğinde dış istek yapılmaz. On aracın
  [kapsamı ve kalibrasyon akışı](model-studio.md) aynı yerel motoru kullanır.
  Oturumda en çok 20 konuşma, konuşma başına
  son 30 tur tarayıcı belleğinde tutulur. Sekmeyi yenilemek geçmişi temizler.
- Finansal hesaplarda dış modele işlem, senaryo veya alan adları iletilir.
  Tutarları, oranları ve model katsayılarını yerel motor işler. Model araç
  yönlendirmesi isteğe bağlıdır. Araç çağrısı başarısız olsa da yerel
  motor hesap yapabilir. Eğitim yanıtının metni ancak son kontrol geçince görünür.
- Örnek veride bağlı model, rakam içermeyen eğitim sorusunu ve aynı karar, konuşma ve bağlantıdaki
  önceki etkileşimin sınırlı metnini alabilir. Serbest metin filtresi tüm hassas
  verileri yakalayamaz. Gizli verileri sohbete yazmayın. Özel profiller ve
  dosyalardan okunan portföyler için uygulama yerel hesaplamaya döner.
- Fiyatları girerseniz tahmin USD cinsindendir. Sağlayıcının bildirdiği
  token sayıları esas alınır. Eksik kullanım verisi varsa ücret bilinmiyor
  olarak gösterilir. Yerel bütçe sağlayıcının hesap kotasından bağımsızdır.
  Durdurma, zaten işlenen tokenların ücretini geri almaz.

### OpenCode Go bağlantısını kontrol edin

**Listeyi yenile** düğmesi [Go kataloğunu](https://opencode.ai/inference/go/v1/models) anahtarsız okur.
Uygulama her konuşmayı ayrı bir oturum kimliğiyle izler. Katalog, bağlantı denetimleri ve
sentetik karşılaştırmalar sohbetten ayrı kimlikler kullanır. Katalogdaki adreslere anahtar
gönderilmez. Uygulama yalnızca [resmî Go yollarını](https://opencode.ai/docs/console/harnesses)
kullanır. Farklı modellerin istek biçimleri farklı olabilir.

- Oturum kimliği reddedilirse yeni sohbet açın. Araç seçimi veya protokol reddedilirse listeyi yenileyin ve modeli tekrar seçin.
- **Model, araç çağrısına serbest metin ekledi** uyarısı bağlantı kurulsa bile yanıtın güvenli biçimde kullanılamadığını gösterir. Uygulama bu yanıtı atar. Aynı soruya otomatik olarak ikinci bir ücretli istek göndermez.
- Sağlayıcı şema biçimini reddederse diğer iki sonucu ayrı okuyun. Denetim yalnızca gönderilen örneği ölçer. Tek bir başarılı sonuç modelin her soruda aynı şekilde davranacağını garanti etmez.

## Workspace and AI setup

Start the source server with `python -B -m deposit_renewal.server --port 8765`.
A scenario is valid only for the current service session, dataset and column mapping.
“Is severe stress mandatory?” reads the status. “Make severe stress mandatory” changes
the preview. “Change offer 35% to 36%” keeps that offer's retention assumptions.
During model generation, only progress is visible until the complete answer is checked.

English is the default. Select **Analyze with AI** to focus the assistant in the current decision. Use **How to use** for guidance.

Choose **Settings → AI connections** to configure a model for this session.
Use a trusted HTTPS base URL or a loopback model server. For ChatGPT, follow
the official sign-in link, grant plan access if eligible and choose a model.
OAuth tokens stay in memory. The Windows key option encrypts supported API keys for the current account. Test calls may incur charges.
The three checks cover chat, tool calls and structured output independently.
For OpenCode Go, **Refresh models** reads the public catalog without authentication.
A new conversation gets a new session ID. A connection test and each synthetic
comparison keep separate IDs. Only fixed Go endpoints receive authenticated calls.
The supported protocols are Chat Completions, Responses, Messages and Gemini Generate Content.
The app sends a single scoped tool. It requests that tool by name only when advertised,
uses a required call when supported, and otherwise allows automatic selection.
A mixed reply, missing tool or wrong scenario still fails. Refresh the catalog after
a protocol or selection error. Start a new chat if the service rejects the session.
The app never displays raw provider error bodies or retries a paid request automatically.

Local tools compare offers, test funding constraints, run an unsaved scenario
and calculate break-even rates. Six further tools support [portfolio, market,
model and reporting tasks](model-studio.md). Connected educational chat may send the current question
and the previous exchange from this sample conversation. Never type sensitive
data into chat. Imported portfolios and custom policies use local calculations.
Chat history is held only in tab memory. The per-connection call limit is
independent of provider billing. Cost estimates require prices and reported usage.

Run `python -B -m tests.workspace_headless` for temporary-profile checks using
simulated provider I/O. Live login and model access require separate verification.

## Başabaş sorusunda kim ne yapıyor?

**Başabaş faizi nedir?** veya **Başa baş faizi nedir?** sorusunu yazın.
Örnek portföyde bağlı modelden tek bir araç çağrısı istenir. Uygulama araç adını,
baz senaryoyu ve parametrelerin yapısını kontrol eder. Model yüzde veya tutar
göndererek hesap sonucunu belirleyemez. Yanlış aracı, karışık metni ya da
uyumsuz parametreyi reddederiz. Yerel yönlendirme soruyu anlayabiliyorsa
aynı hesap çalışır. Anlayamıyorsa hata gösterilir. Bir yanıtın reddedilmesi,
bağlantının sonraki sorular için kesildiği anlamına gelmez.

Kartın **Bu oran nasıl bulundu?** satırını açın. %38 teklifte 80 milyon TL,
%40 teklifte 90 milyon TL yenilenir. Aradaki 10 milyon TL kadar daha az ikame
gerekir. Yenilenen tutarın yıllık faiz yükü 30,4 milyondan 36 milyona çıkar.
5,6 milyon TL ek yükün, 10 milyon TL daha az ikame ile dengelenmesi için
ikame faizi %56 olmalıdır. Aynı vade çarpanı eşitliğin iki tarafında da bulunur.
Bu oran bir müşteri teklifi veya piyasa tahmini değildir.

**Ayarlar → AI bağlantıları → OpenCode Go → Seçilenleri sına** isteğe bağlıdır.
Seçili model ve listeden işaretlediğiniz en çok iki ek model için aynı
iki Türkçe sentetik soru kullanılır. Hiçbir karar veya konuşma gönderilmez.
Başabaşta %56, birleşik stres kapasitesi 18 milyon TL olunca %40 teklifte
2 milyon TL açık beklenir. Yalnız doğru araç, doğru senaryo ve doğru yerel
hesap birlikte başarı sayılır. Model başına iki istek oturum bütçesinden düşer.
Otomatik tekrar yoktur. Bağlantı, anahtar, kota veya zaman aşımı hatasında
test erken durabilir. Farklı modellerin birim fiyatları farklı olabileceği için
bu testten sonra toplam ücret bilinmiyor olarak gösterilir. Bu iki vaka modelin
genel doğruluğunu ölçmez. Contributor modellerine gönderilen içerik eğitim için
kullanılabilir. [OpenCode Go veri kullanımı](https://opencode.ai/docs/console/go/#privacy)

Panelin sol kenarını sola, alt kenarını aşağı veya sol alt köşeyi çapraz çekin.
Ayırıcıya çift tıklayarak ya da klavyede Enter ile varsayılan boyuta dönün.
Yön tuşları küçük, Shift ile yön tuşları büyük adımlarla hareket eder.
Dar ekranlarda dikey ayarlama açıktır. Sayısal boyutlar yalnız bu tarayıcı
kökeninde saklanır. Yeni portta varsayılan ölçüler gelebilir.

## Reading an assistant result

A model may propose a tool. The local engine validates its arguments and owns
the numbers, table and chart. The break-even card explains the funding rate
that makes two term costs equal. Rejected replies are discarded. If local
intent is clear the app runs the calculation without a second model call.

Under **Settings → AI connections → OpenCode Go**, **Test selection** checks
two fixed synthetic questions per model, up to six billable calls. It checks
tool routing and local reference values separately from ordinary connectivity.
A fallback cannot earn a pass. The checks do not measure general model accuracy.
Contributor prompts may be used for training.

Drag the left or bottom edge, or the lower left corner. Double-click to reset.
Keyboard users can use arrows and Enter on the splitters. Width follows the
available space. Small screens allow vertical resizing only.
