# Feature kapsamı (11-24)
Hedef: parça modellemede kullanılan bütün feature'lar iki CAD'de (Fusion, SolidWorks) spec'ten kurulabilsin, doğrulansın ve ağaçta düzenlenebilir kalsın. Her parti: iki CAD probe → şema → doğrulama → referans parça → regresyon. Sıra: gerçek parçalarda (traktör 30, kahve ~15; `docs/kapasite_*.md`) ne kadar sık geçtiği.

Durum: ✓ var · F yalnızca Fusion · – yok. Parti: kullanıcı kararı (11-24) "envanter + partiler".

## Sketch
| Öğe | Fusion | SW | Parti |
|---|---|---|---|
| Dikdörtgen (merkez/köşe, köşe R), daire, çokgen, eksen paralel çoklu çizgi | ✓ | ✓ | — |
| Slot, yaylı/teğet yaylı kapalı profil | ✓ | ✓ | — |
| Açık profil (ince feature; sweep yolu C.2b) | ✓ | ✓ | C.2a (11-27) |
| Spline / kanat kesiti / ölçekli kesit | ✓ | ✓ | A.2 (11-28) |
| DXF sabit geometri (1.1) | ✓ | ✓ | A.1 (11-28) |
| Sketch deseni / aynası, offset eğrisi, metin | – | – | C.3 |
| Elips (`section` `{"superellipse": 2}`, loft dışında; 11-29) | ✓ | ✓ | – |

## Referans geometri
| Öğe | Fusion | SW | Parti |
|---|---|---|---|
| Orijin düzlemleri, offset düzlem, yüz düzlemi | ✓ | ✓ | — |
| Eğik düzlem (eksen + açı) | ✓ | ✓ | — |
| Offset'li eğik düzlem, 3 nokta / normal düzlemi, referans eksen ve nokta | – | – | C.3 |

## Katı feature'lar
| Feature | Fusion | SW | Parti |
|---|---|---|---|
| Extrude: mesafe, simetrik, boydan boya, yüzeye kadar | ✓ | ✓ | — |
| Extrude: iki yönlü farklı mesafe, sonraki yüze kadar, offset başlangıç | – | – | C.3 |
| Extrude/revolve ince cidar | ✓ | ✓ | C.2a (11-27) |
| Revolve tam tur | ✓ | ✓ | — |
| Revolve açılı | ✓ | ✓ | C.2a (11-27) |
| Loft (2 / N kesit, nokta uç) | ✓ | ✓ | A.2 (11-28) |
| Sweep (yol + profil; kılavuz eğri sonra) | ✓ | ✓ | C.2b (11-28) |
| Draft (yüz eğimi), eğimli extrude, iki yönlü extrude | ✓ | ✓ | C.2b (11-28) |
| Rib | ✓ | ✓ | C.2b (11-28) |
| Helix / yay (coil), dişli (modellenmiş) diş | – | – | C.4 |
| Kabartma / yazı (emboss, wrap) | – | – | C.4 |

