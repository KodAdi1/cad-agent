# İş akışı: görseller + ölçüler → parametrik parça

## 1. Girdiyi hazırlayın
`inputs/<parca>/` klasörü oluşturun. `<parca>` ASCII küçük harf ve alt çizgi olmalı (ör. `motor_braketi`). Klasöre şunları koyun:
- **Görseller** (`.png` / `.jpg`): teknik resim (ön/üst/yan görünüşler) veya parçanın fotoğrafları. Ne kadar çok görünüş, o kadar az varsayım.
- **Ölçüler** (`olculer.md` veya `olculer.txt`): serbest metin, mm cinsinden. Örnek:
  ```
  - Dikdörtgen plaka 120 × 80 mm, kalınlık 10 mm; zemine yatay oturur.
  - 4 adet M8 geçiş deliği (Ø9), merkezleri kenarlardan 15 mm içeride.
  - Köşeler R5 yuvarlatılmış.
  - Görseller: on.png ön görünüş, ust.png üst görünüş.
  ```
  Bilmediğiniz ölçüyü yazmayın. Ajan bunu `VARSAYIM` olarak işaretler ve onay kapısında size sorar.

Sistem `inputs/` klasörüne hiçbir zaman yazmaz.

## 2. Fusion'ı açın
Fusion'ı açın ve **Utilities › Add-Ins › CadAgentBridge › Run** yapın. Açık bir diyalog kalmamalı; özellikle "Server Verification" penceresi köprüyü bekletir.
SolidWorks lisansı geldiğinde aynı akış SolidWorks builder ile de çalışacak (Faz 2-SW).

## 3. Komutu çalıştırın
Claude Code'un sohbet kutusuna şunu yazın (terminale değil; PowerShell bu komutu tanımaz):
```
/model-part <parca>
/model-part <parca> <baska_bir_girdi_klasoru>
```
Komut yalnızca siz yazınca çalışır; Claude kendiliğinden başlatamaz. Her Python komutu için onayınız istenir.

## 4. Neler olur
1. **Analiz** — `image-analyst` ajanı (salt okunur) görselleri ve ölçüleri okur, bir spec taslağı çıkarır.
2. **Doğrulama ve kayıt** — spec `outputs/<parca>/spec.json` olarak kaydedilir (sonraki sürümler `spec_v2.json`…). Ajanın notları `analysis*.md` dosyasına yazılır.
3. **Onay kapısı** — değişken tablosu gösterilir: her ölçü, kaynağı (verildi / görselden / VARSAYIM / türetildi), belirsizlikler.
   - Her VARSAYIM ve belirsizlik için size sorulur.
   - "Onayla ve kur" demeden hiçbir şey kurulmaz.
   - Düzeltirseniz yeni bir spec sürümü oluşur ve kapı yeniden gösterilir.
4. **Kurma** — Fusion'da sıfırdan, düzenlenebilir feature ağacıyla kurulur. Her ölçü bir kullanıcı parametresidir (Change Parameters).
5. **Ölçüm doğrulaması** — hacim, dış ölçüler, delikler ve düzenleme testi spec'ten türetilen beklentilerle karşılaştırılır (`docs/verification.md`).
6. **Görsel doğrulama** — `verifier` ajanı (salt okunur) görsellerinizi CAD görünüşleriyle karşılaştırır, rapordaki kontrol listesini doldurur.
7. **Tur sınırı** — kurma, ölçüm veya görsel karşılaştırma 3 kez başarısız olursa sistem durur, özetler ve size sorar.

## 5. Çıktılar (`outputs/<parca>/`)
| Dosya | İçerik |
|---|---|
| `spec*.json` | Onaylanan parça tarifi (kaynak gerçek; aynı spec → aynı model) |
| `analysis*.md` | Ajanın görsel bulguları ve notları (DXF yolunda: okuma raporu) |
| `dxf_onizleme*.svg` | DXF yolunda: okunan dış hat, boşaltmalar ve delik grupları |
| `<parca>*.f3d`, `<parca>*.step` | Fusion arşivi ve STEP |
| `views*/` | 4 gölgeli + 3 teknik resim tarzı görünüş |
| `report*.md` | Değişkenler, varsayımlar, feature ağacı, doğrulama tabloları, görsel karşılaştırma |
| `visual_review*.md` | Görsel karşılaştırmanın sonucu |
| `build_log*.json` | Ham ölçümler + doğrulama (Fusion olmadan yeniden doğrulamak için: `scripts/verify_part.py`) |

