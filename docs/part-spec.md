# part_spec 1.0–1.4
CAD'den bağımsız, kullanıcının onayladığı ve builder'ın sıfırdan kurduğu parça tarifi. Şema `specs/part_spec.schema.json`; doğrulama `specs/validate_spec.py <spec.json>`. Örnekler: `tests/reference_parts/*/spec.json`, `tests/spec_cases/kutu_valid.json` (1.0), `sabit_plaka_valid.json` (1.1), `govde_valid.json` (1.3), `c14_valid.json` ve `tests/reference_parts/{yuvarlak_kutu,kanalli_kol,egik_kollu_plaka}` (1.4). Her sürüm öncekine yalnızca ekleme yapar; 1.4 alanları yalnızca `spec_version: "1.4"` ile (`E_SPEC_VERSION`).

## Koordinatlar ve birimler
- Y yukarı; Front = XY, Top = XZ, Right = YZ. Uzunluk mm, açı derece (CAD birimine yalnızca builder'ın units modülü çevirir). Zemindeki parça XZ'de çizilir, +Y'ye yükselir.
- Sketch düzlemi çerçeveleri (teknik resim görünüşleriyle aynı):

| Düzlem | Görünüş | u | v | Normal |
|---|---|---|---|---|
| XY | Ön | +X | +Y | +Z |
| XZ | Üst | +X | −Z | +Y |
| YZ | Sağ | −Z | +Y | +X |

- `offset`: `base` origin düzlemine paralel, normal yönünde `distance`; çerçevesi `base`'inki.
- `face`: `point`'i içeren düzlem yüz, `normal` dışa doğru; çerçeve normale dik origin düzleminin çerçevesi (±Y → XZ, ±Z → XY, ±X → YZ), (u, v) yine model koordinatı (XZ'de u = x, v = −z). `point` yalnızca düzlemi belirler; boşluğa düşerse aynı düzlemde aynı normalli en büyük yüz kullanılır (yine de malzeme üstünde nokta tercih edilir).
- `direction`: `normal` / `reverse`. Üst yüzden aşağı delik: `face` normal `+Y`, `reverse`.

## Değişkenler ve ifadeler
- Her anlamlı ölçü bir değişken (Fusion kullanıcı parametresi / SW global değişken). Ad ASCII `Kelime_Kelime`, büyük harfle başlar; değişken ve feature adları birlikte benzersiz. `unit`: `mm`, `deg`, `adet`.
- `source`: `verildi` (kullanıcı/çizim), `gorselden`, `VARSAYIM` (sorulmadan kesinleşmez, `W_ASSUMPTIONS`), `turetildi` (`expr` ile).
- İfadeler string: sayılar, değişkenler, `pi`, `+ - * / ( )`, `sqrt`, `sin/cos/tan` (derece alır), `asin/acos/atan` (oran alır, derece döndürür; 11-28, ör. `atan(Yukseklik / Uzunluk)`); başka yapı yok.
- **Çıplak sayı yasak** (`E_BARE_NUMBER`), yalnızca `0` serbest (`Plaka_En / 2 - 10` geçerli, `110` değil); `checks` ve `fixed_geometry` içinde serbest.
- Birim: uzunluk alanları `mm`+`adet`, açı alanları `deg`+`adet`, adet alanları yalnızca `adet`; trig argümanı `deg`.

## Feature'lar
Sıra: temel gövde → ek gövdeler → kesmeler → delikler → desen/ayna → fillet/pah (en son). İlk katı feature `new_body`; tek gövde.

