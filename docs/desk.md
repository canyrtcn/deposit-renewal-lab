# Workbench and exports / Çalışma alanı

## Connect a model

**Settings → AI connections → OpenCode Go** queries the [official model
catalog](https://opencode.ai/docs/console/go/) without a credential. Enter a key,
choose a model if needed, then **Add to session**. Discovery lists candidates.
It cannot verify plan access or suitability for a particular task. Use only within
provider terms. **Test connection** may incur charges for up to three requests.
A model may support chat but fail tool or schema checks. Local tools remain available.

For OpenAI, Anthropic and Gemini, entering a key and leaving the input loads
the model list. Retry with **Refresh models**. Custom services require their own
URL and model ID. Default local endpoints also support discovery.
A session key can be reused for a different model on the same fixed service only.
On Windows, use **Delete saved key** to clear the optional encrypted copy. Closing the server clears only the in-memory session. Never put keys in chat.

Blank call, answer timeout and token fields disable user budgets. Provider billing,
network errors, parser safety checks and service limits still apply. Discovery has a
12 second transport deadline. Anthropic Messages requires an explicit maximum,
so an empty output setting requests 4,096 tokens for that protocol. The earlier
review harness and optional CLI sandbox retain their own safety checks.

## Review a change

Ask **Set alpha=0.01 beta=0.98**. The assistant binds only the numbers in your
request. Starting from `share`, the draft is `alpha + beta * share`. At 80% the
new assumption is 79.4%. An existing formula must use the requested symbol.
Compare costs and inspect the decision before approval. The model cannot approve.
A manual change is an assumption. Backtesting with history still requires improvement.
Use **Peak gap** to identify the largest funding shortfall, including informational
scenarios. Use **Retention loss** to compare the selected offer with its own base.

## Report fields

**Reports & Power BI → Power BI · CSV** produces local comma-separated UTF-8
with a BOM. In [Power Query](https://learn.microsoft.com/en-us/power-query/connectors/text-csv)
select **Text/CSV**. Convert rates and amounts with the English (US) locale and
dates as ISO dates. Format shares and rates as percentages (0.38 means 38%).
Use DecisionSHA256, Scenario and OfferNumber as row identifiers. OfferNumber
is the one-based position in the decision. Filter before aggregation. Principal
repeats across alternatives. ScenarioEligible is local feasibility, Required
includes the base, and BaseChoice and ProtectedChoice refer to the entire
decision. A blank cost signals an incomplete calculation. Never impute zero.
The HTML is self-contained for printing. Summary JSON retains decimal strings.
The file contains financial amounts. Keep it in an approved location.
No direct upload, Power BI account or scheduled refresh is involved.

## Türkçe kullanım

**Ayarlar → AI bağlantıları → OpenCode Go** yolunu izleyin. Uygulama model
listesini anahtar göndermeden alır. Anahtarı girdikten sonra modeli seçip
**Oturuma ekle** düğmesine basın. Hesap yetkisini ayrıca sınayın.
Üç yetenek testi ücretli olabilir. Boş bırakılan sınırlar kapalıdır. Katalog sorgusu
12 saniyede kesilir. Anthropic protokolü bir üst sınır istediği için boş çıktı
alanı bu sağlayıcıda 4.096 token olarak gönderilir.

**Alfa=0,01 beta=0,98** yazın. Başlangıçtaki pay %80 ise taslakta
0,01 + 0,98 × 0,80 = 0,794 olur. **Karşılaştır** ile etkisini görün.
Değişiklik ancak insan onayıyla sürümlenir. **En yüksek açık** bilgi amaçlı
stresleri de dikkate alır. **Yenileme kaybı** aynı teklifin baz tutarına göre farktır.

**Raporlar ve Power BI** bölümünde bir senaryo veya tümünü seçin. CSV için
Power BI Desktop içinde **Veri al → Metin/CSV** adımlarını izleyin. UTF-8 ve
virgül seçin. Ondalık sayıları İngilizce (ABD) bölgesel ayarıyla okuyun. Rate ve
Share alanlarını yüzde biçimine alın. Aynı anaparayı alternatif teklifler arasında
toplamayın. Eksik maliyet sıfır değildir. Dışa aktarımlar toplu tutar içerir.
Uygulama bir bulut hizmetine dosya yüklemez.