Hiçbir dosyanın üzerine yazılmaz. Yeni denemeler `_v2`, `_v3` ekleriyle kaydedilir.

## DXF'ten düz plaka (görsel yerine kesim çizimi)
Karbon plaka gibi düz parçalar ölçülü resimle değil, kesim çizimiyle (DXF) paylaşılır. Bu yolda görsel okuyan ajan kullanılmaz; çizim doğrudan okunur.

1. DXF'i `inputs/<proje>/girdi/` altına koyun (bir dosya = bir plaka). Kalınlık çizimde yazmaz; README'den ya da dosya adından alınır.
2. Çevirin ve kaydedin:
   ```
   .venv/Scripts/python.exe scripts/dxf_to_spec.py <dxf> <parca> --thickness <mm> [--layers A,B] [--thickness-note "..."]
   ```
   Yazılanlar: `outputs/<parca>/spec{ek}.json`, `analysis{ek}.md` (okuma raporu), `dxf_onizleme{ek}.svg` (okunan şeklin önizlemesi).
3. Okuma raporuna ve önizlemeye bakın, onaylayın. Soru olarak gelenler: modele alınmayan daireler (ör. deliklerle eş merkezli büyük daireler: havşa ya da işaret) ve birden çok katman.
4. Kurun: `scripts/build_part.py outputs/<parca>/spec{ek}.json --no-expected --edit Plaka_Kalinlik=<x> --export`.

Ne elde edilir:
- Feature ağacı: `Dis_Hat_Sketch` → `Plaka` → `Bosaltma_Sketch` → `Bosaltma` → `Delik_1`, `Delik_2`, … (çapa göre gruplanmış delikler).
- Değişkenler: `Plaka_Kalinlik` ve her delik grubunun çapı (`Delik_N_Cap`).
- **Dış hat ve boşaltmalar sabit geometridir**; değişkenlerle değişmez. Hattı değiştirmek için çizim düzeltilir ve spec yeniden üretilir.
- Doğrulama: hacim = (dış hat alanı − boşaltmalar − delikler) × kalınlık, sınır kutusu, her deliğin konumu ve çapı, düzenleme testi.

Okuyucunun durduğu durumlar (spec üretilmez): birim mm değil (`E_DXF_UNITS`), açık hat (`E_DXF_OPEN`), kapalı dış hat yok (`E_DXF_NO_OUTER`), bozuk dosya (`E_DXF_PARSE`), dallanan hat (`E_DXF_BRANCH`), birden çok dış hat (`E_DXF_MULTI_OUTER`; dosyada birden çok parça var), boşaltma içinde ada (`E_DXF_ISLAND`), kesişen delik ya da hat (`E_DXF_OVERLAP`), okunamayan eğri tipi (`E_DXF_UNSUPPORTED`: SPLINE, ELLIPSE, POLYLINE, INSERT), XY dışındaki çizim düzlemi (`E_DXF_EXTRUSION`), olmayan katman (`E_DXF_LAYER`). Uyarılar: `W_DXF_CIRCLE_EXCLUDED`, `W_DXF_UNITS`.

