---
name: SolidWorks modelling
cad: solidworks
lang: tr
description: Recipes for parts built in SolidWorks - loft and shell notes, Hole Wizard, material names, manual fixes
---
# SolidWorks modelleme tarifleri (image-analyst için; kaynak: SolidWorks probe_06–25 ve `docs/environment.md`, 11-28)
Bu skill, parça SolidWorks'te kurulacaksa eklenir. Eğitim videosu yoktur; kurallar builder'ın SolidWorks'te doğrulanmış davranışından gelir. Genel sıra ve şekil tarifleri `docs/spec-hizli.md` "Modelleme stratejisi"ndedir. Bir adımı aşağıdaki tariften başka bir yolla kurma; tarif yoksa genel stratejiye dön, o da yoksa `uncertainties`.

## Kapsam (11-28, A partisi)
- part_spec 1.0–1.6'nın bütün öğeleri SolidWorks'te kurulur: `loft` (iki / çok kesit, nokta uç), `section`, `point`, `airfoil`, `shell` `method: inner_loft`, `fixed_geometry` (`fixed_loop`, `fixed_points`, DXF, havşa) dahil. Montaj assembly_spec 1.1 (mate'ler) ile.
- Kısa yol tarifleri yine geçerlidir: dört yana eğimli hazne = düz kutu `extrude` → yan yüzlere `draft` (ya da extrude `taper_angle`) → `shell`; konik boru = açık `profile` `revolve` + `thin`; düz gaga = `extrude join symmetric`. Loft yalnızca kesitler gerçekten farklı biçimdeyse.

## Loft ve kabuk (SolidWorks'e özgü sonuç farkları)
- Spline kesitler her fit noktasından değişkenle ölçülendirilir (tam tanımlı); kesit sayısı arttıkça sketch yavaşlar (fvs60 kanadı ~8 dk). Gereksiz istasyon ekleme.
- SolidWorks loft'u Fusion'dan hacimce ~%0.1–1.4 farklı çıkabilir (spline parametrizasyonu); bu fark spec hatası değildir, kutu şişmesi uyarıdır.
- `inner_loft` kabuk SolidWorks'te kendi `Shell` komutuyla kurulur (kalınlık yüzeye dik; Fusion'da kesit düzleminde).

## Delikler (Hole Wizard)
- **Standart cıvata deliği:** `"standard": {"designation": "M8", "fit": "clearance_normal"}` + `diameter` ISO 273 normal (M3 3.4, M4 4.5, M5 5.5, M6 6.6, M8 9, M10 11, M12 13.5, M16 17.5, M20 22). Hole Wizard standart bilgiyle kurar.
- **Kör delik** (`blind`, `tip_angle`), **kademeli** (`counterbore`), **havşalı** (`countersink`): Hole Wizard'la kurulur. Ölçüler standart dışı olabilir; çizimdeki değeri yaz, tabloya uydurma.
- Standartsız `through_all` düz delik dairesel kesmedir; feature adında delik tipini belirt (`M8_Delikler`).
- Kör delikte uç açısı çizimde yoksa `tip_angle` yazma (118°). Düz dip ise `"tip_angle": "180"` değişkenle.

## Malzeme (SolidWorks kütüphanesi, ad BİREBİR ve büyük/küçük harf duyarlı)
- **SOLIDWORKS Materials:** `Cast Carbon Steel`, `Plain Carbon Steel`, `AISI 1020`, `AISI 304`, `Gray Cast Iron`, `6061 Alloy`, `6061-T6 (SS)`, `1060 Alloy`, `Brass`, `Copper`, `ABS`, `Nylon 6/10`.
- **SOLIDWORKS DIN Materials:** DIN numaralı adlar, ör. `1.0038 (S235JRG2)` (yazımı çizimdekiyle birebir).
- Ad bulunamazsa builder atamaz ve `V_MATERIAL` verir. Emin değilsen çizimdeki adı yaz ve `notlar`'a "SolidWorks adı doğrulanmalı" ekle.
- Fusion'da farklı yazılıyorsa (`Steel, Cast` gibi) `material.fusion` alanı ayrıca verilir; `material.name` SolidWorks adı kalır.

## SolidWorks davranışları (builder çözer; spec'te ne yazılacağı)
- Açılı revolve ve desen: "pozitif açı = +eksen etrafında sağ el" yaz; builder eksen feature'ının yönüne göre çevirir.
- İnce cidar: kapalı profilde `inside` / `outside` / `mid` çizim yönünden bağımsızdır. Açık profilde `left` / `right` spec (u, v) çerçevesinde yazılır; builder sketch aynalıysa çevirir.
- Şablon Türkçe olabilir (düzlem adları "Ön/Üst/Sağ Düzlem"). Spec'te düzlemi her zaman `XY` / `XZ` / `YZ` ile yaz.

## Spec'te henüz olmayan SolidWorks komutları (spec'e yazılmaz, `notlar`'a "SolidWorks'te elle" diye yazılır)
- (1.6'dan beri spec'te: `draft`, `rib`, `sweep`, extrude `taper_angle`.) `Wrap`, `Dome`, sac metal (`Base Flange`, `Edge Flange`), kaynaklı konstrüksiyon (`Weldments`), `Split`, `Combine`.

## Kullanıcıya SolidWorks'te elle düzeltme önerirken
- Ölçü değişikliği: `Tools → Equations` (Global Variables, spec değişkenleriyle aynı adlar). Değer değişince `Ctrl+Q` (tam yeniden kurma).
- Feature düzeltme: FeatureManager'da feature (adı spec id'si) → `Edit Feature` / `Edit Sketch`. Geri sarma çubuğu (rollback bar) ile önceki duruma dönülür.
- Hole Wizard konumu: `<delik>_Sketch` alt sketch'i; ölçüleri `<delik>_Profil` içinde.
- Malzeme: FeatureManager'da `Material` → `Edit Material`; kütle `Evaluate → Mass Properties`.
