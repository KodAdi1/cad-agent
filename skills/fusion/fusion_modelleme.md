---
name: Fusion modelling
cad: fusion
lang: tr
description: Recipes for parts built in Fusion - Fusion-specific recipes, material names, pitfalls, manual fixes in Fusion
---
# Fusion modelleme tarifleri (image-analyst için; kaynak: eğitim videoları v1/v2 + probe_26–28, 11-27)
Bu skill, parça Fusion'da kurulacaksa eklenir. Genel sıra ve şekil tarifleri `docs/spec-hizli.md` "Modelleme stratejisi"ndedir; burada yalnızca Fusion'a özgü olanlar var. Bir adımı aşağıdaki tariften başka bir yolla kurma; tarif yoksa genel stratejiye dön, o da yoksa `uncertainties`.

## Loft, kesit, DXF ve montaj (11-28'den beri iki CAD'de)
- `loft` (1.2 iki kesit, 1.3 N kesit + `section` / `point`), `airfoil` (1.2), `shell` `method: inner_loft`, `fixed_geometry` / `fixed_loop` / `fixed_points` (1.1, DXF) ve montaj (assembly_spec 1.1, mate'ler) SolidWorks'te de kurulur.
- Bunlar serbestçe kullanılır; tarifi olan yerde (aşağıda) tercih edilir. Fusion montajında her bileşenin ortağıyla bir eş eksen (delik) mate'i olmalıdır (rigid joint delik kenarından kurulur).

## Fusion'a özgü tarifler
- **Dört yana eğimli hazne / kutu:** önce 1.6 `draft` (düz kutu `extrude` → yan yüzlere `draft`, nötr düzlem taban, `pull` +Y) ya da tek adımda extrude `taper_angle`. Loft yolu (aşağıdaki) yalnızca üst ve alt kesitler farklı biçimdeyse — doğrulandı, `outputs/egimli_hazne`:
  1. alt kesit `XZ` sketch: `rectangle_center` + `corner_radius`;
  2. üst kesit `{"ref": "offset", "base": "XZ", "distance": "Yukseklik"}` sketch, büyük `rectangle_center` + aynı `corner_radius`;
  3. `loft` `new_body`;
  4. `shell` T, `remove_faces` üst yüz (`normal: +Y`).

  Eğim açısı verilmişse üst en = alt en + 2·Yükseklik·tan(açı) türetilmiş değişkenle.
- **Konik boru iki ucu açık:** iki `circle` kesit `loft` → `shell` T, `remove_faces` iki uç. (Tek yöne eğimli dönel boru için genel tarif: açık `profile` + `revolve` `thin`.)
- **Konik gaga / ağız (sürahi):** gövde `revolve` → gaga iki kesit (`offset` düzlemler) `loft` `join` (shell'den ÖNCE) → `shell`, `remove_faces` üst + gaga üstü → V ağız `cut` → fillet.
- **Gövde, kanat, pürüzsüz çok kesitli şekil:** `section` kesitler + `loft` (uçlar `point` + `ends` `tangent`). 27+ kesitte Fusion `shell` başarısız → `shell` `method: inner_loft`.
- **DXF'li plaka:** `scripts/dxf_to_spec.py` çıktısı (`fixed_loop`) olduğu gibi kullanılır; delikler `fixed_points`.
- **İnce cidarlı revolve:** Fusion'da sketch öğesi `profile` olmalı (dikdörtgen ya da `circle` değil): builder cidarı sketch'te offset ile kurar.

## Fusion tuzakları (spec'i doğrudan etkiler)
- **Parametre adları birim gibi okunursa reddedilir** (`E_CAD_PARAM_NAME`): tek harfli ya da birim adı olan değişken yazma (A, B, C, N, L, Mm, Deg, In, Ft, G…). Çizimdeki harf ölçüleri anlamlı ada çevrilir: A → `Dis_Ust_Cap`, C → `Olcu_C`.
- **Malzeme adları Fusion kütüphanesinde farklıdır.** `material.name` SolidWorks yazımıysa Fusion karşılığını `material.fusion`'a yaz:

  | Çizim / SolidWorks | Fusion |
  |---|---|
  | Cast Carbon Steel | Steel, Cast |
  | Plain Carbon Steel | Steel, Carbon |
  | AISI 304 | Stainless Steel AISI 304 |
  | 6061 Alloy / 6061-T6 | Aluminum 6061 |
  | Gray Cast Iron | Iron, Gray |
  | ABS | ABS Plastic |
  | Brass, Copper, Steel | aynı |

  Liste dışı ad için `W_MATERIAL_FUSION` uyarısındaki yakın adı kullan. Fusion yoğunluğu farklı olabilir ("Steel, Cast" 7850, çizim 7800): kütle farkı `W_MASS` uyarısıdır, geometri değiştirilmez.
- Fusion revolve ve desen yönünü builder hesaplar: spec'te her zaman "pozitif açı = +eksen etrafında sağ el" yaz.

## Spec'te henüz olmayan Fusion komutları (spec'e yazılmaz, `notlar`'a "Fusion'da elle" diye yazılır)
- (1.6'dan beri spec'te: extrude `taper_angle`, `draft`, `sweep`, `rib` — `docs/spec-hizli.md`.) `Coil` (silindir çapı = gövde, `Section Position: Outside`).
- `Split Body` (uç kapak ayırma; profilleri tek tek böl), `Split Face` + `Appearance` (renk bandı).
- `Combine` `Cut` + `Keep Tools` (eğik yüze sıfır boşlukla oturan kapak), çok gövde / component / joint (montaj fazı).

## Kullanıcıya Fusion'da elle düzeltme önerirken
- Ölçü değişikliği: `Modify → Change Parameters` (spec değişkenleri burada, aynı adlarla).
- Feature düzeltme: Timeline'da feature → sağ tık `Edit Feature` / `Edit Sketch`. Gövdeye tıklayınca etkileyen adımlar altı çizili görünür.
- Gövde kaldırma `Remove` ile yapılır (`Delete` geçmişi ve bağımlıları bozar). Geri dönmek için History Marker sürüklenir.
- Kesit kontrolü: `Inspect → Section Analysis` (bir kez oluşturulur, Browser > Analysis altından açılıp kapatılır).
- Malzeme: `Modify → Physical Material`; kütle `Inspect → Properties`.
