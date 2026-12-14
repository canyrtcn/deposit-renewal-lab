# Portfolio inputs and market evidence

Start in **Connect data**. Inspect a CSV or JSON file and map the columns.
Excel and Parquet readers are optional. The [sample CSV](../examples/portfolio.tr.csv)
uses Turkish amounts, semicolons and percentages. Each group represents the same
maturing principal across alternative offers. Count that principal only once.

- Choose the source locale independently of the interface language. In fraction mode
  enter 0.38 for 38%. Check the preview and explicitly acknowledge ignored columns.
- Confirm shared dates, simple annual TRY rates and the availability of replacement
  funding after renewal. A new import resets prior chat overrides and market selections.
  Review the active institution and stress assumptions before saving.
- Read-only connectors use configured aliases. See [example configuration](../examples/sources.example.toml).
  Keep real configuration and credentials outside the checkout. SQLite is built in.
  Other databases require deployment-specific adapters and read-only accounts.
- An observation date alone cannot prove what was known when the decision was made.
  Historical comparisons require independent release evidence. Latest-only series
  provide context. Pricing works when the benchmark is missing or stale.
  The assistant requests up to 93 days of EVDS history. The server reads the EVDS
  credential from the environment, separately from Windows AI key storage.

## Piyasa karşılaştırması ve bağlantı kuralları

## Bir kararın zamanını denetleme

[Örnek CSV](../examples/market.tr.csv) iki gözlem ve bir revizyon içerir.
Tarih, saat ve oranlar bu sınamaya özgü sentetik değerlerdir. Kurum A
örneğinde **Piyasa karşılaştırması → Seri bağla** ile dosyayı seçin.
Aşağıdaki üç anı sırayla deneyin. Saatler Türkiye saatidir.

| Karar anı | Kullanılan gözlem | Sürüm | Yıllık bileşik piyasa | Teklif eksi piyasa |
|---|---|---:|---:|---:|
| 10.12.2026 14.29 | 27.11.2026 | 1 | %44,90 | +42,57 bp |
| 10.12.2026 14.30 | 04.12.2026 | 1 | %45,00 | +32,57 bp |
| 11.12.2026 10.00 | 04.12.2026 | 2 | %45,10 | +22,57 bp |

**Kaynak ve yayım geçmişi** seçilen gözlemi ve hangi sürümün nereden
geldiğini gösterir. EVDS ile eşleştirilmiş bir arşivde geçmiş bir değer
CSV'den gelebilir. **Açıkla** aynı kaynağı ve faiz türü uyarısını kullanır.
**Kaldır** piyasa seçimini silerek yeniden hesaplar. Başarısız bir bağlama
işlemi ekrandaki son geçerli analizi korur.

### Seçim kuralı

1. `as_of` açık UTC farkı veya `Z` içeren bir andır. 2017 ve sonrası için
   UTC+03.00 kullanılır. Karar anı şimdiden, Türkiye gününe çevrilmiş tarihi
   de valör gününden ileri olamaz. Portföy için `/api/sources/read` alanındaki
   `as_of` ise yalnızca kaynak görüntüsünün tarihidir.
2. `observed_on` karar gününü, `available_at` karar anını aşamaz. Tam yayım
   zamanı verildiyse o anda kullanılabilir. Yalnız gün biliniyorsa izleyen
   günün 00.00'ı beklenir. Geçmiş veya aynı günlü bir gözlemin yayım tarihi
   de yoksa karşılaştırma kapanır. İndirme saati yayım saatinin yerine geçmez.
3. Önce en yeni uygun gözlem günü, o gün içinde yayımlanmış en yüksek
   revizyon seçilir. Eski günün geç gelen düzeltmesi yeni gözlemi bastırmaz.
   Sürümler 1'den başlayıp kesintisiz artmalı, kullanılabilirlik zamanları
   kesin artan sırada olmalıdır. Yürürlük tarihi taşıyan repo serisinde
   önceki duyuruya izin verilir, yürürlük öncesinde değer kullanılamaz.
4. Yaş gözlem tarihinden itibaren takvim günüyle ölçülür. Aşağıdaki sınırlar
   uygulamanın ihtiyatlı varsayımlarıdır. Sınır günü dahildir. Resmî yayım
   takvimi veya mevzuat gereği olarak yorumlanmamalıdır.

