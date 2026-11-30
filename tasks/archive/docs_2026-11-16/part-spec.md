# part_spec 1.0 / 1.1 / 1.2

Görselden üretilen, kullanıcının onayladığı ve builder'ın (Fusion / SolidWorks) sıfırdan model kurduğu CAD'den bağımsız parça tarifi.
Şema: `specs/part_spec.schema.json`. Doğrulama: `.venv/Scripts/python.exe specs/validate_spec.py <spec.json>`.
Örnekler: `tests/reference_parts/*/spec.json`, en küçük örnek `tests/spec_cases/kutu_valid.json`.
1.1, 1.0'a yalnızca sabit geometriyi ekler (aşağıda); 1.0 spec'ler aynen geçerlidir. Örnek: `tests/spec_cases/sabit_plaka_valid.json`.

## Koordinat sistemi ve birimler
- Y yukarı. Front = XY, Top = XZ, Right = YZ (SolidWorks ve Fusion'ın varsayılanı).
- Uzunluk mm, açı derece. Builder CAD'in iç birimine yalnızca kendi units modülüyle çevirir.
- Zemindeki parçalar XZ düzleminde çizilir ve +Y yönünde yükselir.

## Sketch düzlemi çerçeveleri (u, v)
Teknik resim görünüşleriyle aynıdır:

| Düzlem | Görünüş | u | v | Normal |
|---|---|---|---|---|
| XY | Ön | +X | +Y | +Z |
| XZ | Üst | +X | −Z | +Y |
| YZ | Sağ | −Z | +Y | +X |

- `offset` düzlemi: `base` origin düzlemine paralel, normal yönünde `distance` kadar ötelenmiş; çerçevesi `base`'inki.
- `face` düzlemi: `point` noktasını içeren düzlem yüz; `normal` dışa doğru. Çerçeve, normale dik origin düzleminin çerçevesidir (±Y → XZ, ±Z → XY, ±X → YZ). (u, v) orijini, model orijininin o düzleme izdüşümüdür; yani u ve v yine model koordinatlarıdır (ör. XZ çerçevesinde u = x, v = −z).
  - `point` yalnızca düzlemi belirler. Nokta önceki bir kesmenin boşluğuna düşerse (ör. merkez deliğin ortası) builder aynı düzlemde aynı dış normalli en büyük yüzü kullanır. Tercih yine de malzemenin üstündeki bir noktadır.
- `direction`: `normal` düzlem normali yönünde, `reverse` tersi. Üst yüzden aşağı delik: `face` normal `+Y`, `direction: reverse`.

## Değişkenler
- Her anlamlı ölçü bir değişkendir; CAD'de kullanıcı parametresi (Fusion) / global değişken (SolidWorks) olur.
- Ad: ASCII `Kelime_Kelime`, büyük harfle başlar (`Plaka_En`, `Delik_Cap`). Değişken ve feature adları birlikte benzersiz olmalı.
- `unit`: `mm`, `deg` veya `adet`.
- `source` (onay kapısında gösterilir):
  - `verildi`: kullanıcı veya çizim verdi.
  - `gorselden`: görselden ölçüldü veya oranlandı.
  - `VARSAYIM`: bilinmiyor; kullanıcıya sorulmadan kesinleşmez (`W_ASSUMPTIONS`).
  - `turetildi`: `expr` ile başka değişkenlerden hesaplandı (ör. `Plaka_En - 2 * Delik_Kenar`).

## İfadeler
- Ölçü ve konumlar string ifadedir. İzin verilenler: sayılar, değişken adları, `pi`, `+ - * / ( )`, `sqrt`, `sin`, `cos`, `tan` (derece). Bunların dışında hiçbir yapıya izin verilmez.
- Çıplak sayı yasak (`E_BARE_NUMBER`); yalnızca `0` serbest. `Plaka_En / 2 - 10` geçerlidir, `110` geçersizdir.
- Birim kuralları:
  - Uzunluk ve konum alanları `mm` ve `adet` değişkenlerini kullanabilir.
  - Açı alanları `deg` ve `adet` değişkenlerini kullanabilir.
  - Adet alanları yalnızca `adet` değişkenlerini kullanabilir.
  - `sin`/`cos`/`tan` argümanları `deg` olmalı.
- `checks` bölümünde çıplak sayı serbesttir.

## Sabit geometri (1.1)
Bir çizimden (DXF) alınan dış hat ve delik konumları için. Yüzlerce köşe noktası tek tek değişken yapılamaz; bu yüzden sayılar spec'in `fixed_geometry` bölümünde durur ve CAD'de **sabitlenmiş** sketch geometrisi olur.
- "Çıplak sayı yok" kuralı yalnızca `fixed_geometry` içinde uygulanmaz. Kalınlık, delik çapı gibi ölçüler yine değişkendir.
- Sonuç: sabit hat değişkenlerle değişmez. Hattı değiştirmek için kaynak çizim düzeltilir ve spec yeniden üretilir (`scripts/dxf_to_spec.py`).
- `fixed_geometry.source`: kaynak dosya (proje köküne göre), `sha256`, `unit: "mm"`, kullanılan katmanlar.
- `fixed_geometry.loops`: ad → kapalı hat. `start` noktasından başlar; her parça bir önceki bitiş noktasından kendi noktasına gider; son parça `start`'ta biter.
  - `["line", x, y]`: düz parça.
  - `["arc", x, y, bulge]`: yay; `bulge = tan(açı / 4)`, pozitif = saat yönünün tersi (DXF'teki tanım). 1 = yarım daire.
- `fixed_geometry.points`: ad → nokta listesi (delik merkezleri).
- Koordinatlar, kullanıldıkları sketch düzleminin (u, v) çerçevesindedir. `dxf_to_spec.py` plakayı XZ düzlemine koyar: DXF x → X, DXF y → −Z, kalınlık +Y.
- Kullanım: sketch öğesi `{"type": "fixed_loop", "loop": "Dis_Hat"}`; delikte `"positions": {"fixed_points": "Delik_1_Konum"}`.
- Bir sketch'te `fixed_loop` başka öğe tipleriyle karışmaz. Birden çok `fixed_loop` içeren sketch'in ekstrüzyonu bütün hatları birlikte kullanır (boşaltmalar için).
- Ad kuralı değişken adlarıyla aynıdır; `fixed_geometry` adları ayrı bir ad alanıdır.

## Kanat profili ve loft (1.2)
- `fixed_geometry.profiles`: ad → birim veterli profil noktaları `[[x/c, y/c], …]`, Selig sırasıyla (firardan üst yüzey, hücum kenarı, alt yüzey, firar). `.dat` dosyası `specs/airfoil.py` ile okunur; birim veterli bir dosya olduğu gibi kullanılır (kaydırılmaz). Keskin firarlı profilde son nokta (ilkiyle aynı) builder'da atılır, firar kısa bir çizgiyle kapanır.
- `airfoil` sketch öğesi: `{"profile", "chord", "leading_edge": [u, v], "reference_chord"}`. Sketch'te tek başına durur.
  - Builder profili `reference_chord` veterinde çizer; fit noktaları hücum kenarı noktasına göre `Referans * k` ile ölçülür; hücum kenarı noktası `leading_edge`'e ölçülür.
  - Sketch sonra hücum kenarı etrafında `chord / reference_chord` oranında ölçeklenir (feature adı `<sketch>_Olcek`).
  - Neden: Fusion spline'ı her boyutta yeniden uydurur; doğrudan `Chord * k` ile ölçülen kesitler birbirinin tam kopyası olmaz (185 / 322 mm'de alan +%0.23). Ölçekleme ile kesitler tam kopya olur (oran 0.999999998) ve veter değişince kesit ölçeklenir.
  - `reference_chord` parçanın ölçüsü değildir (ör. `Profil_Ref_Veter` = 100 mm); değeri sonucu yalnızca spline uydurma düzeyinde (yaklaşık 1e-6) etkiler.
- `polygon` sketch öğesi: kenarları eksenlere paralel olmak zorunda olmayan kapalı çokgen; her köşe iki ölçüyle konumlanır (ör. eğik firar kesmesi).
- `loft` feature'ı: `{"sections": [sketch, sketch], "operation"}`; iki kesit paralel düzlemlerde ve tek profilli. İki kesitte loft düz yüzeylidir.
- Hacim formülle yazılamıyorsa `checks.volume` konmaz; doğrulama sınır kutusu, kesit alanları ve doğru cevapla karşılaştırma üzerinden yapılır.

## Gövde kesitleri, çok kesitli loft ve kabuk (1.3)
- **Kesit profili** (`specs/sections.py`): birim boyutlu kapalı hat, `[[x, y], …]`, x ve y −0.5…0.5 (en, yükseklik).
  - Saat yönünün tersine, **üst ortadan başlar** (x = 0, y > 0); kapanış noktası tekrarlanmaz; 8–64 nokta.
  - Bütün kesitlerin aynı yerden başlaması loft'un burulmasını önler.
  - İki kaynağı var: `fixed_geometry.sections.<ad>` (nokta listesi; ör. `sections.from_outline` ile ölçülmüş bir çevreden) ya da `{"superellipse": n, "points": 24}`.
  - Süperelips: n = 2 elips, n büyüdükçe köşeli-yuvarlak, 1 ≤ n < 2 baklava benzeri.
- **`section` sketch öğesi:** `{"profile", "center": [u, v], "width", "height"}`. Profil merkez çevresinde en (u) ve yükseklik (v) ile ölçeklenir. Sketch'te tek başına durur.
  - Builder kapalı bir spline çizer; her fit noktası merkezden `width * k` ve `height * k` ile ölçülüdür. En ve yükseklik düzenlenebilir; sketch tam tanımlıdır (probe_21).
  - Kesitlerin birbirinin ölçekli kopyası olması gerekmediği için ölçekleme feature'ı kullanılmaz.
- **`point` sketch öğesi:** `{"at": [u, v]}`. Yalnızca bir loft'un ilk ya da son kesiti olabilir; sketch'te tek başına durur.
- **`loft`, 1.3:** 2–40 kesit.
  - Kesitler paralel düzlemlerde ve düzlemin normali boyunca sıralı (artan ya da azalan).
  - İlk ve son kesit nokta olabilir. `ends: {"start" | "end": "sharp" | "tangent"}` uç koşulunu verir: `tangent` yuvarlak burun, `sharp` sivri uç. Yalnızca nokta kesitte geçerlidir.
  - Üç ve daha fazla kesitli loft kesitlerin arasında **şişebilir**; kutusu kesitlerin kutularının birleşimi değildir (probe_21: 5 kesitte 2.65 mm).
- **`shell`:** `{"thickness", "method"}`. Gövdeyi içe doğru, yüz kaldırmadan kapalı kabuk yapar. Önce bir gövde gerekir.
  - `method: "offset"` (varsayılan): CAD'in kabuk komutu.
  - `method: "inner_loft"`: gövde kesitli bir loft ise, her kesitin eğrisi aynı düzlemde `thickness` kadar içe ötelenir; uç kesitler `thickness` kadar içeri alınır; bu iç loft gövdeden kesilir.
    - Kalınlık kesit düzleminde ölçülür, gövdenin eksene eğik olduğu yerlerde dik kalınlık daha incedir.
    - Fusion'ın kabuğu çok kesitli (27) loft yüzeylerinde başarısız olduğu için gövdelerde bu yöntem kullanılır.
    - `E_SHELL`: gövde kesitli bir loft değil ya da bir kesit 2 × kalınlıktan küçük.
- **Eksen kuralı (gövde):** boy +Z (burun +Z), yukarı +Y; kesitler XY'ye paralel öteleme düzlemlerinde.

## Feature'lar
Sıra: temel gövde → ek gövdeler → kesmeler → delikler → desen/ayna → fillet/pah (en sonda). İlk katı feature `new_body` olmalı; MVP tek gövde.

| Tip | Not |
|---|---|
| `sketch` | Entity'ler: `rectangle_center`, `rectangle_corner` (en küçük köşe), `circle`, `polyline_closed`, `fixed_loop` (1.1). `polyline_closed` kenarları u/v eksenine paralel olmalı; ardışık iki kenar aynı doğrultuda olamaz. Kendi kendini kesen profil kontrol edilmez. |
| `extrude` | `distance` tek yön, `symmetric` toplam mesafe iki yöne eşit, `through_all` yalnızca `cut`. |
| `revolve` | Sketch bir origin düzleminde olmalı ve eksen o düzlemde olmalı. Profil eksenin tek tarafında kalmalı. `angle` yoksa tam tur. |
| `hole` | `positions` düzlem çerçevesinde (ifade listesi ya da 1.1'de `fixed_points`); isteğe bağlı `countersink: {diameter, angle}` (1.1): havşa deliğin başladığı yüzde (`plane`) açılır, `diameter` yüzdeki büyük çap, `angle` koni tepe açısı (ör. 90); `diameter` asıl ölçüdür, `standard` (ör. M8 normal açıklık) bilgi amaçlıdır. ISO 273 normal açıklık: M6 6.6, M8 9, M10 11. |
| `pattern_rectangular` | `dir1`/`dir2`: işaretli eksen (`+X`, `-Z`…), adet, aralık. Tohum feature'ı ve desen ayrı feature'lardır. |
| `pattern_circular` | Origin ekseni etrafında; `angle` yoksa tam tur eşit aralık. |
| `mirror` | Origin düzlemine göre. |
| `fillet` / `chamfer` | Kenarlar, kenarın üstündeki model koordinatlı noktalarla seçilir; `expect_count` kadar kenar seçilmelidir. Pah eşit mesafelidir (45°). |

## Doğrulayıcı kodları
| Kod | Anlamı |
|---|---|
| `E_SCHEMA` | Yapı şemaya uymuyor (eksik veya fazla alan, yanlış tip, `through_all` ile `cut` dışı bir işlem vb.) |
| `E_NAME_FORMAT`, `E_NAME_DUPLICATE` | Ad biçimi hatalı; ad tekrar ediyor |
| `E_EXPR_SYNTAX`, `E_EXPR_FORBIDDEN`, `E_EXPR_UNKNOWN_VAR`, `E_EXPR_MATH`, `E_VAR_CYCLE` | İfade hataları |
| `E_BARE_NUMBER`, `E_UNIT_MISMATCH`, `E_NON_POSITIVE` | Ölçü kuralları |
| `E_REF_UNKNOWN`, `E_REF_ORDER`, `E_REF_TYPE` | Feature referansları |
| `E_FIRST_BODY`, `E_FINISH_ORDER` | Feature sırası |
| `E_POLYLINE_NOT_ORTHO`, `E_POLYLINE_DEGENERATE`, `E_REVOLVE_AXIS` | Geometri kuralları |
| `E_PROFILE` | 1.2: profil noktaları kullanılamaz (10'dan az, x/c 0…1 dışında, Selig sırası değil, aynı ardışık nokta, alan sıfır ya da ters yön) |
| `E_LOFT_SECTIONS` | 1.2: loft kesitleri paralel düzlemlerde değil ya da aynı sketch. 1.3: nokta kesit ortada; yalnızca iki nokta |
| `E_LOFT_ORDER` | 1.3: kesitler normal boyunca sıralı değil ya da iki kesit aynı düzlemde |
| `E_LOFT_END` | 1.3: uç koşulu nokta olmayan bir kesitte verilmiş |
| `E_PROFILE` (1.3) | Kesit profili kullanılamaz: 8–64 nokta değil, −0.5…0.5 dışında ya da birim boyutta değil, üst ortadan başlamıyor, kapanış noktası tekrarlanmış, saat yönünde, kenarlar kesişiyor |
| `E_REF_TYPE` (1.3) | Nokta sketch'i extrude ya da revolve'da kullanılmış |
| `E_COUNTERSINK` | Havşa çapı delik çapından büyük değil ya da havşa açısı 180° veya üstü |
| `E_FIXED_REF`, `E_FIXED_LOOP`, `E_FIXED_MIXED` | 1.1: `fixed_geometry` içinde olmayan ad; kapanmayan, sıfır uzunluklu parça içeren ya da 2'den az parçalı hat; `fixed_loop` ile başka öğe tipi aynı sketch'te |
| `W_UNUSED_VAR`, `W_UNUSED_SKETCH`, `W_UNUSED_FIXED`, `W_ASSUMPTIONS` | Uyarılar; spec geçerli kalır |
