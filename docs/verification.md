# Doğrulama (verify/)
Builder parçayı kurar ve **yalnızca ham ölçüm** döndürür; karar CAD'den bağımsız `verify/` (saf Python) paketinde verilir. Komutlar CLAUDE.md tablosunda; fikstürler (`tests/verify_cases/*.result.json`) gerçek build'lerin `--save-result` çıktısıdır, builder değişirse yeniden üretilir.

```
build_part.py <spec> → şema → build_spec işi (kur + ham ölçüm) → verify.compare → (--export) export_part → build_log.json + report.md
verify_part.py <build_log | result.json> → aynı doğrulama, Fusion'sız
```

## Builder sonuç şeması (sözleşme; Fusion: `scripts/fusion/build_spec.py`; mm, mm³)
| Alan | İçerik |
|---|---|
| `cad`, `part` | `{name, version}`; spec `part.name` |
| `build` | `{ok, steps, last_ok}`; hatada `error: {code, feature, message, last_ok, traceback}`; `steps[].profile_areas_mm2` |
| `parameters` | `[{name, expression, unit, value, spec_value, ok, source}]` (spec biriminde) |
| `model_parameters` | `[{name, expression, role, value, created_by}]` |
| `unbound_parameters` / `cad_defaults` | değişkene bağlı olmayan sıfırdan farklı model parametreleri / hariç tutulan varsayılanlar (`FUSION_DEFAULTS`) |
| `timeline`, `sketches_fully_constrained` | `[{name, health, message}]`; `{sketch: bool}` |
| `measured` | anlık görüntü `{bodies, timeline_healthy, volume_mm3, bbox, cylinders, cones}` |
| `edit` | `{variable, value, expression, restored_expression, edited, restored}` ya da `null` |

- Silindir grubu (aynı eksen çizgisi + çap): `{axis, at, diameter, concave, coverage, length_mm, faces}`; `coverage` = alan / (2πrL).
- Koni grubu: `{axis, at, angle_deg, max_diameter, min_diameter, length_mm, range_mm, concave, faces}`; içbükey ve eksene hizalı = havşa.
- **Delik** = eksene hizalı + içbükey + `coverage ≥ 0.75` (çeyrek fillet 0.25 ve kanal ucu 0.5 dışarıda). Revolve eksenindeki iç silindir ve iç koni (eğimli iç duvar) delik ya da havşa sayılmaz (`I_REVOLVE_BORE`, `I_REVOLVE_CONE`, 11-28).

## Beklentiler
1. **Spec'ten türetilen** (`verify/expectations.derive`):
   - Delikler: `hole` ve `cut` daireleri + dikdörtgen/tam tur dairesel desen ve ayna kopyaları (zincirler dahil); konum `specs/geometry.py` çerçevesinden; 1.1'de `fixed_points`.
   - Bbox üst sınırı: malzeme ekleyen feature'ların kutularının birleşimi (`fixed_loop` için yay uçları dahil tam kutu; `airfoil` için fit noktaları + `0.01 + 5e-4 × veter`).
   - Feature sırası: spec id'leri timeline'da spec sırasıyla (`<id>_Sketch`, `<id>_Duzlem` araya girebilir).
   - **Loft şişmesi (1.3):** 3+ kesitli ya da nokta uçlu loft'ta (`bbox_exact` False) kutu yalnızca alt sınırdır → aşılırsa `W_BBOX_LOFT_BULGE`.
2. **Spec `checks`:** `volume`, `bbox_min/max`, `holes` (düzenlenmiş halde yeniden hesaplanır). Sabit hat ve havşa hacmi spec'ten türetilmez → `checks.volume` (`dxf_to_spec.py` yazar).
3. **`expected.json`** (yalnızca referans parçalar): hacim formülü (düzenlemede yeniden), sabit bbox ve delik sayıları.

Havşa: büyük ucu deliğin `plane`'i üzerinde (probe_09); kopyalar havşayı taşır. Derinlik ≥ kalınlıkta silindir kalmaz; koninin küçük ucu delik çapına inmiyorsa `V_HOLE_MISSING`.