| Katalog `TR/1` | Tanım | Frekans ve tür | Azami yaş | Kullanım |
|---|---|---|---:|---|
| `TP.TRYTAS.MT02` | TL tasarruf mevduatı, akım | weekly, compound | 14 gün | CSV / EVDS, karşılaştırma |
| `TP.TRY.MT02` | TL mevduat, akım | weekly, compound | 14 gün | CSV / EVDS, karşılaştırma |
| `TP.APIFON4` | Ağırlıklı ortalama fonlama maliyeti | daily, simple | 5 gün | CSV / EVDS, bağlam |
| `TCMB.REPO.1W` | Bir hafta vadeli repo ihale faizi | effective, simple | 45 gün | Yalnız CSV, bağlam |
| `BIST.TLREF` | Türk Lirası gecelik referans faiz oranı | daily, simple | 5 gün | Yalnız CSV, bağlam |

Son iki kod uygulamanın yerel adlandırmasıdır. Katalog için
`GET /api/config` yanıtındaki `market_series` alanını kullanın. İki mevduat
serisinin kapsamı farklıdır. Seri seçerken [TCMB haftalık mevduat
metaverisini](https://www.tcmb.gov.tr/wps/wcm/connect/933493cb-5251-43f3-af70-920eee213041/RIPMetaveri-1_Haftal%C4%B1k_Mevduat_Ag%C4%B1rl%C4%B1kl%C4%B1_Ortalama_Faiz.pdf?MOD=AJPERES)
ve [EVDS kataloğunu](https://evds3.tcmb.gov.tr/tumSeriler/450501/bie_mt100h)
kontrol edin. [TCMB repo tablosu](https://tcmb.gov.tr/wps/wcm/connect/tr/tcmb%2Btr/main%2Bmenu/temel%2Bfaaliyetler/para%2Bpolitikasi/merkez%2Bbankasi%2Bfaiz%2Boranlari/1%2Bhafta%2Brepo)
ve [Borsa İstanbul TLREF](https://www.borsaistanbul.com/endeksler/tlref)
ayrı bağlam kaynaklarıdır.

### Aynı faiz bazında fark

Karşılaştırma yalnız vade sonu valörden bir takvim ayı sonrasını geçen
ve üç ay sonrasını aşmayan teklifler için açılır. Hedef ayda aynı gün yoksa
ayın son günü kullanılır. `r` yıllık basit ondalık baz teklif, `d` gerçek
gün sayısı, `p` yıllık bileşik piyasa yüzdesidir. [Hesap](../deposit_renewal/market.py)
Decimal ile yapılır. Yuvarlama yalnız gösterim içindir.

```text
yıllık_bileşik_eşdeğer = (1 + r × d / 365) ^ (365 / d) − 1
fark_bp = (yıllık_bileşik_eşdeğer − p / 100) × 10 000
```

%38 basit faiz ve 32 gün için ACT/365F eşdeğeri %45,3257'dir.
Pozitif fark, teklifin eşdeğerinin piyasa ortalamasının üzerinde olduğunu
gösterir. Hesap aynı koşullarda yeniden yatırımı varsayar. Piyasa ortalaması
farklı müşteri gruplarını ve vadeleri içerir. Bu fark toplam ikame maliyetini,
kârlılığı veya müşteri yenileme olasılığını ölçmez.

## CSV ve API

Piyasa CSV'si tek seri, UTF-8, noktalı virgül, en fazla 1 MiB,
2.000 veri satırı ve alan başına 160 karakter kabul eder. Başlıklar
tekil ve eksiksiz olmalıdır.

```text
code;name;currency;frequency;rate_type;unit;observed_on;published_at;revision;value;vintage
```

- Kod, tam ad, `TRY`, frekans, faiz türü ve `percent` katalogla birebir
  eşleşmelidir. `value` 0–100 arasında yüzde puanıdır. Nokta veya virgül
  ve en çok 10 ondalık hane kullanın. Binlik ayraç kullanmayın.
  0 ile 1 arasındaki oranlarda `0,45%` gibi açık yüzde işareti zorunludur.
- `vintage` tüm satırlarda aynı olmalıdır. `archive` kurumun beyan ettiği
  yayım geçmişini, `synthetic` örnek veriyi, `latest_only` yalnız son
  sürümü belirtir. Son sınıfta revizyon boş olabilir ve tarihsel kıyas
  kapalıdır. Dosyanın kaynağını ve tarihlerin doğruluğunu veri sahibi
  doğrulamalıdır. Özet eşitliği tek başına yayım geçmişini ispatlamaz.
- [Repo örneği](../examples/policy.tr.csv) iki yürürlük tarihi içerir.
  Fiilî yayım anları bilinmediği için `latest_only` kullanır.

Sunucu çalışırken [HTTP kurallarına](architecture.md) uygun olarak
`POST /api/market/file?code=TP.TRYTAS.MT02` gövdesine
`application/octet-stream` türünde CSV baytlarını gönderin. Dönen
`dataset` değerini yalnız piyasa için kullanın. `GET /api/config`
yanıtındaki `initial_request` nesnesine aşağıdaki alanı ekleyip `POST /api/evaluate`
ile gönderin. Portföyün kendi `dataset` alanını koruyun.

```json
{
  "market": {
    "dataset": "<piyasa yüklemesinden dönen kimlik>",
    "code": "TP.TRYTAS.MT02",
    "as_of": "2026-12-12T10:00+03:00"
  }
}
```

Sunucu en fazla dört piyasa arşivini 15 dakika bellekte tutar. Kapasite
aşılırsa ilk eklenen çıkarılır. `source.market` kaynak ve karşılaştırma
sonucunu içerir. Geçersiz tarih, uyumsuz seri, çelişkili revizyon veya
ölçek hatası HTTP 422 ile reddedilir. Aşağıdaki durumlarda motor yine
sonuç verir ve `active=false` ile farkın neden hesaplanmadığını bildirir.

| Durum | Anlam |
|---|---|
| `missing`, `unpublished` | Oturum yok veya henüz yayımlanmış gözlem yok |
| `unknown_release`, `latest_only` | Karar anında bilinen sürüm kanıtlanamıyor |
| `stale` | Yaş sınırı aşıldı |
| `context_only`, `term_mismatch`, `no_offer` | Seri bağlamsal, vade uyumsuz veya uygun baz teklif yok |

### EVDS yolu

[EVDS bağdaştırıcısı](../deposit_renewal/evds.py) yalnız sunucu ortamındaki
`EVDS_API_KEY` değerini HTTPS `Key` başlığına ekler. Anahtarı tarayıcıya,
URL'ye, yapılandırma dosyasına veya karar kaydına yazmayın. Katalogdaki
`TP.` kodları için `POST /api/market/evds` isteği aşağıdaki biçimdedir.

```json
{
  "code": "TP.TRYTAS.MT02",
  "start": "2026-11-27",
  "end": "2026-12-04",
  "ledger": "<aynı serinin gerçek yayım arşivinden dönen kimlik>"
}
```

- Başlangıç ile bitiş farkı 0–365 gündür. [EVDS web servisi](https://evds3.tcmb.gov.tr/igmevdsms-dis/documents/showDocument?docId=3)
  için sabit `evds3.tcmb.gov.tr` adresinde önce seri tanımı, sonra gözlemler
  istenir. Her yanıtta en çok 1 MiB, en çok 1.000 gözlem ve 8 saniye soket
  zaman aşımı uygulanır. Yönlendirme izlenmez. Kod ve ad ile varsa birim,
  para, frekans ve faiz türü eşleşmelidir. Canlı şema uyumu henüz sınanmadı.
- `ledger` çıkarılırsa sonuç `latest_only` kalır. `Tarih` veya `UNIXTIME`
  yayım kanıtı sayılmaz. Arşiv varsa istenen aralıktaki tarih kümesi ve
  her tarihin son Decimal değeri birebir eşleşmelidir. CSV sunucuda kalır.
  Örnek sentetik dosya yalnız yerel benzetim için hazırlanmıştır.
- Mutabakat sonrası `point_origin` son gözlemde `evds`, geçmiş düzeltme
  öncesindeki değerlerde `csv_ledger` olur. `release_origin` her ikisi için
  `csv_ledger` kalır. Değerlendirmede EVDS yanıtındaki yeni `dataset` kullanılır.

### Denetim izi

`raw_sha256` dosya veya gözlem yanıtının baytlarını, `raw_id` seçilen
satırın ayrıştırılmış alanlarını tanımlar. `normalized_id` gözlem, seri
tanımı, yayım, revizyon ve `annual_percent_to_fraction/1` dönüşümüne bağlıdır.
`normalized_sha256` sıralanmış tüm sürümleri kapsar. Daha sonra yayımlanan
bir düzeltme arşivin özetini değiştirebilir. Karar anında bu düzeltmenin
oranı hesaba girmez. EVDS üst verisi ve varsa arşiv ayrıca özetlenir.
`context_sha256` karar anı, kaynak ve karşılaştırma sonucunu bağlar.
Fark kuralı `offer_ACT365F_to_annual_effective_minus_market_bp/1` sürümündedir.

Kayıt sırasında seçilen bağlam SQLite'a ve JSON dışa aktarıma girer.
Geçmiş kayıtlar yeni seriyle yeniden fiyatlanmaz. Oturum süresi geçmişse
eski önizlemenin farklı bağlamla kaydedilmesi engellenir. Özgün arşivi
yeniden üretim için kurum ayrıca saklamalıdır. Piyasa içeren açıklama
`market` kanıtını ve `market_basis` uyarısını yerel şablonda işler.
Stres taslağı insan onayından sonra aynı piyasa bağlamıyla ayrı kayda geçer.

## Kurum portföyü için SQL ve REST

[Örnek yapılandırma](../examples/sources.example.toml) bağlantı bilgilerinin
ortam değişkeni adlarını içerir. [Bağdaştırıcılar](../deposit_renewal/connectors.py)
yalnız işletmecinin kaydettiği kaynakları açar. Kullanıcı takma ad ve tarih
gönderir. Tarayıcıdan SQL, adres, bağlantı bilgisi veya yeni sürücü kabul edilmez.

- **SQLite** dosyası salt okunur `mode=ro` ve `query_only` ile açılır.
  Tarih bağlı parametredir. Sorgu ilerlemesi 30 saniye sınırıyla izlenir.
- **Kurumsal SQL** için `ManagedReadOnlyAdapter(connect, verify)` bağlantı
  fabrikasıyla çalışır. `connect(dsn_env=..., timeout=5)` bağlantıyı açar.
  `verify(db, timeout)` salt okunur yetkiyi, TLS'yi ve sürücü düzeyinde
  zaman aşımını doğrulayıp `True` döndürmelidir. Yalnız kayıtlı görünümde
  tarih filtreli SELECT biçimi ve tek tarih parametresi kabul edilir.
  PostgreSQL `%s`, MSSQL `?`, Oracle `:1` kullanır. Her 512 satırlık
  parçada tarih ve şema denetlenir. Süre aşımında veya kesintide kısmi
  sonuç verilmez. Bağlantıda geri alma ve kapatma uygulanır. Uygulamanın
  süre kontrolü sürücüde bloklanan çağrıyı tek başına kesemez.
- **REST** için `page_key = "row_id"` sayfalamayı açar. HTTPS GET ilk
  istekte `as_of` ve `limit=512`, devamında aynı köken ve yolda ayrıca
  `cursor` ve `snapshot` gönderir. HTTP yalnız anahtarsız 127.0.0.1
  testi için desteklenir. Soket zaman aşımı 5 saniyedir.

```json
{
  "as_of": "2026-12-14",
  "snapshot": "batch_17",
  "rows": [{"row_id": 1, "group": "G1", "offer": "A", "principal": "1000", "rate": "0.38", "retention": "0.8"}],
  "next_cursor": null,
  "total": 1
}
```

Görüntü kimliği ve devam işareti 1–128 harf, rakam, alt çizgi veya kısa çizgi
içerir. Son sayfada `next_cursor` null olmalıdır. Görüntü, toplam, tarih ve
şema sabit kalır. Benzersiz ve sürekli artan 0–2⁶³−1 tamsayı sıralama alanı
eşlemeden önce çıkarılır. Görüntü kimliğinin yalnız özeti kaydedilir.
Sayfa başına 1–512 satır ve 1 MiB, toplamda 1.000 sayfa, 500.000 satır
ve 32 MiB sınırları vardır. Sayfalar arasında 30 saniyelik süre denetlenir.
İşaret tekrarı, sıra bozulması, görüntü değişimi, kesinti veya eksik toplam
tüm okumanın reddine yol açar.
