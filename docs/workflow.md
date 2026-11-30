# İş akışı: görseller + ölçüler → parametrik parça
Komut özeti CLAUDE.md'de; doğrulama kodları `docs/verification.md`'de.

## 1. Girdi
`inputs/<parca>/` (ASCII küçük harf + alt çizgi, ör. `motor_braketi`):
- **Görseller** (`.png`/`.jpg`/`.pdf`): teknik resim ya da fotoğraf; görünüş arttıkça varsayım azalır. Ölçüleri yazılı bir teknik resim tek başına yeter.
- **Tarif ve ölçüler** (`olculer.md`/`.txt`, mm, serbest metin; arayüzdeki metin kutusu). Görsel varsa isteğe bağlı: resimde ve metinde olmayan ölçüyü ajan bilinen bir ölçüyle görünüşten ölçer ya da `VARSAYIM` der ve onay kapısında sorar.
- **Yalnızca metin (11-30):** görsel yoksa parça metinle tarif edilir; ajan biçimi metinden çıkarır, ölçüm istemez, eksik ölçüyü `VARSAYIM`, açık olmayan biçim kararını (yön, konum, simetri) belirsizlik olarak kapıda sorar; görsel kontrol CAD görünüşlerini metne göre değerlendirir. En az bir görsel ya da boş olmayan bir metin gerekir. Örnek:
  ```
  - Dikdörtgen plaka 120 × 80 mm, kalınlık 10 mm; zemine yatay oturur.
  - 4 adet M8 geçiş deliği (Ø9), merkezleri kenarlardan 15 mm içeride.
  - Köşeler R5 yuvarlatılmış. Görseller: on.png ön, ust.png üst.
  ```
Sistem `inputs/`'a yazmaz.

## 2. Fusion
Fusion'ı açın, **Utilities › Add-Ins › CadAgentBridge › Run**. Açık diyalog kalmamalı ("Server Verification" penceresi köprüyü bekletir).

## 3. `/model-part <parca> [girdi_klasoru]`
Claude Code sohbet kutusuna yazılır (terminale değil); yalnızca kullanıcı başlatır.
1. **Analiz:** `image-analyst` (salt okunur) spec taslağı çıkarır; alan kalıpları için `docs/spec-hizli.md`'yi okur (şemayı değil).
2. **Kayıt:** `outputs/<parca>/spec{_vN}.json` + `analysis{_vN}.md`.
3. **Onay kapısı:** değişken tablosu (kaynak: verildi / gorselden / VARSAYIM / turetildi), her VARSAYIM ve belirsizlik sorulur; "Onayla ve kur" olmadan kurulmaz; düzeltme → yeni sürüm → kapı yeniden.
   - **Önizleme (11-29):** `scripts/sketch_preview.py <spec> [--show Ad …]` CAD'siz çalışır ve `outputs/<parca>/onizleme{ek}/` altına PNG yazar.
     - Ön, üst ve sağ görünüşte tel kafes çizilir.
     - `--show` ile verilen her değişken için ayrı bir resim çıkar: ölçünün CAD'deki yeri turuncu çizgiyle gösterilir, etiket görünüşün dışında durur.
     - Ölçüler CAD'in koyduklarıyla aynıdır; kural `specs/sketch_preview.py`'de.
4. **Kurma:** Fusion'da sıfırdan, her ölçü bir kullanıcı parametresi.
5. **Ölçüm doğrulaması:** hacim, kutu, delikler, düzenleme testi.
6. **Görsel doğrulama:** `verifier` girdi görsellerini CAD görünüşleriyle karşılaştırır.
7. **Tur sınırı:** 3 başarısız tur (build, ölçüm ya da görsel) → durur ve sorar.

## Arayüz (`ui/launcher.py`)
Aynı akış tarayıcıda. "Start analysis"ın yanında o koşunun **CAD**'i (Fusion / SolidWorks) ve **ajan modeli** seçilir (varsayılan Ayarlar'dan). Analiz sırasında ilerleme satırı ajanın o anki adımını gösterir ("image-analyst: Read …/on.png (40 s)").

Onay kapısında "Sketch preview" bölümü vardır (aç/kapa düğmesi tarayıcıda saklanır): parçanın üç görünüşlü tel kafesi.
- **Vurgulama:** tablo satırının üstüne gelince yalnızca o değerin ölçüsü turuncu görünür, etiketi görünüşün dışında durur. Birlikte yanan etiketler ayrı satıra (gerekirse görünüşün öbür yanına) yazılır. Ölçüde doğrudan geçmeyen bir değer, onu kullanan en yakın türetilmiş ölçüyü gösterir. Desen sayısı gibi uzunluk olmayan değerler ilgili feature'ın çizgilerini yakar. Fillet, pah ve draft değeri kenar/yüz noktalarında halkayla gösterilir.
- **Sabitleme:** satıra tıklayınca vurgu sabit kalır (yeniden tıklama ya da Esc bırakır); çizim kaydırırken üstte durur.
- **Canlı yenileme:** tabloda değer değişince çizim yenilenir; türetilmiş değişkenlerin hesaplanan değeri tabloda görünür.
- **Kayıt yok:** önizleme spec kaydetmez; kayıt yine onayda yapılır.

**Son model CAD'de açık kalır (11-29):** arayüzün kurduğu son parça CAD'de açık bırakılır; bir sonraki build başlarken önceki belge kapatılır, ama yalnızca siz değiştirmediyseniz. Değiştirdiyseniz belge açık kalır ve ajan ona bir daha dokunmaz (kaydetmek size kalır).