## Durumlar ve kodlar
Kontroller üç durumda çalışır: `base`, `edit` (beklentiler yeni değerle), `restored`; son ikisinde kod `EDIT` içerir (`V_EDIT_HOLE_MISSING`). `V_` hata (çıkış 1, export yok), `W_` uyarı (OK), `I_` bilgi.

| Kod | Anlamı |
|---|---|
| `V_BUILD` | builder durdu (`build.error`) |
| `V_PARAM_VALUE` | CAD parametresi ≠ spec ya da yok |
| `V_UNBOUND_PARAM` | model parametresi değişkene bağlı değil |
| `V_SKETCH_UNDERDEFINED` | tam tanımlı olmayan sketch |
| `V_ORDER`, `V_TIMELINE`, `V_BODY_COUNT` | spec sırası bozuk; sağlıksız timeline öğesi; gövde sayısı ≠ 1 |
| `V_VOLUME`, `V_BBOX` | `checks`/`expected.json` ile fark (bağıl ±%0.01, ±0.01 mm) |
| `V_MATERIAL` | 1.5: spec'teki malzeme CAD kütüphanesinde adıyla bulunamadı, atanmadı (Fusion'da yakın adlar yazılır); bu durumda `V_MASS` denetlenmez |
| `W_MASS` | 1.5: kütle çizimdeki `checks.mass`'tan (± `mass_tol_rel`, varsayılan %0.5) farklı. UYARI (11-28): kütüphane yoğunluğu çizimdekinden farklı olabilir; kütleyi tutturmak için geometri değiştirilmez |
| `V_MASS` | 1.5: kütle `expected.json mass_g` (test doğrusu) ile farklı |
| `V_HOLE_DEPTH`, `V_HOLE_TIP` | 1.5: kör delik silindir boyu; uç konisi (açı, çap) yok |
| `V_BBOX_EXCEEDS_SPEC` / `W_BBOX_SMALLER_THAN_SPEC` | türetilen sınırın dışında / küçük (bir kesme kenardan almış olabilir; firar kesmesinde beklenir) |
| `W_BBOX_LOFT_BULGE` | loft kesitler arasında şişti (1.3) ya da `to_face` uzunluğu tahminden farklı (1.4; sınır kesin değil) |
| `V_HOLE_MISSING` / `V_HOLE_EXTRA` | beklenen delik yok (eksen, konum, çap ±0.01) / fazla (türetme tamsa) |
| `V_COUNTERSINK_MISSING` / `_EXTRA` | havşa yok (eksen, açı ±0.01°, büyük çap, başladığı yüz) / fazla içbükey koni (delik kenarı pahı yanlış alarm verir) |
| `W_HOLES_PARTIAL` | türetme eksik (açılı dairesel desen, revolve kesme, ekseni eğen desen, eğik düzlemde dairesel kesme); fazla delik değerlendirilmez |
| `W_NO_EDIT_TEST`, `I_NO_VOLUME_CHECK`, `I_REVOLVE_BORE`, `I_REVOLVE_CONE` | düzenleme testi yok; hacim yalnızca raporlandı; revolve eksenindeki iç silindir / koni delik sayılmadı |

## report.md
`outputs/<parca>/report<_vN>.md` (export ekiyle aynı): sonuç, değişkenler (VARSAYIM vurgulu), varsayımlar/belirsizlikler, feature ağacı ve CAD varsayılanları, üç durumun tabloları, delik sayılmayan silindirler, görsel karşılaştırma (girdi görselleri, gölgeli + teknik resim görünüşleri, kontrol listesi — "Sonuç" sütununu verifier doldurur), dosyalar.

