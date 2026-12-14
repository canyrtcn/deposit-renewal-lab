# Deposit Renewal Lab · Release notes / Sürüm notları

[English](README.md) · [Türkçe](README.tr.md) · [Desktop guide](docs/desktop.md)

## 1.3.3

> [!WARNING]
> Experimental decision support. Independently validate inputs, model assumptions and results before real use.
>
> Deneysel karar desteği. Gerçek kullanım öncesinde verileri, model varsayımlarını ve sonuçları bağımsız olarak doğrulayın.

### OpenCode Go · 1.3.3

- Each conversation keeps its own session ID. The model catalog selects a native protocol and a supported tool mode. Model responses with additional prose, incorrect scenarios or extra arguments still fail validation. No automatic retries.
- Her sohbet kendi oturum kimliğini korur. Uygulama katalogdan modele uygun protokolü ve araç seçimini okur. Ek metin, yanlış senaryo veya fazladan parametre içeren yanıtlar hâlâ reddedilir. Otomatik tekrar yapılmaz.

### Files / Dosyalar

[GitHub Release · v1.3.3](https://github.com/canyrtcn/deposit-renewal-lab/releases/tag/v1.3.3) · [SHA256SUMS](https://github.com/canyrtcn/deposit-renewal-lab/releases/download/v1.3.3/SHA256SUMS)

| Platform | ZIP | Signed manifest / İmzalı liste |
|---|---|---|
| Windows x64 | `lab-windows-x86_64.zip` | `lab-windows-x86_64.json` |
| macOS Apple silicon | `lab-macos-arm64.zip` | `lab-macos-arm64.json` |
| macOS Intel | `lab-macos-x86_64.zip` | `lab-macos-x86_64.json` |
| Linux x64 | `lab-linux-x86_64.zip` | `lab-linux-x86_64.json` |
| Linux ARM64 | `lab-linux-arm64.zip` | `lab-linux-arm64.json` |

**Verify before extraction.** Compare the digest with the matching line of a trusted `SHA256SUMS`. Stop on a mismatch. The in-app updater also verifies the matching Ed25519 manifest against its pinned public key. Platform publisher signing and notarization are separate.

**Çıkarmadan doğrulayın.** Özeti güvenilir bir `SHA256SUMS` dosyasının ilgili satırıyla karşılaştırın. Eşleşme yoksa durun. Uygulama içi güncelleyici ayrıca ilgili Ed25519 imzasını sabitlenmiş açık anahtarla doğrular. İşletim sistemi yayımcı imzası ve noter onayı ayrı işlemlerdir.

Windows PowerShell

```powershell
Get-FileHash .\lab-windows-x86_64.zip -Algorithm SHA256
```

macOS

```sh
shasum -a 256 lab-macos-arm64.zip
```

Linux

```sh
sha256sum lab-linux-x86_64.zip
```

Use the name for your CPU from the table. Start with the [installation guide](README.md). Back up your decision store before an upgrade.

Tablodan işlemcinize uygun dosya adını kullanın. [Kurulum rehberiyle](README.tr.md) başlayın. Yükseltmeden önce karar kayıtlarınızı yedekleyin.

## 1.3.2

### English

- The assistant distinguishes a question from an edit, targets the intended stress and can retry a verified preview without a second model request. Funding charts show the funded amount and gap on a shared scale.
- Model Studio compares fitted coefficients on fresh dates. Approval requires better error on both the full test sample and the shared rate range. Reporting lag uses the decision cutoff.
- Market ingestion checks the TCMB lending column and distinguishes EVDS authentication errors. Missing publication evidence disables historical comparison.
- Both guides include the same screenshots, localized diagrams, installation steps and bundled SVG badges. Each target includes the guides and reviewed assets.

### Türkçe

- Asistan soruyla değişiklik talebini ayırır, ilgili stresi hedefler ve doğrulanan önizlemeyi ikinci bir model isteği olmadan tekrar deneyebilir. Fonlama grafikleri karşılanan tutarla açığı ortak ölçekte gösterir.
- Model Atölyesi eğitimli katsayıları yeni tarihlerde sınar. Onay için hem tüm sınama örneğinde hem ortak faiz aralığında hata düşmelidir. Ek gecikme karar kesim tarihini kullanır.
- Piyasa bağlantısı TCMB'nin borç verme sütununu kontrol eder ve EVDS yetki hatalarını ayırır. Yayım kanıtı eksikse tarihsel kıyas kapanır.
- İki dilde de aynı ekran görüntüleri, dile özel şemalar, kurulum komutları ve yerleşik SVG rozetler bulunur. Her paket rehberleri ve incelenmiş görselleri içerir.
