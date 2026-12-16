[English](README.md) · Türkçe

# Deposit Renewal Lab

![Sürüm 1.3.3](docs/assets/badge-version.svg) ![Python 3.12+](docs/assets/badge-python.svg) ![Apache-2.0 lisansı](docs/assets/badge-license.svg) ![Windows taşınabilir x64](docs/assets/badge-windows.svg)

> [!WARNING]
> **Bu deneysel uygulama aktif olarak geliştiriliyor.** Sonuçlar eksik veya hatalı olabilir, tamamen güvenilir kabul edilmemelidir. Gerçek bir hazine veya finans kararından önce verileri, yayım zamanlarını, varsayımları, limitleri ve hesapları bağımsız olarak doğrulayın. Tek başına bir öneriye veya yapay zekâ yanıtına dayanarak karar vermeyin.

**Fonlama açığını önlemenin maliyeti nedir?** Aynı vadedeki TL mevduat tekliflerini karşılaştırın. Bugünkü fonlama kapasitenize göre en düşük maliyetli teklifi bulun. Beklenenden fazla para çekilirse hangi tekliflerin uygulanabilir kaldığını ve bunun ek maliyetini görün. Temel hesaplar yerel olarak ve yapay zekâ hesabı olmadan çalışır.

[Sürüm notları](CHANGELOG.md) · [Masaüstü kurulumu](docs/desktop.md) · [Yöntem](docs/method.md) · [Mimari](docs/architecture.md) · [English](README.md)

![İngilizce çalışma alanında %38 baz teklif, %40 korumalı teklif ve %56 başabaş ikame faizi](docs/assets/workspace.png)

## Sürüm ve indirme