## Doğru cevapla karşılaştırma
- **STEP gövdesi** (`compare_to_step.py`, `verify/step_compare.py`; STEP geçici belgeye alınır, kaydedilmeden kapanır): hacim ±%0.1, sıralı kutu boyları ±0.05 mm (yalnızca 90°'nin katı dönmede), çapa göre delik sayısı, (açı, büyük çap) başına havşa sayısı. Kodlar `S_VOLUME`, `S_BBOX`, `S_HOLE_COUNT`, `S_COUNTERSINK_COUNT`.
  - `--sections Sketch=Bilesen,…`: profil alanı ±%0.1 (`S_SECTION_AREA`, `S_SECTION_MISSING`); doğru cevap `.f3d` olabilir, gizli yüzey gövdeleri de ölçülür. `--body-info`: gövde karşılaştırması yalnızca bilgi.
- **Gövde dış yüzeyi** (`compare_surface.py`, `verify/surface_compare.py`): iki gövde aynı istasyonlarda kesilir (`scripts/fusion/measure_sections.py`; `before` ile timeline bir feature'ın öncesine alınır, bizde spec'in `shell` id'si otomatik).
  - İstasyon başına: alan (sıralı çevrenin çokgen alanı; Fusion yüz alanı %0.5'ten çok ayrışırsa not), en, yükseklik, iki yönlü Hausdorff sapması. Bütün gövde: hacim, kutu.
  - Hizalama yalnızca öteleme: `none` aynı koordinat, `bbox` kutu merkezleri.
  - Ölçütler: `altin` alan ±%1, sapma ≤ 0.5 mm (hacim, kutu bilgi); `ajan` hacim ±%5, en/yükseklik ±3 mm, sapma ≤ 4 mm (alan, kutu bilgi).
  - Kodlar `S_SURF_MISSING`, `S_SURF_AREA`, `S_SURF_SIZE`, `S_SURF_DEVIATION`, `S_VOLUME`, `S_BBOX`.
  - Hedef, girdinin gösterdiği hal olmalı. Tom Stanton: hedef `Shell2` öncesi dış yüzey; kabuktan sonraki kesmeler kuyruk güvertesini 6–7.6 mm indirir ve görseller indirilmiş hali gösterir → orada üst çizgi farkı hedef farkıdır (son gövdeye karşı ±1–4 mm; `outputs/tomstanton_kesif/truth_final_sections30.json`).

## Montaj (assembly_spec 1.1 mate'ler; biçim `docs/assembly-spec.md`)
`verify/assembly_compare.verify(plan, result)` iki CAD'de aynı satırları verir. Konumun beklentisi mate çözücüsünün (`specs/mates.py`) matrisidir; dünya ölçümü yapılmaz. Kodların hepsi hata:

| Kod | Ne zaman |
|---|---|
| `V_ASM_BUILD` | kurulamadı (tek başına raporlanır). Builder kodları: `E_ASM_BUILD`, `E_ASM_JOINT` (Fusion: hiçbir joint denemesi planı vermedi), `E_ASM_PLACEMENT` (Fusion: joint sonrası matris plandan farklı), `E_ASM_MATE_REF` (yüz/silindir parçada yok), `E_ASM_PART_OPEN` (SolidWorks: parça zaten açık) |
| `V_TIMELINE` | CAD ağacı sağlıksız (Fusion zaman çizelgesi, `Group…` sayılmaz; SolidWorks What's Wrong) |
| `V_MATE_ERROR` | bir joint (Fusion) ya da mate (SolidWorks `AddMate5` hata durumu ≠ 1) hatalı |
| `V_ASM_UNDERDEFINED` | bileşen tam tanımlı değil (Fusion: grounded ya da sağlıklı rigid joint yok; SolidWorks `GetConstrainedStatus` ≠ 3) |
| `V_PLACEMENT` | CAD'in bileşen matrisi mate çözümünden farklı (döndürme 1e-6, öteleme ±0.01 mm) |
| `V_INTERFERENCE` | iki bileşen iç içe (değen yüzler sayılmaz, < 0.001 mm³ yok sayılır) |
| `V_EDIT_MATES`, `V_EDIT_MOVE` | `edit_test`: değişkenden sonra mate'ler hatalı / bileşen `expect_move` kadar kaymadı ya da geri alınınca plana dönmedi |

- **Spec kodları (`specs/assembly.validate`, CAD'den önce):** `E_SCHEMA`, `E_NAME_FORMAT`, `E_NAME_DUPLICATE`, `E_ASM_PART_FILE` (seçilen CAD'in build_log'u yok ya da başka CAD'in), `E_ASM_PART_NOT_VERIFIED`, `E_ASM_REF`, `E_ASM_FIXED`, `E_ASM_MATE_REF` (silindir parçanın ölçümünde yok / nokta kutunun dışında), `E_ASM_EDIT`, `E_ASM_CAD` (1.0 yalnızca Fusion).
- **Çözücü kodları:** `E_ASM_UNDERDEFINED`, `E_ASM_MATE_CONFLICT`, `E_ASM_MATE_AMBIGUOUS`; uyarılar `W_ASM_REDUNDANT_MATE`, `W_UNUSED_PART`. Geçersiz spec de `SONUÇ:` satırı yazar (regresyon kodları okur).

### Montaj 1.0 (eski kayıtlar, yalnızca Fusion)
Her yerleşimin beklentisi parçanın kendi doğrulanmış ölçümünün `world = R · local + t` ile taşınmasıdır (hacim aynı; kutu köşeleri ve delik eksenleri dönüştürülür). Toleranslar parçadakiyle aynı; çakışma < 0.001 mm³ yok sayılır. Kodların hepsi hata:

| Kod | Ne zaman |
|---|---|
| `V_ASM_BUILD` | kurulamadı (tek başına raporlanır); builder kodları `E_ASM_BUILD`, `E_ASM_PLACEMENT` (occurrence `computeAll` sonrası plandaki matriste değil) |
| `V_TIMELINE` | grup olmayan öğe sağlıksız (`Group…` sayılmaz) |
| `V_PLACEMENT_MISSING` / `_VOLUME` / `_BBOX` / `_HOLES` | gövde yok / hacim farklı / dünya kutusu farklı / delik eksik-fazla (90°'nin katı olmayan dönmede kontrol edilmez) |
| `V_MATE_MISALIGNED` | `coaxial`: Ø`diameter_a` deliklerden `count`'tan azı eş eksenli; `contact`: kutular değmiyor (> 0.01 mm) ya da örtüşmüyor |
| `V_INTERFERENCE`, `V_ASM_VOLUME` | iki yerleşim iç içe (çift başına analiz, değen yüzler sayılmaz); toplam hacim ≠ parçaların toplamı |

- Spec kodları (`specs/assembly.validate`): `E_SCHEMA`, `E_NAME_FORMAT`, `E_NAME_DUPLICATE`, `E_ASM_PART_FILE`, `E_ASM_PART_NOT_VERIFIED`, `E_ASM_REF`, `E_ASM_MATE_HOLES`; uyarı `W_ASM_ROTATION`, `W_UNUSED_PART`, `W_NO_MATES`.
- STEP montajıyla (`compare_assembly_to_step.py [--up z|y]`): her yerleşim aynı dünya kutusu (±0.05) ve hacimdeki (±%0.1) STEP gövdesiyle eşlenir, sonra delik konumları; `S_ASM_PLACEMENT`, `S_ASM_HOLES`; eşlenmeyen STEP gövdeleri bilgi.

## Sınırlar
- Hacim genel olarak spec'ten hesaplanmaz (yalnızca `checks.volume` / `expected.json`).
- Malzeme sınırını kesen delik kısmi silindirdir (`coverage < 0.75`) ve "eksik" görünür. Kapsama yüzlerin eksen üzerindeki aralıklarının birleşimiyle hesaplanır: boşlukla bölünen delik (çatal bacakları) tam delik sayılır (11-23).
- Teknik resimde gizli silindir siluetleri çizilmez; delik yalnızca kendi eksenine bakan görünüşte görülür.
- Tek gövde (MVP).