## Delikler
| Tür | Fusion | SW | Parti |
|---|---|---|---|
| Geçen delik (standart → Hole Wizard) | ✓ | ✓ | — |
| Havşalı | ✓ | ✓ (sabit geometrili plaka A'da) | C.2a (11-27) |
| Kör (uç açılı / düz dip), kademeli (counterbore) | ✓ | ✓ | C.2a (11-27) |
| Dişli delik (kozmetik diş + diş bilgisi), konik boru dişi | – | – | C.4 |

## Desen, ayna, çoğaltma
| Feature | Fusion | SW | Parti |
|---|---|---|---|
| Doğrusal desen (1–2 yön), tam tur dairesel desen, ayna | ✓ | ✓ | — |
| Açılı dairesel desen | ✓ | ✓ | C.2a (11-27) |
| Eğri boyunca / sketch noktalarına göre desen, gövde deseni | – | – | C.3 |

## Kenar ve yüz işlemleri
| Feature | Fusion | SW | Parti |
|---|---|---|---|
| Sabit yarıçaplı fillet, eşit mesafeli pah | ✓ | ✓ | — |
| Açık/kapalı kabuk | ✓ | ✓ | — |
| Kabuk (iç loft yöntemi) | ✓ | ✓ (SW Shell) | A.2 (11-28) |
| Değişken fillet, yüz filleti, açı-mesafe / iki mesafeli pah | – | – | C.3 |
| Yüz taşıma/öteleme, yüz silme | – | – | C.3 |

## Gövdeler
| Feature | Fusion | SW | Parti |
|---|---|---|---|
| Tek gövde | ✓ | ✓ | — |
| Çok gövde, boolean (birleştir/çıkar/kesişim), böl (split), gövde taşı/kopyala | – | – | C.3 |

## Yüzey (serbest biçim)
| Feature | Fusion | SW | Parti |
|---|---|---|---|
| Yüzey extrude/revolve/loft, thicken, fill, knit/stitch, boundary, trim | – | – | C.5 (ayrı karar: Boeing/yüzey örnekleri) |

## Sac metal ve kaynaklı konstrüksiyon
| Feature | Fusion | SW | Parti |
|---|---|---|---|
| Base/edge flange, büküm, açınım, kabartma | – | – | G ile karar |
| Kaynaklı konstrüksiyon (profil, kesim listesi) | – | – | G |

## Parça düzeyi ve mühendislik verisi
| Konu | Fusion | SW | Parti |
|---|---|---|---|
| Global değişkenler / denklemler, MMGS | ✓ | ✓ | — |
| Malzeme atama (kütüphane adıyla), kütle, ağırlık merkezi, atalet; çizimdeki kütleyle doğrulama | ✓ | ✓ | C.2m (11-26) |
| Özel özellikler (parça no, açıklama, malzeme notu), görünüm/renk | – | – | C.2m |
| Delik toleransı / geçme (H7 vb.), kozmetik diş bilgisi | – | – | C.4 |
| Konfigürasyonlar / parametre tabloları | – | – | C.6 |
| Teknik resim üretimi (görünüş, ölçü), BOM | – | – | C.6 |
| Analiz (FEA: statik gerilme, modal) | – | – | ayrı karar (Simulation lisansı) |

## Montaj
| Konu | Fusion | SW | Parti |
|---|---|---|---|
| Montaj 1.1: mate'ler (yüz teması / hizalı / uzaklık, eş eksen), çoklu örnek, çakışma, düzenlemede izler | ✓ (rigid joint) | ✓ (mate) | A.3 (11-28) |
| Montaj 1.0: dünya koordinatında yerleşim (eski kayıtlar) | F | – | — |
| Alt montaj, açı/paralel/teğet mate, hareket, ayna parça | – | – | D |

## Partiler
- **C.2a** ince cidar, açık profil, kör/kademeli/havşalı delik, açılı revolve ve desen (iki CAD). Kanıt: traktör 03 ön göbek, 04 ön jant.
- **C.2m** malzeme ve kütle (iki CAD): spec'te malzeme (CAD kütüphane adı + yoğunluk), CAD'de atama, kütle / ağırlık merkezi / atalet ölçümü, hacim × yoğunluk ve çizimdeki kütleyle doğrulama, özel özellikler. Kanıt: CSWA dişlisi (`outputs/gear_wheel/girdi`: dökme karbon çeliği 7800 kg/m³, kütle 636.48 g).
- **C.2b** sweep, draft, rib. Kanıt: direksiyon, kahve huni/hazne, traktör 10.
- **A** SolidWorks eşitliği: loft, spline/kesit, DXF sabit geometri, iç loft kabuk; montaj mate tabanlı (1.1, kullanıcı 11-28) iki CAD'de.
- **C.3** çok gövde/boolean/split, sketch desen/ayna/offset, gelişmiş extrude uçları, referans geometri, değişken fillet ve pah türleri, yüz işlemleri, eğri/sketch güdümlü desen, malzeme/kütle.
- **C.4** dişler (kozmetik + modellenmiş), helix/yay, kabartma/yazı.
- **C.5** yüzey feature'ları (ayrı karar). **C.6** konfigürasyonlar, teknik resim.
- Sonra: **D** montaj ajanı, **E** skill'ler (kullanıcı kararı 11-24: feature partilerinden sonra), **G** sac metal/kaynak.

## Eğitim videolarından gelen ve feature bekleyen tarifler (11-27, Faz E)
- C.2b (11-28 yapıldı): `draft`, extrude `taper_angle`, `rib`, extrude `two_sides`, `sweep`.
- C.3: `split_body` / `split_face` + görünüm, `combine` (cut + keep tools), `coil`, gövde deseni/aynası, sketch spline / offset / project.
- D: çok gövde, component, joint (kullanıcı 11-27: işi kolaylaştırıyorsa montajda çok gövde).
