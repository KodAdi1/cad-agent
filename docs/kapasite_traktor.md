# Kapasite raporu — traktör (B.2 + B.4, 11-23)

## Girdiler ve doğru cevap
- **Çizimler:** 30 parçanın hepsinin çizimi var.
  - 20 PDF + 11 PNG (`teknik_resim_<n>` = part<n>); parça eşlemesi CATPart kutularıyla tutarlı.
  - `arka_aks_1.pdf`, `arka_aks.pdf`'in bayt bayt kopyası.
- **Doğru cevap (B.2):** SolidWorks 3D Interconnect, `probe_12_catia_import.py`.
  - 30 CATPart diyalogsuz açıldı, parça başına 16–29 s.
  - Her parça ölçüldü: hacim, sıkı kutu, yüz tipleri.
  - Kendi belgemiz kapatıldı; hata 0.
  - Sonuç: `outputs/traktor_kesif/catia_olcum_v2.json`, 4 görünüş/parça `views_v2/`.
- **Feature ağacı yok:** ağaçta tek bir `MBimport` (içe aktarılmış gövde) var; CATIA feature'ları gelmez. Doğru cevap olarak geometri yeter (`compare_to_step` mantığı).
- **Montaj konumu yok:** parçalar kendi yerel koordinatlarında (çoğu orijinde ortalı), `.CATProduct` yok. Montaj için ya CATProduct ya da bir montaj görünüşü/ölçüsü gerekir; ikisi de yoksa konumlar parçaların bağlantı ölçülerinden çıkarılır.
- **Çok gövdeli parçalar:** `part14_arka_aks` 7, `part24_kaput` 5, `part04_on_jant` 2 katı gövde; `part17` ayrıca 2 yüzey gövdesi.

## Parça × feature
Ölçü = CATPart kutusu (mm). "bspl" = B-spline yüz sayısı (serbest biçim belirtisi). Bugün = part_spec 1.0–1.3 (Fusion hepsi, SolidWorks 1.0).

| Parça | Kutu | bspl | Gereken (özet) | Bugün eksik | Zorluk |
|---|---|---|---|---|---|
| 03 ön göbek | 180×180×105 | 0 | revolve, kör delik, saplama + pah, dairesel desen | kör delik (SW) | kolay |
| 05 ön aks | 830×80×330 | 0 | boru extrude, pim, üçgen destek + cep, ayna | — | kolay |
| 09 kaldırma çubuğu | 40×35×318 | 2 | göz, delik, çubuk, fillet, pah | — | kolay |
| 11 kol kaliperi | 40×130×50 | 0 | yuvarlak uçlu profil, çatal kesme, çapraz delik | sketch yayı | kolay |
| 13 arka bağlantı desteği | 60×315×325 | 0 | taban, 3 kesme, plaka, Ø120 delik, eğik destekler, ayna | — | kolay |
| 18 arka far | 90×55×45 | 8 | flanş, kesit loft, mercek cebi, R1 | — | kolay |
| 30 arka tekerlek göbeği | 218×100×218 | 0 | flanş, göbek, saplama + pah, desen ×8 | — | kolay |
| 06 arka bağlantı | 70×710×85 | 0 | eğik çizgili + yaylı profil extrude, kesme, delikler | sketch yayı | kolay–orta |
| 07 kaldırma kolu | 65×511×105 | 0 | kırık profil extrude, R32.5 uçlar, göbekler, delikler | sketch yayı | kolay–orta |
| 12 dayanak | 40×70×96 | 4 | teğet yaylı çatal profil, U kesme, delikler, fillet | sketch yayı (teğet) | kolay–orta |
| 02 ön tekerlek | 652×122×652 | 16 | çok yaylı içi boş kesit revolve, diş kanalları | sketch yayı | orta |
| 04 ön jant | 100×460×460 | 0 | 2 mm ince profil revolve, altıgen kesme + desen, delikler | sketch yayı / ince profil | orta |
| 15 vites kolu | 250×270×381 | 2 | plaka, R230 kemer, kanal, küre, eğik düzlemde kol | eğik düzlem, kanal | orta |
| 16 koltuk | 400×375×497 | 10 | oturak + 95° sırt, kolçak, ayak, eğik bağlantı | eğik düzlem, sweep | orta |
| 19 ön aks parça 1 | 199×100×368 | 0 | silindir, eğik düzlemde disk, eyer kesme, kol | eğik düzlem | orta |
| 20 ön aks parça 2 | 100×249×270 | 0 | disk, boru, 10° eğik kol, yüzeye kadar extrude | eğik düzlem, "yüzeye kadar" | orta |
| 21 ön aks parça 3 | 440×392×270 | 0 | V/kavis profil, pencere, kulaklar, fillet, pah | sketch yayı | orta |
| 22 direksiyon | 420×420×110 | 6 | simit (revolve), göbek, eğik kollar ×3 | sweep / eğik düzlem | orta |
| 23 ön far | 80×155×218 | 8 | kubbeli gövde revolve, kabuk 3, boru sap | profil yayı, açık kabuk | orta |
| 28 arka jant | 750×750×228 | 4 | ince profil revolve, U klips + desen ×6 | ince profil, sac klips | orta |
| 29 arka jant desteği | 594×129×665 | 0 | çanak revolve, 6 loblu kesme + desen, delikler | sketch yayı | orta |
| 01 ön ızgara | 290×510×768 | 22 | profil + açık kabuk, kabartma kanal, panjur yarıkları (desen + ayna), fillet | açık kabuk, kabartma, kanal | zor |
| 08 kaldırma kolu 2 | 190×388×79 | 24 | koni göbek, iki görünüşte daralan loft kol, çatal uç | eğik loft, kesişen gövdeler | zor |
| 10 kaldırma dayanak kolu | 330×540×220 | 0 | yaylı profil + açık kabuk, flanş, kulaklar, iç boru, draft | açık kabuk, draft | zor |
| 14 arka aks (7 gövde) | 1480×1075×380 | 4 | gövde kabuğu, konik aks boruları, bükülü basamaklar, kamalı mil, braketler | çok gövde, sac bükme, konik, kama | zor |
| 17 debriyaj kutusu | 613×330×811 | 24 | sekizgen gövde, serbest biçimli çan (loft/spline), eğik kol, yan plaka | serbest loft, eğik düzlem | zor |
| 24 kaput (5 gövde) | 1227×510×1041 | 8 | 2 mm ince profil, kabartma kanal, egzoz borusu (45° kesik), hava filtresi | ince profil, kabartma, eğik kesme | zor |
| 25 gösterge paneli | 154×500×530 | 12 | iki profilin kesişimi, açık kabuk 3, cep, kanal, fillet | açık kabuk, profil kesişimi | zor |
| 26 arka çamurluk | 360×1070×600 | 0 | 3 mm sac: kemer profil, flanşlar, bükümler, kabartma tutamak | sac metal, kabartma | zor |
| 27 arka lastik | 1180×265×1180 | 0 | içi boş kesit revolve, eğri yüzeyde V diş + ayna + dairesel desen | eğri yüzey üstünde feature | zor |

