# assembly_spec 1.1 — mate'lerle konumlanan bileşenler

**Nedir:** kurulmuş ve doğrulanmış parçalardan oluşan bir montaj. Bileşenler sayıyla değil, parçaların seçilen yüzleri ve silindirleri arasındaki ilişkilerle (mate) konumlanır. SolidWorks'te gerçek mate, Fusion'da rigid joint kurulur. Parça değişince (ör. kalınlık) bileşenler mate'leri izleyerek kayar.

**Dosyalar:**
- şema `specs/assembly_spec.schema.json`;
- doğrulayıcı ve plan `specs/assembly.py`;
- çözücü `specs/mates.py`;
- karar `verify/assembly_compare.py`;
- kodlar `docs/verification.md` "Montaj".

## Biçim
```json
{
  "assembly_version": "1.1",
  "assembly": {"name": "Iki_Plaka_Mate"},
  "parts": [{"id": "Plaka", "build_log": {"fusion": "outputs/sabit_plaka/build_log.json",
                                          "solidworks": "outputs/sabit_plaka/build_log_v2.json"}}],
  "components": [
    {"id": "Alt_Plaka", "part": "Plaka", "fixed": true},
    {"id": "Ust_Plaka", "part": "Plaka"}
  ],
  "mates": [
    {"type": "coincident",
     "a": {"component": "Alt_Plaka", "face": {"point": [0, 2, 12], "normal": "+Y"}},
     "b": {"component": "Ust_Plaka", "face": {"point": [0, 0, 12], "normal": "-Y"}}},
    {"type": "concentric",
     "a": {"component": "Alt_Plaka", "cylinder": {"point": [22, 0, 12], "axis": "Y", "diameter": 3.2}},
     "b": {"component": "Ust_Plaka", "cylinder": {"point": [-22, 0, -12], "axis": "Y", "diameter": 3.2}}}
  ],
  "edit_test": {"part": "Plaka", "variable": "Plaka_Kalinlik", "value": 3, "expect_move": {"Ust_Plaka": [0, 1, 0]}}
}
```

### parts
`build_log`, CAD başına `scripts/build_part.py --export` çıktısıdır (proje içi yol): Fusion'da f3d, SolidWorks'te SLDPRT. Model dosyası ve parçanın kendi koordinatındaki ölçümleri (kutu, silindirler) buradan okunur. Doğrulaması geçmemiş ya da başka CAD'in build'i kabul edilmez.

### components
İlki `fixed: true`'dur ve isteğe bağlı `translate`/`rotate` alır (dünya eksenleri, sırayla; `world = R · local + t`). Diğerlerinin konumu yalnızca mate'lerden gelir. Aynı parça birden çok bileşende kullanılabilir.

### Referanslar
Parçanın KENDİ koordinatındadır (mm).
- **`face`:** düzlem yüzün üzerindeki bir nokta ve DIŞA bakan normal. Normal `"+Y"` gibi ya da vektör olabilir.
- **`cylinder`:** delik ya da mil:
  - eksen üzerindeki bir nokta;
  - eksen yönü (`"Y"`, `"+Y"` ya da vektör);
  - çap (parçanın ölçülen silindirleriyle karşılaştırılır).

### mates
- **`coincident`:** iki yüz.
  - `align: opposed` (varsayılan): yüzler karşılıklı değer. `aligned`: aynı yöne bakar (hizalı).
  - `offset` mm: b yüzünün a'ya uzaklığı, a'nın normali yönünde. Negatifse iç içe.
- **`concentric`:** iki eksen aynı doğruda. `align: aligned` (yönler aynı) ya da `opposed`. Yalnızca yön sonucu değiştiriyorsa zorunludur (`E_ASM_MATE_AMBIGUOUS`).
- **En az mate:** bir bileşeni tam tanımlamaya yetecek kadar mate yazılır. Tipik kurgu: bir yüz + iki eş eksen delik. Fazlası `W_ASM_REDUNDANT_MATE` verir; SolidWorks onu fazla tanımlı sayabilir.

### edit_test
Parçanın değişkeni değiştirilir. Her CAD'de bileşenlerin `expect_move` (mm) kadar kayması ve geri alınınca plana dönmesi beklenir.

