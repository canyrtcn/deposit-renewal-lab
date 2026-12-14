# Deposit rate pass-through

The weekly experiment compares changes in TRY savings deposit rates with changes in the one-week repo rate.
It reports lag coefficients, HAC uncertainty and out-of-time errors. The included data are latest vintages.
The last 52 weeks show a small retrospective reduction in mean absolute error, with worse results in
30 weeks. Without publication vintages this is insufficient evidence of live forecasting improvement.
The pricing engine never consumes these coefficients. Run `python -B -m deposit_renewal.study`
to reproduce the study using the supplied [source ledger](../examples/study/sources.json).

## Araştırma yöntemi ve sonuçlar

**Deney kartı · 12 Aralık 2026 · weekly-research/1**

[Kaynak dökümü](../examples/study/sources.json) · [Haftalık hatalar ve katsayılar](../examples/study/results.json)

**Araştırma sorusu** — Son gözleme göre, bilinen politika faizi ve mevduat
faizi değişimleri bir sonraki haftanın yayımlanan oranı hakkında ne kadar
ek bilgi sağlıyor?

**Sonuç** — Sonradan erişilen seriyle yapılan hesapta son 52 haftanın
ortalama mutlak hatası regresyonda 39,81 bp, son gözlemde 40,25 bp oldu.
Regresyon 30 haftada daha yüksek hata verdi. Fiilî yayım geçmişi olmadan
0,44 bp farkın gerçek zamanlı olarak elde edilebileceği gösterilemiyor.
Son gözlem referans olarak korunuyor. Hiçbir katsayı veya tahmin yenileme
fonksiyonuna, teklif sırasına ya da AI açıklamasına aktarılmaz.

## Veri ve zaman sınırı

