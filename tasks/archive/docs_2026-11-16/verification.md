# Doğrulama (verify/)

Builder (Fusion, ileride SolidWorks) parçayı kurar ve **yalnızca ham ölçüm** döndürür. Karar CAD'den bağımsız
`verify/` paketinde (saf Python, venv) verilir. Böylece her builder aynı kontrollerden geçer.

```
build_part.py <spec> → doğrula (şema) → build_spec işi (kur + ham ölçüm) → verify.compare → (--export) export_part işi
                                                                                         → build_log.json + report.md
verify_part.py <build_log.json | *.result.json>  → aynı doğrulama, Fusion olmadan
```

## Builder sonuç şeması (sözleşme)
Her builder bu sözlüğü döndürmelidir (Fusion: `scripts/fusion/build_spec.py`). Uzunluklar mm, hacim mm³.

| Alan | İçerik |
|---|---|
| `cad` | `{name, version}` |
| `part` | spec `part.name` |
| `build` | `{ok, steps, last_ok}`; hata varsa `error: {code, feature, message, last_ok, traceback}` |
| `parameters` | `[{name, expression, unit, value, spec_value, ok, source}]` — `value` spec biriminde (mm/deg/adet) |
| `model_parameters` | CAD'in tüm model parametreleri `[{name, expression, role, value, created_by}]` |
| `unbound_parameters` | Değişkene bağlı olmayan ve sıfır olmayan model parametreleri (CAD'in bilinen varsayılan ayarları hariç) |
| `cad_defaults` | Hariç tutulan varsayılan ayarlar (Fusion: `builder.FUSION_DEFAULTS`) |
| `timeline` | `[{name, health, message}]`; sağlıklı = `HealthyFeatureHealthState` |
| `sketches_fully_constrained` | `{sketch adı: bool}` |
| `measured` | Anlık görüntü (aşağıda) |
| `edit` | `{variable, value, expression, restored_expression, edited: <görüntü>, restored: <görüntü>}` veya `null` |

Anlık görüntü: `{bodies, timeline_healthy, volume_mm3, bbox: {min, max}, cylinders: [...], cones: [...]}`.
Silindir grubu (aynı eksen çizgisi + çap; bir delik iki yarım yüz olabilir):
`{axis: "X"|"Y"|"Z"|null, at: {eksene dik iki koordinat}, diameter, concave: bool|"mixed", coverage, length_mm, faces}`.
- `concave`: yüzün dış normali eksene doğru (delik, iç köşe fillet'i).
- `coverage` = toplam alan / (2π·r·L), L eksen boyunca uzunluk. 1 = tam tur, 0.25 = çeyrek fillet.

Koni grubu (havşa, yuvarlak kenar pahı): `{axis, at, angle_deg, max_diameter, min_diameter, length_mm, range_mm, concave, faces}`.
- `angle_deg`: tepe açısı. `range_mm`: eksen boyunca [en küçük, en büyük] koordinat; havşanın hangi yüzde açıldığını gösterir.
- İçbükey ve eksene hizalı koni = havşa. Dış pahlar dışbükeydir.

## Beklentiler
1. **Spec'ten türetilen** (`verify/expectations.derive`, her zaman):
   - **Delikler.** Kaynaklar `hole` feature'ları ve `cut` extrude'lardaki daireler. Bunlara `pattern_rectangular`, tam tur `pattern_circular` ve `mirror` kopyaları eklenir (zincirler dahil). Konumlar spec düzlem çerçevesinden (`specs/geometry.py`) hesaplanır.
   - **Bbox üst sınırı.** Malzeme ekleyen feature'ların (new_body/join extrude, revolve ve bunların desen/ayna kopyaları) kutularının birleşimi. Kesme, fillet ve pah malzemeyi bu kutunun dışına çıkaramaz.
   - **Feature sırası.** Spec id'leri timeline'da spec sırasıyla geçmeli. Builder'ın yardımcı öğeleri (`<id>_Sketch`, `<id>_Duzlem`) araya girebilir.
   - **Sabit geometri (part_spec 1.1).** `fixed_points` kullanan deliklerin konumları `fixed_geometry.points`'ten alınır. `fixed_loop` içeren sketch'lerin kutusu hattın tam kutusudur (yay uçları dahil). Sabit hatların alanı spec'ten türetilmez; hacmi `checks.volume` kontrol eder (`dxf_to_spec.py` her zaman yazar).
2. **Spec `checks`**: `volume`, `bbox_min`/`bbox_max`, `holes` (ifadeler; düzenlenmiş halde yeni değerlerle yeniden hesaplanır).
3. **Testlerin `expected.json`'ı** (yalnızca referans parçalar): hacim formülü, bbox ve delik sayıları.
   - Bbox ve delikler sabit sayılardır; düzenlenmiş halde kullanılmaz.
   - Hacim formülü düzenlenmiş halde yeni değerlerle yeniden hesaplanır.

Bir silindir grubu ancak şu üç koşulu birlikte sağlıyorsa **delik** sayılır:
- eksene hizalı
- içbükey
- `coverage ≥ 0.75`

Bu eşik çeyrek fillet'leri (0.25) ve kanal uçlarını (0.5) dışarıda bırakır; birbirini kesen deliklere de pay bırakır. Revolve ekseni üzerindeki iç silindirler (ör. boru iç çapı) fazla delik sayılmaz (`I_REVOLVE_BORE`).

## Durumlar ve kodlar
Aynı kontroller üç durumda çalışır:
- **kurulan parça** (`base`)
- **düzenlenmiş hal** (`edit`): beklentiler yeni değerle yeniden türetilir
- **geri alınmış hal** (`restored`)

Düzenlenmiş ve geri alınmış hallerde kodlar `EDIT` içerir (ör. `V_HOLE_MISSING` → `V_EDIT_HOLE_MISSING`).
Önem dereceleri:
- `V_…` hata: çıkış kodu 1, export yapılmaz
- `W_…` uyarı: sonuç yine OK
- `I_…` bilgi

| Kod | Önem | Anlamı |
|---|---|---|
| `V_BUILD` | hata | Builder durdu (feature hatası); ayrıntı `build.error` |
| `V_PARAM_VALUE` | hata | CAD parametresi ≠ spec değeri (veya CAD'de yok) |
| `V_UNBOUND_PARAM` | hata | Bir model parametresi değişkene bağlı değil (çıplak sayı) |
| `V_SKETCH_UNDERDEFINED` | hata | Tam tanımlı olmayan sketch |
| `V_ORDER` | hata | Spec id'leri timeline'da spec sırasıyla değil |
| `V_TIMELINE` | hata | Timeline'da sağlıksız öğe |
| `V_BODY_COUNT` | hata | Gövde sayısı 1 değil |
| `V_VOLUME` | hata | Hacim ≠ `checks.volume` / `expected.json` (bağıl ±%0.01) |
| `V_BBOX` | hata | Bbox ≠ `checks` / `expected.json` (±0.01 mm) |
| `V_BBOX_EXCEEDS_SPEC` | hata | Bbox, spec'ten türetilen üst sınırın dışında |
| `W_BBOX_SMALLER_THAN_SPEC` | uyarı | Bbox sınırdan küçük (bir kesme kenardan almış olabilir) |
| `V_HOLE_MISSING` | hata | Beklenen delik yok (eksen, konum, çap ±0.01 mm) |
| `V_HOLE_EXTRA` | hata | Spec'te olmayan delik (yalnızca türetme tamsa) |
| `V_COUNTERSINK_MISSING` | hata | Beklenen havşa yok: aynı eksen çizgisi, açı (±0.01°), büyük çap ve büyük ucu deliğin başladığı yüzde olan içbükey koni bulunamadı |
| `V_COUNTERSINK_EXTRA` | hata | Spec'te olmayan içbükey koni (yalnızca delik türetmesi tamsa). Not: bir deliğin kenarına pah kırmak da içbükey koni üretir; spec böyle bir pah içerirse bu kod yanlış alarm verir |
| `W_HOLES_PARTIAL` | uyarı | Delik türetmesi eksik: açılı dairesel desen, revolve kesme, ekseni eğen desen. Fazla delik değerlendirilmez |
| `W_NO_EDIT_TEST` | uyarı | Düzenleme testi yapılmadı |
| `I_NO_VOLUME_CHECK` | bilgi | Hacim beklentisi yok; hacim yalnızca raporlanır |
| `I_REVOLVE_BORE` | bilgi | Revolve eksenindeki iç silindir delik sayılmadı |

## report.md
`outputs/<parca>/report<_vN>.md`, export setiyle aynı ek. İçeriği:
- sonuç, değişkenler (VARSAYIM vurgulu), varsayımlar ve belirsizlikler
- feature ağacı ve CAD'in varsayılan ayarları
- üç durumun doğrulama tabloları ve delik sayılmayan silindirler
- görsel karşılaştırma: spec `inputs` görselleri, gölgeli ve teknik resim tarzı görünüşler, kontrol listesi
- dosyalar

Kontrol listesinin "Sonuç" sütununu Faz 4'teki verifier ajanı doldurur.

## Profil kesitleri ve loft (1.2)
- Loft'un malzeme kutusu iki kesitin kutularının birleşimidir (iki kesitli düz loft'ta her nokta kesitler arasında doğrusal gider, uç değerler kesitlerdedir).
- Kesit kutusu profil fit noktalarından hesaplanır. Spline noktaların biraz dışına taşabildiği için türetilen sınırın toleransı `0.01 mm + 5e-4 × veter` olur (`specs.airfoil.spline_margin`; probe_12: 200 mm'de 0.0105 mm).
- Builder her sketch'in profil alanlarını kaydeder (`build.steps[].profile_areas_mm2`, ölçeklemeden sonra). Doğru cevapla karşılaştırma: `compare_to_step.py … --sections Sketch=Bilesen,…` (±%0.1; `S_SECTION_AREA`, `S_SECTION_MISSING`). Doğru cevap `.f3d` olabilir; gizli yüzey gövdeleri de ölçülür.
- `--body-info`: gövde karşılaştırması yalnızca bilgi olarak yazılır (doğru cevaptaki gövde spec'in bilerek dışarıda bıraktığı ayrıntıları taşıyorsa).
- Bir kesme (ör. firar kesmesi) parçayı türetilen kutudan kısaltır: `W_BBOX_SMALLER_THAN_SPEC` beklenen bir uyarıdır.

## Havşa (1.1)
- Beklenen havşa, deliğin `plane`'i üzerinde açılır (probe_09): büyük ucunun eksen koordinatı deliğin başlangıç noktasınınkidir. Desen ve ayna kopyaları havşayı taşır; düz bir deliğin üstüne düşen havşalı kopya o deliği havşalı yapar.
- Havşa derinliği plaka kalınlığına eşit ya da büyükse delikte silindir kalmaz. Delik, koninin küçük ucu delik çapına iniyorsa var sayılır; inmiyorsa (`min_diameter` > delik çapı) `V_HOLE_MISSING`.
- Havşa hacmi spec'ten türetilmez; `checks.volume` içinde olmalıdır (`dxf_to_spec.py --countersink` yazar).

## STEP ile karşılaştırma
`scripts/compare_to_step.py <build_log.json> <model.step | olcum.json> [--body AD] [--save-measure PATH]`: kurulan parçayı başkasının çizdiği bir STEP gövdesiyle konumdan ve yönden bağımsız karşılaştırır (`verify/step_compare.py`). STEP, köprünün açtığı geçici belgeye içe aktarılır ve kaydedilmeden kapatılır (`scripts/fusion/measure_step.py`).
- Karşılaştırılanlar: hacim (bağıl ±%0.1), küçükten büyüğe sıralı kutu boyları (±0.05 mm), çapa göre delik sayıları, (açı, büyük çap) başına havşa sayısı. Toleranslar bağımsız iki CAD modeli için gevşek tutuldu.
- Kodlar: `S_VOLUME`, `S_BBOX`, `S_HOLE_COUNT`, `S_COUNTERSINK_COUNT`.
- Sınır: kutu boyları yalnızca iki model eksenlere aynı biçimde hizalıysa (90°'nin katları dışında dönme yoksa) karşılaştırılabilir. Delik konumları karşılaştırılmaz.

## Gövde dış yüzeyi (1.3)
- **Kutu:** 3+ kesitli ya da nokta uçlu loft kesitlerin arasında şişebilir. Türetilen sınır (kesitlerin kutularının birleşimi) yalnızca alt sınırdır; aşılması `W_BBOX_LOFT_BULGE` uyarısıdır, hata değil.
- **Doğru cevapla karşılaştırma:** `scripts/compare_surface.py` + `verify/surface_compare.py`.
  - **Kesme:** iki gövde aynı istasyonlarda kesilir (`scripts/fusion/measure_sections.py`: `planeIntersection` → teli zincirleyen sıralı çevre; isteğe bağlı olarak timeline bir feature'ın öncesine alınır, ör. `Shell2`).
  - **Her istasyonda:**
    - alan, iki tarafta da sıralı çevrenin çokgen alanı;
    - en ve yükseklik;
    - çevre sapması (iki yönlü Hausdorff, nokta–kenar).
  - **Bütün gövde:** hacim, kutu boyları.
  - Fusion'ın yüz alanı bilgi olarak tutulur; çevreden %0.5'ten fazla ayrışırsa ölçüm notu düşülür. Doğru cevabın bir istasyonunda %1.14 ayrıştı (T-spline yüz sınırı).
  - **Ölçüt profilleri:**

    | Profil | Ölçüt | Bilgi |
    |---|---|---|
    | `altin` | alan ±%1, sapma ≤ 0.5 mm | hacim, kutu |
    | `ajan` | hacim ±%5, en ve yükseklik ±3 mm, sapma ≤ 4 mm | alan, kutu |

  - **Kodlar:** `S_SURF_MISSING`, `S_SURF_AREA`, `S_SURF_SIZE`, `S_SURF_DEVIATION`, `S_VOLUME`, `S_BBOX`.
  - **Hizalama:** yalnızca öteleme. `none` aynı koordinat; `bbox` kutu merkezleri.

## Montaj (assembly_spec 1.0)
`verify/assembly_compare.verify(plan, result)`: Fusion işi `build_assembly`'nin ham sonucunu plana göre yargılar. Spec biçimi `docs/assembly-spec.md`'de.
- **Beklenti:** her yerleşim için parçanın kendi doğrulanmış ölçümü (`build_log` → `result.measured`), yerleşimin dönüşümüyle (`world = R · local + t`) taşınır. Bu dönüşüm katı olduğu için hacim aynı kalır; kutunun 8 köşesi ve deliklerin eksen noktaları da dönüştürülür.
- **Toleranslar:** parça build'leriyle aynı: uzunluk ±0.01 mm, hacim bağıl ±%0.01. Çakışma hacmi 0.001 mm³'ün altındaysa yok sayılır.
- **Kodlar** (hepsi hata):

| Kod | Ne zaman |
|---|---|
| `V_ASM_BUILD` | Montaj kurulamadı. Tek başına raporlanır; eksik yerleşim ve eşleşme zinciri üretilmez. Builder kodları: `E_ASM_BUILD`, `E_ASM_PLACEMENT` (occurrence `computeAll` sonrasında plandaki matriste değil). |
| `V_TIMELINE` | Grup olmayan bir timeline öğesi sağlıksız. İçe almanın `Group…` öğeleri `Unknown` sağlık durumu verir ve sayılmaz. |
| `V_PLACEMENT_MISSING` | Yerleşimin gövdesi yok. |
| `V_PLACEMENT_VOLUME` | Yerleşimin hacmi parçanın hacminden farklı. |
| `V_PLACEMENT_BBOX` | Dünya kutusu beklenenden farklı (yanlış konum ya da döndürme). |
| `V_PLACEMENT_HOLES` | Dünya koordinatında eksik ya da fazla delik. Döndürme 90°'nin katı değilse kontrol edilmez (not düşülür). |
| `V_MATE_MISALIGNED` | `coaxial`: Ø`diameter_a` deliklerden `count`'tan azı, b'nin Ø`diameter_b` bir deliğiyle eş eksenli. `contact`: kutular eksen boyunca değmiyor (aralık > 0.01 mm) ya da izdüşümleri örtüşmüyor. |
| `V_INTERFERENCE` | İki yerleşim iç içe. Çakışma analizi her yerleşim çifti için ayrı çalışır; değen yüzler sayılmaz. |
| `V_ASM_VOLUME` | Toplam hacim, parça hacimlerinin toplamından farklı. |

- **Spec kodları** (`specs/assembly.validate`):
  - Hata: `E_SCHEMA`, `E_NAME_FORMAT`, `E_NAME_DUPLICATE`, `E_ASM_PART_FILE` (build_log ya da f3d yok, ya da proje dışında), `E_ASM_PART_NOT_VERIFIED`, `E_ASM_REF`, `E_ASM_MATE_HOLES` (parçada istenen çapta yeterli delik yok).
  - Uyarı: `W_ASM_ROTATION`, `W_UNUSED_PART`, `W_NO_MATES`.
- **Doğru cevap montajıyla karşılaştırma:** `scripts/compare_assembly_to_step.py <build_log | --save-result kaydı> <step | ölçüm.json> [--up z|y]` (`verify/assembly_compare.compare_to_step`).
  - Her yerleşim, aynı dünya kutusu (±0.05 mm) ve hacimdeki (±%0.1) bir STEP gövdesiyle eşlenir; sonra delik konumları karşılaştırılır.
  - STEP'in yukarı ekseni +Y'ye çevrilir.
  - Kodlar: `S_ASM_PLACEMENT` (eşlenecek gövde yok; en yakını gösterilir), `S_ASM_HOLES`.
  - Montajda karşılığı olmayan STEP gövdeleri (ör. pod) bilgi olarak yazılır.
- **Fusion bulguları** (probe_10, probe_19; `docs/environment.md` "Montaj"):
  - Konumlar `transform2` ile verilir ve hemen ardından snapshot alınır.
  - `addExistingComponent` birim matrisle kaynağın konumunu kopyalar.
  - Çakışma gövdesinin hacmi `body.volume` ile okunur.

## Sınırlar
- Sabit dış hat (1.1) spec'te CAD'dekinden büyükse türetilen sınır yalnızca uyarı verir (`W_BBOX_SMALLER_THAN_SPEC`); hatayı `checks.bbox` ve `checks.volume` yakalar.
- Hacim spec'ten genel olarak hesaplanmaz; yalnızca `checks.volume` veya `expected.json` varsa kontrol edilir.
- Malzeme sınırını kesen delik kısmi silindir olur (`coverage < 0.75`) ve "eksik" görünür.
- Teknik resim görünüşlerinde gizli silindir siluetleri çizilmez (Fusion stilinin sınırı). Bir delik yalnızca kendi eksenine bakan görünüşte (daire olarak) görülür.
- Tek gövde (MVP).

## Komutlar
```
.venv/Scripts/python.exe scripts/build_part.py <spec.json> [--no-expected] [--edit Degisken=deger] [--export] [--save-result PATH]
.venv/Scripts/python.exe scripts/verify_part.py <build_log.json | result.json> [--no-expected] [--report-out PATH]
.venv/Scripts/python.exe scripts/build_assembly.py <montaj.json> [--export] [--save-result PATH]   # tests/test_assembly.py
.venv/Scripts/python.exe -m unittest discover -s tests -v      # tests/test_verify.py: türetme, 18 bozma, rapor
```
Test fikstürleri (`tests/verify_cases/*.result.json`) gerçek Fusion build'lerinin ham sonuçlarıdır (`--save-result`). Builder değişirse yeniden üretilmelidir.