## Çözücü (CAD'den önce, ücretsiz)
- **Sıra:** sabit bileşenden başlar. Her adımda, çözülmüş bileşenlere mate'i olan ilk bileşeni (spec sırasıyla) konumlar.
- **Döndürme:** yön çiftlerinden bulunur (yüz normalleri, eksenler). Bütün yönler paralelse iki eş eksenin aralığı ikinci çifti verir.
- **Öteleme:** en küçük kareler.
- **Hata ve uyarılar:**
  - serbest kalan bileşen `E_ASM_UNDERDEFINED`;
  - tutmayan mate'ler `E_ASM_MATE_CONFLICT` (döngüler dahil: başka mate'lerle konumlanmış iki bileşen arasındaki mate de denetlenir);
  - fazla mate `W_ASM_REDUNDANT_MATE`.
- **Plan:** her bileşen için R, t ve onu konumlayan mate'ler. Ayrıca açık `align` değerleri; bunlar CAD'e aynen gider.
- **Doğrulama:** podracer gövdesinin 1.1 mate'leri, 1.0'ın STEP ile doğrulanmış konumlarını birebir verir (`tests/test_mates.py`).

## Kurma
- **Fusion** (`scripts/fusion/build_assembly.py`, `fusion/joints.py`):
  - Her bileşen çözücünün konumuna konur; sabit olan grounded yapılır.
  - Diğer her bileşene ortağıyla bir rigid joint kurulur. Ortak, ilk eş eksen mate'inin karşı tarafıdır. Joint, iki deliğin çözülmüş konumda birbirine en yakın daire kenarlarının merkezleri arasında kurulur.
  - Flip ve açı, joint sonucu çözücünün matrisiyle karşılaştırılarak bulunur. Fusion'da her bileşenin bir eş eksen mate'i olmalıdır.
- **SolidWorks** (`sw/assembly.py`, `scripts/sw/build_assembly.py` alt süreçte):
  - Parçalar salt okunur açılır, `AddComponent5` ile eklenir; ilki sabitlenir.
  - Diğerleri çözücünün döndürmesiyle, 10 mm kaydırılmış başlar. Mate'leri (`AddMate5`) onları yerine taşır:
    - offset yoksa coincident, varsa distance;
    - concentric CLOSEST;
    - uzaklık mate'inin tarafı planla karşılaştırılarak çevrilir.
  - Mate yüzü, parça belgesinin yüzünden `GetCorrespondingEntity` ile bulunur.
- **İki CAD'de de ölçülenler:** bileşen matrisi, tam tanım, mate/joint hatası, çakışma (değen yüzler hariç) ve düzenleme testi.

## Komutlar
```
.venv/Scripts/python.exe scripts/build_part.py <parça spec> --cad <cad> --no-expected --export   # önce her parça
.venv/Scripts/python.exe scripts/build_assembly.py <montaj.json> [--cad fusion|solidworks] [--export] [--save-result PATH]
```
`--export`, doğrulama hatası yoksa `outputs/<montaj adı küçük harf>/` altına şunları yazar:
- model (f3d / SLDASM), STEP ve görünüşler;
- `build_log.json` ve `report.md`.

Var olan dosyanın üzerine yazılmaz; SolidWorks parçaları hiç kaydedilmez.

## Sınırlar
- Mate tipleri yalnızca `coincident` (offset dahil) ve `concentric`. Açı, paralel, teğet yok; hareket ve limit yok. Her bileşen tam tanımlı olmalı.
- Çözücü bileşenleri tek tek konumlar. İki bileşenin ancak birlikte belirlendiği kurgular `E_ASM_UNDERDEFINED` verir.
- Alt montaj, ayna (sol/sağ parça) ve vida/ara parça yok; ara parçanın yerini boşluk tutar.
- Fusion: düzenleme testindeki değişken, montajdaki adıyla bulunur. Çakışan adlara Fusion `_1` ekler.

## assembly_spec 1.0 (eski kayıtlar; yalnızca Fusion)
`placements[]` dünya koordinatında sayıdır: `translate` + `rotate`. `mates` (`contact`, `coaxial`) yalnızca kutu ve delik ölçümüyle sonradan denetlenir. Podracer ve alpaca gövde kayıtları bu sürümdedir (`tests/verify_cases/montaj_*.result.json`). Yeni montaj 1.1 ile yazılır.
