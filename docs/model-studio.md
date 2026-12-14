# Model Atölyesi · Model Studio

## Bir karar üzerinde deneyin

[Kontrol Merkezi](desktop.md) üzerinden **Çalışma alanı** seçin.
**Öğrenme modu** için Ayarlar → Görünüm yolunu kullanın. Fonlama akışından bir
teklif seçtiğinizde Karar analizi altında tutarların nasıl hesaplandığını görün.
Grafik noktaları fareyle veya Tab tuşuyla incelenebilir. Maliyet eğrisi tam
fonlanan teklifleri gösterir. Bir teklifin zorunlu koşulları geçip geçmediğini
stres haritasında kontrol edin. Başabaş çizgileri baz senaryoya aittir.

1. **Model Atölyesi → Denklem ve teklifler** içinde `share + alpha` yazın.
   Sabit terimi 0,01 yapın. %80 pay %81 olur. Alanlarda yüzdeler 38 gibi,
   denklemin içinde oranlar 0.38 gibi yazılır. Teklifler portföy düzeyindedir.
   Yeni hesapta tek havuz kullanılır. İçe aktarılan asıl gruplar değişmez.
2. **Politika ve stres** bölümünde ikame faizini ve kapasiteyi değiştirin.
   Katsayı 1 ise eski stresin bazdan sapması korunur. Örneğin %80 → %70 şoku,
   yeni baz %81 ise %71 üretir. Katsayı 2 olursa sonuç %61 olur. Katsayı
   0–5 aralığındadır. Asıl kurum sınırları aşılamaz. Zorunlu stres kaldırılamaz.
3. **Taslak oluştur → Karşılaştır** ile eski ve yeni değerleri inceleyin.
   Geçmiş bağlı değilse elle kurulan model bir varsayımdır. **Düzenle** formülü
   manuel taslağa taşır. **Reddet** taslağı kapatır. Onay kutusunu işaretleyip
   **Onayla** dediğinizde karar kaydedilir. **Sürümler** bölümünden ilk karara
   dönmek de yeni bir işlem oluşturur. Önceki kayıtlar değişmez.
4. Yeni bir örnek denemek için **Kalibrasyon → Sentetik geçmiş ile dene**
   seçeneğini kullanın. Bu dosya tamamen kurgusaldır. **Test et ve öner**,
   ekrandaki kaydedilmemiş düzenlemeleri dışarıda bırakıp etkin sürümü sınar.
   Sentetik eğitimle kuruma ait karar güncellenemez. Yalnız fonlama, politika
   veya stres değişirse mevcut model ve eğitim kimliği korunur.
5. **Karar asistanı** içinden “Portföyü incele”, “Modeli kalibre et”,
   “Geriye dönük test”, “Denklem öner” veya “Rapor hazırla” komutlarını deneyin.
   Öneri işlem yapamaz. Faiz ile yenileme arasındaki ilişki nedensellik göstermez.
   Düşük hata, stres durumunda yeterli fon bulunacağını da garanti etmez.

## Geçmiş sözleşmesi

UTF-8 CSV, en çok 2 MiB ve 10.000 satır. Türkçe örnek başlık ve satır aşağıdadır.

```text
Tarih;VadesiDolan;Yenilenen;TeklifFaizi
2025-04-30;100000;82000;%38,5
```

İngilizce sütunlar için [sentetik örneğe](../examples/renewals.synthetic.csv) bakın.
Her tarih ve teklif faizi çifti tekil olmalıdır. Tarih, sonucun bilindiği ilk
gündür. Bugün (UTC+3), valör ve varsa kaynak kesiminin en erkeninden önce
olmalıdır. Vadesi dolan tutar pozitif, yenilenen tutar sıfır ile vadesi dolan
tutar arasında, yıllık basit teklif oranı 0–1 veya açık yüzde biçiminde olmalıdır.
Dosyada kişi veya hesap bilgisi bulunmamalıdır. Kullanıcı kaynağın gerçekliğini
teyit eder. Uygulama verinin doğruluğunu bağımsız kanıtlayamaz. Örnek portföyün
varsayımları kendiliğinden gerçekleşmeye dönüştürülmez.

## Bilimsel kapsam ve sınırlar

- Manuel denklemde izinli adlar `share`, `rate`, `alpha`, `beta` ve tek argümanlı
  `sigmoid` işlevidir. Toplama, çıkarma, çarpma, bölme, işaret, parantez ve
  ondalık sabitler kullanılabilir. AST üzerinde uzunluk, düğüm ve derinlik
  denetlenir. Katsayı sınırı ±1000, pay sınırı her senaryoda 0–1.