| Öğe | Sabitlenen seçim |
|---|---|
| Deney kimliği | `5fc5ebda54cf9d1e8c96a36a90746c6477a8391adb2e4a435a975c13ef1e6fdc` |
| Kesim | 12.12.2026 23.10.30 Türkiye saati, son ortak cuma 04.12.2026 |
| y | [TCMB EVDS, haftalık akım tablosu](https://evds3.tcmb.gov.tr/charts/portlet/Njk4YjFkODBkNmMwM2YxNDg2MjQ0ZmUx/tr), `TP.TRYTAS.MT02`, üç aya kadar TL tasarruf mevduatı, yıllık bileşik yüzde |
| x | [TCMB bir hafta repo ihale faizi](https://tcmb.gov.tr/wps/wcm/connect/tr/tcmb%2Btr/main%2Bmenu/temel%2Bfaaliyetler/para%2Bpolitikasi/merkez%2Bbankasi%2Bfaiz%2Boranlari/1%2Bhafta%2Brepo), yürürlük günündeki yıllık basit yüzde |
| Örneklem | 07.01.2022–04.12.2026, 257 cuma, eksik mevduat haftası yok |
| Olaylar | 17.12.2021 başlangıç seviyesi ve 24 değişim. Her cuma için o gün veya öncesinde yürürlüğe giren son oran |
| Bilgi düzeyi | `latest_only`. Kimlik doğrulamalı EVDS API erişimi yapılmadı |
| Hesap | Python 3.12.10, NumPy 2.3.5, araştırmada float64, karar motorunda Decimal |

[Mevduat dosyası](../examples/study/deposit.csv) ve [repo dosyası](../examples/study/repo.csv)
TCMB'nin yayımladığı tablolardan alınmış araştırma kesitleridir. EVDS
tablosunun normal ve transpoze gösterimlerinde kod, ad ve seçilen değerler
kontrol edildi. Bu iki gösterim aynı kaynağa aittir. Genel TL mevduatı
`TP.TRY.MT02` ayrı bir evrendir ve bu çalışmaya eklenmedi. Verinin kaynağı
Türkiye Cumhuriyet Merkez Bankasıdır. [EVDS kullanım şartları](https://evds3.tcmb.gov.tr/igmevdsms-dis/documents/showDocument?docId=18)
geçerlidir. Hesap ve yorumlar projeye aittir.

Kaynak dökümünde edinme zamanları, özgün yanıt ve seçilmiş CSV özetleri
bulunur. EVDS yanıt özeti UTF-8'e dönüştürülmüş yanıt gövdesine aittir.
Tekrar üretim için yalnız seçilen satırlar saklandı. `published_at` ve
`revision` alanları boş bırakıldı. Gözlem, karar duyurusu ve indirme
tarihleri birbirinin yerine kullanılmadı. Karar ekranının sentetik arşivi
bu kesitle karıştırılmamalıdır.

## Betimleyici geçişkenlik

Haftalık değişimler yüzde puan cinsindendir. OLS ile tahmin edilen model

$$
\Delta y_t=\alpha+\sum_{\ell=0}^{4}\beta_\ell\Delta x_{t-\ell}+u_t.
$$

İlk beş hafta fark ve gecikmeler için kullanıldı. 11.02.2022–04.12.2026
arasında 252 satır kaldı. Tasarım matrisi sırası 6/6, koşul sayısı 1,473.
Katsayı ve standart hatalar altı ondalık basamağa yuvarlandı.

| Terim | Katsayı | HAC 4 SH | HAC 8 SH |
|---|---:|---:|---:|
| Sabit | 0,039476 | 0,077973 | 0,079469 |
| Aynı hafta β₀ | 0,140951 | 0,079901 | 0,074331 |
| β₁ | 0,507193 | 0,154265 | 0,157439 |
| β₂ | 0,116721 | 0,081736 | 0,083907 |
| β₃ | −0,019813 | 0,100890 | 0,100280 |
| β₄ | −0,059955 | 0,107320 | 0,102356 |
| Beş katsayı toplamı | **0,685096** | **0,355549** | **0,363963** |

Bir puanlık politika hareketiyle aynı hafta tahmin edilen birlikte değişim
0,141 puan, dört gecikme dahil toplam 0,685 puandır. Toplamın yaklaşık
%95 normal yaklaşım aralığı HAC 4 ile −0,012 ila 1,382, HAC 8 ile
−0,028 ila 1,398. Her iki aralık sıfırı içeriyor. Bu betimleyici ilişki
nedensel etki, uzun dönem denge, fonlama marjı veya müşteri tepkisi
olarak kullanılamaz.

[Hesap kodu](../deposit_renewal/econometrics.py) katsayıları en küçük
kareler çözümüyle bulur. [Newey–West HAC](https://www.statsmodels.org/stable/generated/statsmodels.stats.sandwich_covariance.cov_hac.html)
için Bartlett ağırlığı `1 − h/(L+1)` ve `n/(n−k)` düzeltmesi uygulanır.
Gecikme eşlemesi takvim haftasına göre yapılır. Eksik haftalar sıkıştırılmaz.
Toplamın standart hatası `sqrt(c′ V c)`, `c = (0,1,1,1,1,1)` ile hesaplanır.
Terimlerin kovaryansları korunur.

**Artıklar.** Artık RMSE 99,24 bp. Durbin–Watson 1,145. Artıkların 1, 4
ve 8 haftalık örnek otokorelasyonları 0,425, −0,013 ve −0,289.
Bir haftalık bağımlılık belirgindir. HAC belirsizlik hesabını düzeltir.
İçselliği, seri kapsamındaki değişimleri veya model eksiklerini gidermez.

### Dönem ve büyük hareket duyarlılığı

| Alt örneklem | n | Hareket | Sıra | β₀ | Toplam | SH 4 | SH 8 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Tümü | 252 | 24 | 6 | 0,141 | 0,685 | 0,356 | 0,364 |
| 2022–2023 | 99 | 12 | 6 | 0,051 | 0,347 | 0,514 | 0,536 |
| 2024 ve sonrası | 153 | 12 | 6 | 0,370 | 1,268 | 0,355 | 0,381 |
| Büyük hareket pencereleri dışarıda | 214 | 14 | 6 | 0,187 | 0,301 | 0,348 | 0,350 |

2024 başı takvim ayrımıdır. Yapısal kırılma tahmin edilmedi. Alt dönemler
bağımlı değişkenin tarihine göre ayrıldı, ilk haftaların geçmiş gecikmeleri
korundu. Büyük hareket eşiğini mutlak 3 yüzde puan olarak belirledik.
Böyle bir hareket içeren t ile t−4 arasındaki bütün pencereler çıkarıldı.
Sonuçların döneme ve büyük hareketlere duyarlılığı tek bir sabit geçişkenlik
varsayımını desteklemiyor.

## İleri yürüyen karşılaştırma

[İleri yürüyen değerlendirmede](https://otexts.com/fpptr/tscv.html) her
tahminin eğitim kümesi yalnız o ana kadarki gözlemlerle büyür. İlk 104
haftalık seviye 102 kullanılabilir regresyon satırı verir. Birer hafta
ilerlenir. Son 52 takvim haftası için yöntem ve gecikme değiştirilmez.
Bu bölümde önceki test haftalarının gerçekleşmeleri yayımlandıkça eğitim
kümesine girer. Aynı haftayı açıklayan β₀ tahminde kullanılmaz.

1. **Son gözlem** son bilinen y değerini taşır.
2. **Dört hafta** son dört ardışık y seviyesinin aritmetik ortalamasıdır.
3. **Değişim** her adımda `Δy_s = a + b Δy_{s−1} + c Δx_{s−1} + e_s`
   modelini yeniden tahmin eder. Bir sonraki seviye
   `ŷ_{t+1} = y_t + â + b̂ Δy_t + ĉ Δx_t` olur. Gelecek politika
   kararı ve ertesi haftanın gerçekleşen faizi modele verilmez.

**Yayım esaslı sınama** gerçek veride `blocked_latest_only` döndürdü.
Bu alan için gerçek zamanlı hata ölçüsü yok. Tarihli arşivlerde hedef ilk
yayımlanan mevduat değeridir. Eğitimde her geçmiş gözlemin o anda erişilebilir
son sürümü seçilir. Repo olayları için hem yayım hem yürürlük koşulu aranır.
Eşzamanlı veya ters sıralı ilk yayımlar belirsiz sayılır. Saat bilinmiyorsa
yayım esaslı sınama kapatılır.

**Son sürümle geriye dönük hesap** ayrı `retrospective` alanındadır. Satırlar
sırayla açılır. Sonradan yapılan bir düzeltme geçmiş bir satırda yer alabilir.
Bu yüzden aşağıdaki hatalar ilk yayım başarısı olarak raporlanamaz.

Hata `100 × (tahmin − gerçekleşme)` baz puandır. Pozitif yanlılık yukarı
tahmindir. MAE ana ölçüdür. RMSE ve yanlılık aynı ortak hedeflerde ölçülür.

| Hedef dönemi | Yöntem | n | MAE | RMSE | Yanlılık |
|---|---|---:|---:|---:|---:|
| 05.01.2024–05.12.2025 | Son gözlem | 101 | 73,26 | 116,22 | +6,01 |
| | Dört hafta | 101 | 143,40 | 213,48 | +12,14 |
| | Değişim | 101 | 65,13 | 94,24 | +7,29 |
| 12.12.2025–04.12.2026 | Son gözlem | 52 | 40,25 | 61,10 | +8,13 |
| | Dört hafta | 52 | 71,56 | 98,18 | +24,81 |
| | Değişim | 52 | 39,81 | 57,38 | +3,34 |
| Tüm hedefler | Son gözlem | 153 | 62,04 | 100,92 | +6,73 |
| | Dört hafta | 153 | 118,99 | 182,65 | +16,45 |
| | Değişim | 153 | 56,52 | 83,56 | +5,95 |

İlk dönemde regresyonun MAE farkı −8,13 bp, son dönemde −0,44 bp.
Son bölümde 22 hafta iyileşti, 30 hafta kötüleşti. 10.04.2026 haftasında
regresyonun mutlak hatası son gözlemi 41,51 bp aştı. Ek olarak sonuçlar
görüldükten sonra yapılan keşif amaçlı kontrolde yalnız gecikmeli mevduat
değişimi kullanan modelin son bölüm MAE'si 43,41 bp çıktı. Bu ek karşılaştırma
yöntem seçmekte kullanılmadı. Model üstünlüğü için bir anlamlılık iddiası yok.

## Yeniden çalıştırma

Hazır deney, proje kökünde internet bağlantısı olmadan çalışır.

```powershell
python -B -m deposit_renewal.study
```

Kendi [yayım geçmişi içeren CSV arşivlerinizle](data.md) aşağıdaki komutu dosya ve
tarihlere uyarlayın. Örnek yollar kullanıcı tarafından sağlanacak arşivleri
gösterir. `--output` yalnız yeni bir dosya oluşturur.

```powershell
python -B -m deposit_renewal.study --deposit mevduat.csv --repo politika.csv --through 2026-12-04 --as-of 2026-12-12T10:00+03:00 --output deney.json
```

- Varsayılan seri `TP.TRYTAS.MT02`. Daha geniş seri için açıkça
  `--code TP.TRY.MT02` seçin. Aynı yayım sınıfında iki kaynak gerekir.
- Repo olay listesinin ilk haftadan önce geçerli seviyeyi ve kapsam sonuna
  kadar tüm değişimleri içerdiğini doğrulayın. Bir olayın eksikliği yalnızca
  tarih aralıklarından anlaşılamaz. Olay serisinde sonraki değişikliğe kadar
  son yürürlük değeri kullanılır. Güncel ekranın yaş sınırı ayrı kalır.
- `--through` iki kaynağın da kapsadığı son cumadır. `--as-of` araştırma
  kesim anıdır. `latest_only` için bu an indirilmiş son sürümü geçmişin
  sürümüne dönüştürmez. Kendi son sürüm dosyalarında geriye dönük hesap
  ayrıca `--retrospective` ile etkinleştirilir.
- 156 haftadan kısa geçmişte ileri yürüyen sonuç üretilmez. Takvim boşlukları,
  tekillik, 20'den az regresyon satırı, 5'ten az hareket veya 10⁸ üzeri koşul
  sayısı için eksik sonuçlar ve nedenleri kaydedilir. Bunlar uygulama
  eşikleridir. Az sayıda değişimin yeterli kanıt olduğunu garanti etmez.
- `card` deney tanımını, `descriptive` dönem sonuçlarını, `forecast`
  yayım sınamasını, `retrospective` ayrı tanısal hesabı taşır. Her geçerli
  hedefte üç tahmin ve işaretli hatalar, eğitim satırı ve hareket sayısı,
  sıra ve `delta_abs_bp` bulunur. Eksi fark regresyon lehinedir.
