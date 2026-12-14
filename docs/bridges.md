# Yerel CLI köprüleri · 1.3.3

**Ayarlar → AI bağlantıları → Yerel CLI köprüleri** yolunu açın. Bu seçenekler
çalışma alanının parçasıdır. Yerel araçlar bağlantı kurulmadan kullanılabilir.

1. Kurumunuzun izin verdiği resmî CLI sürümünü yerel olarak hazırlayın.
   **Kurulu** etiketi yalnız çalıştırılabilir dosyanın bulunduğunu söyler.
   **Canlı bağlantı doğrulanmadı** uyarısı modelden geçerli yanıt gelene kadar önemlidir.
2. Sağlayıcınızın ücret ve kullanım koşullarını kontrol edin. CLI için ayrı
   izin kutusunu işaretleyin. **Oturuma ekle** bir yerel bağlantı oluşturur.
   **Bağlantıyı test et** en çok üç dış görevle kısa bir yanıtı, yerel araç
   önerisi JSON'unu ve beklenen durum nesnesini sınar. Her biri ayrı sonuç verir.
   CLI araç testi, uygulamanın JSON öneri sözleşmesini sınar. Sağlayıcının yerleşik
   fonksiyon çağırma özelliği için bir sertifika vermez.
3. Sohbet seçicisinden bağlantıyı seçin. Örnek kararda “Teklifleri karşılaştır”
   veya “Likidite nedir?” diye sorun. Görevin tanımı ya da kavram adı ve dil
   aktarılır. Sohbetin ham metni ve geçmişi CLI'ya aktarılmaz. Serbest sohbet
   için izinli API bağlantılarının [ayrı veri politikasına](workspace-ai.md) bakın.
4. **Kaldır** ile oturumdan çıkarın. Çağrı sınırı bağlantı başına 1–12,
   zaman aşımı 1–90 saniyedir. CLI'nın vermediği token ve ücret bilgileri
   bilinmiyor olarak gösterilir. İptal edilmiş bir isteğin sağlayıcıda
   harcanmış kotasını geri almak garanti edilemez.

## Google Antigravity

Oturumunuzu resmî Antigravity CLI içinde yönetin. Uygulama parola istemez.
Kurulu `agy acp` sürecini geçici bir çalışma dizininde, terminal kısıtları
ve varsayılan özelleştirmeleri kapatma seçeneğiyle başlatır.
[ACP başlangıç sözleşmesinde](https://agentclientprotocol.com/protocol/initialization)
istemci dosya veya terminal yeteneği sunmaz. Yeni oturumun MCP listesi boştur.
[ACP görev akışında](https://agentclientprotocol.com/protocol/prompt-turn)
izin isteği iptal edilir. Dosya ve terminal istekleri geri çevrilir. Ajanın
araç çağırma olayları kabul edilmez. Yerel analizi kendi Python motorumuz yürütür.

[Google izin ayarları](https://antigravity.google/docs/cli-permissions/)
kurulu CLI ve işletim sistemine bağlıdır. ACP istemci kısıtları, CLI'nın kendi
işletim sistemi yetkilerini tamamen kaldırmaz. Yalnız güvenilir kurulum ve
dar yetkili kullanıcı hesabı kullanın. Uygulamanın geçici klasörü silinir.
CLI'nın kendi hesabında tuttuğu kayıtların veya servis tarafındaki geçmişin
silinmesi garanti edilmez. Oturum yetkisizse veya uyumlu yanıt yoksa
desteklenen finansal işlemler yerelde sürer. Araç çağrısı otomatik tekrarlanmaz.

## Claude Code

[Anthropic kullanım ve kimlik doğrulama koşulları](https://code.claude.com/docs/en/legal-and-compliance)
uygulamaya Claude.ai girişinin gömülmesini ve kullanıcı adına bireysel plan
kimlik bilgilerinin aktarılmasını sınırlar. Bu sürümde Claude.ai abonelik
köprüsü sunulmuyor. Kullanıcı kendi yetkili Anthropic API anahtarını ve model
kimliğini girer. API kullanımı abonelikten ayrı ücretlendirilebilir.
Ürün dağıtımı öncesinde ilgili ticari koşulları ayrıca değerlendirin.

Uygulama, kullanıcı tarafından kurulmuş resmî ikiliyi [CLI seçenekleriyle](https://code.claude.com/docs/en/cli-reference)
tek tur yazdırma kipinde çalıştırır. `--bare`, boş `--tools`, `--strict-mcp-config`,
`--permission-mode dontAsk`, `--disable-slash-commands` ve
`--no-session-persistence` kullanılır. Anahtar yalnız süreç belleği ve
çocuk sürecin ortamında bulunur. Komut satırına, finansal kayda veya
tarayıcının kalıcı deposuna yazılmaz. CLI uygulama paketine eklenmez.

## Trust boundary

Use **Settings → AI connections → Local CLI bridges** on a sample decision.
Opt in for each adapter. Test each capability independently. Installed software,
a successful ACP handshake and an authenticated, billed model turn are three
distinct checks. The Claude adapter uses a personal Anthropic API key. No
Claude.ai subscription credentials are collected. Real portfolios, custom
profiles and attached realized renewal history force local tools. Neither
adapter has a local route to approve a model, change policy or submit a trade.

A desktop account and the installed CLI binaries must be trusted. Review provider
retention rules before use. Keep secrets out of model names, prompts and file
names. Use a dedicated OS identity if stronger isolation is required.
`python -m unittest tests.test_center` uses local stdio fixtures and a temporary
database. It consumes no provider quota.