- Ağırlıklı model toplam yenileneni toplam vadeye böler. Lojistik modelde
  p = 1 / (1 + exp(−α − βr)). Tutar ağırlıklı kesirli yanıt, standartlaştırılmış
  tek faiz değişkeni ve sabit terimle sayısal olarak çözülür. Katsayı uyumu
  kayan nokta Newton iterasyonu kullanır. Son katsayılar ve tahminler 12 ondalık
  basamaklı Decimal değerlerdir. Para hesabı orijinal Decimal motorunda kalır.
  En az 8 eğitim tarihi, 3 ayrı faiz, yeterli değişkenlik ve yakınsama gerekir.
  [Binom modelinde oran ve ağırlık](https://www.statsmodels.org/stable/generated/statsmodels.genmod.families.family.Binomial.html)
  kavramları için ek okuma. Bu paket çalışma zamanı bağımlılığı değildir.
- [İleri yürüyen test](https://otexts.com/fpp3/tscv.html) son 2–24 benzersiz
  tarihte her adımda tekrar öğrenir. Ufuk h = 1–12 için hedef t iken en son
  eğitim tarihi t−h olur. Tarih grubu bölünmez. Eğitim penceresi en çok 8–250
  tarihle sınırlanır. İlk eğitimde en az 3 tarih gerekir. Tahmin, teklif
  faizinin önceden bilindiğini varsayar. Manuel model en yakın teklifin payını
  kullanır. Eşit mesafede düşük faiz seçilir. Eğitilmiş etkin modelin katsayıları yeni bir
  dönem sınanırken sabit kalır. Önceden kullandığı tarihlerle örtüşen
  sınama yalnızca keşif amaçlıdır ve sürüm onayına açılmaz. Son uyumda
  ek gecikme, veri dosyasının son satırından değil kararın kesim
  tarihinden geriye sayılır. Dönemler eşit takvim günleri olmak zorunda değildir.
- Hatalar satır bazında hesaplanır. Ağırlık vadesi dolan tutardır. MAE mutlak
  hata ortalaması, RMSE kareli hata ortalamasının karekökü, yanlılık ise
  tahmin eksi gerçekleşme ortalamasıdır. Birim yüzde puandır. Grafik tarih
  bazında ağırlıklı payları gösterir. Adayın MAE değeri kesin olarak daha düşük
  olmalıdır. Test aralığında aday seçimi iyimser sonuç üretebilir. Deneme
  sonrasında yeniden ayarlanmış modeli ayrı bir ileri dönemde tekrar doğrulayın.
  Yenileme modeli, makro geçişkenlik çalışmasından katsayı almaz.

## Local interface and review boundary

Use **Model Studio → Calibration → Try synthetic history → Test & propose**.
Use the verified upload option only for aggregated realized outcomes known
before the cutoff. The English schema is `date,matured,renewed,offered_rate`.
Enter fractions such as 0.385 or explicit percentages. Open **Versions** to
inspect the history or restore a recorded decision. A restored version is
another ledger entry. The active model belongs to one decision lineage.

The [MCP tool descriptor format](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
is exposed at `GET /api/ai/tools`. Each descriptor contains a name, description
and inputSchema. There is no external MCP server requirement. The host binds
the decision, capacity, model settings and history. A provider can select a
permitted tool and scenario. It cannot write an equation or approve a change.

| Tool | Local result |
| --- | --- |
| compare_offers | Base and protected quotes, premium |
| check_constraints | Feasibility, limits and shortfalls |
| run_stress | Temporary capacity simulation |
| find_break_even | Equal-cost funding rate at fixed shares |
| inspect_portfolio | Principal, groups, missing shares, exclusions and source hash |
| analyze_market | As-of benchmark, revision and comparable effective spread if available |
| calibrate_model | Fitted coefficients and eligibility of each candidate family |
| backtest_model | Matched out-of-time predictions, weighted MAE, RMSE and bias |
| propose_equation | Time-limited review draft with impact and evidence |
| generate_report | Downloadable JSON decision summary and stress counts |

Imported portfolios, custom policies and loaded realized history use local tools.
External model calls are optional on sample data. Never type identifying
information or secrets in chat. A local session holds one dataset for 30 minutes
and one outstanding draft for 15 minutes. Loading another dataset replaces the
previous working set. SQLite stores hashes, settings, coefficients, aggregate
test results and review events. Protect the database and reports as sensitive.
The event hash chain detects accidental edits and missing entries against its
local head. It is not a digital signature or an authenticated multi-user record.
A new portfolio-level model decision does not reuse a stale market comparison.

Run `python -m unittest tests.test_studio` and `python -m tests.studio_headless`
with the project test extras and local Chrome. The tests use disposable data.

## Geriye dönük sınamanın sınırı

Manuel karşılaştırma, seçilen sabit varsayımları geçmiş tarihlere uygular.
Bir tarihsel faiz iki teklifin tam ortasına düşerse düşük faizli teklifin
payını kullanır. Aralık dışındaysa en yakın uç teklifi kullanır. Bu,
o tarihte gerçekten kullanılan modelin hata kaydı değildir. Kullanıcının
test dönemini görüp ayarları seçmesi iyimser sonuç üretebilir. Test için
ayrı tuttuğunuz dönemden önce varsayımları ve sınama penceresini belirleyin.
Ufuk farklı gözlem tarihleriyle ölçülür. Gerçekleşmelerin o tarihe kadar
bilindiğini ve vade gecikmesinin bu aralığa sığdığını ayrıca kontrol edin.

## Walk-forward safeguards

Set the test period before comparing models. Use the date when each renewal became known.
At forecast index *t* the latest eligible observation is initially *t − horizon*.
**Extra lag** removes any observations fewer than the specified number of calendar days
before that cutoff. For the final fit, count back from the decision data cutoff.
A file last updated weeks ago does not lose its last few settled observations
simply because the user specified a reporting delay. Zero preserves the original
window. This setting cannot infer maturity dates.

The current fitted model keeps its saved coefficients when the first forecast
origin has reached the end of the data previously reviewed. Otherwise we show
a rolling reconstruction for exploration and block approval. Repricing an
existing offer under a fitted equation keeps its training identity. A new fit
requires fresh outcomes, lower error and human approval.

A manual benchmark uses the nearest offered rate. The chart counts test rows
outside its range. To avoid rewarding a candidate merely for poor endpoint
extrapolation, we compare the full sample and the subset covered by both
manual grids, where applicable. Approval requires strictly lower weighted MAE
on both, at least two matched dates and more than half of both rows and
maturing volume inside the common range. This is a conservative application
rule, not a statistical significance test. Retain a fresh period for
confirmation after tuning. Forecast accuracy never overrides liquidity limits.
