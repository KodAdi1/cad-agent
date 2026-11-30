# Ortam

Son güncelleme: 2026-11-08 (Faz 2.1)

## Makine ve araçlar
| Konu | Değer | Nasıl doğrulandı |
|---|---|---|
| İşletim sistemi | Windows 11 Pro 10.0.26300 | oturum ortam bilgisi |
| Python (venv) | 3.13.5 (tags/v3.13.5:6cb20a2, MSC v.1943), 64-bit, taban `C:\Python313` | `.venv/Scripts/python.exe -` → `sys.version`, `platform.architecture()`; `.venv/pyvenv.cfg` |
| pywin32 | 312 | `.venv/Lib/site-packages/pywin32.version.txt`, `pywin32-312.dist-info`; `import win32api, pythoncom, win32com.client` OK |
| git | `master`, ilk commit `0942c3d Faz 0: proje iskeleti` | `git log --stat`, `git status` |
| Autodesk Fusion | 2706.1.17 kurulu (kullanıcı başına kurulum) | kayıt defteri `HKCU\...\Uninstall` → DisplayName "Autodesk Fusion" |
| SolidWorks | **Kuruldu ama lisans yok, açılamıyor (kullanıcı, 2026-11-09) — açılmayacak, SolidWorks scriptleri çalıştırılmayacak; lisans gelince kullanıcı açar.** 2026-11-08 notu: kurulum sürüyordu. Diskte: `C:\Program Files\SOLIDWORKS Corp\SOLIDWORKS\SLDWORKS.exe` FileVersion 32.3.1.0002 (SOLIDWORKS 2024). COM: `HKCR\SldWorks.Application\CLSID` = `{afbec3b2-b1a6-4908-b608-d97d2aab5498}` → LocalServer32 bu exe, ProgID `SldWorks.Application.32`. Ana ürün Uninstall listesinde henüz yok (yalnızca "CEF for SOLIDWORKS Applications 123.0.32733.0") — kurulum bitmediği için | `sw.connection.is_registered()` (pozitif kontrol: `Scripting.FileSystemObject` True), kayıt defteri CLSID/LocalServer32, `Get-Item` sürüm bilgisi. İlk keşifte yalnızca `CurVer` alt anahtarına bakılıp yanlışlıkla "kayıt yok" denmişti (bkz. lessons) |

## CAD bağlantısı
- SolidWorks: pywin32 → COM (`win32com.client.GetActiveObject("SldWorks.Application")`). Kurulunca doğrulanacak.
- Fusion: COM arayüzü yok. API yalnızca Fusion'ın gömülü Python'unda ve ana thread'de çalışır.
  Proje içi add-in köprüsü kullanılır: `fusion_addin/CadAgentBridge` (ayrıntı: aşağıda "Fusion köprüsü").