**Özet:**
- Bugün çizimden kurulabilen (kolay): 7 parça. Bugünkü araçlarla, sketch yayı gelince: +3 (kolay–orta).
- Eğik düzlem ve ince profil gerektiren (orta): 11 parça. Zor: 9 parça.
- Çizimlerde ölçülerin çoğu var. Tahmin gereken yerler cidar kalınlıkları, bazı delik çapları ve serbest biçimli eğriler; bunlar onay kapısında sorulur.

## C fazı için öncelik (traktörden; kahveyle birleşik)
| # | Yetenek | Traktör parçaları | Kahve |
|---|---|---|---|
| 1 | **Sketch yayı / teğet yay** (parametrik, tam tanımlı) | 02, 04, 06, 07, 11, 12, 21, 23, 29 + çoğu zor parça | kolon, hazne |
| 2 | **Açık yüzlü kabuk / ince profil** | 01, 04, 10, 23, 24, 25, 28 | 6 parça |
| 3 | **Eğik referans düzlem** (açı + eksen) ve "yüzeye kadar" extrude | 15, 16, 17, 19, 20, 22 | — |
| 4 | **Sweep** | 16, 22 (+ boru biçimleri) | saplar |
| 5 | **Kör/kademeli delik SolidWorks'te** ve açılı revolve (SW eşitliği) | 03, 30 | — |
| 6 | Draft, rib | 10 | huni |
| 7 | Sac metal (büküm, flanş, kabartma) | 24, 26, 14 | — |
| 8 | Serbest yüzey (eğri yüzeyde desen, serbest loft) | 17, 27, 08 | sürahi burnu |

Öneri:
- C.1 = 1–3 (en çok parçayı açan üçlü).
- C.2 = 4–6.
- 7 ve 8 ayrı karar: sac metal için Faz G (kaynak) ile birlikte değerlendirilir; serbest yüzey Boeing/yüzey örnekleriyle birlikte.
- Montaj (D) en az: çoklu örnek (tekerlek ×2, jant ×2, göbek ×2, far ×2, çamurluk ×2…) ve eş eksen/çakışık mate'ler.
