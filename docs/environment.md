# Ortam ve doğrulanmış API davranışları
Her madde bir probe'la ya da build'le doğrulandı (probe adı ve tarih parantezde). Eski uzun metin: `tasks/archive/docs_2026-11-16/environment.md`.

## Makine
| Konu | Değer |
|---|---|
| OS | Windows 11 Pro 10.0.26300 |
| Python venv | 3.13.5 64-bit (taban `C:\Python313`); pywin32 312 |
| Fusion | 2706.1.17, gömülü Python **3.14.7**, arayüz İngilizce, **Y-up** (zemin = `xZConstructionPlane`), varsayılan birim mm |
| SolidWorks | 2024 (32.3.1.0002) kurulu, **lisans yok → açılmaz, SW scriptleri çalıştırılmaz** (kullanıcı, 11-09). ProgID `SldWorks.Application.32`, CLSID `{afbec3b2-…5498}` |
| Ağ | Fusion "Server Verification Warning" bu makinede IPv6 kaynaklıydı (lessons 11-15) |

## Fusion köprüsü (CadAgentBridge)
- Kurulum: Utilities › Add-Ins › Scripts and Add-Ins › "+" → `fusion_addin/CadAgentBridge` → Run; kullanıcı 11-28'de Run on Startup'ı açtı (Fusion açılınca köprü kendiliğinden başlar).
- `scripts/fusion_run.py <is> [--arg k=v]`, `--status`. Çıkış: 0 ok, 1 iş başarısız, 2 köprü çalışmıyor, 3 zaman aşımı, 4 geçersiz iş.
- Dosyalar `outputs/_bridge/{inbox,running,results,done}/`, `heartbeat.json`, `addin_errors.log` (silinmez).
- Uzun API çağrısında ana thread heartbeat yazamaz; iş `running/`'e alınmışsa istemci eski heartbeat'te bekler, tek sınır zaman aşımı (`tests/test_fusion_run_client.py`).
- Kendi belgelerini kapatma: `fusion_run.py close_owned --arg keep=<Parca>`. `build_part` ve `build_assembly` iş sonunda kendi belgesini kapatır (montaj 11-29'dan beri; önce her regresyonda 3 montaj belgesi açık kalıyordu).
- **Son model açık (11-29, `build_part --keep-last`; arayüz ve `/model-part`):** belge `keep_owned` ile `state["kept"]`'e parmak iziyle alınır (timeline sayısı + işaretçi, bütün parametre ifadeleri, gövde sayısı). Sonraki `--keep-last` build önce `session.release_kept`: değişmemişse `close(False)`, değişmişse `owned_docs`'tan çıkar ve bir daha dokunulmaz. Aynı adlı parça yeniden kurulurken de (`new_owned_design`) aynı kontrol. probe_34: parmak izi iki okumada aynı, parametre değişince farklı; A→B'de A kapandı, değiştirilen B açık kaldı, değiştirilen aynı adlı belge `--keep-last`'siz build'de de korundu.
- **SolidWorks'te aynısı (probe_27, 11-30):** belge açık kalır, iş kaydına `document_kept` (başlık + parmak izi: feature sayısı, yol, `GetSaveFlag`, denklemler) yazılır; sonraki `--keep-last` build en yeni kayda bakar. **`GetOpenDocumentByName` kaydedilmemiş belgeyi başlığıyla (`Part1`) bulamaz** → `session.open_by_title` açık belgeleri `GetDocuments` + `GetTitle` ile tarar. Doğrulandı: Part1→Part2 (kapandı), değiştirilen Part2 açık kaldı, export'lu `elips_kol.SLDPRT` → `_v2` (kaydedilmiş belge kapandı, parmak izi kaydetmeden sonra kararlı).
- Teşhis (iş göndermez): `fusion_run.py --diagnose` → heartbeat, meşgul iş, inbox/running, `addin_errors.log` sonu, son başarısız iş ve build'ler. Hata ayıklama build'i: `build_part.py <spec> --until <feature_id>` (belge açık kalır, doğrulama yok).
- **Köprü 0.3** (11-16; değişiklikten sonra eklenti Stop/Run): iş dosyası ≤ 1 MB JSON nesnesi, `job` `[a-z0-9_]+` ve `scripts/fusion/`'ın doğrudan çocuğu, `args` nesne; proje kökünde stdlib adlı bir dosya/klasör varsa (`sys.stdlib_module_names`) iş çalışmaz.

## Claude Code CLI (arayüz; `scripts/claude_probe.py`, 11-17, CLI 2.1.326)
- Yerel kurulum `%USERPROFILE%\.local\bin\claude.exe`; kurulumdan önce başlamış süreçte PATH eski → `ui/llm.find_exe` bu konuma da bakar.
- Kullanıcının varsayılan modeli (Fable 5.2) `-p`'de "requires usage credits" verdi → model her çağrıda `--model` ile verilir (varsayılan `opus`, arayüzden seçilir); bu mesaj `E_CLAUDE_LIMIT`.
- `--agent verifier --tools Read,Grep,Glob --json-schema … --output-format json`: `structured_output` geldi; isteğe bağlı alanlar atlanabiliyor → arayüzün kullandığı `ozet` zorunlu. Bash yok (araç kısıtı çalışıyor).
- `-p` modunda proje içindeki görsel izin sormadan okunur; yol proje köküne göre bildirilir.
- `--resume <session_id>` aynı oturumu sürdürür; önbellekten ~15 bin token okunur. Küçük çağrı ≈ 0.03–0.15 USD karşılığı (`total_cost_usd`, abonelikte de raporlanır), 9–19 s.

## Güvenilmeyen girdiler
- `inputs/` ve `outputs/` `sys.path`'te değil; yalnızca proje betikleri çalışır, girdiler veri olarak okunur (`eval`/`subprocess`/`pickle`/`zip` yok).
- Yollar proje içinde denetlenir: venv'de `scripts/_common.rel`, Fusion işlerinde her dosya argümanı; `export_part` parça adı `[A-Za-z0-9_]+`, çıktı `outputs/` içinde.
- Boyut sınırı: DXF 50 MB (`E_DXF_SIZE`), .dat 1 MB (`E_AIRFOIL_SIZE`). f3d/STEP'i Fusion okur (köprünün geçici belgesinde, kaydedilmeden kapanır).
- Bağımlılıklar `requirements.txt`'te sabit sürümlü.

## Temel API (probe_01–05, 11-08/09)
- İç birim **cm**/rad: `createByReal` cm; ifade için `createByString("20 mm")`. Çeviri yalnızca `fusion/units.py`.
- Origin düzlemleri: XY normal +Z; **XZ normal +Y, sketch x = +X, y = −Z**; YZ normal +X, x = −Z, y = +Y. XZ'de pozitif extrude +Y.
- Yüz sketch'i: normal hep dış normal, x/y eksenleri yüze göre (ve aynı normalli yüzlerde bile) değişir → `modelToSketchSpace` + `frames.sketch_axes`. `sketches.addWithoutEdges(face)` temiz sketch.
- Offset düzlem çerçevesi tabanınkiyle aynı. `sketch.project2([e], True)` → `SketchEntityVector` (`[0]`, `len`).
- `addTwoPointRectangle` kısıt eklemez (yatay/dikey elle). `addDistanceDimension` diyalog açmaz; otomatik adlar (`d4`) öngörülemez → `dim.parameter.expression = "Ad"` ile bağla.
- İfadeler spec semantiğiyle aynı (çıplak sayı uzunlukta mm, açıda derece; trig derece). **`pi` geçersiz → `PI`** (`fusion/expr.py`). Birimsiz parametre unit `""`.
- Reddedilen parametre adları: `A C E F J K N R S T V W Pa Hz In Ft Mm Deg Rad PI` → `E_CAD_PARAM_NAME`.
- `.name` ataması timeline adını değiştirir; kaydedilmemiş belgeye `doc.name` verilebilir, kök bileşen adı verilemez.
- Hacim: `getPhysicalProperties` varsayılanı ±%1 → `VeryHighCalculationAccuracy`; geçici gövdede `body.volume`.
- `close(False)` sorusuz kapatır; **`close(True)` modal → yasak**. `Documents.add/close` komut olayında desteklenmez (köprünün custom event'i çalışır).
- Görünüş: `saveAsImageFile(path, w, h)`; ViewOrientations Front 3, Top 10, Right 9, IsoTopRight 7. VisualStyles 0–5 (WireframeWithHiddenEdges 4: gizli gerçek kenarlar kesik; silindir siluetleri kenar değil). Kamera varsayılanı ortografik; stil/kamera geri yüklenir.

## Feature'lar (probe_02/03, Faz 2 build'leri, 11-08)
- Extrude: `setOneSideExtent(Distance…, Positive/Negative)`, **Positive = sketch normali**; `setSymmetricExtent(v, True)` toplam; kesme `ThroughAll`. Negatif mesafe `-( Ad )` saklanır.
- **Delik:** `createSimpleInput` + `setPositionBySketchPoints` + `setAllExtent`; Positive = sketch normalinin **tersi** (extrude `normal`→Positive; delik `reverse`→Positive). Kör delik uç açısı 118° (`tipAngle "180 deg"` → düz taban).
- Havşa `createCountersinkInput(çap, havşa çapı, açı)`: deliğin başladığı yüzde açılır; hacim kesik koniyle tutar (probe_09, 11-14).
- Desen: dikdörtgen `createInput(coll, eksen, adet, aralık, Spacing…)` + `setDirectionTwo`, negatif aralık yön çevirir; dairesel `quantity/totalAngle/isSymmetric`. Ayna `mirrorFeatures`. Revolve `setAngleExtent(False, "360 deg")`.
- Fillet `addConstantRadiusEdgeSet`; pah `createInput2` + `addEqualDistanceChamferEdgeSet` (non-manifold kenarda hata).
- Ölçü dışı model parametreleri yalnızca varsayılanda (`builder.FUSION_DEFAULTS`): TaperAngle 0, TangencyWeight 1, TipAngle 118°, TotalAngle/AlongAngle 360°, End Weight 1, ExtraOffset 0. Yalnızca sweep'te (`SWEEP_DEFAULTS`): taranan yol oranı 1, yol profilden uzaklaşıyorsa `AlongDistance`, yolun kendi yönü profile doğruysa `AgainstDistance` (koltuk dikmesi, 11-29). Extrude da aynı rolleri mesafe için kullanır (10 mm = 1.0 cm).
- Rol adları: `Linear/Diameter Dimension-n`, `AlongDistance`, `HoleDiameter`, `CSDiameter`, `CSAngle`, `countU/CountV/uSpaceDistance/vSpaceDistance`, `Radius`, `Distance`, `ScaleFactor`.

## Seçim ve ölçüm
- `findBRepUsingPoint(pt, Edge|Face, tol_cm, True)`; spec noktası delik boşluğuna düşerse aynı düzlem + aynı normalli en büyük yüz (`face_method: largest_coplanar`).
- Dış normal `face.evaluator.getNormalAtPoint(face.pointOnFace)` (`geometry.normal` ters olabilir).
- Bir delik iki yarım silindir gelebilir → eksen + çapla tekilleştir; eksen işareti yok sayılır.
- Kesit: `TemporaryBRepManager.planeIntersection(body, plane)` **tel** döner → alan için `createFaceFromPlanarWires`; kenarlar `measure._ordered_outline` ile sıralı dış hatta zincirlenir (probe_20, 11-15). Alan dış hat çokgeninden hesaplanır (doğru cevabın yüz alanı bir istasyonda %1.14 sapmıştı).

## Sabit geometri ve spline (probe_06/07 11-12, probe_12–18 11-14)
- `addByThreePoints` yayı hep CCW saklar (CW verilince start/end yer değiştirir). Var olan `SketchPoint` uç olarak verilirse paylaşılır.
- `curve.isFixed` tam tanımlı yapar; aynı doğru üzerindeki ardışık çizgilerin ortak noktası serbest kalır → uç noktalar da sabitlenir (süre ~2×). Ayrı kapalı hatlar ayrı profil; extrude `ObjectCollection` profil alır.
- Fitted spline: `fitPoints[0] = startSketchPoint`; ilk nokta sona eklenince kapalı (keskin uçta ilmek → firar çizgiyle kapatılır). Her fit noktası iki ölçüyle (`Veter * k`, `W * k`, `H * k`) bağlanınca tam tanımlı ve ölçeklenir.
- Sıra: önce eğriler, sonra ölçüler (sonradan çizilen çizgi "tam tanımlı değil" görünür).
- Spline her boyutta yeniden uydurulur (185 ↔ 322 mm'de alan %0.23 fark) → ölçekli kopyalar referans boyutta çizilip `scaleFeatures` ile ölçeklenir. **`createByString("A / B")` ölçekte yalnızca değeri saklar** → oluşturduktan sonra `scaleFactor.expression` yazılır.
- Süre: 61 noktada 120 ölçü ~14 s; 66 nokta/131 ölçü 25–30 s; `isComputeDeferred` hızlandırmaz.
- Loft: `loftFeatures.createInput` + `loftSections.add(profile | SketchPoint)`; nokta uç `setPointSharpEndCondition` / `setPointTangentEndCondition(v)`. 3+ kesitte loft kesit kutusunun dışına şişebilir (5 kesitte 2.65 mm) → kutu yalnızca uyarı.
- Gövde kesiti: 24 noktalı elips alanı π·W·H/4 ile 2.5e-7; süperelips n = 3'te −%0.05. Kesit başına 48 ölçü; 12 kesit 111 s (belge büyüdükçe yavaşlar).
- **Kesit hızı (probe_25, 11-16):** süreyi ölçü sayısı belirler; kesit başına süre belge büyüdükçe artar (altın gövde 27 kesit: 7 → 20 s, build'in %99'u). İfadeleri sonradan bağlamak kazandırmaz. `addSymmetry(p1, p2, yardımcı çizgi)` ölçüden ucuz: 12 süperelips kesitte bütün noktalar ölçülü 58.8 s, sol-sağ simetri 37.4 s, çeyrek simetri (13 ölçü + 17 simetri) **26.3 s**; üçü de tam tanımlı, alanlar ve düzenleme davranışı aynı → `sketcher.section` aynalı profillerde çeyrek simetri kullanır (`sections.mirror_sources`). Ölçülmüş profiller nokta düzeyinde aynalı değil (sol/sağ farklı yerden örneklenir) → hepsi ölçülü kalır.

- **Elips (probe_33, 11-29):** `sketchEllipses.add(merkez, büyük eksen noktası, elips üzerindeki nokta)` (sketch uzayı, cm).
  - Üyeler: `centerSketchPoint`, `majorAxisLine` / `minorAxisLine` (yardımcı çizgiler), `majorAxisRadius` / `minorAxisRadius`.
  - Tam tanımlı olması için:
    - merkezin orijinden iki konum ölçüsü (sıfırsa hizalama);
    - `addHorizontal(majorAxisLine)`;
    - `addEllipseMajorRadiusDimension` + `addEllipseMinorRadiusDimension`.
  - Hacim π·a·b·L ile birebir; yan yüz `EllipticalCylinderSurfaceType`.
  - Küçük yarıçap büyükten uzun yapılırsa hata yok.
  - `sketcher.ellipse` `{"superellipse": 2}` kesiti loft dışında böyle çizer (SolidWorks: probe_26).

## Yay, eğik düzlem, yüzeye kadar (probe_26, 11-23; SolidWorks probe_13 aynı sonuç)
- Sketch fillet (`sketchArcs.addFillet(çizgi, nokta, çizgi, nokta, r)`) köşeye bağlı ölçüleri korur (sanal köşe); 4 yaya `addEqual` + tek `addRadialDimension` → tam tanımlı, alan birebir, genişlik düzenlemesi izler.
- **Aynı koordinattaki iki noktaya** ölçü eklerken çözücü `VCS_SKETCH_OVER_CONSTRAINTS` verebilir (P1 u=60 varken P2 u=60): eğriler hedeften biraz kaydırılmış çizilir, ölçüler eklenir, sonra ifadeler yazılır → tam tanımlı, birebir. `addByThreePoints` + `addTangent(çizgi, yay)` teğet yay için yeter.
- `constructionPlanes.setByAngle(eksen, açı, taban)`: taban normali +eksen etrafında sağ el kuralıyla döner; sketch x = +eksen, y = n × x (XY/X, XY/Y, XZ/Z, XZ/X, YZ/Y ölçüldü); açı parametresi düzenlenebilir.
- Yüzeye kadar: `ToEntityExtentDefinition.create(yüz, False)` (silindir yüzü dahil), yön sketch normaline göre seçilir.

## İnce cidar, kör delik, açı yönü (probe_27, 11-25; SolidWorks probe_14 aynı geometri, hacimler birebir)
- İnce extrude: `ExtrudeFeatureInput.setThinExtrude(konum, kalınlık)`. Kapalı profilde `Side1` = içe, `Side2` = dışa, `Center` = ortalı (dikdörtgen, üçgen, daire); dış köşeler **keskin (miter)**. Açık profil `root.createOpenProfile(ilk_eğri, True)`; `Side1` tarafı çizim yönüne bağlı DEĞİL (L ileri/geri aynı) → taraf `body.pointContainment` ile denetlenir; kurulmuş feature'da konum değiştirmek "Didn't roll editing feature back" verir (silinip öbür konumla yeniden kurulur).
- İnce revolve API'de YOK (`RevolveFeatureInput`'ta thin üyesi yok). Yol: `geometricConstraints.createOffsetInput([eğriler] (liste, ObjectCollection değil), ValueInput)` + `addOffset2` → `childCurves` (keskin köşe, uçlar normal yönünde ötelenir), `dimension.parameter` ifadeli (3 mm'ye düzenleme izler); uçlar çizgiyle kapatılır → tek profil, revolve hacmi analitik (25911.856). Pozitif offset = ilerleme yönünün sağı. Yüzey revolve + `thickenFeatures` de çalışır ama gizli yüzey gövdesi kalır (seçilmedi).
- Kör delik: `setDistanceExtent(d)` + `tipAngle` (varsayılan 118, 180 = düz dip); derinlik silindir boyu (uç konisi ayrıca). Varsayılan yön sketch normalinin TERSİ; `isDefaultDirection = False` normal yönünde. `createCounterboreInput(çap, kademe çapı, kademe derinliği)`: derinlik üst yüzden kademe dahil (Ø18×5 + Ø10×15). Uç konisinin tepe kenarının geometrisi None → `fusion/measure.cone_faces` yarıçap 0 yazar.
- Açılı dairesel desen (`totalAngle`): pozitif açı = +eksen etrafında sağ el kuralı. Açılı revolve (`setAngleExtent(False, açı)`): pozitif açı profili SKETCH NORMALİNE doğru döndürür (XZ sketch / Z ekseninde sağ el kuralıyla aynı, XY / Y ekseninde ters; builder geometriden hesaplar).
- Malzeme (probe_28, 11-26): "Fusion Material Library" (Steel 7850 varsayılan, Aluminum 6061 2700, Iron Cast 7150, ABS Plastic 1060, Brass 8490, Copper 8940, Stainless Steel AISI 304 8000, Nylon 6/6 1130; "Cast Carbon Steel" ve PLA yok). `body.material = lib.materials.itemByName(ad)`; özel yoğunluk: `design.materials.addByCopy(m, ad)` + `materialProperties.itemByName("Density").value` (kg/m³), kütle izler. `getPhysicalProperties`: mass kg, centerOfMass cm, `getXYZMomentsOfInertia` dünya orijinine göre kg·cm² (çarpımlar −m·x·y), `getPrincipalMomentsOfInertia` ağırlık merkezine göre. `rootComponent.partNumber` / `description` yazılabilir.

## Taper, iki yönlü extrude, draft, sweep, rib (probe_29, 11-28; SolidWorks probe_20 aynı geometri, hacimler birebir)
- Eğimli extrude: `setOneSideExtent(DistanceExtentDefinition, PositiveExtentDirection, taperAngle)`; POZİTİF açı profili BÜYÜTÜR (60×40×30, 5° → 80149.5333 = prizmatoid, miter köşe).
- İki yönlü: `setTwoSidesExtent(ext1, ext2)`: 1. taraf sketch normali (+Z) yönünde.
- Draft: `draftFeatures.createInput(yüzler, nötr düzlem, isTangentChain)` + `setSingleAngle(False, açı)`; `isDirectionFlipped=False` → nötr düzlemden normal (+Z) yönünde ilerledikçe gövde DARALIR (64401.5739), True → genişler.
- Sweep: `features.createPath(ilk eğri, True)` (zincir) + `sweepFeatures.createInput(profil, yol, op)` + `orientation = PerpendicularOrientationType`; daire r5, L+yay yol → π r² L birebir (7628.0925).
- Rib: `ribFeatures.createInput([sketch eğrileri], kalınlık, hedef gövde)` (3 argüman; dökümana bak, `__doc__`); varsayılan sketch düzlemine simetrik, sonraki yüze kadar; köşe nervürü 111800 birebir. `webFeatures` de var.

- Ters trigonometri (probe_30, 11-28): `atan` / `asin` / `acos` parametre ifadelerinde aynı adlarla çalışır, sonuç açı birimiyle (45°, 30°, 60°); çeviri gerekmez.

## Kabuk (probe_20–24, 11-15)
- `shellFeatures.createInput([body], False)` + `insideThickness` dolu loft gövdesinde çalışır, ama 27 kesitli Tom Stanton loft'unda her kalınlık/yönde başarısız (`ASM_LOP_TWK_NO_LOOP`/`NO_VERT`); 5–10 kesitli parçalar kabuklanır; eğrilik yarıçapı her yerde > 2 mm.
- Eğrilik: `face.evaluator.parametricRange()` doğrudan `BoundingBox2D`; `getCurvature` tekil noktada hata atar.
- **İç loft:** `sketch.project(spline)` → bağlı `SketchFixedSpline` (construction yapılır); `sketch.offset(coll, yön noktası, cm)` → `SketchControlPointSpline` + `SketchOffsetCurvesDimension` (ifadesi değişkene bağlanır, tam tanımlı). Dış kesit düzenlenince iç izler; düzenle-geri al hacmi %0.07 oynatabilir. `spline.geometry.evaluator` (`spline.evaluator` yok).
- Açık kabuk (probe_26, 11-23): koleksiyona gövde yerine kaldırılacak yüzler (`findBRepUsingPoint`) → hacim birebir.
- Başkasının f3d'sinde `timeline.markerPosition = k` + `computeAll` ile geri alınabilir (92 öğede dakikalar). `getTSMDescription()` T-spline kafesini verir.

## STEP ve montaj (probe_08 11-12, probe_10/19 11-14/15)
- `importToNewDocument(createSTEPImportOptions)` pencere açmadan parametrik belge; montajda gövdeler `allOccurrences` altında, vekil gövdeler dünya koordinatında. PodRacer STEP Z-up → karşılaştırma yönden bağımsız.
- `importToTarget2(createFusionArchiveImportOptions(f3d), root)` parçayı parametrik bileşen olarak alır; çakışan değişken adlarına `_1` eklenir (düzenleme yalnızca o parçayı değiştirir).
- `addExistingComponent(c, birim)` kaynağın o anki konumunu kopyalar → her occurrence'a `transform2` + hemen `snapshots.add()` (yoksa `computeAll` geri alır); aynı f3d iki kez alınırsa iki bileşen.
- Çakışma: `createInterferenceInput(occs)` + `analyzeInterference`; `entityOne/Two` vekil gövde, `assemblyContext` None → analiz çift başına. Çakışma gövdesi hacmi `body.volume`. Değen yüzler `areCoincidentFacesIncluded` False'ta sonuç vermez.
- İçe almanın `Group…` öğeleri `UnknownFeatureHealthState` → sağlık kontrolü atlar. f3d değişkenleri korur, STEP korumaz.
- Joint'ler (probe_31, 11-28, `fusion/joints.py`):
  - **Geometri:** `JointGeometry.createByCurve(daire kenarı vekili, CenterKeyPoint)` → rigid joint iki kenar merkezini çakıştırır. Çerçeve eksenleri gövdeye bağlı DEĞİL, bu yüzden doğru flip ve açı okunamaz: önce `(False, 0°)` kurulur, plana kalan dönüş `D = R_plan·R_gotᵀ` ekseni ters çeviriyorsa flip edilir, eksen etrafındaysa açı eklenir. İki plakada üçüncü denemede `(True, 180°)` tuttu.
  - **Düzenleme:** eklenmiş joint düzenlenemez ("Cannot be edited before rolling back") → silinip yeniden kurulur. Silme ve `computeAll` sonrası BRep kenarları geçersizleşir ("object is invalid") → her denemede yeniden bulunur.
  - **Offset:** 1. geometrinin merkezini 2. geometrinin birincil ekseni boyunca taşır.
  - **Parça düzenlemesi:** rigid joint izler (`Plaka_Kalinlik` 2 → 3: üst plaka +1 mm Y); as-built rigid joint izlemez. `occ.isGrounded` zaman çizelgesinde `Pin` öğesi verir.
- Doğru cevap STEP'inde kesit (probe_32, 11-28): `measure.plane_sections` her halkayı ayrı verir; halka başına alan (shoelace), ağırlık merkezi ve asal boyutlar gövdenin ne olduğunu söyler (traktör direksiyonu: kol 35 × 15 elips, eksen (r 35, z 12) → (r 200, z 100); yatay ve dikey kesit alanları elipsle %0.05 içinde tutarlı).

## SolidWorks (2024, 32.3.1; lisans FortiVPN üzerinden; probe_01–03, 11-22)
- `pywintypes.IID(ProgID)` kayıtlıysa CLSID verir; `GetActiveObject` SW'yi başlatmaz, `Dispatch` başlatır → kullanılmaz. SolidWorks'ü ve VPN'i kullanıcı açar. (11-24) Süreç çalıştığı halde `GetActiveObject` MK_E_UNAVAILABLE verebilir (ROT kaydı yok; yönetici/oturum/sandbox farkı değil): kullanıcıdan SolidWorks'ü yeniden açmasını iste.
- Arayüz İngilizce, ama şablon Türkçe: varsayılan parça şablonu `C:\ProgramData\SolidWorks\SOLIDWORKS 2024\templates\Parça.prtdot`, düzlemler **"Ön Düzlem", "Üst Düzlem", "Sağ Düzlem"** → düzlemler yalnızca RefPlane sırasıyla bulunur.
- `sw/constants.py` değerleri `swconst.tlb` ile aynı (`constants.verify`); eksik sabitler `read_typelib_enums` ile okunur (ör. `swAllConfiguration` = 2).
- Geç bağlama (`sw/com.py`): argümansız metotlar özellik gibi gelebilir ya da "üye bulunamadı" verir → `flag(obj, …)` (`_FlagAsMethod`); boş nesne argümanı (`SelectByID2`/`Select4` Callout, `SaveAs` ExportData) `NOTHING = VARIANT(VT_DISPATCH, None)` (None → "tür uyuşmazlığı"); byref çıktı `byref_int()`.
- Modify penceresi: `swInputDimValOnCreate` okunur → kapatılır → `finally` ile eski değerine döner (doğrulandı). `AddDimension2` diyalog açmadan döner (0.03 s).
- Global değişken: `IEquationMgr.Add2(-1, '"Ad" = 20', True)` ve ölçü bağlama `'"D1@Sketch1" = "Ad"'` çalışır; `Parameter("D1@Sketch1").SystemValue` metre. Değer değiştirme: `SetEquation` yok, `SetEquationAndConfigurationOption` -1 döner ve değiştirmez; **`Equation(i)` özelliğine PROPERTYPUT** (`com.set_equation`) + `EvaluateAll` + `ForceRebuild3` → bağlı ölçü 20 → 25 izledi.
- `ForceRebuild3(False)` True; `Extension.GetWhatsWrongCount()` 0; `Extension.SaveAs(yol, swSaveAsCurrentVersion, Silent, NOTHING, byref, byref)` → errors 0, warnings 0, dosya oluşur; kayıttan sonra belge başlığı değişir (kapatırken yeniden okunur). `CloseDoc(başlık)` yalnızca o belgeyi kapatır.
- Ölçüm (probe_04/05): `LoadFile4(step, "r", NOTHING, byref)` STEP'i yeni belgeye alır (2–12 s, diyalog yok); `GetBodies2(0, True)`; hacim `GetMassProperties(1.0)[3]` (m³); sıkı kutu `GetExtremePoint(yön, byref x, y, z)`; `CylinderParams` = [orijin, eksen, r], `ConeParams` = [orijin, eksen, r, yarım açı rad]; yüz uzanımı ve içbükeylik `GetTessTriangles(True)`/`GetTessNorms()`'tan. 7 Fusion parçasında hacim, kutu, silindir ve koni grupları Fusion ile aynı.
- CATIA V5 (probe_12, 11-23): `LoadFile4(catpart, "r", NOTHING, byref)` 3D Interconnect ile diyalogsuz açar (16–29 s; kullanıcı ayarları: içe aktarma teşhisi sorulmaz, 3D Interconnect açık — yalnızca okundu). Ağaçta tek `MBimport`, CATIA feature'ı gelmez; yüz tipi `ISurface.Identity()` (swconst `PLANE_TYPE`… `BSURF_TYPE`). 30 traktör parçası yerel koordinatlarda.
- Fusion f3d keşfi: `scripts/fusion/explore_f3d.py` (bileşen başına `comp.features.*Features` sayıları, gövde/yüz tipi, oluşum, görünüş; kendi belgesi kapatılır).
- Builder (probe_06–10, `sw/builder.py`): `SketchManager.AddToDB=True` iken ortak uç noktalar kendiliğinden birleşir; ölçü `AddHorizontalDimension2`/`AddVerticalDimension2` (iki nokta) ve `AddDimension2` (çizgi boyu, daire çapı); model orijini (OriginProfileFeature'ın tek sketch noktası) her düzlem/yüz sketch'inden ölçülebilir; `GetConstrainedStatus()` 3 = tam tanımlı. Sketch yeniden adlandırılınca ölçü adları (`D1@Ad`) güncellenir; bağlama denklemleri ad verildikten sonra eklenir.
- Yön: `FeatureExtrusion3`/`FeatureCut4` 2. argüman `Flip` = kesilecek tarafı ters çevir; yön 3. argüman `Dir`: extrude `False` → sketch normali yönünde, kesme `False` → normalin tersine. Ölçü adları: extrude/kesme/revolve/fillet D1; pah mesafe-mesafe D1+D3 (`swChamferEqualDistance` sessizce hiçbir şey yapmaz); doğrusal desen D1/D2 adet, D3/D4 aralık; dairesel desen D1 adet, D3 toplam açı. Seçim işaretleri: revolve ekseni 16; doğrusal desen yön 1/2, tohum 4; dairesel desen eksen 1, tohum 4; ayna düzlem 2, tohum 1. Referans eksen (`InsertAxis2`, iki düzlem) yönü düzlem sırasına bağlı → `GetRefAxisParams` ile okunur.
- C.1 (probe_13, 11-23): köşe noktaları seçili `SketchManager.CreateFillet(r, swConstrainedCornerKeepGeometry=1)` ölçüleri korur, eşit ilişki + tek yarıçap ölçüsünü kendisi ekler (tam tanımlı). `CreateArc(merkez, baş, son, +1 ccw/−1 cw)` + `sgTANGENT`; çizgi uç noktası (0,0)'da olsa da model orijinine BAĞLANMAZ → hizalama ilişkisi gerekir; aynı koordinat sorunu yok. Kabuk `ModelDoc2.InsertFeatureShell(t, False)` (FeatureManager'da yok), seçili yüzler kaldırılır, hiç yüz seçili değilse kapalı kabuk; D1 = kalınlık. Eğik düzlem: taban düzlemi + referans eksen (mark 1) seçili, `InsertRefPlane(Angle=16, rad, Coincident=4, …)`; dönüş eksen FEATURE'ının yönüne göre → `GetRefAxisParams` işareti −1 ise `OptionFlip` (256) ile Fusion'la aynı normal; D1 açı. Yüzeye kadar: sketch (mark 0) + yüz (mark 1), `swEndCondUpToSurface` (4), `Dir=False`.
- Hole Wizard (`HoleWizard5`): yalnızca seçilen tablonun boyutlarını kabul eder (ISO matkap tablosunda Ø40 yok → None); ISO cıvata açıklığı `"M8"` = ISO 273 normal (6.6/9/11). Konum alt sketch'inde noktalar `SetCoords` + orijinden ölçü; çap `"Thru Hole Dia.@<profil sketch>"` denklemle sürülür. `RevDir=False`: düzlemde normal yönünde, yüzde malzemeye doğru.
- C.2a (probe_14, 11-25):
  - İnce extrude `FeatureManager.FeatureExtrusionThin2` (30 argüman; `Thk1`, `RevThinDir` oluştururken ETKİSİZ): tek yön = kapalı profilde DIŞA, açık profilde ilerleme yönünün SAĞINA; içe/sola ve ortalı için `GetDefinition()` + `AccessSelections(model, NOTHING)` + `ThinWallType` (`swThinWallOppDirection` 1, `swThinWallMidPlane` 2) + `ModifyDefinition`. Köşeler keskin (Fusion'la aynı hacim). Ölçüler D1 derinlik, D5 kalınlık.
  - İnce revolve `FeatureRevolve2(…, IsThin=True, …, ThinType, t, t, …)`: 0 = ilerleme yönünün sağı (Fusion pozitif offset ile aynı hacim), 1 = sol, 2 = ortalı; D1 açı, D3 kalınlık.
  - Hole Wizard ölçüleri SONRADAN standart dışı değere çekilir (tablo boyutu gerekmez): yeniden kurulumda geometri izler. Profil sketch ölçü adları: basit kör `Hole Dia.`, `Hole Depth`, `Drill Angle` (oluşturmada 0 → uç açısı yazılmalı; 180 = düz dip); kademeli `Hole Dia.`, `Hole Depth` (üstten, kademe dahil), `C'Bore Dia.`, `C'Bore Depth`, `Drill Angle`; havşalı (boydan boya) `Thru Hole Dia.`, `Thru Hole Depth`, `Near C'Sink Dia.`, `Near C'Sink Angle`. Tablo dışı ilk boyut (ör. ISO matkap "Ø10.0", soket başlı "M8" kademe) inç varsayılanıyla kurulur → ölçüler hemen yazılmalı. SolidWorks uç konisinde tepe yarıçapı yok (min çap = delik çapı).
  - probe_17 (11-27): kapalı profilde ince cidar tarafı çizim yönüne BAĞLI DEĞİL: extrude tek yön = dışa; revolve ThinType 0 dışa, 1 içe (oluştururken etkili), 2 ortalı. Açık zincirde "ilerlemenin sağı" SKETCH çerçevesinde: spec (u, v) çerçevesi aynalıysa (det < 0) sol/sağ yer değiştirir (`SketchBuilder.mirrored`). Nokta-gövde içerme API'si yok (IBody2'de yok).
  - probe_18 (11-27): açılı revolve `ReverseDir=False` = referans EKSEN FEATURE'ının yönünde sağ el kuralı (XY/Y, YZ/Z, XZ/X, XZ/Z dördü de); eksen feature'ı −eksen yönündeyse `ReverseDir=True`. Fusion'dan farklı (orada sketch normaline doğru).
  - Matkap ucu konisinin tessellation'ı tepe noktasıyla başlar → içbükeylik eksenden en uzak noktadan (`specs/faces.concave_of`).
  - Açılı revolve `FeatureRevolve2` açı + `ReverseDir`; açılı dairesel desen `FeatureCircularPattern5(n, açı, Flip, …, EqualSpacing=True)`: eksen feature'ı +eksen yönündeyse `False` = sağ el kuralı (Fusion'la aynı), eksen ters ise çevrilir.
- C.2b (probe_20, 11-28), hacimler Fusion'la birebir:
  - eğimli extrude `FeatureExtrusion3(…, Dchk1=True, Ddir1, Dang1)`: `Ddir1=True` dışa (büyür), False içe;
  - iki yönlü `Sd=False`, `T2=Blind`, `D2`: D1 sketch normali yönünde;
  - draft `FeatureManager.InsertMultiFaceDraft(açı, FlipDir, False, 0, False, False)`: nötr düzlem mark 1, yüzler mark 2 (`CreateSelectData().Mark`); `FlipDir=False` → normal yönünde daralır (Fusion'la aynı);
  - sweep `InsertProtrusionSwept4(… 20 argüman)`: profil mark 1, yol mark 4;
  - probe_21: ölçü adları taper `D1` derinlik + `D3` açı (`Ddir1=True` extrude ters yöne de gitse büyütür), iki yönlü `D1`/`D2`, draft `D1`, rib `D1`, sweep ölçüsüz; draft `FlipDir=False` Front/Top/Right'ta düzlem normali (+Z/+Y/+X) yönünde daraltır.
  - rib `FeatureManager.InsertRib(Is2Sided, …, Thickness, 0, ReverseMaterialDir, …, IsNormToSketch, …)`: dönüş değeri feature DEĞİL (False/None) → `session.last_feature`; yanlış malzeme yönünde hata vermeden hiçbir şey eklemez → hacim artmadıysa ters yönle yeniden.
- Ters trigonometri (probe_22, 11-28): denklemde `atn`, `arcsin`, `arccos` (atan/asin/acos/arctan reddedilir, Add2 −1); sonuç derece (MMGS) → `sw/expr` çevirir.
- A.1 (11-28): sabit DXF hattı = çizgi/yay + `sgFIXED` (eğri ve uç noktaları) → tam tanımlı. Hole Wizard bir REFERANS DÜZLEMDE ilk noktayı düzlemin orijinine koyar; orijin malzeme dışındaysa `HoleWizard5` None döner → düzlemdeki gövde yüzü (ilk delik noktasını içeren) seçilir, yön yüz kuralıyla (dış normal).
- A.2 (probe_24/24b, 11-28):
  - **Spline:** `CreateSpline2(VARIANT(VT_ARRAY|VT_R8, xyz…), True)`; fit noktaları `GetPoints2` (kapalıda ilk nokta tekrar verilir). Her fit noktası iki ölçüyle bir çapa noktasından konumlanır → tam tanımlı, düzenlemede izler. Yeni çizgi uçları spline noktalarıyla birleşmez → `sgCOINCIDENT`; simetri eksenlerinin iki ucu da bağlanır (yoksa 2 serbest nokta).
  - **Loft:** `InsertProtrusionBlend2` / `InsertCutBlend`. Kesitler `SelectByID2(sketch adı, "SKETCH", başlangıç noktası, True, mark 1, …)` ile seçilir: `Select4` ile seçilirse kesitler burulur (−%28 hacim). Nokta uçta teğetlik tip 1.
  - **Kabuk:** SolidWorks kabuğu çok kesitli spline loft'ta çalışır (Fusion'da başarısızdı) → `inner_loft` = kapalı kabuk.
  - **Sıfır ötelemeli düzlem:** ölçüsü yoktur → taban düzlemi kullanılır.
  - **Denklemler:** başta tekli eksiyi kabul etmez → `0 - …`.
- Elips ve kütle doğruluğu (probe_26/26b/26c, 11-29):
  - **Elips:** `SketchManager.CreateEllipse(merkez xyz, büyük eksen noktası xyz, küçük eksen noktası xyz)`, sketch koordinatında m; dönen segment tip 2.
    - Noktalar: `GetCenterPoint2` / `GetMajorPoint2` / `GetMinorPoint2`.
    - Tam tanımlı (durum 3) olması için:
      - merkez konumu (sıfır koordinat hizalanır);
      - merkez → büyük eksen noktasına yatay/düşey nokta ilişkisi;
      - merkez → büyük ve küçük noktaya birer yatay/düşey ölçü.
    - Düzenlemede küçük eksen büyükten uzun olursa rebuild hatasızdır, hacim doğrudur.
    - Yan yüz yüzey tipi 4009 (extrusion).
  - **Kütle özelliği doğruluğu:** varsayılan düşük seviyede extrude elipsin hacmi +%0.024 çıkar (uç yüzün `GetArea`'sı +%0.07). Yüksek doğruluk: `Extension.CreateMassProperty2()` → `AccuracyLevel = 2` (`swMassPropertyAccuracyLevel_Higher`) → `Recalculate()` → rebuild → `Recalculate()` (+%0.00001).
    - Seviye belgeye kaydolur ama ancak bir rebuild'den sonra etkili olur; boş belgede ayarlamak işe yaramaz.
    - `body.GetMassProperties` seviyeyi hiç kullanmaz.
    - `sw/measure.mass_property` tek gövdeli parçada hacmi ve kütleyi böyle okur. Eski spline direksiyonun Fusion'a göre −%0.012 farkı da buydu.
  - **Tip bilgisi:** canlı SolidWorks nesnesi tip bilgisi vermez (`GetTypeInfo` "geçersiz dizin"); imzalar `sldworks.tlb`'den okunur (probe_26b).
- Montaj (probe_25, 11-28, `sw/assembly.py`):
  - **Belge ve parçalar:** şablon kullanıcı tercihinden (`swDefaultTemplateAssembly` 9, burada Türkçe `Montaj.asmdot`). Parçalar `OpenDoc6(Silent|ReadOnly)` ile açılır, kaydedilemez.
  - **`AddComponent5(x, y, z)`:** parçanın KUTU MERKEZİNİ oraya koyar. Ardından `Transform2` = `MathUtility.CreateTransform`. Dizi: yerel X, Y, Z eksenlerinin görüntüleri arka arkaya (R'nin sütunları), sonra t (m), ölçek 1; Y 90° ile doğrulandı. `IComponent2.Select4` 3 argümanlıdır (ShowPopup), sabitleme `FixComponent`.
  - **Yüz seçimi:** `GetBodies2` yüzleri PARÇA koordinatındadır. `PlaneParams` yüzeyin normalidir; dışa bakan normal `IFace2.Normal`'dır. Güvenli yol: parça belgesinin kendi yüzü (her seferinde yeniden okunur) → `IComponent2.GetCorrespondingEntity` → `IEntity.Select4`.
    - **Kullanılmaz:** `GetCorrespondingEntity(None)` ya da bileşen gövde yüzünün doğrudan seçimi. Bu iki çağrıdan biri SolidWorks'ü ÇÖKERTTİ; bileşen yüzü verilince `GetCorrespondingEntity` "tür uyuşmazlığı" verir.
    - **Kullanılmaz:** `SelectByID2(FACE, nokta)` görünüşe bağlıdır; montajda yanlış yüzü seçer ya da hiç seçmez.
  - **`AddMate5`:** hata durumu 1 = hatasız. Tipler: coincident 0 (anti-aligned 1 = temas), concentric 1 (CLOSEST 2; bileşen planın döndürmesiyle başlar), distance 5. Uzaklık mate'inde taraf `IMate2.Flipped` ile seçilir: -1 mm'de çevrildi.
  - **Tanım durumu ve çakışma:** `GetConstrainedStatus` 3 = tam tanımlı (sabit dahil). `InterferenceDetectionManager.TreatCoincidenceAsInterference=False` → değen yüzler sayılmaz; `IInterference.Volume` m³.
  - **Düzenleme:** parça denklemi YALNIZCA parça belgesi etkinken değişir (`ActivateDoc3`; montaj etkinken `set_equation` sessizce etkisiz). Montaj `ForceRebuild3` → mate'ler izler (+1 mm). Düzenleme parçayı "değişmiş" yapar; montajın `SaveAs`'i parçaları kaydetmez (salt okunur).
  - **Bağlantı:** `connection.status()` COM'u kapatır (`CoUninitialize`) → aynı süreçte ardından `connect` çağrılmaz.
- C.2m (probe_15, 11-26) malzeme ve kütle:
  - `PartDoc.SetMaterialPropertyName2("", "SOLIDWORKS Materials", ad)` dönüşü None; bulunamayan adda (ör. "PLA") HATA VERMEZ, önceki malzeme kalır → atamadan sonra `GetMaterialPropertyName2("", byref BSTR)` ile ad doğrulanır.
  - probe_16: ad birebir ve büyük/küçük harf duyarlı ("cast carbon steel" bulunmaz); veritabanı `""` = yalnızca SOLIDWORKS Materials; diğerleri .sldmat dosya adıyla (harf duyarsız): "SOLIDWORKS DIN Materials" (ör. "1.0038 (S235JRG2)"), "Custom Materials", "Sustainability Extras". `GetMaterialDatabases()` yalnızca yolları verir; malzemeleri listeleyen API yok.
  - Fusion kütüphaneleri `scripts/fusion/list_materials.py` → `specs/material_library/fusion.json` (Material 324, Additive 20, Nonlinear 12; "Steel, Cast" 7850).
  - Yoğunluklar (kg/m³): Cast/Plain Carbon Steel 7800, AISI 1020 7900, AISI 304 8000, Gray Cast Iron 7200, 6061 Alloy / 6061-T6 (SS) / 1060 Alloy 2700, Brass 8500, Copper 8900, ABS 1020, Nylon 6/10 1400.
  - Malzemesiz belgede kütle belge yoğunluğundan: `Extension.SetUserPreferenceDouble(swMaterialPropertyDensity = 7, 0, kg/m³)` (varsayılan 1000); kütüphane malzemesi atanırsa onun yoğunluğu geçer; `SetMaterialPropertyName2("", "", "")` malzemeyi kaldırır. Var olmayan veritabanı yolu sessizce yok sayılır.
  - `Extension.CreateMassProperty()` + `UseSystemUnits = True`: `Mass` kg, `Volume` m³, `Density`, `CenterOfMass` m, `GetMomentOfInertia(0)` ağırlık merkezinde 3×3 kg·m² (köşegen pozitif), `(1)` koordinat sisteminde, `PrincipleMomentsOfInertia`. Küp 10×20×30, 7800: 46.8 g, Ixx 5.07e-6 (analitik).
  - Özel özellik `CustomPropertyManager("").Add3(ad, swCustomInfoText 30, değer, swCustomPropertyDeleteAndAdd 1)` → 0.
- Export (probe_11, `sw/export.py`): `Extension.SaveAs` .SLDPRT (Silent) belge başlığını dosya adı yapar → kapatırken başlık yeniden okunur; .step Silent|Copy (belge SLDPRT kalır; içe aktarılan STEP de `<ad>.SLDPRT` başlığıyla açılır, hacim/kutu aynı). Görünüş: belgenin sketch/düzlem/orijin/eksen anahtarları (196/5/6/4) kapatılır, `ShowNamedView2('', ID)`, `ViewZoomtofit2`, `ActiveView.DisplayMode` 5 (gölgeli+kenar) / 3 (gizli kenar kesik), .png SaveAs (ekran çözünürlüğünde). Durum: `connection.status()` her iş parçacığında `CoInitialize` + `GetActiveObject` (SolidWorks'ü başlatmaz).