## Fusion
| Konu | Değer | Kanıt |
|---|---|---|
| Fusion sürümü | 2706.1.17 | heartbeat, probe_01_api |
| Fusion gömülü Python | **3.14.7** (venv 3.13.5'ten farklı; Fusion içinde çalışan kod ikisiyle de uyumlu olmalı) | probe_01_api `sys.version` |
| Arayüz dili | English (`UserLanguages.EnglishLanguage`) | probe_01_api |
| Modelleme yönelimi | **Y-up** (`YUpModelingOrientation`) → zemin ("üst") düzlemi `xZConstructionPlane` | probe_01_api |
| Varsayılan tasarım birimi | mm | probe_01_api |
| Ağ | Fusion "Server Verification Warning" verdi (sertifika doğrulanamadı); kullanıcı **Work Offline** seçti. Sistem saati doğru, WinHTTP proxy yok | kullanıcı ekranı, `date`, `netsh winhttp show proxy` |

### Fusion köprüsü (CadAgentBridge)
- Kurulum: Fusion › Utilities › Add-Ins › Scripts and Add-Ins › Add-Ins › "+" → `C:\dev\cad-agent\fusion_addin\CadAgentBridge` → Run (Run on Startup kapalı).
- Çalıştırma: `.venv/Scripts/python.exe scripts/fusion_run.py <is_adi>`; durum: `--status`.
- Çıkış kodları: 0 ok, 1 iş başarısız, 2 köprü çalışmıyor, 3 zaman aşımı, 4 geçersiz iş adı.
- Dosyalar: `outputs/_bridge/{inbox,running,results,done}/`, `heartbeat.json`, `addin_errors.log`. Hiçbir dosya silinmez; büyürse kullanıcı temizler.

### Doğrulanmış API davranışları (probe_01_api, 2026-11-08)
- İç uzunluk birimi **cm**: `"20 mm"` parametresinin `.value` = 2.0. `ValueInput.createByReal` iç birimle (cm) yorumlanır; ifade için `createByString`.
- Origin düzlemleri (property ile alınır): XY normal +Z; **XZ normal +Y, sketch X = model +X, sketch Y = model −Z**; YZ normal +X, sketch X = model −Z, sketch Y = model +Y.
- XZ'de pozitif ekstrüzyon +Y yönüne gider (bbox Y 0..1 cm).
- `SketchLines.addTwoPointRectangle` köşe noktalarını paylaşır (4 köşe + orijin = 5 nokta) ama **hiç geometrik kısıt eklemez**. Yatay/dikey kısıtlar elle eklenmeli; yoksa ölçü değişince şekil bozulur (25 mm'de 7.5 yerine 6.75 cm³).
- `addDistanceDimension(p1, p2, orientation, textPoint)` diyalog açmaz (iş 0.99 s'de bitti); otomatik parametre adları öngörülemez (`d4`, `d5`).
- `dim.parameter.expression = "Probe_En"` bağlar; `userParameter.dependentParameters.count` = 1 ile doğrulanır.
- `extrudeFeatures.addSimple(profile, ValueInput.createByString("Probe_Yukseklik"), NewBody)` → `DistanceExtentDefinition.cast(ext.extentOne).distance.expression` = `"Probe_Yukseklik"`.
- Otomatik adlar: `Sketch1..3`, `Extrude1`, `Body1`; `.name` ataması timeline adını değiştirir.
- Hacim: `getPhysicalProperties()` varsayılanı **Low = ±%1** → `VeryHighCalculationAccuracy` kullan. Kutu için `body.volume` = VeryHigh = 6.0 cm³.
- `body.boundingBox` kutu için sıkı (min/max eksen hizalı); `measureManager.getOrientedBoundingBox` ve `orientedMinimumBoundingBox` da mevcut.
- Parametre değişince gövde nesnesi geçerli kalır (`isValid` True), model otomatik yeniden hesaplanır.
- `Document.close(False)` değişiklikleri atarak kapatır; **`close(True)` kullanıcıya kaydetme sorusu açar (modal) → işlerde yasak**.
- `Documents.add` / `Document.close` komut olaylarının içinde desteklenmez; köprünün custom event'i komut değil, çalışıyor.
- `Viewport.saveAsImageFile(path, w, h)` → True; `ViewOrientations` ID'leri: Front 3, Top 10, Right 9, IsoTopRight 7.

### Köprü zamanlaması (Faz 2.1)
- Fusion uzun bir API çağrısındayken ana thread yorumlayıcıyı bırakmaz; add-in'in poll thread'i heartbeat yazamaz. probe_02'nin ilk çalışması 27 s sürdü, heartbeat 10 s'den fazla eskidi, istemci "köprü durdu" dedi; iş aslında başarıyla bitmişti.
- İstemci (`scripts/fusion_run.py` `submit_job`): iş `running/`'e alınmışsa (veya son heartbeat bir işin meşgul olduğunu söylüyorsa) eski heartbeat'te beklemeye devam eder; yalnızca zaman aşımı geçerlidir. Heartbeat `stopped` ise veya iş alınmamışsa kod 2. Testler: `tests/test_fusion_run_client.py` (sahte köprü, 4 test; eski mantık ilk testte kalır).

### Builder API davranışları (probe_02_builder_api + probe_03_builder_followup, 2026-11-08)
İfadeler ve parametreler:
- Fusion ifadeleri spec semantiğiyle aynı (20/20 eşleşme, `specs.expressions.evaluate` ile karşılaştırıldı): uzunluk ifadesindeki çıplak sayı mm (`P - 10` → 10 mm), açı ifadesindeki derece (`Aci + 15`, `360 / Adet`), trig argümanındaki çıplak sayı derece (`cos(30)` = 0.866), birimsiz parametreler `P * (Adet - 1)`, `Adet * 10` (mm), `sqrt(P * P + P * P)` doğru.
- **`pi` geçersiz, `PI` geçerli** → tek çeviri `pi` → `PI` (`fusion/expr.py`).
- Birimsiz parametre: `userParameters.add("Adet", createByString("3"), "", "")` → unit `""`; desen adedi olarak `createByString("Adet")` / `"Adet - 1"` çalışır.
- **Reddedilen parametre adları** (`RuntimeError: param name is not valid`): `A C E F J K N R S T V W Pa Hz In Ft Mm Deg Rad PI` (birim/sabit simgeleri; kısmen büyük-küçük harf duyarsız). Kabul: `G L M X Cm Aci Adet Pah Kalinlik Delik_Sayisi Cap_1 Boy_1`. Builder bu hatayı adıyla raporlar.
- `design.unitsManager.evaluateExpression(expr, "mm")` ve `isValidExpression(expr, unit)` çalışır (`UnitsManager` `adsk.core` altında).

Sketch, düzlem ve kısıtlar:
- Offset düzlem (`constructionPlanes.createInput().setByOffset(xZ, createByString("P"))`) çerçevesi tabanınkiyle aynı (x = +X, y = −Z).
- **Yüz sketch'inin x/y eksenleri yüze göre değişir; sketch normali her zaman dış normaldir** (6 kutu yüzü): +Y x=+Z y=+X; −Y x=−X y=−Z; +X x=−Z y=+Y; −X x=+Z y=+Y; +Z x=+X y=+Y; −Z x=−X y=+Y. → Spec (u, v) çerçevesi varsayılmaz; noktalar `sketch.modelToSketchSpace` ile çevrilir, yatay/dikey sketch koordinatından belirlenir.
- `sketches.add(face)` yüzün kenarlarını projekte eder (4 eğri, 1 profil); **`sketches.addWithoutEdges(face)`** temiz sketch verir (0 eğri).
- `Sketch.project` emekli; **`sketch.project2([entity], True)`** liste ister ve `SketchEntityVector` döndürür (`[0]`, `len()`; `.item` yok). Projekte model orijini: `isReference`/`isLinked` True, tam tanımlı.
- `geometricConstraints.addHorizontalPoints(p1, p2)` / `addVerticalPoints` mevcut; `addDistanceDimension(proj, pt, Horizontal, text)` negatif taraftaki noktada pozitif büyüklük verir; `parameter.expression = "P / 4"` noktayı tarafında tutar (−0.5 cm). Nokta H-hizası + ölçüyle tam tanımlı.
- `sketchDimensions.addDiameterDimension(circle, textPt)` çalışır.

Feature'lar:
- Extrude: `setOneSideExtent(DistanceExtentDefinition.create(v), Positive/Negative)`; **Positive = sketch normali** (yüzde dışa doğru: +X yüzünde join → x max 1.5 cm). `setSymmetricExtent(v, True)` = toplam uzunluk. Kesme: `ThroughAllExtentDefinition.create()`.
- **Delik**: `createSimpleInput(çap)` + `setPositionBySketchPoints(coll)` + `setAllExtent(dir)`; doğal (Positive) yön **sketch normalinin tersi** (docstring + ölçüm: YZ'de Positive −X, Negative +X, uzunluk 1.0 cm). Origin düzleminde delik çalışır → yedek yola gerek yok.
  - Eşleme: extrude `normal`→Positive, `reverse`→Negative; delik `reverse`→Positive, `normal`→Negative.
  - Kör delik: `setDistanceExtent(v)`; varsayılan uç açısı **118°** (hacim > silindir); `tipAngle = createByString("180 deg")` → düz taban, hacim silindirle eşit.
- Desen: `rectangularPatternFeatures.createInput(coll, eksen, adet, aralık, SpacingPatternDistanceType)` + `setDirectionTwo(eksen, adet, aralık)`; **negatif aralık yönü çevirir**. `circularPatternFeatures.createInput(coll, yConstructionAxis)` + `quantity` / `totalAngle` / `isSymmetric=False`. Feature (HoleFeature) desenlenebilir.
- Ayna: `mirrorFeatures.createInput(coll, xYConstructionPlane)` çalışır.
- Revolve: `revolveFeatures.createInput(profile, xConstructionAxis, NewBody)` + `setAngleExtent(False, "360 deg")` (hacim 2π cm³ beklenen).
- Fillet: `createInput()` + `edgeSetInputs.addConstantRadiusEdgeSet(edges, r, True)`.
- Pah: `createInput2()` + `chamferEdgeSets.addEqualDistanceChamferEdgeSet(edges, d, True)`; düz kenar ve dairesel kenarda kaldırılan hacim analitik değerle eşleşti (0.01 / 0.0932006 cm³). Non-manifold kenarda (teğet delik) `CANNOT_CHAMFER_NONMANIFOLD_EDGE`.

Seçim ve ölçüm:
- `component.findBRepUsingPoint(pt, BRepEdgeEntityType|BRepFaceEntityType, tol_cm, True)` kenar/yüz bulur; 0.05 mm sapmayla tolerans 0.1 mm'de 1 kenar.
- Yüz dış normali: `face.evaluator.getNormalAtPoint(face.pointOnFace)` (`geometry.normal` alt yüzde ters: `isParamReversed`).
- Silindirik yüzler: `adsk.core.Cylinder` (origin, axis, radius); **bir delik iki yarım silindir yüzü olarak gelebilir** (aynı eksen/çap tekrar eder) → delik eşleştirmesi eksen + çapa göre tekilleştirir. Delik silindirinin `axis` değeri delme yönündedir (yüzde Positive → −Y, YZ'de Negative → +X); eşleştirmede eksen işareti yok sayılır.

### Builder notları (Faz 2 build'leri, 2026-11-08)
- Kullanım: `.venv/Scripts/python.exe scripts/build_part.py <spec.json> [--edit Degisken=deger] [--export]`; bozuk spec Fusion'a gönderilmez. Kendi belgelerini kapatma: `scripts/fusion_run.py close_owned --arg keep=<Parca>`.
- Yüz sketch eksenleri aynı normalli yüzlerde bile değişebilir: taban_plaka üst yüzünde x=v y=u, l_braket üst yüzünde x=u y=v → `frames.sketch_axes` her sketch'te ölçer.
- Spec `face` noktası daha önce açılmış bir deliğin boşluğuna düşebilir (flans `Civata_Delik`): `findBRepUsingPoint` yüz bulamaz → aynı düzlem + aynı dış normalli en büyük yüz (`face_method: largest_coplanar`).
- Fusion'ın feature başına oluşturduğu, ölçü olmayan model parametreleri (rol → varsayılan): `TaperAngle` 0 (extrude), `TangencyWeight` 1 (fillet), `TipAngle` 118° (delik), `TotalAngle` 360° (dairesel desen, açı yoksa), `AlongAngle` 360° (revolve, açı yoksa). Builder bunları yalnızca varsayılan değerinde kabul eder (`builder.FUSION_DEFAULTS`); diğer her model parametresi bir kullanıcı parametresine başvurmalı.
- Negatif yönlü extrude mesafesini Fusion `-( Cep_Derinlik )` olarak saklar (hacim doğru).
- Rol adları: sketch `Linear Dimension-n` / `Diameter Dimension-n`, extrude `AlongDistance`, delik `HoleDiameter`, dikdörtgen desen `countU`/`CountV`/`uSpaceDistance`/`vSpaceDistance`, dairesel desen `countU`, fillet `Radius`, pah `Distance`.
- Kaydedilmemiş belgeye ad verilebilir: `doc.name = "L_Braket"` (probe_04; sekmede görünür, Kaydet penceresinin varsayılanı olur). Kök bileşen adı kaydetmeden değiştirilemez (`root component name cannot be changed`, "(Unsaved)" kalır).

### Görünüş ve ölçüm notları (Faz 3, 2026-11-09)
- `adsk.core.VisualStyles`: Shaded 0, ShadedWithHiddenEdges 1, ShadedWithVisibleEdgesOnly 2, Wireframe 3, WireframeWithHiddenEdges 4, WireframeWithVisibleEdgesOnly 5. `adsk.core.CameraTypes`: Orthographic 0, Perspective 1, PerspectiveWithOrthoFaces 2. Varsayılan kamera bu kurulumda ortografik (probe_05_views).
- `viewport.visualStyle` ve `camera.cameraType` okunur/yazılır (`vp.camera = cam` ile); geri yükleme sonrası değerler aynı okunur, kullanıcının etkin belgesi ve görünüm ayarı değişmez.
- WireframeWithHiddenEdges gizli **gerçek kenarları** kesik çizer (cep tabanı). Silindir siluetleri kenar değildir ve hiçbir stilde gizli çizgi olarak çizilmez; Wireframe görünen siluetleri düz çizer. Teknik resim görünüşleri bu yüzden delikleri yalnızca kendi eksenlerine bakan görünüşte (daire) gösterir. Daireler ekran tessellasyonu nedeniyle hafif çokgen görünür.
- Yüz ölçümleri: `face.boundingBox`, `face.area`, `face.pointOnFace`, `face.evaluator.getNormalAtPoint` çalışır; silindir grupları bu sürümde tek yüz geldi (delikler, fillet'ler, mil kademeleri).

### Sabit sketch geometrisi (probe_06_fixed_profile + probe_07_fixed_loop_diagnose, 2026-11-12)
- `sketchArcs.addByThreePoints(start, orta, bitiş)`: yay her zaman saat yönünün tersine saklanır. Saat yönünde verilen yayda `startSketchPoint` ve `endSketchPoint` yer değiştirir; uçlar geometriyle eşlenmelidir.
- Başlangıç ya da bitiş olarak mevcut bir `SketchPoint` verilebilir; uç paylaşılır (kapalı hat tek profil olur).
- `curve.isFixed = True` eğriyi tam tanımlı yapar ve bütün eğrileri sabit bir sketch'te `sketch.isFullyConstrained` True olur. **İstisna:** aynı doğru üzerindeki iki ardışık çizginin ortak noktası serbest kalır (`SketchPoint.isFullyConstrained` False). Bu yüzden builder her eğrinin iki uç noktasını da sabitler.
- Sabit `SketchPoint` (`isFixed = True`) tam tanımlıdır ve delik konumu olarak kullanılabilir.
- Tek sketch'te ayrı kapalı hatlar ayrı profil verir; `extrudeFeatures.createInput` profil yerine `ObjectCollection` kabul eder (hepsi tek kesme).
- İç içe iki hat tek sketch'te 2 profil verir: halka (2 döngü) ve iç hat.
- Süre: 64 parçalı hatta çizim 0.24 s, eğri sabitleme 1.46 s; uç noktaları da sabitlemek süreyi yaklaşık iki katına çıkarır (38 parçalı hat 1.8 s → 4.1 s).

### STEP içe aktarma ve havşa (probe_08_step_import + probe_09_countersink, 2026-11-12 / 2026-11-14)
- `importManager.importToNewDocument(createSTEPImportOptions(yol))` pencere açmadan yeni bir belge döndürür (`FusionDocument`, parametrik). `close(False)` sorusuz kapatır; belge sayısı önce = sonra, kullanıcının etkin belgesi değişmez. PodRacer montajı (7 MB): içe aktarma 7.5 s, ölçüm 2.3 s.
- İçe aktarılan montajda gövdeler `rootComponent.allOccurrences` altındadır; `occurrence.bRepBodies` vekil gövdeler montaj (dünya) koordinatındadır.
- PodRacer STEP'i Z yukarı; bizim build'lerimiz Y yukarı. Karşılaştırma bu yüzden yönden bağımsızdır.
- `holeFeatures.createCountersinkInput(delik çapı, havşa çapı, açı)`: üçü de birimli ifade ya da parametre adı alır. Havşa, deliğin başladığı yüzde (sketch düzlemi) açılır: XZ düzleminden +Y yönünde açılan delikte alt yüz, öteleme düzleminden ters yönde açılan delikte üst yüz. Hacim formülle tutar (±%0.01); havşa çapı, açı ve delik çapı düzenlemeleri izlenir.
- Havşa derinliği plaka kalınlığına eşitse delikte silindir kalmaz, yalnızca koni olur; daha derinse koni plakanın öbür yüzünde delik çapından büyük bir çapla biter. İki durumda da hacim kesik koni formülüyle tutar.
- Havşalı delik yeni model parametresi rolleri ekler: `HoleDiameter`, `CSDiameter`, `CSAngle` (değişkene bağlanır), `TipAngle` (varsayılan, zaten `FUSION_DEFAULTS`'ta) ve `ExtraOffset` (0 mm; sıfır olduğu için bağlılık kontrolüne takılmaz).

### Profil kesiti ve loft (probe_12_airfoil_loft + probe_14_line_status, 2026-11-14)
- `sketchFittedSplines.add(ObjectCollection<Point3D>)` açık spline çizer; `fitPoints` birer `SketchPoint`'tir ve `startSketchPoint` = ilk fit noktası. Her fit noktası orijinden iki uzaklık ölçüsüyle (ifade `Veter * k`) konumlanınca spline tam tanımlı olur ve veter değişince kesit ölçeklenir (alan veter² ile, sapma 3e-6).
- İlk ve son noktası aynı olan nokta listesi kapalı (periyodik) spline üretir; keskin firarda ilmek yapıp 2 profil verebilir. Keskin firarlı profilde kapanış noktası atılır ve firar kısa bir çizgiyle kapatılır.
- Sıra: eğriler önce, ölçüler sonra. Ölçülü noktalara sonradan çizilen çizgi "tam tanımlı değil" görünür.
- 61 noktalı bir kesitte 120 ölçü yaklaşık 14 s sürer; `isComputeDeferred` belirgin hızlandırmaz.
- `loftFeatures.createInput(op)` + `loftSections.add(profile)`: iki kesitli loft düz yüzeylidir; benzer kesitlerde hacim A·L·(c₁² + c₁c₂ + c₂²)/(3c₁²) ile tutar. Öteleme düzlemindeki sketch'e nokta verirken model koordinatı düzlemin üzerinde olmalı (z = öteleme).

### Spline ölçek bağımlılığı ve ölçekli kesit (probe_15 … probe_18, 2026-11-14)
- Fusion fitted spline'ı her boyutta yeniden uydurur: aynı (ölçeklenmiş) MH-45 noktalarından geçen spline 185 mm'de 322 mm'dekinden oransal olarak %0.23 büyük alan verir. Fit noktaları tam yerinde (sapma 0); ölçüsüz düz spline'da da aynı (probe_16). Referans veter 10, 100 ve 322 mm'de fark çok küçük (6315.35–6315.38 mm², 322'ye ölçekli), 1 mm'de büyüktür (probe_17).
- `scaleFeatures.createInput(ObjectCollection(sketch), basePoint, factor)` bir sketch'i ölçekler; sketch tam tanımlı kalır, profili ölçeklenmiş hâlidir.
- **`ValueInput.createByString("A / B")` ölçek çarpanının yalnızca değerini saklar** (`ScaleFactor` model parametresi "3.22" olur, ifade kaybolur, düzenleme etkisiz). Feature oluşturulduktan sonra `scaleFeature.scaleFactor.expression = "A / B"` yazılmalıdır (probe_18).
- Ölçekli kesit tasarımı: hücum kenarı noktası orijine ölçülü; spline referans veterde, fit noktaları hücum kenarı noktasına ölçülü; sketch hücum kenarı etrafında ölçeklenir. Kesitler tam kopya (oran 0.999999998); uç veteri, kök veteri ve ok kayması düzenlemeleri izlenir; bağlı olmayan parametre yok.
- Bir profil kesiti (66 nokta, 131 ölçü) yaklaşık 25–30 s sürer.

### Montaj (probe_10_assembly, 2026-11-14)
- **Parçayı içe alma:** `importManager.importToTarget2(createFusionArchiveImportOptions(f3d), rootComponent)` export edilmiş bir parçayı bizim tasarımımıza bileşen olarak alır.
  - Yeni belge açmaz, pencere açmaz. Dönüş bir `ObjectCollection`'dır (1 occurrence); taban_plaka için yaklaşık 1 s.
  - Bileşen parametriktir: sketch'ler, feature'lar ve değişkenler gelir. `isReferencedComponent` False.
- **Değişken adları:** bileşenin değişkenleri tasarımın değişken listesine eklenir. Var olan bir adla çakışırsa sonuna `_1`, `_2` eklenir (ör. `Plaka_Kalinlik` → `Plaka_Kalinlik_1`).
  - Böyle bir değişken montajdan düzenlenince yalnızca o parça değişir. Örnekte üst plakanın kalınlığı 1.5 → 3 mm yapıldı; hacim tam iki kat oldu, alt plaka değişmedi.
- **Aynı parçanın kopyası:** `occurrences.addExistingComponent(bileşen, Matrix3D)` aynı bileşenin yeni bir kopyasını verilen konumda oluşturur. Timeline'da `CopyPaste` olarak görünür; konum `computeAll` sonrasında korunur.
- **Birim matrisle kopya** (probe_19_instance_transform, 2026-11-15): `addExistingComponent(bileşen, birim matris)` kaynak occurrence'ın o anki konumunu kopyalar.
  - Kaynak (0, 1, 0)'a taşınıp Y etrafında 180° döndürülmüşse yeni kopya da oraya gelir.
  - Birim olmayan bir matris (ör. (5, 0, 0)) olduğu gibi uygulanır.
  - Kaynak hiç taşınmamışsa ya da kopya kaynaktan önce oluşturulmuşsa kopya orijinde kalır.
  - Çözüm: kopyaya `transform2 = matris` yeniden atanır ve `snapshots.add()` çağrılır; konum `computeAll` sonrasında (0, 0, 0)'da kalır.
  - Aynı f3d iki kez içe alınırsa iki ayrı bileşen oluşur (`sabit_plaka`, `sabit_plaka (1)`).
- **Çakışma sonucunun hangi occurrence'a ait olduğu:** `entityOne`/`entityTwo` birer `BRepBody`'dir; `assemblyContext` ve `nativeObject` None döner, `entityToken` occurrence gövdeleriyle eşleşmez. Sonucu yerleşime bağlamak için analiz occurrence çiftleri için ayrı ayrı çalıştırılır.
- **Konumu sonradan değiştirme:** `occurrence.transform2 = Matrix3D` atanınca `snapshots.hasPendingSnapshot` True olur.
  - Hemen ardından `design.snapshots.add()` çağrılırsa konum korunur ve timeline'a `Position1` girer.
  - Çağrılmazsa ilk `computeAll` konumu geri alır. Snapshot `computeAll`'dan sonra alınırsa da konum geri dönmüş olur.
- **Dünya koordinatı:** occurrence'ın `bRepBodies`'i vekil gövdelerdir ve geometrileri dünya koordinatındadır. `measure.cylinder_groups` kaydırma ve +Y etrafında 90° döndürmeden sonra delik konumlarını doğru verir (x' = z, z' = −x).
- **Çakışma analizi:** `design.createInterferenceInput(ObjectCollection<Occurrence>)` + `analyzeInterference`. Her sonuçta `entityOne`/`entityTwo` vekil gövdedir.
  - `interferenceBody` geçici bir gövdedir. **Hacmi `getPhysicalProperties` ile 0 gelir; `body.volume` doğru değeri verir.** Örnek: 10 mm'lik iki plaka 5 mm iç içe → çakışma hacmi tam V/2.
  - `areCoincidentFacesIncluded = False` iken yüz yüze değen parçalar sonuç vermez. True iken hacmi 0, tek yüzlü bir sonuç döner. Ayrık parçalar her iki durumda da sonuç vermez.
- **Timeline grupları:** içe almanın oluşturduğu `Group1…` öğelerinin sağlık durumu `UnknownFeatureHealthState`'tir (`isGroup` True). Sağlık kontrolü grupları atlamalıdır.
- **Export:** montaj f3d ve STEP olarak export edilir. İkisi de geri okununca aynı sayıda occurrence ve gövde, aynı toplam hacim verir. f3d değişkenleri korur (19), STEP korumaz (0).

### Gövde: kapalı kesit, çok kesitli loft, nokta uç, kabuk (probe_20, probe_21, 2026-11-15)
- **Kapalı spline:** `sketchFittedSplines.add` noktaları, ilk nokta sona yeniden eklenince kapalı spline verir (`isClosed`, fit noktası sayısı tekrarsız sayı).
  - Her fit noktası sabit bir merkez noktasından `W * k` ve `H * k` ölçüsüyle (k = 0 ise dikey ya da yatay hizayla) bağlanınca sketch tam tanımlı olur.
  - En ya da boy düzenlemesi alanı tam oranında değiştirir (1.2 → 1.1999994).
  - 24 noktalı elipsin alanı π·W·H/4 ile 2.5e-7 bağıl farkla tutar. Süperelips n = 3'te fark −%0.05 (köşe yaklaşımı).
- **Süre:** her kesit 48 ölçü. 5 kesit 21 s; 12 kesit 111 s, belge büyüdükçe kesit başına süre artıyor. Loft 1 s'nin altında.
- **Loft şişer:** 3 ve daha fazla kesitli loft kesitlerin arasında kesitlerin kutusunun dışına taşabilir (5 kesitte 2.65 mm). Kutu beklentisi yalnızca uyarı sınırı olabilir.
- **Nokta uç:** `loftSections.add(SketchPoint)`, ilk ya da son kesit olarak. `LoftSection.setPointSharpEndCondition()` / `setPointTangentEndCondition(ValueInput)` var; ikisi de sağlıklı gövde verir.
- **Kabuk:** `shellFeatures.createInput(ObjectCollection[body], False)` + `insideThickness` → yüz kaldırmadan kapalı kabuk (dolu loft gövdesinde sağlıklı).
- **Kesit ölçümü:** dolu gövdede `TemporaryBRepManager.planeIntersection(body, plane)` bir **tel** gövdesi döndürür (yüz yok). Alan için `createFaceFromPlanarWires([tel])` kullanılır. Alan, kesit düzleminde sketch profil alanıyla %0.012 içinde tutar; kesim 15 istasyonda 0.2 s.
- **Doğru cevabın ağacı:** başkasının f3d'sinde timeline geri alınabilir (`timeline.markerPosition = k`, sonra `computeAll`); örneğin T-spline sonrası dolu dış yüzey. 92 öğeli ağacı birkaç kez yeniden hesaplamak dakikalar sürer. `FormFeature.tSplineBodies.item(i).getTSMDescription()` T-spline kafesini metin olarak verir.

### Kabuk sınırı ve iç loft (probe_22–24, 2026-11-15)
- **Kabuğun sınırı:** Fusion'ın kabuğu (`shellFeatures`) 27 kesitli tek bir loft yüzeyinde (Tom Stanton gövdesi) her kalınlık ve yönde başarısız: `ASM_LOP_TWK_NO_LOOP` / `NO_VERT`.
  - Aynı yüzeyin 5–10 kesitli parçaları kabuklanıyor.
  - Eğrilik yarıçapı her yerde > 2 mm.
- **Eğrilik okuma:** `face.evaluator.parametricRange()` doğrudan `BoundingBox2D` döner. `getCurvature(Point2D)` → `(ok, yön, kmax, kmin)`; tekil noktada (loft'un nokta ucu) `InternalValidationError` atar.
- **İç loft yöntemi:**
  - `sketch.project(SketchFittedSpline)` bağlı bir `SketchFixedSpline` verir; `isConstruction` yapılabilir.
  - `sketch.offset(ObjectCollection, yön noktası, mesafe_cm)` bir `SketchControlPointSpline` ve bir `SketchOffsetCurvesDimension` ekler. Ölçünün `parameter.expression`'ı değişkene bağlanır; sketch tam tanımlı olur.
  - Dış kesit düzenlenince iç kesit izler. Öteleme düzlemine izdüşüm paralel yapılır.
  - Düzenleyip geri alınca hacim %0.07 farklı dönebilir (ötelenmiş eğri yeniden uydurulur).

## SolidWorks
Doğrulanan (SolidWorks açık değilken, 2026-11-08):
- `pywintypes.IID("<ProgID>")` ProgID'yi CLSID'ye çözer; kayıtlı değilse `com_error` atar → `sw.connection.is_registered()`.
- `win32com.client.GetActiveObject("SldWorks.Application")` SolidWorks kapalıyken `com_error` atar ve SolidWorks'ü başlatmaz (testten sonra `tasklist` ile SLDWORKS.exe yok). `Dispatch` ise başlatır → kullanılmaz.
- `scripts/sw/smoke_01_connect.py` ve `scripts/sw/probe_01_api.py` SolidWorks kapalıyken temiz mesaj + çıkış kodu 2 verir.

Doğrulanmayı bekleyen (kurulum bitip kullanıcı SolidWorks'ü açınca `scripts/sw/probe_01_api.py`): `sw/constants.py` değerleri (swconst.tlb ile), RefPlane sırası, SelectByID2 Callout VARIANT, swInputDimValOnCreate oku/kapat/geri yükle, SystemValue (m), EquationMgr bağlama ve düzenleme (`SetEquation` geç bağlamada çalışıyor mu), ForceRebuild3, SaveAs byref hata/uyarı kodları.