| Tip | Not |
|---|---|
| `sketch` | `rectangle_center`, `rectangle_corner` (en küçük köşe), `circle`, `polyline_closed` (kenarlar u/v'ye paralel, ardışık iki kenar aynı doğrultuda değil), `polygon` (1.2, her köşe iki ölçülü), `fixed_loop` (1.1), `airfoil` (1.2), `section`, `point` (1.3); `corner_radius`, `slot`, `profile` (1.4, aşağıda). Kendini kesme yalnızca 1.4 `profile`'da kontrol edilir. |
| `extrude` | `distance` tek yön, `symmetric` toplam, `through_all` yalnızca `cut`; `to_face` (1.4) |
| `revolve` | sketch ve eksen aynı origin düzleminde, profil eksenin tek tarafında; `angle` yoksa tam tur |
| `hole` | `positions` çerçevede (ifade listesi ya da `fixed_points`); `countersink: {diameter, angle}` (1.1) deliğin başladığı yüzde; `diameter` asıl ölçü, `standard` bilgi (ISO 273 normal: M6 6.6, M8 9, M10 11) |
| `pattern_rectangular` | `dir1`/`dir2` işaretli eksen (`+X`, `-Z`), adet, aralık; tohum ayrı feature |
| `pattern_circular` / `mirror` | origin ekseni etrafında (`angle` yoksa tam tur) / origin düzlemine göre |
| `fillet` / `chamfer` | kenarlar üzerindeki model noktalarıyla seçilir, `expect_count` kadar; pah eşit mesafe (45°) |
| `loft` | 1.2: iki tek profilli paralel kesit (düz yüzey). 1.3: aşağıda |
| `shell` | 1.3 kapalı, 1.4 açık (`remove_faces`): aşağıda |

## Sabit geometri (1.1)
DXF'ten gelen dış hat ve delik konumları; CAD'de **sabitlenmiş** sketch geometrisi, değişkenle değişmez (değiştirmek için çizim düzeltilip `dxf_to_spec.py` yeniden çalıştırılır).
- `fixed_geometry.source`: dosya (proje köküne göre), `sha256`, `unit: "mm"`, katmanlar.
- `loops`: ad → kapalı hat; `start`'tan başlar, her parça bir öncekinin bitişinden: `["line", x, y]`, `["arc", x, y, bulge]` (`bulge = tan(açı/4)`, pozitif CCW, 1 = yarım daire); son parça `start`'ta biter.
- `points`: ad → delik merkezleri. Koordinatlar kullanıldıkları sketch'in (u, v) çerçevesinde (`dxf_to_spec`: DXF x → X, y → −Z, kalınlık +Y).
- Kullanım: `{"type": "fixed_loop", "loop": "Dis_Hat"}`; delikte `"positions": {"fixed_points": "Delik_1_Konum"}`. `fixed_loop` başka öğe tipiyle karışmaz; çok hatlı sketch'in extrude'u bütün hatları birlikte kullanır. `fixed_geometry` adları ayrı ad alanı, kural değişkenlerle aynı.

## Kanat profili (1.2)
- `fixed_geometry.profiles`: ad → birim veterli `[[x/c, y/c], …]`, Selig sırası (firar → üst → hücum → alt → firar); `.dat` `specs/airfoil.py` ile okunur. Keskin firarda kapanış noktası atılıp firar çizgiyle kapatılır.
- `airfoil` öğesi `{profile, chord, leading_edge: [u, v], reference_chord}`, sketch'te tek başına. Profil `reference_chord`'da çizilir (fit noktaları hücum kenarına `Referans * k` ölçülü) ve hücum kenarı etrafında `chord / reference_chord` ölçeklenir (`<sketch>_Olcek`): Fusion spline'ı her boyutta yeniden uydurduğu için kesitler ancak böyle tam kopya olur. `reference_chord` parçanın ölçüsü değildir (ör. 100 mm).
- Hacim formülle yazılamıyorsa `checks.volume` konmaz; kutu, kesit alanları ve doğru cevap karşılaştırması kullanılır.

## Gövde kesitleri, çok kesitli loft, kabuk (1.3)
- **Kesit profili** (`specs/sections.py`): birim boyutlu kapalı hat `[[x, y], …]`, x, y ∈ −0.5…0.5; CCW, **üst ortadan başlar** (x = 0, y > 0; loft burulmasın diye), kapanış tekrarlanmaz, 8–64 nokta. Kaynak: `fixed_geometry.sections.<ad>` (ör. `from_outline` ile ölçülmüş çevre) ya da `{"superellipse": n, "points": 24}` (n = 2 elips, büyüdükçe köşeli-yuvarlak, 1 ≤ n < 2 baklava).
- **`section`** `{profile, center: [u, v], width, height}`, sketch'te tek başına: kapalı spline, her fit noktası merkezden `width * k` / `height * k` ölçülü; ölçekleme feature'ı yok.
  - **İstisna (11-29):** `{"superellipse": 2}` olan ve loft kesiti olmayan kesit CAD'in kendi elipsidir. Merkez konumu ve iki yarı eksen ölçülür (`(width) / 2`, `(height) / 2`); 3–4 ölçü, spline ve simetri yok. Düzenlemede eksenler yer değiştirebilir.
  - Loft kesitleri her zaman spline kalır.
- **`point`** `{at: [u, v]}`: yalnızca loft'un ilk ya da son kesiti, sketch'te tek başına.
- **`loft`** 2–40 kesit, paralel düzlemlerde ve normal boyunca sıralı; uçlar nokta olabilir, `ends: {start|end: sharp|tangent}` (tangent = yuvarlak burun). 3+ kesitte kesitler arasında şişebilir (kutu yalnızca alt sınır).
- **`shell`** `{thickness, method}`: yüz kaldırmadan içe kapalı kabuk. `offset` (varsayılan) CAD'in kabuğu; `inner_loft`: her kesit eğrisi kendi düzleminde `thickness` içe ötelenir, uç kesitler `thickness` içeri alınır, iç loft gövdeden kesilir (kalınlık kesit düzleminde ölçülür; eğik yerde dik kalınlık incelir). Fusion kabuğu 27 kesitli loft'ta başarısız olduğu için gövdelerde `inner_loft`.
- **Eksen kuralı:** boy +Z (burun +Z), yukarı +Y, kesitler XY'ye paralel öteleme düzlemlerinde.

## Yaylar, eğik düzlem, yüzeye kadar, açık kabuk (1.4)
Ortak geometri `specs/profiles.py` (doğrulayıcı, verify ve iki builder aynı hattı görür); CAD davranışı `docs/environment.md` (probe_26 / SW probe_13).
- **`corner_radius`** (`rectangle_center` / `rectangle_corner`): dört köşe eşit yarıçaplı sketch fillet; tek yarıçap ölçüsü. < min(en, boy) / 2 (`E_CORNER_RADIUS`).
- **`slot`** `{center, length, width, orientation: u|v}`: `length` yay merkezleri arası, `width` = uç çapı; ölçüler uzunluk, genişlik, merkez.
- **`profile`** `{start, segments}`: `["line", u, v]`, `["arc", u, v, R, "ccw"|"cw"]` (küçük yay; R ≥ kiriş/2, `E_ARC_RADIUS`), `["tangent_arc", u, v]` (önceki parçaya teğet; ilk parça olamaz). Her köşe orijinden u/v ölçülü, yay yarıçap ölçülü, teğet yay teğetlik ilişkili. Kapanmıyorsa `E_PROFILE_OPEN`, kendini kesiyorsa `E_PROFILE_SELF_INTERSECT`, sıfır parça `E_POLYLINE_DEGENERATE`. Builder'lar köşeleri hedeften biraz kaydırarak çizer, değerleri sonra yazar (Fusion aynı koordinatlı iki ölçüyü aşırı kısıt sayar).
- **Eğik düzlem** `{"ref": "angled", "base": XY|XZ|YZ, "axis": <base içindeki eksen>, "angle": ifade}` (`E_PLANE_AXIS`; 0 < |açı| < 180): base normali +eksen etrafında sağ el kuralıyla döner; çerçeve u = +eksen, n = döndürülmüş normal, v = n × u; orijinden geçer (gerekirse parça orijini oraya konur, `traktor_on_aks_parca_2`). Delik ve loft kesiti eğik düzlemde olmaz (`E_PLANE_UNSUPPORTED`); eğik düzlemde dairesel kesme delik olarak türetilmez.
- **`to_face`** `"extent": {"type": "to_face", "face": {"point": [x, y, z]}}`: noktayı içeren tek yüze (düzlem ya da eğri) kadar; yön noktanın sketch düzleminin hangi tarafında olduğundan çıkar (`direction` verilmez); önce bir gövde olmalı. Kutu üst sınırı tahmin (kesin değil).
- **Açık kabuk** `shell` + `"remove_faces": [{"point", "normal"}]`: her nokta tam bir düzlem yüzü seçer (dış normal = `normal`), yalnızca `method: offset`.

## İnce cidar, açık profil, kör ve kademeli delik, açı yönü (1.5)
İki CAD'de aynı hacim (probe_27 / SW probe_14, 17, 18; `docs/environment.md`).
- **`thin`** `{"thickness", "side"}` (`extrude` ve `revolve`, yalnızca `new_body` / `join`; sketch tek öğeli): kapalı profil `inside` / `outside` / `mid`; açık profil `left` / `right` / `mid` (çizim yönüne göre, spec (u, v) çerçevesinde). Köşeler keskin (miter). Fusion'da ince revolve sketch'te offset ile kurulur (yalnızca `profile`). `E_THIN_PROFILE`, `E_THIN_THICKNESS`.
- **Açık `profile`** `"closed": false`: yalnızca `thin` ile (yoksa `E_PROFILE_OPEN`).
- **Kör delik** `"depth": {"type": "blind", "depth", "tip_angle"?}`: derinlik başladığı yüzden silindirin sonuna (kademe dahil, uç konisi hariç); `tip_angle` varsayılan 118, 180 = düz dip (`E_HOLE_TIP`). **Kademe** `"counterbore": {"diameter", "depth"}`, havşayla birlikte olmaz (`E_HOLE_COUNTERBORE`). SolidWorks: Hole Wizard, ölçüler denklemle spec değerine; Fusion: hole feature.
- **Açı yönü:** açılı `revolve` ve `pattern_circular` için pozitif açı = +eksen etrafında sağ el. Builder'lar CAD'in kendi kuralını geometriden hesaplar (Fusion revolve sketch normaline doğru döner, SolidWorks eksen feature'ının yönünde).
- Doğrulama: ince cidarın kutusu (`thin_bbox`), boru deliği, kör delik derinliği `V_HOLE_DEPTH`, uç konisi `V_HOLE_TIP`.

## Sweep, draft, rib, eğimli ve iki yönlü extrude (1.6)
İki CAD'de aynı hacim (probe_29 / SW probe_20, 21; `docs/environment.md`); referanslar `egimli_kutu`, `draftli_kutu`, `boru_dirsek`, `nervurlu_kose`.
- **Extrude `taper_angle`** (derece): pozitif profil extrude boyunca büyür, negatif daralır; yalnızca `distance` / `symmetric`, thin'siz; daralan profil kendine çökmemeli (`E_TAPER`). Kutu: büyüyen uç miter ötelemeyle kesin.
- **Extent `two_sides`** `{distance, distance2}`: `distance` spec normali yönünde, `distance2` ters yönde.
- **`sweep`** `{profile, path, operation}`: yol tek açık `profile` (düzlemsel); profil sketch'i yolun başında teğete dik düzlemde ve başlangıç noktasından geçer (`E_SWEEP_PROFILE`), yol açık tek öğe (`E_SWEEP_PATH`), yay yarıçapı profilin uzanımından büyük (`E_SWEEP_RADIUS`). Yolda ortalı dairede hacim = π r² L ve kutu kesin.
- **`draft`** `{faces: [{point, normal}], neutral, pull, angle}`: nötr düzlem origin ya da offset, `pull` onun normaline paralel (`E_DRAFT`); pozitif açıda yüzlerin dış normali `pull`'a eğilir (dış duvarlar `pull` yönünde daralır). Kutu kesin değil; hacimle denetlenir.
- **`rib`** `{sketch, thickness, direction: in_plane}`: tek açık `profile` (çoğunlukla tek çizgi) origin/offset düzlemde, gövdeye kadar uzar, kalınlık sketch düzlemine simetrik (`E_RIB`). SolidWorks'te malzeme yönü hacimden denetlenir.
- Açık `profile` 1.6'da tek parça olabilir (sweep yolu, rib çizgisi).

## Malzeme ve kütle (1.5)
- `"material": {"name": ad, "fusion"?: ad, "solidworks"?: ad}` yalnızca çizimde yazıyorsa ya da kullanıcı verdiyse (kullanıcı kararı 11-26). `name` CAD kütüphanesindeki ad; `fusion` / `solidworks` o CAD'de yazım farklıysa (ör. SolidWorks `Cast Carbon Steel`, Fusion `Steel, Cast`). Yoğunluk yazılmaz.
- Builder malzemeyi kütüphaneden ADIYLA atar, yoğunluk kütüphaneden gelir. SolidWorks: birebir ad (büyük/küçük harf duyarlı), sırayla SOLIDWORKS Materials, DIN, Custom, Sustainability veritabanları. Fusion: bütün kütüphaneler, önce birebir sonra harf duyarsız. Kütüphanede yoksa atanmaz, build sürer, `V_MATERIAL` + yakın adlar (Fusion). Malzemesiz parçaya bir şey atanmaz; kullanıcı CAD'de sonradan atar.
- Doğrulayıcı adı Fusion kataloğunda (`specs/material_library/fusion.json`, `scripts/fusion/list_materials.py`) bulamazsa `W_MATERIAL_FUSION` uyarısı verir (yalnızca bilgi; SolidWorks adları listelenmez). `part.number` ve `part.description` CAD'e yazılır.
- Ölçülen: kütle (g), ağırlık merkezi (mm), ağırlık merkezinde atalet (g·mm²; Ixx, Iyy, Izz ve çarpımlar Pxy = Σ m·x·y). `checks.mass` (gram) ± `mass_tol_rel` (varsayılan 0.005); çizimdeki sabit kütle düzenlenmiş halde denetlenmez.

## Doğrulayıcı kodları
| Kod | Anlamı |
|---|---|
| `E_SCHEMA` | şemaya uymuyor (eksik/fazla alan, yanlış tip, `cut` dışında `through_all`…) |
| `E_NAME_FORMAT`, `E_NAME_DUPLICATE` | ad biçimi; tekrar eden ad |
| `E_EXPR_SYNTAX`, `_FORBIDDEN`, `_UNKNOWN_VAR`, `_MATH`, `E_VAR_CYCLE` | ifade hataları |
| `E_BARE_NUMBER`, `E_UNIT_MISMATCH`, `E_NON_POSITIVE` | ölçü kuralları |
| `E_REF_UNKNOWN`, `E_REF_ORDER`, `E_REF_TYPE` | feature referansları (1.3: nokta sketch'i extrude/revolve'da) |
| `E_FIRST_BODY`, `E_FINISH_ORDER` | feature sırası |
| `E_POLYLINE_NOT_ORTHO`, `E_POLYLINE_DEGENERATE`, `E_REVOLVE_AXIS` | geometri kuralları |
| `E_PROFILE` | 1.2 profil (< 10 nokta, x/c 0…1 dışı, Selig değil, tekrar, sıfır alan, ters yön); 1.3 kesit (8–64 değil, −0.5…0.5 dışı ya da birim değil, üst ortadan başlamıyor, kapanış tekrarlı, CW, kendini kesiyor) |
| `E_LOFT_SECTIONS`, `E_LOFT_ORDER`, `E_LOFT_END` | paralel değil / aynı sketch / nokta ortada / yalnız iki nokta; sıralı değil ya da aynı düzlem; uç koşulu nokta olmayan kesitte |
| `E_SHELL` | gövde kesitli loft değil ya da kesit 2 × kalınlıktan küçük (`inner_loft`); `remove_faces` + `inner_loft` |
| `E_COUNTERSINK` | havşa çapı ≤ delik çapı ya da açı ≥ 180° |
| `E_SPEC_VERSION` | 1.4 alanı 1.4 dışı spec'te |
| `E_CORNER_RADIUS`, `E_ARC_RADIUS`, `E_PROFILE_OPEN`, `E_PROFILE_SELF_INTERSECT` | 1.4 yay geometrisi |
| `E_PLANE_AXIS`, `E_PLANE_UNSUPPORTED` | eğik düzlemin ekseni taban düzleminde değil; delik/loft eğik düzlemde |
| `E_FIXED_REF`, `E_FIXED_LOOP`, `E_FIXED_MIXED` | olmayan ad; kapanmayan / sıfır parçalı / < 2 parçalı hat; `fixed_loop` başka öğeyle |
| `E_THIN_PROFILE`, `E_THIN_THICKNESS`, `E_HOLE_TIP`, `E_HOLE_COUNTERBORE` | 1.5 ince cidar ve delik kuralları |
| `E_TAPER`, `E_SWEEP_PROFILE`, `E_SWEEP_PATH`, `E_SWEEP_RADIUS`, `E_DRAFT`, `E_RIB` | 1.6 eğimli extrude, sweep, draft, rib kuralları |
| `E_MATERIAL` | `checks.mass` malzemesiz |
| `W_MATERIAL_FUSION` | malzeme adı Fusion kütüphanesinde yok (Fusion'da atanmaz; `fusion` alanına yakın ad yazılabilir) |
| `W_UNUSED_VAR`, `W_UNUSED_SKETCH`, `W_UNUSED_FIXED`, `W_ASSUMPTIONS` | uyarı; spec geçerli |
