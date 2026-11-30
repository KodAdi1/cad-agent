# part_spec hızlı başvuru (image-analyst için; 1.0–1.4)
Spec yazmak için bu sayfa yeterli. Kurallar ve ayrıntı: `docs/part-spec.md`. Şema (`specs/part_spec.schema.json`) yalnızca burada olmayan nadir bir alan için açılır. Doğrulayıcı her hatayı kodla ve JSON yoluyla geri bildirir. İfadeler string: değişkenler, sayılar, `pi`, `+ - * / ( )`, `sqrt`, `sin/cos/tan` (derece), `asin/acos/atan` (derece döndürür; açı iki ölçüden çıkıyorsa ölçme, `atan(Karsi / Komsu)` yaz); çıplak sayı yalnızca `"0"`.

## Üst düzey
```json
{"spec_version": "1.4", "part": {"name": "Gear_Wheel", "description": "...", "material": "bilgi"},
 "inputs": ["outputs/gear_wheel/girdi/on.png"],
 "variables": [{"name": "Plaka_En", "value": 120, "unit": "mm", "source": "verildi", "note": "ön görünüş 120"},
               {"name": "Delik_Kenar", "expr": "Plaka_En / 2 - 15", "unit": "mm", "source": "turetildi"}],
 "features": [], "uncertainties": [{"about": "Kol_Genislik", "question": "Kol genişliği çizimde yok; 5 mm doğru mu?"}],
 "checks": {"bbox_min": ["-Plaka_En / 2", "0", "-Plaka_Boy / 2"], "bbox_max": ["...", "...", "..."], "volume": "..."}}
```
- `spec_version`: gereken en küçük sürüm. 1.0 temel; 1.1 `fixed_geometry`, havşa; 1.2 `polygon`, `airfoil`, iki kesitli loft; 1.3 `section`, `point`, N kesitli loft, kapalı `shell`; 1.4 `corner_radius`, `slot`, `profile`, `angled`, `to_face`, `remove_faces`; 1.5 `thin`, açık `profile`, kör/kademeli delik, `material`, `checks.mass`.
- `unit`: `mm` | `deg` | `adet`. `source`: `verildi` | `gorselden` | `VARSAYIM` (onay kapısında sorulur) | `turetildi` (`expr` ile).
- Ad: `Kelime_Kelime`, ASCII, büyük harfle başlar; değişken ve feature adları birlikte benzersiz. `part.name` = klasör adı (`gear_wheel` → `Gear_Wheel`).

## Düzlemler (`plane`)
| Kalıp | (u, v) | normal |
|---|---|---|
| `{"ref": "XY"}` | (+X, +Y) | +Z |
| `{"ref": "XZ"}` | (+X, −Z) | +Y |
| `{"ref": "YZ"}` | (−Z, +Y) | +X |
| `{"ref": "offset", "base": "XY", "distance": "D"}` | base'inki | base'inki (distance kadar ötede) |
| `{"ref": "face", "point": ["x", "y", "z"], "normal": "+Z"}` | normale dik origin düzlemininki | dışa |
| `{"ref": "angled", "base": "XZ", "axis": "X", "angle": "A"}` (1.4) | u = +eksen, v = n × u | base normali +eksen etrafında sağ el |

`direction`: `normal` | `reverse` (düzlem normaline göre). Üst yüzden aşağı: `face` normal `+Y`, `reverse`.