**[1.3.3 sürümünü indir](https://github.com/canyrtcn/deposit-renewal-lab/releases/tag/v1.3.3)** · [Doğrulama rehberi](CHANGELOG.md) · [SHA-256 özetleri](https://github.com/canyrtcn/deposit-renewal-lab/releases/download/v1.3.3/SHA256SUMS)

İşletim sisteminiz ve işlemciniz için uygun arşivi seçin. Başlatıcılar bilgisayarınızdaki Python kurulumunu kullanır. ZIP dosyalarında Python ve bağımlılıklar bulunmaz.

| Sistem | Arşiv | ZIP'in tamamını çıkardıktan sonra |
|---|---|---|
| Windows x64 | [lab-windows-x86_64.zip](https://github.com/canyrtcn/deposit-renewal-lab/releases/download/v1.3.3/lab-windows-x86_64.zip) | `DepositRenewalLab.exe` dosyasına çift tıklayın |
| macOS Apple silicon / Intel | [lab-macos-arm64.zip](https://github.com/canyrtcn/deposit-renewal-lab/releases/download/v1.3.3/lab-macos-arm64.zip) / [lab-macos-x86_64.zip](https://github.com/canyrtcn/deposit-renewal-lab/releases/download/v1.3.3/lab-macos-x86_64.zip) | `Deposit Renewal Lab.app` paketini açın |
| Linux x64 / ARM64 | [lab-linux-x86_64.zip](https://github.com/canyrtcn/deposit-renewal-lab/releases/download/v1.3.3/lab-linux-x86_64.zip) / [lab-linux-arm64.zip](https://github.com/canyrtcn/deposit-renewal-lab/releases/download/v1.3.3/lab-linux-arm64.zip) | `./run.sh` çalıştırın veya `./install-menu.sh` ile menüye ekleyin |

ZIP'i **açmadan önce** özetini güvenilir kaynaktan aldığınız `SHA256SUMS` ile karşılaştırın. Her arşivin yanında Ed25519 imzalı bir JSON dosyası bulunur. Windows başlatıcısı yerel Kontrol Merkezi’ni açar. macOS ve Linux başlatıcıları çalıştırma izni gerektirir.

## Hızlı başlangıç

Çıkardığınız klasörü bir arada tutun. Bir masaüstü oturumu ve tarayıcı, klasik pencere için ayrıca Tk gerekir. Aşağıdaki kurulum yollarından birini seçin.

### Windows

**Taşınabilir EXE.** Kayıtlı CPython 3.12 x64 ve bağımlılıklar hazırsa EXE'yi açmanız yeterli. İlk kurulumda Python dizinine yazma yetkiniz varsa çıkardığınız klasörde PowerShell açıp bu komutları çalıştırın. EXE kayıtlı Python'u kullanır ve yalnız kullanıcı dizinine kurulu paketleri görmez. Gerekirse aşağıdaki sanal ortam yolunu kullanın.

```powershell
py -3.12 -m pip install ".[web,desktop,research,ai]"
.\DepositRenewalLab.exe --self-test
.\DepositRenewalLab.exe
```

**Kaynak koddan.** Proje klasöründe PowerShell açın. Ortamı etkinleştirmeniz veya betik yürütme politikasını değiştirmeniz gerekmez.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[web,desktop,research,ai]"
.\.venv\Scripts\python.exe -I -B -X utf8 start.py
```

### macOS ve Linux

**İki sistemde de kaynak koddan.** Python 3.12 veya üzeriyle `start.py` dosyasının bulunduğu klasörde çalıştırın. Linux dağıtımınızda `venv` desteği eksikse önce onu kurun. Desteklenen daha yeni bir Python sürümü kullanıyorsanız `python3.12` yerine o sürümün çalıştırılabilir dosya adını yazın.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install ".[web,desktop,research,ai]"
.venv/bin/python -I -B -X utf8 start.py
```

**Hazır başlatıcılar** arama yollarında bu bağımlılıkların kurulu olduğu uyumlu bir Python bulmalıdır. macOS'ta kaynak dosyaları uygulamanın `Contents/Resources` dizinindedir. Linux'ta betiklerin çalıştırma izinlerini koruyun. [Masaüstü gereksinimleri](docs/desktop.md)

### Tüm platformlarda uv ile

`uv` kuruluysa kaynak kodun ana klasöründe bu tek komut proje ortamını hazırlar ve uygulamayı başlatır.

```sh
uv run --python 3.12 --extra web --extra desktop --extra research --extra ai python -I -B -X utf8 start.py
```

Kontrol Merkezi'nde **TR** seçip **Çalışma alanını aç** düğmesine basın. Kontrol Merkezi açık kalsın. Örnek portföyle başlayın ve **Ayarlar** üzerinden dili veya temayı değiştirin. Pencere açmadan sınamak için `start.py` sonuna `--self-test` ekleyin.

## 32 günlük bir karar

14 Aralık 2026'da vadesi dolan **100 milyon TL** tutarında sentetik bir portföy düşünün. Hazine yıllık %45 faizle 25 milyon TL'ye kadar kaynak bulabiliyor. Kurum en az %75 yenileme istiyor. Birleşik stres her teklifin yenileme varsayımını 10 yüzde puan, kapasiteyi de 5 milyon TL düşürüyor.

![Yenilenen ve ikame edilen tutarlar, kalan kapasite ve üç teklifin stres açıkları](docs/assets/decision-tr.svg)

| Teklif | Baz yenileme | İkame ihtiyacı | Baz dönem faizi | Birleşik stres |
|---|---:|---:|---:|---|
| %35 | %60 | 40 milyon TL | Fonlama açığı | 30 milyon TL açık |
| %38 | %80 | 20 milyon TL | 3.454.246,58 TL | 10 milyon TL açık |
| %40 | %90 | 10 milyon TL | 3.550.684,93 TL | Tam fonlama |

Baz senaryoda uygun teklifler arasında en düşük maliyeti **%38** sağlar. Birleşik stresi de geçen tek teklif **%40**. Bu korunmanın maliyeti **96.438,36 TL**. Motor yıllık gider farkını tam hassasiyetle alır ve vadeye uyarlar. İşlem (40.500.000 − 39.400.000) × 32 / 365 şeklindedir. Tablodaki yuvarlanmış tutarları çıkarırsanız bir kuruş daha az bulursunuz.

Korunma maliyeti, baz senaryodaki ek faiz giderini ölçer; olası likidite açığının büyüklüğünü değil.

### Motor kararı nasıl veriyor?

1. **Yenileme.** Her grubun anaparasını varsayılan yenileme payıyla çarpın. Toplamı bankada kalan `R` tutarıdır. Toplam anapara `P` ise ayrılan paranın yerine bulunacak kaynak, yani ikame ihtiyacı `N = P − R` olur.
2. **Likidite.** Kullanılabilir kapasite `K`, kurum limiti ile bulunabilen kaynağın küçüğüdür. Karşılanamayan açık `max(0, N − K)`, bu ekrandaki likidite tamponu yani kullanılmamış kapasite `max(0, K − N)` olur. %38 teklifte baz tampon 5 milyon TL'dir.
3. **Uygunluk.** Faiz aralığı ve adımı, yenileme tabanı ve fonlama kapasitesi bazda ve her zorunlu streste kontrol edilir. Gerekli varsayım eksikse karşılaştırma durur. Fonlanamayan teklife tam fonlama maliyeti yazılmaz.
4. **Maliyet.** Yıllık basit teklif faizi `r`, ikame faizi `f` ve gerçek gün sayısı `d` ise faiz gideri `(R × r + N × f) × d / 365` olur. Uygun teklifler yuvarlanmamış baz maliyetine göre Decimal ile sıralanır. Hiçbiri uygun değilse seçim yapılmaz.
5. **Başabaş.** Yenileme payları sabitken iki fonlanabilir teklifin maliyeti %56 ikame faizinde eşitlenir. Bu eşik varsayılan paylara bağlıdır. [Denklemler ve eşitlik kuralları](docs/method.md)

![Dokuz sonucu gösteren stres haritasında %40 teklif birleşik stres kapasitesinin tamamını kullanıyor](docs/assets/stress.png)

Çarpı işareti bir kısıtın ihlal edildiğini gösterir. Bilgi amaçlı stres riski görünür kılar, teklifi elemez. Bu örnekte ağır stres zorunlu olursa uygun teklif kalmaz.

## Veriden karar kaydına

![Kontrol Merkezi, yerel API ve üç veri yolunun farklı çıktıları](docs/assets/architecture-tr.svg)

Kontrol Merkezi yerel HTTP hizmetini başlatır. Çalışma alanı tarayıcıda açılır. Windows'ta başlatıcı ayrı bir uygulama penceresi de kullanabilir. Karar asistanı aynı portföyle çalışır. Python motoru, zaman denetimleri ve SQLite karar deposu bilgisayarınızda çalışır.

| Girdi | Neler deneyebilirsiniz? |
|---|---|
| Bakiyeler | **Hızlı hesap** ile tek tutar girin veya **Veri bağla** üzerinden [Türkçe örnek CSV'yi](examples/portfolio.tr.csv) noktalı virgül ayırıcısıyla açın. Sütun eşlemelerini ve birimleri kontrol edin. JSON, salt okunur SQLite ve yapılandırılmış REST kaynakları da desteklenir. Excel ve Parquet için `excel` veya `parquet` ekini kurun. [Veri sözleşmeleri](docs/data.md) |
| Piyasa | TCMB'nin bir haftalık repo geçmişini isteyin, ortam değişkenindeki anahtarla EVDS'yi bağlayın veya tarihli seri yükleyin. Bugünkü tablo, geçmişte neyin bilindiğini tek başına kanıtlamaz. Yayım zamanı belirsizse, gözlem eskimişse veya uygun revizyon yoksa ilgili kıyas kapatılır. Yerel maliyet hesabı sürer. [Seri kaynakları](examples/study/sources.json) |
| Gerçekleşmeler | **Model Atölyesi → Kalibrasyon → Sentetik geçmiş ile dene → Test et ve öner** adımları, sabit varsayım, tutar ağırlıklı tahmin ve lojistik modeli ileri tarihlerde karşılaştırır. [Geçmiş veri biçimini](examples/renewals.synthetic.csv) ve [model sınırlarını](docs/model-studio.md) inceleyin. |

Piyasa kıyası aynı faiz bazında ve baz puanla yapılır. Ayrı [haftalık geçişkenlik çalışması](docs/research.md) mevduat faizini belirlemez. **Raporlar ve Power BI** yazdırılabilir HTML, toplulaştırılmış JSON ve içe aktarılabilir CSV hazırlar. Karar kaydı girdileri, kuralları ve kaynak sürümlerini ilişkilendirir. [Dışa aktarma rehberi](docs/desk.md)

<details>
<summary>Model Atölyesi · daha düşük tahmin hatasına rağmen neden uygun teklif kalmayabilir?</summary>

![İleri yürüyen tahminler, gerçekleşen yenilemeler, ortak aralıktaki hata ve insan onayı](docs/assets/calibration.png)

Sentetik örnekte lojistik modelin tahmin hatası daha düşük. Yine de varsaydığı yenileme payları zorunlu bir kısıtı geçemiyor. Yeni sürüm insan onayı ister. Sürüm geçmişiyle karşılaştırma ve geri dönüş yapılabilir.

</details>

## Karar asistanı ve güvenlik sınırları

![Soru yönlendirme, doğrulama ve yerel hesaptan geçtikten sonra kullanıcı kanıtları görür](docs/assets/harness-tr.svg)

**“Birleşik streste kapasite 18 milyon TL olursa?”** diye sorun. %40 teklifte bile 2 milyon TL açık kalır. Soru ana ekrandaki kararı değiştirmez. **“Birleşik stres kapasitesini 18 milyon yap”** çalışma önizlemesini günceller. **Geri al** önceki varsayımları yükler.

<details>
<summary>Üç teklifin yanıtını birlikte görün</summary>

![Asistan 50, 30 ve 20 milyonluk ikame ihtiyaçlarını 18 milyonluk kapasiteyle karşılaştırıyor](docs/assets/assistant.png)

</details>

On araç teklif, kısıt, stres, başabaş, portföy, piyasa, kalibrasyon, geriye dönük test, denklem ve rapor işlemlerini kapsar. Asistan, desteklenen hesaplamalarda isteği yerel olarak tanır. Bağlı model izin verilen aracı çağırabilir. Denetim katmanı (harness) çalıştırmadan önce araç adını, girdileri ve senaryoyu doğrular. Tutarları ve uygunluğu Python hesaplar. Model yanıtı reddedilirse bu durum sohbette görünür. Güvenli bir yerel araç varsa hesap onunla sürdürülebilir. Model değişiklikleri açık onay gerektirir.

**Gizlilik.** Yüklenen portföylerin hesabı yerelde kalır. Örnek veride bağlı sağlayıcıya kavramsal sorunun metni ve sınırlı konuşma geçmişi gidebilir. Sohbete kişisel bilgi veya sır yazmayın. Windows desteklenen sağlayıcı anahtarlarını kullanıcıya bağlı DPAPI ile koruyabilir. Veritabanını, dışa aktarımları ve yedekleri ayrıca koruyun. [AI bağlantıları](docs/workspace-ai.md) ve [isteğe bağlı CLI köprüleri](docs/bridges.md)

## Kaynak kodunu doğrulama

Python 3.12+ bulunan kaynak kod ortamında aşağıdaki komutları aynı Python yorumlayıcısıyla çalıştırın. Sözdizimi denetimi için Node.js, isteğe bağlı görsel testler için Chrome gerekir.

```sh
python -m pip install ".[web,desktop,research,ai,benchmark,excel,parquet,ui-test]"
python -B -X utf8 -m unittest discover -s tests -v
python -B -m tests.stress_matrix
python -B -m tests.review_matrix
python -B -m release_tools.verify
```

Stres sınaması uygunluk ve sıralamayı tam sayı TL ve baz puanla bağımsız olarak yeniden hesaplar. İnceleme matrisi kontrollü örneklerle doğru ve yanıltıcı AI yanıtlarını sınar. Tarayıcı testleri Chrome DevTools Protocol üzerinden geçici profillerde grafikleri, temaları ve yerleşimi denetler. [CI iş akışı](.github/workflows/verify.yml) ve [doğrulama rehberi](docs/architecture.md)

## Kapsam ve lisans

Araç tek vade içindir. Ücret, vergi, muhasebeleştirme ve banka genelinde likidite optimizasyonu kapsam dışındadır. İşlem gerçekleştirmez veya müşteriye teklif göndermez. Yenileme varsayımları ve faizle gözlenen ilişkiler nedenselliği kanıtlamaz.

[Apache 2.0](LICENSE) · [Hak sahibi](NOTICE) · [TCMB, EVDS, Borsa İstanbul ve dış veri hakları](DATA_RIGHTS.md)

**Etiketler** · `treasury` `deposit-pricing` `liquidity-risk` `stress-testing` `asset-liability-management` `decision-support` `ai-harness` `python` `sqlite`
