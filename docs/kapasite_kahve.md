# Kapasite raporu — kahve makinesi (Moccamaster KBG tipi) (B.3–B.4, 11-23)

## Girdiler ve doğru cevap
- `inputs/cofee_machine/`: ön görünüş (genişlik 327, yükseklik 356), yan görünüş (derinlik 166), 2 fotoğraf. Parça ölçüsü yok; oranlardan çıkarılır.
- `Moccamaster_Generative_Design_Example.f3d` makinenin tamamı **değil** (keşif: `outputs/kahve_kesif/f3d_kesif.json`, görünüşler `views/`):
  - Kolonun içindeki ısıtıcı/su borusu bölgesinin generative design kurulumu: tek bileşen, 18 katı gövde.
  - Gövdeler: engel blok 115×160×177, taban plakası 99×133×6, ısıtıcı halkaları Ø86×114 ve Ø53, 4 burç, 2 boru ucu, yük okları.
  - Timeline 45 öğe: extrude 13, move 6, base 2, mirror 2, combine 2, shell, coil, scale, split, remove; kullanıcı parametresi yok.
- Sonuç: dış parçalar için doğru cevap yok, karşılaştırma görünüşlerle (oran, kutu) yapılır. f3d yalnızca "ısıtıcı braketi" alt parçasına doğru cevap olabilir.

## Parça × feature (bugün = part_spec 1.0–1.3; Fusion hepsi, SolidWorks yalnızca 1.0)
| Parça (kaba ölçü, mm) | Gereken feature'lar | Bugün eksik | Zorluk |
|---|---|---|---|
| Taban kasası (327×166×45) | extrude, açık yüzlü kabuk (alt açık), anahtar yuvaları (cep), kenar fillet | açık kabuk | orta |
| Taban uç kapakları ×2 (siyah) | extrude, fillet, ayna | — | kolay |
| Ayaklar ×4 | extrude, dikdörtgen desen | — | kolay |
| Isıtıcı plaka (Ø~150) | revolve (kademeli disk) | — | kolay |
| Kolon (~75×95×200) | yuvarlatılmış dikdörtgen sketch, ince cidarlı extrude (iki ucu açık) | sketch yayı / ince cidar | orta |
| Su haznesi (üstü geniş, ~110×150×150) | iki yuvarlak dikdörtgen kesit arası loft ya da eğimli extrude, açık kabuk (üst açık), seviye işaretleri (atlanabilir) | sketch yayı, draft, açık kabuk | orta |
| Hazne kapağı | extrude + fillet + açık kabuk | açık kabuk | orta |
| Su kolu / üst köprü | extrude ya da sweep (dikdörtgen kesit) | (sweep) | kolay–orta |
| Filtre tutucu kolu (tabla) | extrude, cep, fillet | — | kolay |
| Filtre hunisi (Ø~150 üst) | ince cidarlı revolve ya da yuvarlaktan dikdörtgene loft, alt kaburgalar (rib + doğrusal desen), sap (sweep) | ince cidar, rib, sweep | zor |
| Filtre kapağı | revolve (profil), açık kabuk | açık kabuk (ya da profil revolve) | orta |
| Sürahi gövdesi (cam, Ø~140×150) | revolve profil (ince cidar), ağız/burun | burun için yüzey/loft | zor |
| Sürahi kapağı + sapı | revolve; sap için sweep ya da extrude + kabuk | sweep, açık kabuk | orta |
| Düğmeler ×2 | extrude | — | kolay |
| (kablo) | sweep | sweep | kapsam dışı (temsilî) |

**Montaj:** yaklaşık 15 parça, aynı parçadan birden çok örnek (ayak, uç kapak, düğme). Mate'ler: çakışık, eş eksenli, mesafe.
- Bugünkü montaj (assembly_spec 1.0) yalnızca konumla yerleştiriyor.
- Gereken: çoklu örnek ve mate'ler (D).

## C fazı için öncelik (kahveden)
1. **Açık yüzlü kabuk** (kaldırılacak yüz noktayla seçilir): 6 parça.
2. **Sketch yayı / sketch fillet** (yuvarlatılmış dikdörtgen, kanal): kolon, hazne, kapaklar.
3. **İnce cidarlı revolve/extrude** (ya da profil revolve ile kabuk): kolon, huni, sürahi.
4. **Sweep**: saplar, kol.
5. **Draft / eğimli extrude**: hazne, huni.
6. **Rib + doğrusal desen**: huni kaburgaları.

1–3 olmadan makinenin yarısı kurulamaz; 4–6 ayrıntı (saplar, kaburgalar) içindir.