## Sketch öğeleri (`{"id", "type": "sketch", "plane", "entities": [...]}`)
- `{"type": "rectangle_center", "center": ["u", "v"], "width": "W", "height": "H"}`; `rectangle_corner` aynı, `corner` = en küçük köşe. 1.4: `"corner_radius": "R"`.
- `{"type": "circle", "center": ["u", "v"], "diameter": "D"}`
- `{"type": "polyline_closed", "points": [["u", "v"], ...]}`: kenarlar u/v'ye paralel; ardışık iki kenar aynı doğrultuda olmaz.
- `{"type": "polygon", "points": [["u", "v"], ...]}` (1.2): serbest açılı kapalı çizgi (ör. diş yamuğu).
- `{"type": "slot", "center": ["u", "v"], "length": "L", "width": "W", "orientation": "u"}` (1.4): length = yay merkezleri arası.
- `{"type": "profile", "start": ["u", "v"], "segments": [["line", "u", "v"], ["arc", "u", "v", "R", "ccw"], ["tangent_arc", "u", "v"]]}` (1.4): kapalı; arc küçük yay; tangent_arc öncekine teğet, ilk parça olamaz.
- `{"type": "point", "at": ["u", "v"]}` (1.3, yalnızca loft ucu), `section` (1.3 gövde kesiti), `airfoil` (1.2 kanat), `fixed_loop` (1.1 DXF): `docs/part-spec.md`.
- Sketch başına bir tasarım amacı; birden çok kapalı öğe iç içe olmaz.

