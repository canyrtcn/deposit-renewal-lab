# Data and attribution / Veri ve atıf

[Apache-2.0](LICENSE) applies to the project code. It grants no additional
rights to market feeds, third-party databases, logos, or institutional files.
The sample portfolio, policies and stresses are synthetic.

* **TCMB (Central Bank of the Republic of Türkiye)** supplies the historical
  deposit series through EVDS and one-week repo decisions through its website.
  The [source ledger](examples/study/sources.json) records the URLs, acquisition
  times, identifiers and hashes for the research CSVs. The lab normalized
  these extracts and computed the results independently. Preserve the attribution
  when reusing the data. Check the [EVDS terms, section 3](https://evds3.tcmb.gov.tr/igmevdsms-dis/documents/showDocument?docId=18)
  including the source credit, additional charge and translation conditions,
  and the [TCMB website terms](https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB%2BTR/Bottom%2BMenu/Diger/Kullanim%2BSartlari)
  before redistribution. The lab's text and conclusions are unofficial.
* **Borsa İstanbul** market feeds are outside these artifacts. A TLREF identifier
  in code grants no right to redistribute observations. Consult the
  [Borsa İstanbul data distribution agreement](https://www.borsaistanbul.com/veriler/veri-yayini/borsa-istanbul-veri-dagitim-sozlesmesi)
  and your vendor contract for the intended use.
* **BYOD** operators must authorize the source, purpose, access, retention and
  export of their own files and backups. Do not publish credentials, customer
  data, local databases, mappings or institutional profiles.

## Türkçe

Kod lisansı haricî verileri kapsamaz. Araştırma verisinin kaynağı TCMB
(EVDS ve bir hafta repo kararları) olup analiz proje tarafından üretilmiştir.
Atfı ve [kaynak kaydını](examples/study/sources.json) koruyun. EVDS koşullarındaki
ek ücret ve çeviri hükümlerini kontrol edin. BIST veri dağıtımı ve kurum
verileri için kendi sözleşme ve yetkilerinizi ayrıca doğrulayın.