## 4. Çıktılar (`outputs/<parca>/`, üzerine yazılmaz, `_v2`, `_v3`)
`spec*.json` (kaynak gerçek) · `analysis*.md` · `dxf_onizleme*.svg` (DXF yolu) · `<parca>*.f3d/.step` · `views*/` (4 gölgeli + 3 teknik resim) · `report*.md` · `visual_review*.md` · `build_log*.json` (Fusion'sız yeniden doğrulama) · arayüzde ayrıca `kosu_gunlugu.md` (koşu günlüğü) ve `kullanim.jsonl` (ajan çağrısı başına süre, model, token, maliyet, araçlar; yalnızca sonuna eklenir).

## DXF'ten düz plaka
Görsel ajan kullanılmaz; çizim doğrudan okunur.
1. DXF `inputs/<proje>/girdi/` altında (dosya başına bir plaka). Kalınlık çizimde yoktur (README ya da dosya adı).
2. `dxf_to_spec.py <dxf> <parca> --thickness <mm> [--layers A,B] [--thickness-note "…"] [--countersink bottom|top] [--countersink-angle 90]` → `spec`, `analysis` (okuma raporu), `dxf_onizleme`.
3. Rapora ve önizlemeye bakılıp onaylanır. Sorulanlar: modele alınmayan daireler (delikle eş merkezli büyük daire: havşa mı?), birden çok katman, havşanın yüzü ve açısı (`VARSAYIM`).
4. `build_part.py outputs/<parca>/spec{ek}.json --no-expected --edit Plaka_Kalinlik=<x> --export` (SolidWorks için `--cad solidworks`: SLDPRT + STEP + aynı 7 görünüş; part_spec 1.0).

Sonuç: `Dis_Hat_Sketch → Plaka → Bosaltma_Sketch → Bosaltma → Delik_N`; değişkenler `Plaka_Kalinlik`, `Delik_N_Cap`. **Dış hat ve boşaltmalar sabit geometridir**: değiştirmek için çizim düzeltilip spec yeniden üretilir.
Okuyucu hataları: `E_DXF_SIZE` (> 50 MB), `E_DXF_UNITS`, `_OPEN`, `_NO_OUTER`, `_PARSE`, `_BRANCH`, `_MULTI_OUTER`, `_ISLAND`, `_OVERLAP`, `_UNSUPPORTED` (SPLINE, ELLIPSE, POLYLINE, INSERT), `_EXTRUSION`, `_LAYER`; uyarılar `W_DXF_CIRCLE_EXCLUDED`, `W_DXF_UNITS`. Henüz yok: tek dosyada birden çok parça, `/model-part` bağlantısı.

## Montaj
1. Parçalar `build_part.py … --export` ile kurulur (doğrulama geçmeli).
2. Montaj spec'i (`docs/assembly-spec.md`): parçalar `build_log` yoluyla, yerleşim döndürme + öteleme, eşleşmeler `coaxial`/`contact`.
3. `build_assembly.py <montaj.json> --export` → yerleşim hacmi/kutusu/delikleri, eşleşmeler, çakışma, toplam hacim; çıktı `outputs/<montaj>/`.
Örnekler `tests/assembly_cases/iki_plaka_*.json` (hizalı geçer, kaydırılmış `V_MATE_MISALIGNED`, iç içe `V_INTERFERENCE`); gerçek: `outputs/podracer_govde/montaj.json`.

## Kanat (1.2)
Girdi: kanat planı (veterler, yarım açıklık, ok kayması, firar kesmesi) + profil `.dat` (Selig/Lednicer). Profil `fixed_geometry.profiles`'ta, kesitler `airfoil`, gövde `loft`. Doğru cevapla: `compare_to_step.py <log> <cevap> --sections Kok_Kesit=…,Uc_Kesit=… [--body … --body-info]`. Fusion `.f3z` açmaz: içindeki `.f3d` ZIP'ten `outputs/`'a çıkarılır. Örnek `outputs/fvs60_kanat/` (spec_v2).

## Gövde (1.3)
Pürüzsüz gövde (uçak gövdesi, pod, burun konisi): istasyon kesitleri (`section`), burunda teğet nokta uç, çok kesitli loft, kabuk (`inner_loft`). Kurallar `docs/part-spec.md` (1.3).
- Görselden: `/model-part`; image-analyst istasyonları yan ve üst görünüşten, kesit biçimini süperelips üssüyle çıkarır.
- Doğru cevapla: `compare_surface.py <log> <cevap.f3d|olcum.json> [--truth-before Shell2] [--criteria altin|ajan] [--align bbox|none] [--stations 30]`; bizde `shell` öncesi hal ölçülür.
- Ölçülmüş çevreden profil: `specs/sections.from_outline` (uç noktalar kırılma noktası).
- Örnek: Tom Stanton gövdesi, `outputs/tomstanton_govde/spec_v3.json` (altın; 27 kesit; 30 istasyonda sapma ≤ 0.48 mm, alan ±%0.76, hacim −%0.1; kurulum ~8 dk).

## Sınırlar
Tek gövde; görselden okunan parçalarda kör delik, eğik kenar ve yay profili yok (yaylı hat yalnızca DXF'te sabit geometri); PDF teknik resim girdisi yok.