Havşa: `--countersink bottom|top` ile delikle eş merkezli büyük daireler havşa olur (yüzdeki çap DXF'ten, açı `--countersink-angle`, varsayılan 90°, `VARSAYIM`). Hangi yüzde açıldığı ve açısı DXF'te yazmaz; onay kapısında sorulur. Seçenek verilmezse bu daireler modele alınmaz ve soru olarak raporlanır.

Doğru cevap olarak bir STEP varsa (ör. `inputs/<proje>/cevap/`): `scripts/compare_to_step.py outputs/<parca>/build_log.json <step> --body <bileşen adı>` (`docs/verification.md`).

Henüz yok: tek dosyada birden çok parça (ör. Source One), `/model-part` komutuna bağlama.

## Montaj (assembly_spec 1.0)
1. Her parça kurulup export edilir: `build_part.py <spec> --no-expected --export` (doğrulama geçmeli).
2. Montaj spec'i yazılır (`docs/assembly-spec.md`).
   - Parçalar `build_log` yollarıyla verilir; yerleşimler döndürme + öteleme (mm, derece).
   - Eşleşmeler `coaxial` (delikler) ve `contact` (yüzler) ile tanımlanır.
3. `build_assembly.py <montaj.json> --export`: içe alır, konumlar, ölçer. Kontroller:
   - her yerleşimin hacmi, kutusu ve delikleri;
   - eşleşmeler;
   - çakışma;
   - toplam hacim.

   Çıktı `outputs/<montaj>/` altına yazılır (f3d, STEP, görünüşler, rapor).

Örnekler: `tests/assembly_cases/iki_plaka_*.json`. Hizalı olan geçer, kaydırılmış olan `V_MATE_MISALIGNED`, iç içe olan `V_INTERFERENCE` verir.

## Kanat (profil + loft, 1.2)
Girdi: ölçülü kanat planı (veterler, yarım açıklık, ok kayması, firar kesmesi) ve profil koordinatları (`.dat`, Selig ya da Lednicer). Spec'te profil noktaları `fixed_geometry.profiles` altında durur; kesitler `airfoil` öğeleri, gövde `loft`. Kurma ve doğrulama `build_part.py` ile. Doğru cevap varsa: `compare_to_step.py <build_log> <cevap.f3d|step> --sections Kok_Kesit=…,Uc_Kesit=… [--body … --body-info]`.
Fusion `.f3z` arşivini açmaz; içindeki `.f3d` tasarımları ZIP'ten çıkarılıp kullanılır (outputs/ altına).
Örnek: FVS60 kanadı, `outputs/fvs60_kanat/` (spec_v2, report_v2). Henüz yok: burulma, gövde (pod), birden çok kesitli loft, `/model-part` ile ajan sınaması.

## Gövde (kesitler + loft + kabuk, 1.3)
Pürüzsüz gövdeler için (uçak gövdesi, pod, burun konisi): istasyon kesitleri (`section`: süperelips ya da ölçülmüş profil), burunda teğet nokta uç, çok kesitli loft, kabuk. Kurallar `docs/part-spec.md` "Gövde kesitleri".
- **Görselden (ajan):** `/model-part <parca> <girdi>`. `image-analyst` gövde kalıbıyla istasyonları yan ve üst görünüşlerden, kesit biçimini süperelips üssüyle çıkarır.
- **Doğru cevap varsa** dış yüzey istasyon istasyon karşılaştırılır:
  ```
  .venv/Scripts/python.exe scripts/compare_surface.py <build_log.json> <doğru cevap .f3d | ölçüm.json> \
      [--truth-before Shell2] [--criteria altin|ajan] [--align bbox|none] [--stations 30]
  ```
  - Bizim spec'te `shell` varsa ondan önceki hal ölçülür (dış yüzey).
  - `--align bbox`: kendi koordinatında kurulmuş model, kutu merkezleri çakıştırılır. `none`: aynı koordinat.
- **Doğru cevaptan profil:** `specs/sections.from_outline` ölçülmüş bir çevreden birim profil çıkarır. Uç noktalar kırılma noktasıdır; örnekler gerilmez.
- **Örnek:** Tom Stanton RC uçak gövdesi.
  - `outputs/tomstanton_govde/spec_v3.json`: altın; 27 kesit, 32 nokta. Doğru cevabın T-spline dış yüzeyiyle 30 istasyonda sapma ≤ 0.48 mm, alan ±%0.76, hacim −%0.1.
  - Kurulum yaklaşık 8 dakika sürer.

## Sınırlar (şimdilik)
- Tek gövdeli parçalar.
- Desteklenen geometri:
  - eksene paralel kenarlı profiller, daireler
  - extrude, revolve
  - boydan boya delikler
  - dikdörtgen / dairesel desen, ayna
  - fillet, eşit pah
- Görselden okunan parçalarda kör delik, eğik kenar ve yay profili henüz yok. Ajan bunları belirsizlik olarak bildirir. (Yaylı dış hat yalnızca DXF yolunda, sabit geometri olarak.)
- PDF teknik resim girdisi henüz yok.