## Feature'lar
```json
{"id": "Govde", "type": "extrude", "sketch": "Govde_Sketch", "operation": "new_body",
 "extent": {"type": "distance", "distance": "H", "direction": "normal"}}
```
- `extrude` extent: `distance` (+`direction`) | `symmetric` (toplam) | `through_all` (yalnızca `cut`) | `to_face` `{"face": {"point": [x, y, z]}}` (1.4). `operation`: `new_body` (ilk ve tek) | `join` | `cut`.
- `{"id", "type": "revolve", "sketch", "axis": "Y", "operation", "angle": "A"}`: sketch origin düzleminde, eksen o düzlemde, profil eksenin tek tarafında; `angle` yoksa tam tur, pozitif = +eksen etrafında sağ el.
- İnce cidar (1.5, `new_body`/`join` extrude ve revolve): `"thin": {"thickness": "T", "side": "inside"}`; kapalı profil `inside`/`outside`/`mid`, açık profil (`{"type": "profile", "closed": false, ...}`, yalnızca thin ile) `left`/`right`/`mid` (çizim yönüne göre). Boru, kâse, kutu duvarı, sac kesit → tek çizgi/profil + thin.
- `{"id", "type": "hole", "plane", "positions": [["u", "v"]], "diameter": "D", "direction": "reverse", "depth": {"type": "through_all"}, "countersink": {"diameter": "Dc", "angle": "Ac"}, "standard": {"designation": "M8", "fit": "clearance_normal"}}`. `countersink` ve `standard` isteğe bağlı. ISO 273 normal: M6 6.6, M8 9, M10 11. 1.5 kör delik `"depth": {"type": "blind", "depth": "L", "tip_angle": "118"}` (derinlik başlangıç yüzünden silindir sonuna, kademe dahil; `tip_angle` 180 = düz dip, yoksa 118); kademeli `"counterbore": {"diameter": "Dk", "depth": "Lk"}` (havşayla birlikte olmaz).
- `{"id", "type": "pattern_circular", "features": ["Tohum"], "axis": "Z", "count": "N", "angle": "A"}`: angle yoksa tam tur eşit aralık.
- `{"id", "type": "pattern_rectangular", "features": [...], "dir1": {"axis": "+X", "count": "N", "spacing": "S"}, "dir2": {...}}`
- `{"id", "type": "mirror", "features": [...], "plane": "YZ"}`: desenlenebilir/aynalanabilir yalnızca `extrude`, `revolve`, `hole` (desen feature'ı kaynak olamaz).
- `{"id", "type": "fillet", "edges": {"by": "points", "points": [["x", "y", "z"]], "expect_count": 4}, "radius": "R"}`; `chamfer` aynı, `distance`. Nokta = kenarın ortası (model koordinatı).
- `{"id", "type": "shell", "thickness": "T", "remove_faces": [{"point": [x, y, z], "normal": "+Y"}]}` (1.4 açık; `remove_faces` yoksa kapalı, 1.3).
- `{"id", "type": "loft", "sections": ["K1", "K2"], "operation", "ends": {"end": "tangent"}}` (1.2/1.3).
- 1.6 (`spec_version: "1.6"`): extrude `"taper_angle": "A"` (derece; pozitif profil extrude boyunca büyür, negatif daralır; yalnızca `distance`/`symmetric`, thin'siz); extent `two_sides` `{"type": "two_sides", "distance": "L1", "distance2": "L2"}` (L1 normal yönünde, L2 ters).
- `{"id", "type": "sweep", "profile": "Kesit_Sketch", "path": "Yol_Sketch", "operation"}` (1.6): yol tek açık `profile` (line/arc/tangent_arc); profil sketch'i yolun başında yola dik düzlemde ve başlangıç noktasından geçer (ör. yol XY'de +X yönünde başlıyorsa profil YZ'de, merkezi başlangıç noktası); yay yarıçapı > profil yarıçapı. Boru, sap, kol, tel.
- `{"id", "type": "draft", "faces": [{"point": [x, y, z], "normal": "+X"}], "neutral": {"ref": "XZ"}, "pull": "+Y", "angle": "A"}` (1.6): kalıp eğimi; pozitif açıda dış duvarlar `pull` yönünde daralır; nötr düzlem origin/offset; shell ve fillet'ten önce.
- `{"id", "type": "rib", "sketch": "Nervur_Sketch", "thickness": "T", "direction": "in_plane"}` (1.6): sketch tek açık `profile` (çoğunlukla tek çizgi) origin/offset düzlemde, gövdeye kadar uzar; kalınlık sketch düzlemine simetrik.

## Malzeme ve kütle (1.5, `spec_version: "1.5"`)
```json
"material": {"name": "Cast Carbon Steel"},
"part": {"name": "...", "number": "GW-001"},
"checks": {"mass": "636.48", "mass_tol_rel": 0.01}
```
- Yalnızca çizimde yazıyorsa ya da kullanıcı verdiyse. `name` = çizimdeki malzeme adı, CAD kütüphanesindeki yazımıyla (İngilizce; Türkçe adı çevir: "dökme karbon çeliği" → `Cast Carbon Steel`). Yoğunluk yazılmaz: builder malzemeyi kütüphaneden ADIYLA atar; kütüphanede yoksa atamaz, raporda "yok" der (`V_MATERIAL`). Kütüphane listesini okuma.
- Çizimde malzeme yoksa `material` yazma; `uncertainties`'e "Malzeme çizimde yok: atanacak malzeme var mı?" ekle (yanıt yoksa atanmaz).
- `checks.mass` gram (çizimdeki kütle); `mass_tol_rel` varsayılan 0.005. Kütle için `material` gerekli.

## En az feature (hız ve düzenlenebilirlik)
- Tekrar eden şey bir kez çizilir: diş, delik, cep, kol → tohum + `pattern_circular` / `pattern_rectangular` / `mirror`.
- Dönel simetrik gövde (göbek, jant, mil, flanş) → yarım kesit sketch + tek `revolve`.
- Simetrik extrude → `symmetric`. Aynı derinlikteki kesmeler aynı sketch'te.
- Çizim "N feature ile kurulabilir" diyorsa hedef budur; daha fazlasını `notlar`'da gerekçelendir.
- Gövdeye eklenen çıkıntı (diş, kulak) gövdenin içine taşan şekil olarak çizilmez: tabanı gövdenin dairesine `profile` + `["arc", u, v, R, "ccw"]` ile oturur; yan kenarın daireyle kesişimi türetilmiş değişkendir (L = b - sqrt(b*b - (a*a + R1*R1 - R0*R0)), b = R1*cos(h) - a*sin(h); a yarım tepe, h yarım açı, R1 tepe, R0 kök yarıçapı).
- Parça her feature'dan sonra TEK gövdedir: `join` / desen mevcut gövdeye değmeli. Birbirine yalnızca başka bir feature ile bağlanan parçalar (kollarla bağlanan jant ve göbek) o bağlayan feature'dan SONRA eklenir: jant → kol + desen → göbek (`E_BODY_COUNT`).
- Ölçüsü verilen geometri çizilir, verilmeyen boşluk uydurulmaz: kol genişliği `C*2` yazıyorsa kol dikdörtgeni + desen (cepler kollar arasında kendiliğinden kalır), cep profili değil.

## Modelleme stratejisi (eğitim videoları v1/v2, 11-27; CAD'den bağımsız)
Plan bu sırayı ve tarifleri izler; tarifte olmayan yol uydurulmaz, belirsizse `uncertainties`.
- Sıra: ana taşıyıcı gövde (`new_body`) → ikincil gövdeler (`join`) → kabuğun sarması gereken çıkıntı/kanal (`join`/`cut`) → `shell` → duvarı delen delik/kesme ve nervür → desen/ayna → fillet/pah en son.
- Dönel parçalar tek eksende: eksen Y, sketch XY (u = yarıçap, v = yükseklik).
- Komşu yüzeye oturan ölçü sayıyla tahmin edilmez: türetilmiş değişken ya da `to_face`. İç ölçü = dış − 2·T, iç köşe R = R − T, geçme = açıklık − 2·boşluk (boşluk ayrı değişken; çizimde yoksa sorulur).
- Özdeş delikler tek çap değişkeni, tek `hole` (positions) ya da tohum + desen. Sabit adımlı doku: `pattern_rectangular` `spacing`; ortalı tohum u0 = −(N−1)·S/2.
- Düz çizgiden eğriye geçiş `tangent_arc` (teğetsiz `arc` kırık köşe bırakır). Fillet'i hesaplanmıyorsa yarıçap körlemesine küçültülmez: profil yumuşatılır.
- Sonradan fillet'lenecek birleşim kenarları aynı değişkenle hizalı çizilir (kulp üst kenarı = kap üst kenarı).
- İki ucu açık boru/kasa: `shell` + iki uç yüz `remove_faces`.
- Kalıptan çıkmayan kapalı cep (undercut): `uncertainties`.
- Simetrik görünen parçada çizim bir özelliği (köşe yarıçapı, eğim, pah, flanş) yalnızca BİR tarafta ölçülendirir: aynısı karşı tarafa da uygulanır (simetrik profil, aynı değişken). Karşı taraf görünüşte açıkça farklıysa uygulama; emin değilsen `uncertainties` (traktör ön jantı 11-28: tek tarafta R9/R12, öbür taraf keskin çizildi → hacim +%6).

**Şekil tarifleri** (T = et, R = köşe yarıçapı):
- Açık uçlu kasa: `rectangle_center` + `corner_radius` → `extrude symmetric` → `shell` T, `remove_faces` iki uç.
- Altı açık kule/kutu: `face` sketch `rectangle` + `corner_radius` → `extrude` → `shell` T, `remove_faces` alt.
- Geçmeli uç kapak: tırnak (açıklık − 2·boşluk, R − T) `extrude join` içeri → dış tabla `join` → kademe `join` → `shell`, `remove_faces` tırnak iç yüzü.
- Dönel ince kap/huni/kâse: XY açık `profile` (`tangent_arc`) → `revolve` Y + `thin` T `inside` (ya da kapalı yarım kesit `revolve` + `shell` üst açık).
- Konik boru/baca: eğik çizgili açık `profile` → `revolve` + `thin`; taban deliği shell/thin'den sonra `cut`.
- Oluklu kaide: kaide `extrude symmetric` → tek oluk `slot` `cut` → `pattern_rectangular` `spacing` → `shell` alt açık → üstteki parça `join` → içeri taşanı `revolve cut` ile temizle.
- Dönel kapak + üst yuva: kesit + dudak (iç çap = ağız + boşluk) `revolve` → üst blok `join` → U-kanal `cut` (shell'den ÖNCE) → `shell` alt açık → fillet.
- Delikli boru: `extrude symmetric` → `shell` iki uç açık → `hole` N konum tek çap `through_all` → fillet.
- Kulp: kap gövdesinden sonra yan düzlemde `profile` → `extrude join symmetric` → parmak boşluğu `cut` → içe taşan uç `revolve cut` → fillet.
- Sürahi/ağızlı kap: yarım kesit (`tangent_arc`) `revolve` → ağız/gaga `extrude join symmetric` (shell'den ÖNCE) → `shell`, `remove_faces` üst + gaga üstü → V ağız `cut` → fillet.
- Kapak + iç boru tek kesitte: tek kapalı `profile` (içbükey üst `tangent_arc` + boru) → tek `revolve`.
- Yuvalı plaka: `rectangle_center` + `corner_radius` `extrude` → `circle` (oturan çap + boşluk) `cut` derinlik → fillet.
- Kabuk + nervür: gövde → `shell` → nervür `rib` (tek çizgili açık `profile`, gövdeye değen iki duvar arasında) → desen/`mirror` → fillet.
- Duvardan kablo geçişi: iç iz (dış − 2·T, R − T) `rectangle_center` `cut` tek duvar kalınlığı ya da `to_face`.
- Eğimli duvar (1.6): tek yöne eğimli çıkıntı/girinti → extrude `taper_angle` (kapak çıkıntısı −4° gibi); kalıptan çıkacak gövdenin yan yüzleri → `draft` (nötr düzlem = ayırma yüzü, `pull` = kalıp açılma yönü, temas/oturma yüzüne verilmez); konik dönel → `revolve`.
- Direksiyon / tekerlek kolu, basık çubuk (11-28, traktör direksiyonu ↔ CATIA): iki görünüşte iki farklı ölçü bir çelişki değildir (üstte geniş "Ø35", kesitte ince "Ø15"), basık ELİPS kesittir.
  - **Kesit:** tek başına `section` `{"superellipse": 2}`, `width` = geniş ölçü, `height` = ince ölçü.
  - **Kol:** eksenine dik eğik düzlemde (`angled`, eksen = yatay genişlik yönü) `extrude join`.
  - **Uçlar:** kol göbeğin İÇİNDE başlar (başlangıç yüzü göbek tabanına değer: başlangıç yüksekliği = kalınlık/2 · cos açı). Jant borusunun merkezinde biter (ucu borunun içinde kalır).
  - **Açı:** ölçülmez; kol ekseninin iki noktasından `atan` ile türetilir: göbek kenarındaki eksen yüksekliği (kesitte göbek kenarında Ø'sız düşey ölçü; traktörde "12": kalınlık değil, kalınlık "Ø15") ve jant borusu merkezi.
  - **Jant yüksekliği:** yükseklik ölçüsünün üst çizgisi borunun merkez çizgisine mi üstüne mi gidiyor, görünüşte bakılır (traktörde "100" = göbek altı → boru merkezi, toplam 110; CATIA ile doğrulandı).
  - **Sonra:** dairesel desen → göbek `revolve join`.
- Boru, sap, kol, tel, dirsek (1.6): kesit + yol → `sweep` (yol düzlemsel açık `profile`, yay yarıçapı > kesit yarıçapı; içi boş boru → dış çaplı `sweep` + aynı yolda iç çaplı ikinci `sweep` `cut`; iki CAD'de doğrulandı, `outputs/bos_boru`).

## Sık hatalar
`E_BARE_NUMBER` (sayı yerine değişken), `E_UNIT_MISMATCH` (uzunlukta `deg`), `E_REF_ORDER` (referans önce tanımlanmalı), `E_REF_TYPE` (desen/aynanın kaynağı), `E_FINISH_ORDER` (fillet/pah en sonda), `E_FIRST_BODY`, `E_POLYLINE_NOT_ORTHO` (eğik kenar → `polygon` ya da `profile`), `E_REVOLVE_AXIS`, `E_PART_NAME`.
