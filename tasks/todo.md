# 3B Modelleme Ajanı — Plan
Ayrıntılı geçmiş (kanıtlar, Review'lar): `tasks/archive/todo_2026-11-16.md`, `todo_2026-11-23.md` (Faz 8, 9); docs ve ajanın eski uzun hâli `tasks/archive/docs_2026-11-16/`. Kanıt madde başına 1–3 satır (lessons).

## Hedef ve kararlar
- **Hedef:** görseller ve ölçülerden SolidWorks'te düzenlenebilir feature ağaçlı, doğrulanmış parametrik parça. Çıktı: SLDPRT/f3d + STEP + görünüşler + rapor.
- **Mimari:** görsel → part_spec → onay kapısı → builder → verify (CAD'den bağımsız) → verifier ajanı.
- **Ortam:** Claude Code (VS Code), Windows, Python 3.13.5 venv; pywin32 → COM; MCP yok.
- **CAD:** SolidWorks 2024 (lisans FortiVPN; COM venv'den) ve Fusion 2706 (köprü CadAgentBridge); yeni yetenekler iki CAD'de birlikte (11-22).
- **Sıra (2026-11-15):** Faz 8 → Faz 9 → Faz 6.

## Fazlar (özet)
| Faz | Sonuç | Commit |
|---|---|---|
| 0 | Fusion köprüsü, kutu duman testleri; SolidWorks bağlantı kodu yazıldı (SW doğrulaması açık) | 351ac51 |
| 1 | part_spec 1.0 sözleşmesi, doğrulayıcı, 5 altın referans parça | f46faa7 |
| 2 | Fusion builder, 5/5 referans parça | 61628e3 |
| 3 | CAD'den bağımsız doğrulayıcı (`verify/`), report.md | 51983ab |
| 4 | image-analyst ve verifier ajanları, `/model-part`, onay kapısı | 79856ef |
| 5 | DXF'ten plaka (part_spec 1.1 sabit geometri); 9 dron plakası | 0d2503d |
| 5B.1–2 | STEP karşılaştırma; havşa (PodRacer alt plakası STEP ile aynı) | cc6d3f0 |
| 7 | Kanat profili + loft (1.2); FVS60 kanadı doğru cevapla aynı; ajan sınaması geçti | cc6d3f0, 9a76081 |
| 5B.3–4 | Montaj (assembly_spec 1.0): podracer_govde STEP montajıyla aynı, alpaca_govde 0 hata | d93a3be |
| Bakım | Fusion "Server Verification Warning": neden IPv6, eklenti değil | — |
| 8 | Gövde (1.3): `section` kesitleri, N kesitli loft, nokta uç, kabuk (`inner_loft`). Altın gövde doğru cevapla ±0.48 mm; ajan sınaması 2 tur (hacim geçti, biçim FARK) | 08d641f |
| Sadeleştirme (11-16) | Her oturum yüklenen md 170 → 15 KB, docs 64 → 32 KB (arşivde birebir); `scripts/_common.py`, 28 probe `scripts/fusion/_arsiv/` | 08d641f |
| 9 | Ölçüm (adım süreleri), kesitlerde çeyrek simetri (süperelips build'leri ~%45 hızlı), ajan token kuralları, `--diagnose`/`--until`, köprü 0.3 ve girdi güvenliği | 01a6c6c |
| 6 (6.0–6.6, 6.8 kod) | Tarayıcı arayüzü (Claude Code CLI, abonelik/API), tam akış, İngilizce, tema, girdi kaldırma, tablo düzenleme, model klasörü | 624d316 |
| SW | SolidWorks builder (1.0), SLDPRT/STEP/görünüş, `--cad solidworks`, arayüzde CAD seçimi, `regression.py`; 5 referans parça iki CAD'de OK | 624d316 |

## Açık işler

### Yayınlama (kullanıcı kararı 11-30: GitHub'da herkese açık, MIT, geçmişsiz tek commit; plan onaylı)
- [x] `onizleme` → `master` (fast-forward); temiz klonda testler (1 test git dışı `mh45.dat`'a dayanıyordu → izlenen `naca2410.dat`); kişisel iz (arşiv notundaki yol); `LICENSE` (MIT), `README.md`, `.github/workflows/tests.yml` (windows, CAD'siz); `docs/kurulum.md` ve `feature_kapsami` eski satırları.
- [x] `public` yetim dalı (11-30): tek commit `9243c9a`, yazar/committer `363106485+KodAdi1@users.noreply.github.com`; temiz klonda 330 test OK (1 atlandı: git dışı `mh45.dat`), kişisel iz taraması boş. Depo e-posta ayarı no-reply; CLAUDE.md'de dal akışı.
- [x] (11-30) Kullanıcı push etti: `KodAdi1/cad-agent` `main` = `b66d878`; Actions "tests" yeşil (57 s). Uzak adreste kullanıcı adı var (`https://KodAdi1@github.com/...`; makinedeki eski giriş KodAdi0). Node 20 uyarısı → `checkout@v5`, `setup-python@v6`.
- [ ] Kullanıcı: Claude for Open Source başvurusu (`KodAdi1/cad-agent`, metinler konuşmada).

### Ajanın İngilizce seçeneği (kullanıcı 11-30: "Türkçe kalsın, İngilizce opsiyon eklensin"; plan onaylı)
- [x] `CLAUDE.md` ve `docs/solidworks-builder-rules.md` İngilizce; `tasks/archive/` yalnızca yerelde (`63a9714`).
- [x] İngilizce eşler: `.claude/agents/image-analyst-en.md`, `verifier-en.md`; `docs/en/spec-quick.md`, `docs/en/part-spec.md`; `skills/*/…_en.md` (`lang: en`, Türkçe skill'lere `lang: tr`).
- [x] Pipeline `Run.lang`, `AGENTS`, `ANALYST_DOCS_BY_LANG`, `PROMPTS` (Türkçe metinler birebir); sunucu `settings.lang`, `/api/start lang`; arayüz Ayarlar + koşu başına "Agent language", skill dil etiketi ve uyarısı.
- [x] Testler: `test_agent_languages.py` (eşler, anahtarlar, yer tutucular), `test_english_agents`, sunucu `lang` doğrulaması.
- [ ] Kullanıcı denemesi: arayüzde Agent language = English ile bir metin testi (ör. `test1_turbin_kanadi.md`); kapıdaki notlar ve özet İngilizce olmalı.

### ÖNCE BU (kullanıcı 11-30: "ilk test için gereken yetenekleri ekle, sonra yeniden denerim"; plan mode ile başla)
Test 1 (türbin kanadı, SolidWorks, `outputs/turbin_kanadi/`): loft + blok kuruldu, `Kok_Gecis_Fillet` (R2, kanat–blok birleşimi) `E_FEATURE_FAILED`; koşu düzeltme turuna girmeden durdu. Gereken yetenekler (iki CAD'de):
1. **Akış:** fillet/pah/kabuk/draft `E_FEATURE_FAILED` → ajana düzeltme turu (bugün `SPEC_BUILD_CODES` dışında, `ui/pipeline.py:44`, koşu duruyor).
2. **Fillet kök nedeni (probe, doğrulanmadı):** keskin firarlı NACA kökü 2 kenar (spline + firar çizgisi); ajan 1'ini seçti, R2 keskin firarda dönemez. Çözüm adayları: kenar seçiminde "bir yüzün sınır döngüsü" (`by: loop`), firar yarıçaplı profil tarifi, skill'de tarif.
3. **Burulma:** `section`/`airfoil`'a ölçülü dönme açısı (bugün ajan noktaları elle döndürüp kutu oranlarını VARSAYIM yazdı); önizleme de.
4. **Kılavuz eğrili loft** (metin istiyor; C.3).
5. Test 1b için: köknar ağacı kök (`profile` + `tangent_arc` var), platform, kanat–platform filleti (2 ile aynı sorun).
6. Önizleme açıklama satırı (aşağıda Test 1 bulguları).

**Büyük soru (kullanıcı 11-30):** "Yetenek tek tek eklendikçe mi iş yapabilecek? Bir tasarımda gereken bütün özellikleri iki CAD'de kullanabilsin." Bugünkü mimari: ajan yalnızca `part_spec`'in desteklediğini kurabilir (her feature bir kez eklenince her parçada çalışır, ama kapsam dar). Plan mode'da karar: (a) kapsamı `feature_kapsami` partileriyle hızla tamamlamak, (b) desteklenmeyen adım için ajanın CAD API'siyle küçük, denetlenen bir betik adımı yazabildiği "kaçış kapısı" feature'ı (doğrulama ve güvenlik kuralları korunarak), (c) ikisi birlikte.

### Sıradaki (11-30 gecesi bırakıldı; yeni oturum buradan başlar)
**Devam noktası** (dal `onizleme`, son commit'ler `d8656b4` önizleme 2. tur, `0a9327d` son model açık):
1. Kullanıcı önizlemenin 2. turunu arayüzde dener (sunucu yeniden başlatılmalı). Beğenilirse dal `onizleme` master'a.
3. Fusion skill'i + API notları help.autodesk.com'dan (izin 11-30 eklendi). Sıra ve kapsam kullanıcıyla, plan mode'da.
4. SolidWorks skill'i: kullanıcı PDF'leri sonra indirecek (çok sayfa); gelince planın 1. adımı.

- [x] **Yalnızca metinle modelleme (kullanıcı 11-30; plan onaylı):** koşu bir görsel/PDF ya da boş olmayan tarif metniyle başlar. Görsel yoksa analiz istemine "Görsel YOK" notu eklenir (biçim metinden, ölçüm isteği yok, eksik ölçü VARSAYIM, belirsiz biçim kapıda); verifier istemine "Girdi görseli YOK" notu eklenir. Ajan tanımlarına birer cümle eklendi. Arayüzde kutu "Description and dimensions", başlatınca kaydedilmemiş metin de kaydedilir. 330 test OK (+1).
  - [ ] Kullanıcının 3 metin testi (SolidWorks, arayüz yeniden başlatılmalı) → ajanın eksikleri buraya. Metinler `outputs/_test/metin_testleri/` (ekran görüntülerinden):
    - `test1_turbin_kanadi.md` (+ `test1b_..._degisiklik.md`: köknar ağacı kök, platform, 1.5 fillet; düzeltme notuyla). Beklenen eksikler: kesit burulması (airfoil öğesinde dönme yok), kılavuz eğri (C.3), loft–blok birleşim filleti.
    - `test2_planet_disli_kutusu.md` (görüntüde "ASSEMBLY REQUIREMENTS"in ilk satırları yok). Beklenen eksikler: evolvent diş (C.4), arayüzde montaj yok (yalnızca parça; montaj Faz D), dişli mate'i. Kullanıcı: montaj yapamıyorsa bir yerde dursun.
    - `test3_uzay_kafes_sasi.md`. Beklenen eksikler: kaynaklı konstrüksiyon / yapısal eleman (Faz G), kütle/boru seçimi raporu.
- [ ] **Test 1 bulguları (türbin kanadı, 11-30, kapı):**
  - [ ] Önizleme (kullanıcı: "yanlış değer"): `Orta_Veter = 30` CAD ölçüsü değil, onu kullanan `Orta_Kesit_En = 28.98` (dönmüş kesitin kutusu) gösteriliyor ama ilişki yazmıyor → türetilmiş üzerinden yanan değerde çizimin altına açıklama satırı: "X doğrudan ölçülmüyor; sürdüğü ölçü: Y = <ifade> = <değer>". Testlerden sonra.
  - [ ] Burulma parametrik değil: ajan NACA 4412 noktalarını 15°/30° döndürüp kutu oranlarını kendisi hesapladı (`..._Ref`, VARSAYIM; `Orta_En_Ref = 96.6` ≈ yalnızca cos 15°). Çözüm adayı: `section`/`airfoil`'a dönme açısı alanı (iki CAD'de, ölçülü).
  - [ ] Önizleme üst görünüşte dönmüş kesitlerde loft kenar çizgisi çapraz çiziliyor (`_extremes` uç noktaları kesitler arasında yer değiştiriyor).
- [ ] **İlerleme başlığı (kullanıcı 11-30, testlerden SONRA):** yalnızca metinle koşuda da "Analysing the images" yazıyor: başlık `app.js` `TITLES.analiz` sabit. Görsel yoksa "Analysing the description" olmalı (sunucu durumu zaten "analysing the description" diyor; başlık girdiye göre seçilecek).
- [ ] **Parça adında büyük harf (kullanıcı 11-30, testlerden SONRA):** arayüz `SurfaceModelling_Test` gibi adları reddediyor ("lower-case ASCII with underscores"). Büyük harfe izin verilecek; klasör adı, `part.name` eşlemesi (`gear_wheel` → `Gear_Wheel`), `E_PART_NAME` ve Windows'ta büyük/küçük harf duyarsız klasör çakışması birlikte ele alınır.
- [ ] **Parça/tasarım bilgisi skill'i (kullanıcı 11-30):** CAD tarifinden ayrı, parçanın tasarım kuralları (türbin kanadı, planet dişli, şasi). Bugün `cad: genel` skill yüklenip koşuya eklenebiliyor (Ayarlar → yükle); arayüzde ayrı bir "Design knowledge" alanı istendi. Kaynak adayları (kendi cümlelerimizle özet): türbin kanadı → Saravanamuttoo "Gas Turbine Theory", NASA SP-290 "Turbine Design and Application" (NTRS); planet dişli → KHK "Gear Technical Reference", Shigley dişli bölümleri, ISO 53/54; şasi → Formula SAE kuralları (boru ölçüleri, üçgenleme), Costin & Phipps "Racing and Sports Car Chassis Design", Milliken "Race Car Vehicle Dynamics". Testler skill'siz yapılır, sonra plan mode.

- [ ] **Kullanıcı isteği (11-29): onay kapısında ölçülü sketch önizlemesi.** Analizden sonra, build'den önce, ölçülerin girildiği her sketch kendi düzleminde çizilir. Her ölçü çizgisinde değişken adı ve değeri görünür (ör. `Kol_Kalinlik = 15`). Kullanıcı neyin ölçüsü olduğunu görerek onaylar ya da değeri orada düzeltir; önizleme yenilenir, sonra build.
  - **Neden:** yazıyla verilen değişken listesinde ölçünün neyi ölçtüğü anlaşılmıyor. Yanlış ölçüyle kurulup sonra düzeltilen model zaman kaybı (direksiyon: Ø15 → 12, "100" jant üstü).
  - **Geri dönülebilir olmalı (kullanıcı, 11-29: "iyi olmayabilir"):** ayrı git dalında, ayrı modülde, arayüzde aç/kapa seçeneğiyle. Kapalıyken onay kapısı bugünkü gibi çalışır; beğenilmezse dal birleştirilmez.
  - **Plan onaylandı (11-29), dal `onizleme`:**
    - `specs/sketch_preview.py`: builder ölçü kuralıyla sketch çizimi (SVG + PNG) ve 3 görünüş tel kafes;
    - kapıda `POST /api/gate/preview`, aç/kapa, canlı yenileme;
    - `scripts/sketch_preview.py`;
    - kullanıcı denemesi SolidWorks ile.

    İlerleme dalın todo'sunda.
  - [x] 1–5 (11-29, dal `onizleme`):
    - **Modül:** `specs/sketch_preview.py`; ölçü sayıları kayıtlı 23 sketch'te + `outputs/` altındaki 21 sketch'te (Fusion ve SolidWorks) CAD ile aynı.
    - **Görsel kontrol (PNG):** direksiyon v1'in hataları görünür (`Kol_Kalinlik = 12`, `Jant_Merkez_Y = 90`, kol göbeğin üstünden); ön jantın 24 ölçülü profili okunaklı.
    - **Arayüz:** `POST /api/gate/preview`, `Run.preview`, aç/kapa, canlı yenileme, vurgulama.
    - **CLI ve belgeler:** `scripts/sketch_preview.py`, SKILL.md 3. adım, `docs/workflow.md`, CLAUDE.md.
    - **Testler:** 322 OK (+15).
  - [ ] 6 Kullanıcı denemesi: arayüz (yeniden başlatılmalı), SolidWorks, direksiyon girdisi → beğenilirse dal master'a.
    - (11-29) 1. deneme (kullanıcı): genel görünüş iyi; ayrı sketch çizimleri gereksiz; değer vurgusu ilgisiz yerleri de yakıyordu. Düzeltmeler:
      - yalnızca genel görünüş kaldı;
      - her CAD ölçüsü görünüşlerde yerinde, gizli; değerin üstüne gelince yalnızca o ölçü turuncu görünüyor (doğrudan kullanılmayan değer: en yakın türetilmiş ölçü);
      - etiket görünüşün dışında, kılavuzla;
      - CLI `--show`;
      - 323 test OK.
    - (11-29) 2. deneme (koltuk, Fusion; v3 `OK`, görsel "uyumlu"). Kullanıcı bulguları → plan onaylı (11-29):
      - [x] A1 aynı değere bağlı etiketler üst üste ("12550" = `Sirt_Yukseklik / 2 = 125` + `= 250`) → birlikte yanabilen etiketler ayrı satır, gerekirse görünüşün öbür yanında (`_label_rows`);
      - [x] A2 fillet/pah/draft görünmüyor (`Sirt_Radius`) → kenar/yüz noktalarında halka (`ODim.marks`; koltukta 12 kenar);
      - [x] A3 açı etiketi `-Sirt_Egim = -5°` → `Sirt_Egim = 5°` (`magnitude_label`, offset düzlemde de);
      - [x] A4 satıra tıklayınca sabit (yeniden tıkla / Esc bırakır), önizleme sticky (55vh). Kanıt: `onizleme_v3_2`, `onizleme_v3_3` PNG'leri; 329 test OK (+3). Arayüz denemesi kullanıcıda.
- [ ] **Son model CAD'de açık kalsın (kullanıcı 11-29; plan onaylı):** arayüz/`/model-part` build'i belgeyi açık bırakır; bir sonraki build'in başında önceki belge parmak izi değişmemişse kapanır, değiştiyse kullanıcıya bırakılır (dokunulmaz). Regresyon eskisi gibi kapatır.
  - [x] B1 `--keep-last` (build_part, arayüz `keep_last=True`, SKILL.md); B2 parmak izi; B3 Fusion (`session.keep/release_kept`, `keep_owned` işi); ders 11-28 güncellendi; `docs/environment.md`, `docs/workflow.md`.
  - [x] B5 Fusion probe_34 (11-29): A→B'de A kapandı; kullanıcı değiştirdiği B açık kaldı, bizden çıktı; değiştirilen aynı adlı belge `--keep-last`'siz build'de de korundu; parmak izi iki okumada aynı.
  - [x] Ek: Fusion `build_assembly` belgesini kapatmıyordu (her regresyonda 3 belge açık kalıyordu) → iş sonunda `close_owned`; 4 montaj + 2 parça regresyon vakası beklendiği gibi, sonra açık belge yalnızca kullanıcının `Untitled`'ı.
  - [x] B4 SolidWorks probe_27 (11-30): `GetOpenDocumentByName` kaydedilmemiş belgeyi bulmuyordu → `open_by_title`; Part1→Part2 kapandı, değiştirilen Part2 açık kaldı, export'lu `elips_kol.SLDPRT`→`_v2` kapandı; serbest bırakma hatası build'i durdurmaz. Deneme dosyaları: `outputs/elips_kol/elips_kol{,_v2}.*`.
  - Not (11-29, 11-30 tekrar): tam test koşusunda aralıklı 1 ERROR (FAIL değil, yani bir istisna): 12 koşuda 2 kez, ikisi de yük altında (46 s). Sonraki 7 koşu temiz (dosyaya ve `tee`'ye), çıktı yakalanamadı. Varsayım (doğrulanmadı): Windows'ta yeni dosyayı tarayan bir süreç `outputs/_test` altındaki eklemelerde kısa süreli PermissionError veriyor. Tam koşu bundan sonra hep `| tee <scratchpad>/ut.txt` ile; ERROR görülürse traceback incelenir.
- [ ] **Yardım siteleri (11-29):** help.autodesk.com düz HTML (okunuyor; ham konu dosyaları `cloudhelp/ENU/Fusion-GetStarted/files/*.htm`, `cloudhelp/ENU/Fusion-360-API/files/*_UM.htm`); help.solidworks.com JS kabuğu.
  - [x] (11-30) Kullanıcı `WebFetch(domain:help.autodesk.com)` ekledi; CLAUDE.md istisnası genişledi.
  - [ ] Fusion skill'i (Design: Sketch/Solid/Surface/Sheet Metal, Assemblies) + API başvurusu (builder probe'larında imza kaynağı; `docs/environment.md`'ye yalnızca doğrulanmış not). Plan mode.
- [x] **Elips kesit (plan onayı 11-29, dal `onizleme`, ayrı commit'ler; bitti 11-29):** `{"superellipse": 2}` olan ve loft'a girmeyen `section` iki CAD'de yerel elips olur (merkez + 2 yarı eksen; spline yok, simetri yok). Loft kesitleri ve diğer üsler spline kalır.
  - [x] 1 (11-29) SolidWorks probe_26/26b/26c:
    - elips 3–4 ölçüyle tam tanımlı; eksenler yer değiştirince sorun yok;
    - kök neden: SolidWorks kütle özelliği varsayılan doğrulukta elipste +%0.024 → `measure.mass_property` (AccuracyLevel 2 + Recalculate + rebuild).
  - [x] 2 (11-29) `sections.is_ellipse` / `loft_sketches`, SolidWorks builder:
    - `elips_kol` `OK`, üç durumda hacim analitikle ±%0.00002;
    - direksiyon v2 693019.90 (CATIA 693019.46);
    - traktör 648475.26;
    - kol sketch'i 3 ölçü, spline/simetri yok;
    - 326 test OK.
  - [x] 3 (11-29) Fusion probe_33 + builder:
    - `elips_kol` `OK`, hacim analitikle birebir, 3 ölçü;
    - direksiyon v2 693016.55 (SolidWorks 693019.90), `compare_to_step` ↔ CATIA "cevapla aynı";
    - traktör 648474.90 (SolidWorks 648475.26).
  - [x] 4 Doğrulama (elipste kutu payı 0), önizleme (elips ölçüleri sayılır), belgeler.
  - [x] 5 Testler + regresyon (11-29): 326 test OK; SolidWorks 27/27 ve Fusion 27/27 beklendiği gibi, `elips_kol` dahil.
  - Belgeler (11-29): `docs/environment.md` (elips + kütle doğruluğu), `docs/part-spec.md`, şema açıklaması, `feature_kapsami` (Fusion satırı probe_33'ü bekliyor).
- [x] (11-29) Direksiyon `spec_v2` (35 × 15) SolidWorks'te `OK (0 hata, 0 uyarı)`, düzenleme testi `Jant_Yaricap=220`; hacim 692932.8 (Fusion 693016.9, −%0.012) → `direksiyon_v3.SLDPRT`.
- [x] (11-29) Koltuk (arayüz denemesi `onizleme_deneme`) Fusion'da `V_UNBOUND_PARAM d73=1 AgainstDistance`: sweep yolu profile doğru yönlüyse Fusion oranı bu adla kurar. Sweep oranları yalnızca sweep'te varsayılan (`SWEEP_DEFAULTS`; önceden `AlongDistance` 1.0 her feature'da kabul ediliyordu, bağlanmamış 10 mm extrude'u da kaçırırdı) → `report_v2` `OK (0 hata, 3 uyarı)`.
- [ ] (öneri) Ajan PDF'i düşük çözünürlükte okuyor: yüklemede vektör PDF yüksek çözünürlüklü görsele/kırpıntılara çevrilsin.
- [ ] **SolidWorks skill'i eğitim içeriğinden (kullanıcı isteği 11-29).** Kaynaklar: programla gelen öğreticiler + help.solidworks.com. Skill kısa, kendi cümlelerimizle yazılır; her tarif probe/build ile doğrulanır.
  - **İzin (11-29):** `WebFetch(domain:help.solidworks.com)` eklendi, CLAUDE.md'de istisna yazıldı. Ama site JavaScript'le yükleniyor: 2024/2027 kullanıcı, öğretici ve API yardımından 7 sayfa aynı ~1900 karakterlik kabuğu döndürdü → kaynak yerel kopya.
  - **Plan (onaylı 11-29):** kapsam yalnızca parça modelleme (kullanıcı seçimi); montaj, sac metal/kaynak ve API başvurusu sonraki sürümlerde.
    - [ ] 0. Kullanıcı `inputs/egitim/solidworks/` altına koyar: Lesson 1 – Parts, Revolves and Sweeps, Lofts, Patterns, Fillets, Multibody Parts (varsa), isteğe bağlı Mold Design. ASCII adlar.
      - Yol (11-29): yardım sayfasının sağ üstündeki yazıcı simgesi → hedef "Save as PDF". "Alt başlıklarla" seçeneği varsa ders başına tek PDF, yoksa sayfa başına (`ders1_1.pdf`, `ders1_2.pdf`). Kurulu sürüm 2024: `help.solidworks.com/2024/...` dersleri tercih; 2027 "Design Tutorials" da olur.
    - [ ] 1. Envanter: dosya listesi; `.chm` → `hh.exe -decompile` ile scratchpad'e; ders → dosya listesi buraya.
    - [ ] 2. Çıkarım: ders başına salt okunur alt ajan, dört kova: (a) CAD'den bağımsız kural, (b) spec 1.0–1.6 ile kurulabilen SolidWorks tarifi, (c) feature bekleyen, (d) çelişen; kendi cümlesiyle, kaynaklı.
    - [ ] 3. Yazım: `skills/solidworks/solidworks_modelleme.md` (≈ Fusion skill'i uzunluğunda), `spec-hizli` stratejisine yalnızca yeni (a), `feature_kapsami`'na (c).
    - [ ] 4. Doğrulama: her yeni şekil tarifi kendi ölçülerimizle `build_part.py --cad solidworks --edit … --export` → `OK`; kanıt `outputs/sw_egitim_<ad>/`; kurulamayan tarif skill'e girmez.
    - [ ] 5. Arayüz denemesi (kullanıcı): skill'li / skill'siz analiz süresi ve token'ı (`kullanim.jsonl`).
    - [ ] 6. Testler, lessons, Review, commit.
  - En çok sac metal ve kaynaklı konstrüksiyon (Faz G) öncesinde değer katar.
- [ ] **Faz M: MATLAB (kullanıcı isteği 11-29).**
  - **Lisans:** okul bireysel lisansı, araç kutularının çoğu var.
  - **Hedef:** Simulink, Simscape (Multibody), Stateflow; ayrıca Optimization ve PDE.
  - **Aday ilk iş:** traktör kaldırma mekanizması (parça 07–10) → montaj mate'leri → Simscape Multibody eklemleri → Stateflow kontrolü → optimizasyonla kol boyları → sonuç spec değişkenlerine.
  - **Bağlantı:** `matlab -batch` alt süreçle (pip gerekmez).
  - **Sıra:** Faz D'den sonra plan mode.

### Faz 6 — Arayüz (tarayıcı sekmesi) + .exe başlatıcı (plan onayı 11-16)
Kararlar: tarayıcı sekmesi (stdlib sunucu, 127.0.0.1, oturum jetonu); tam akış (/model-part kuralları, ≤ 3 tur); LLM = Claude Code CLI `claude -p --agent …`, iki mod (abonelik: `ANTHROPIC_API_KEY` alt süreçten çıkarılır; API anahtarı: yalnızca ortam/bellek). Agent SDK, onaysız abonelik girişine izin vermiyor (resmi belge) → paket gerekmez. Yüklemeler `outputs/<parca>/girdi/`.
- [x] 6.0–6.6 CLI headless (şema, araç kısıtı, görsel, `--resume`; varsayılan Opus), `run_build`, `ui/llm.py`, `ui/pipeline.py`, `ui/server.py`, `ui/static/` (İngilizce), `ui/launcher.py`, `docs/kurulum.md`; 203 test. Ayrıntı: `tasks/archive/todo_2026-11-23.md`.
- [x] 6.7a Uçtan uca (11-22, kullanıcı arayüzden, Opus, abonelik): `ajan_taban_plaka` → spec_v3, build `_v2`, verifier "uyumlu" (1 tur, 3 küçük bulgu); `compare_to_truth` → doğru cevapla aynı (bbox, 4 delik ±0.01; köşe R5 görselden doğru). 2 ajan çağrısı, 177 bin giriş / 11 bin çıkış token, 0.90 USD karşılığı. Gözlem: aynı görsel iki kez yüklendi (`front_cizim_2.png`).
- [ ] 6.8 Kullanıcı istekleri (11-22, plan onaylı) — kod ve testler tamam, kullanıcı denemesi bekleniyor:
  - girdi kaldırma = `girdi_kaldirilan/`'a taşıma + geri al (`Run.remove_input/restore_input`, `/api/input/*`);
  - kapıda tablodan değer düzenleme (`verildi` de; `apply(allow_given=True)` yalnızca kullanıcıda; not "onay kapısında kullanıcı değiştirdi (eski: X)");
  - f3d/STEP seçilen klasöre: `export_part model_dir`, `build_part --model-dir`, `/api/model-dir`, `/api/pick-folder` (tkinter penceresi); CLAUDE.md istisnası yazıldı;
  - yeni görünüm: yan çubuk, koyu/açık tema (localStorage), küçük resimli girdiler, büyük önizleme;
  - kanıt: 208 test OK (+7: kaldırma/geri alma, tablo düzenleme, `model_dir`, API), `node --check` OK, id çapraz kontrolü.
  Sonra: SolidWorks (FortiVPN) Faz 0-SW.
- [ ] 6.7 Uçtan uca (`ajan_taban_plaka`, gerçek CLI + Fusion; token/süre, `compare_to_truth`), belgeler, Review, commit önerisi.

### Faz SW — SolidWorks builder, temel + arayüz (plan onayı 11-22)
SolidWorks kurulu, lisans FortiVPN üzerinden (VPN'i ve SolidWorks'ü kullanıcı açar). COM venv'den doğrudan; sonuç sözleşmesi ve `verify/` aynı; build alt süreçte, zaman aşımı `E_SW_TIMEOUT`. Kapsam dışı: 1.1/1.2/1.3, montaj, teknik resim.
- [x] SW.0–SW.1 (11-22) SolidWorks 2024 bağlantı, geç bağlama yardımcıları (`sw/com.py`), denklem düzenleme; `specs/faces.py` ortak gruplama, `sw/measure.py` 7 parçada Fusion ile aynı. Ayrıntı: arşiv.
- [x] SW.2 (11-22) `sw/session.py`, `sw/expr.py`, `sw/sketcher.py`, `sw/features.py`, `sw/builder.py`, `scripts/sw/build_spec.py` (kayıt → `verify_part.py`); probe_06–10. 5 referans parça SolidWorks'te `OK (0 hata, 0 uyarı)` (`outputs/_smoke_sw/sw2b_*.json`): bağlanmamış ölçü 0, sketch'ler tam tanımlı, düzenleme testi; CAD ayarı olarak kalanlar yalnızca `Thru Hole Depth` (through_all), tam tur döndürme/dairesel desen açısı. Delik: `standard` + normal geçme → Hole Wizard ISO cıvata açıklığı (M6/M8/M10 = 6.6/9/11), standart yok → dairesel kesme (Hole Wizard tablo dışı boyutu reddediyor, probe_10). Kök nedenler: desen eksenleri seçimden önce oluşturulmalı; gövde/yüz nesneleri feature eklenip silinince eskiyor → taze okunur. `negate` `specs/expressions`'a taşındı; 220 test OK; Fusion 5 parça `OK`.
- [x] SW.3 (11-23) `build_part.py --cad solidworks` → alt süreç `scripts/sw/build_spec.py` (kur, ölç, doğrula, export, kendi belgesini kapat; zaman aşımı `E_SW_TIMEOUT`, iş kaydı `outputs/_sw_jobs/`); `sw/export.py` (probe_11: SLDPRT, STEP kopya — geri okununca hacim/kutu aynı, 7 görünüş Fusion adlarıyla). 5 referans parça `--cad solidworks --export` → `OK (0 hata, 0 uyarı)`, SLDPRT/STEP/görünüş/rapor `outputs/<parca>/*_v3|_v4`. 225 test OK (+5 `test_build_part_sw`). Açık: SLDPRT ağacının kullanıcı tarafından görsel kontrolü.
- [x] SW.4 (11-23) Arayüz: ayarlarda CAD seçimi (Fusion / SolidWorks, açık koşu da izler), SolidWorks göstergesi (`sw/connection.status`, başlatmaz; iş parçacığında doğrulandı), `Run.cad` → `run_build(cad=)`, CAD'e göre mesajlar; SolidWorks'te `E_NOT_IMPLEMENTED` → "Fusion seç" ipucu. +2 test. Ajanın arayüzde ürettiği `ajan_taban_plaka/spec_v3` SolidWorks'te `OK (0 hata, 0 uyarı)`, `compare_to_truth` → doğru cevapla aynı. Açık: kullanıcının arayüzden SolidWorks ile bir koşusu.
- [x] SW.5 (11-23) `scripts/regression.py` (vakalar + beklenen kodlar, CAD kapalıysa 2): Fusion 13/13 beklendiği gibi (düzenleme testleri eklendi: düzenlenmiş halde de bilinen kutu uyarıları), SolidWorks 5/5 (8 vaka henüz 1.0 dışı, atlandı). 227 test OK. Belgeler: `docs/kurulum.md` (SolidWorks/VPN, sorun giderme), CLAUDE.md komutları, `docs/environment.md` export.

#### Faz SW Review (11-23)
| | |
|---|---|
| SolidWorks builder (1.0) | 5 referans parça Fusion'la aynı doğrulama: `OK (0 hata, 0 uyarı)`, bağlanmamış ölçü 0, sketch'ler tam tanımlı, düzenleme testi; build 21–43 s (Fusion 1–3 s) |
| Çıktı | SLDPRT + STEP + 7 görünüş + rapor, Fusion'la aynı düzen; `--cad solidworks`; arayüzde CAD seçimi |
| Probe | 11 SolidWorks probe'u; kök nedenler: özellik/metot ayrımı, eskiyen COM nesneleri, Hole Wizard tablo boyutları, seçim bozan eksen oluşturma |
| Testler | 212 → 227 |
- **Sapmalar:** delikler iki yoldan (standart → Hole Wizard, standart olmayan → kesme); SolidWorks'te açılı revolve/desen, kör/havşalı delik ve 1.1–1.3 yok (Faz 10 A.3).
- **Kullanıcıya:** `outputs/<parca>/*_v3|_v4.SLDPRT` ağacının görsel kontrolü; arayüzden SolidWorks ile bir koşu.

### Faz 10 — Tam teşekküllü mekanik tasarım ajanı (yol haritası, plan onayı 11-22)
Kararlar: yeni yetenekler iki CAD'de birlikte; sıra kahve → traktör; eğitimden skill'ler yerel (`skills_local/`, git dışı, arayüzden yüklenir); Example/ ASCII adlarla inputs/'a. Her faz Review + commit önerisiyle kapanır.
- [x] A SolidWorks yetişmesi: SW.2–SW.5 (yukarıda) + eşitlik 1.1/1.2/1.3 + montaj (11-28 bitti; ayrıntı ve Review aşağıda C bölümünde "A SolidWorks eşitliği").
- [ ] B Girdiler ve doğru cevaplar:
  - [x] B.1 (11-22) 71 dosya `os.replace` ile `inputs/traktor` (+`traktor_montaj/` 30 CATPart), `boeing787`, `yuzey_ornek`, `kaynak_ornek`'e; ASCII adlar, her klasörde `isim_eslemesi.md`. `kaynak_ornek` adları korundu (CATProduct parçalara dosya adıyla bağlı).
  - [x] B.2 (11-23) `scripts/sw/probe_12_catia_import.py`: 30 traktör CATPart'ı diyalogsuz içe aktarıldı (16–29 s), hata 0, kendi belgeler kapatıldı → `outputs/traktor_kesif/catia_olcum_v2.json` + 120 görünüş. Ağaç = tek `MBimport` (kullanıcının gözlemiyle aynı); parçalar yerel koordinatta, montaj konumu yok (CATProduct gerekli).
  - [x] B.3 (11-23) `scripts/fusion/explore_f3d.py` → `outputs/kahve_kesif/f3d_kesif.json`: f3d makinenin tamamı DEĞİL, ısıtıcı bölgesinin generative design kurulumu (1 bileşen, 18 gövde, timeline 45). Dış parçalar için doğru cevap yok → görünüşlerle karşılaştırma.
  - [x] B.4 (11-23) `docs/kapasite_kahve.md` (~15 parça), `docs/kapasite_traktor.md` (30 parça: 7 kolay, 3 kolay–orta, 11 orta, 9 zor). C önceliği: sketch yayı, açık kabuk/ince profil, eğik düzlem → sweep, SW kör delik, draft/rib → sac metal ve serbest yüzey ayrı karar.
- [ ] C part_spec 1.4 yeni feature'lar (B.4'e göre). Her biri: iki CAD probe, şema, verify, referans parça.
  - C.1 (plan onayı 11-23; Pillow kullanıcı kurar, ince cidar C.2'de): sketch yayları (`corner_radius`, `slot`, `profile` line/arc/tangent_arc), açık kabuk (`remove_faces`), eğik düzlem (`ref: angled`), `to_face` extrude, görünüşten ölçü aracı (`measure_views`, ajan `olcum_istekleri`).
    - [x] C.1.0 (11-23) Pillow 13.0.0 kullanıcı kurdu, `import PIL` OK, requirements.txt'e sabitlendi.
    - [x] C.1.1 (11-23) Fusion probe_26 + SW probe_13: sketch fillet (ölçüler korunur, eşit + tek R → tam tanımlı), profil (yay R ölçüsü + teğet yay; Fusion'da aynı koordinatlı noktalar aşırı kısıt → kaydırılmış çizim + sonra değer), açık/kapalı kabuk (hacim birebir), eğik düzlem (n = R(+eksen, açı)·taban normali; SW'de eksen ters ise OptionFlip), yüzeye kadar (silindir yüzü; hacim iki CAD'de aynı). `docs/environment.md`.
    - [x] C.1.2 (11-23) Şema 1.4 (`corner_radius`, `slot`, `profile`, `angled` düzlem, `to_face` + `face.point` (direction yok: yön yüz noktasından), `remove_faces`); `specs/profiles.py` (ortak loop'lar), `specs/geometry` vektörel çerçeve (`angled_frame`, `frame_vectors`; probe ölçümleriyle aynı), doğrulayıcı (yeni kodlar `E_SPEC_VERSION`, `E_CORNER_RADIUS`, `E_ARC_RADIUS`, `E_PROFILE_OPEN`, `E_PROFILE_SELF_INTERSECT`, `E_PLANE_AXIS`, `E_PLANE_UNSUPPORTED`), `verify/expectations` (yay kutuları, to_face tahmini, eğik kesme deliği türetilmez). `tests/test_spec_14.py` + `spec_cases/c14_valid.json`; 243 test OK.
    - [x] C.1.3 (11-23) Fusion: `frames` (eğik düzlem `setByAngle` + normal kontrolü, `single_face` noktayla tek yüz), `sketcher` (`round_corners` sketch fillet + eşit + tek R, `slot`, `profile` kaydırılmış çizim + ertelenmiş ifadeler), `features` (`to_face` ToEntity, açık kabuk yüzleri), builder. Referans parçalar `yuvarlak_kutu`, `kanalli_kol`, `egik_kollu_plaka` (formüllü expected.json) ilk denemede `OK (0 hata, 0 uyarı)`, düzenleme testleri dahil; sketch ölçü sayıları 3/7/3, alanlar analitik. regression.py'ye eklendi (şimdilik FUSION).
    - [x] C.1.4 (11-23) SolidWorks: `sketcher` (eğik düzlem InsertRefPlane açı + eksen yönüne göre OptionFlip, D1 açıya bağlı; düzlem u/v noktaları sketch düzleminde mi kontrolü; `CreateFillet` + otomatik R ölçüsü değerle bağlanır; slot ve profil `CreateArc`, yön sketch koordinatında; `single_face`), `features` (`to_face` UpToSurface mark 1, `shell` açık/kapalı), builder (`_shell`, açı birimi, `planes`), constants (tlb ile aynı). 3 referans parça SolidWorks'te `OK (0 hata, 0 uyarı)` (düzenleme dahil); eğik kolda SW hacmi −2.5 mm³ (bağıl 6e-6, tolerans içinde; Fusion birebir).
    - [x] C.1.5 (11-23) Referans parçalar `yuvarlak_kutu`, `kanalli_kol`, `egik_kollu_plaka` (formüllü expected.json, iki CAD OK, `regression.py` BOTH; `test_spec_validator` PARTS + shell).
    - [x] C.1.6 (11-23) `specs/imagemeasure.py` (Pillow: eşik/Otsu, kenardan doldurma siluet, en büyük bileşen, çatlak izleme + Douglas–Peucker, istasyonlar, bindirme) + `scripts/measure_views.py` (`measure_to_files`, `outputs/<parca>/olcum/`); image-analyst `olcum_istekleri` (1.4 kuralları da), `/model-part` 1b, `ui/pipeline._measure` (en çok 2 tur, yalnızca girdi resimleri). Kahve ön görünüşü: kırpmasız ölçü çizgileri siluete karışıyor → kırpmayla 327 ölçekli boy 357.8 (çizim 356, 1.5 px). 249 test OK (+5 imagemeasure, +1 pipeline).
    - [x] C.1.7 (11-23) Traktör çizimlerinden spec (ben yazdım), iki CAD'de `OK (0 hata, 0 uyarı)` + düzenleme testi:
      - `traktor_kol_kaliperi` (part11; profil yaylı köşeler, çatal kesme, bacaklarda delik, pim): hacim ve kutu CATPart ile BİREBİR (146637.167 mm³, 40×50×130) iki CAD'de. Bulunan hata: çatal boşluğuyla bölünen delik "delik değil" sayılıyordu (kapsama toplam uzanıma bölünüyordu) → `specs/faces` kapsama artık yüz aralıklarının birleşimiyle (+1 test).
      - `traktor_on_aks_parca_2` (part20; eğik düzlemde Ø70 kol, orijin kol ekseninin boru eksenini kestiği yer, türetilmiş `Kol_Y`): y/z kutusu birebir, kol yönünde +4.01 mm ve hacim +%1.23 — çizim kolun başlangıç düzlemini ölçülendirmiyor (boru ekseninden geçtiği varsayıldı; fark ≈ 4 mm kol boyu).
      - Kahve ön görünüşü `measure_views` (C.1.6): 327 ölçekli boy 357.8 (çizim 356). part12 (teğet yay zinciri) sonraya.
    - [x] C.1.8 (11-23) Belgeler: `docs/part-spec.md` 1.4 bölümü + kodlar, `docs/verification.md`, CLAUDE.md ölçü komutu, `docs/environment.md` probe notları. Fusion regresyonu 16/16 beklendiği gibi; SolidWorks regresyonu (11-24) 8/8 `OK (0 hata, 0 uyarı)`, 8 atlandı (SW kapsamı dışı: sabit/havşalı plaka, kanat, gövde, montaj). Not: açık SolidWorks ROT'a kayıt olmamıştı (`GetActiveObject` → MK_E_UNAVAILABLE); kullanıcı yeniden açınca düzeldi.
    - **C.1 Review (11-23):**
      | | |
      |---|---|
      | Yetenek | 1.4: köşe R, slot, yaylı profil (yay/teğet yay), açık/kapalı kabuk, eğik düzlem, `to_face`; iki CAD |
      | Kanıt | 3 yeni referans parça iki CAD'de ilk denemede OK; traktör part11 CATPart ile birebir, part20 varsayım farkı +%1.2 |
      | Görünüş ölçüsü | `measure_views` + ajan ölçüm turu (arayüz ve skill); kahve 327→356 için 357.8 |
      | Testler | 227 → 250 |
      - **Sapmalar:** `to_face` için `direction` kaldırıldı (yön noktadan); eğik düzlem orijinden geçer (offset'li eğik düzlem yok → part20'de orijin taşındı); part12 yapılmadı.
      - **Öğrenilen:** Fusion aynı koordinatlı ölçü = aşırı kısıt (lessons); kapsama hesabı boşluklu deliği kaçırıyordu.
  - **Kapsam kararı (11-24):** hedef = iki CAD'de bütün parça feature'ları; envanter ve partiler `docs/feature_kapsami.md` (C.2a → C.2m → C.2b → A → C.3 → C.4 → C.5/C.6; E skill'ler feature partilerinden sonra). Açık: traktör part12 (teğet yay zinciri).
  - **H — ara iş (plan onayı 11-25; dişli denemesinden):** C.2a burada duraklatıldı.
    - [x] H.1 (11-25) polygon:
      - Fusion kaydırılmış çizim (aşırı kısıt kök nedeni; lessons güçlendirildi), SW polygon → çizgi `profile` yolu;
      - dişli (CSWA) iki CAD'de `OK`, hacim ikisinde 81560.228 mm³ → 7.8 g/cm³ ile 636.17 g (çizim 636.48, %0.05; SW build 103 s);
      - Fusion regresyonu 16/16.
    - [x] H.2 (11-25) Koşu başında CAD + model seçimi ("Start analysis" yanında; `/api/start {cad, model}`, o koşunun runner'ı); SW açıklaması güncel; +1 server testi.
    - [x] H.3 (11-25) Ölçüm kalıcı (`kosu_gunlugu.md`, `kullanim.jsonl`; +test). Dişli karşılaştırması (`outputs/gear_wheel/kullanim.jsonl`):
      - Opus: analiz 461 s + düzeltme 76 s, build OK, görsel doğrulama geçti; ~1.4+1.9 USD;
      - Sonnet: 121+41+36 s, iki geçersiz spec (`uncertainties` metin — hızlı başvurudaki örnek hatalıydı, düzeltildi; çıplak sayı), hacim 80238 mm³ (−%1.7), mil deliği `V_HOLE_EXTRA`, değişiklik listesi yerine başka biçim → `KeyError` (pipeline düzeltildi: bir kez yeniden sorar, sonra açık hata; +test).
      - Karar: analiz için Opus (kullanıcı da Sonnet'i yetersiz buldu); Sonnet seçenek olarak kalır, etiketi uyarır.
      - Kullanıcı bulgusu: Opus cepleri çizip kol genişliğini uydurdu; kol `C*2` verilmişti → kural "ölçüsü verileni çiz" (ajan, başvuru, lessons).
    - [x] H.4 (11-25) `docs/spec-hizli.md` (61 satır; şema 602 satır), image-analyst önce bunu okur; `ANALYST_DOCS`; eskime testi (32 tip).
    - [x] H.5 (11-25) `ClaudeCli` stream-json + `--verbose` (gerçek CLI'da doğrulandı: araç olayları + son `result` olayında `structured_output`), araç kullanımları ilerleme satırına ve günlüğe; `tools` kullanım kaydında; +1 test.
    - [x] H.6 (11-25) Ajan kuralı "en az feature"; çizimdeki malzeme/kütle `part.material` + notlar (şemada kütle alanı yok; C.2m'de kontrol).
    - [x] H.7 (11-25) Belgeler (`docs/workflow.md` arayüz seçimleri ve kalıcı günlük), lessons (polygon tekrarı, revolve yönü). Regresyon: Fusion 16/16, SolidWorks 8/8 (8 atlandı, kapsam dışı). 269 test OK.
    - **H Review:** dişli iki CAD'de çizimdeki kütleye %0.05 yakın; analiz yavaşlığına üç önlem (kısa başvuru, ilerleme satırı, kalıcı ölçüm); koşu başında CAD/model seçimi. Açık: Opus ↔ Sonnet karşılaştırması (H.3).
  - C.2m malzeme ve kütle (plan onayı 11-25; C.2a'nın kalanından önce): spec `material {name}` (11-26: adla atama, C.2m.9), `checks.mass`, `part.number`; `specs/materials.py`; iki CAD atama + kütle/ağırlık merkezi/atalet; `V_MATERIAL`, `V_MASS`; ajan + onay kapısı.
    - [ ] C.2m.1 Probe'lar — DURAKLATILDI (11-25, kullanıcı: token):
      - Fusion `probe_28_material` YAPILDI. Kütüphane "Fusion Material Library": Steel 7850 (varsayılan), Aluminum 6061 2700, Iron Cast 7150, ABS Plastic 1060, Brass 8490, Stainless Steel AISI 304 8000; "Cast Carbon Steel" yok → `design.materials.addByCopy(...)` + `materialProperties.itemByName("Density").value` = kg/m³ (kütle izler). `physicalProperties`: mass kg, centerOfMass cm, `getXYZMomentsOfInertia` dünya orijinine göre kg·cm² (çarpımlar −m·x·y), principal ağırlık merkezine göre. `rootComponent.partNumber` / `description` yazılabilir.
      - SolidWorks: tip kütüphanesi okundu: `PartDoc.SetMaterialPropertyName2(config, db, ad)`, `GetMaterialPropertyName2`, `Extension.CreateMassProperty(2)`, `GetMomentOfInertia(0 = ağırlık merkezi, 1 = koordinat sistemi)`, `SetUserPreferenceDouble(swMaterialPropertyDensity = 7, …)`, `CustomPropertyManager.Add3(ad, swCustomInfoText 30, değer, swCustomPropertyDeleteAndAdd 1)`.
      - SW `probe_15_material` (11-26) YAPILDI: adlar ve yoğunluklar, bilinmeyen ad sessizce yok sayılır (ad geri okunur), belge yoğunluğuyla özel yoğunluk, kütle ve atalet analitikle birebir; `docs/environment.md`.
    - [x] C.2m.2 (11-26) Şema (`material`, `part.number`, `checks.mass`/`mass_tol_rel`), doğrulayıcı (`E_MATERIAL`, sürüm kapısı), `specs/materials.py` (14 malzeme, eş adlar Türkçe/aksansız; CAD malzemesi yalnızca yoğunluk birebirse, yoksa builder yoğunluğu verir), `tests/test_materials.py`.
    - [x] C.2m.3 (11-26) Fusion `fusion/material.py`, `measure.mass_properties` (dünya orijininden ağırlık merkezine paralel eksen), builder adımı: `pirinc_flans` ilk denemede `OK`; kütle, ağırlık merkezi ve atalet SolidWorks'le BİREBİR (1202.731782 g; Ixx 1218824.418 g·mm²); dişli 636.17 g; Fusion regresyonu 20/20.
    - [x] C.2m.4 (11-26) SolidWorks `sw/material.py`, `measure.mass_properties`, builder adımı: dişli + Cast Carbon Steel → 636.17 g (çizim 636.48, %0.05, `V_MASS` OK); `pirinc_flans` `OK (0 hata, 0 uyarı)`, kütle formülle birebir (düzenlemede de).
    - [x] C.2m.5 (11-26) `V_MATERIAL`, `V_MASS` (çizim kütlesi düzenlemede atlanır), `expected.json mass_g`, rapor "Malzeme ve kütle özellikleri" tablosu; +1 test.
    - [x] C.2m.6 (11-26) Ajan: malzeme kuralı + kullanıcı önerisi "önce modelleme planı → ölçüler (yoksa sor, yanıt yoksa yaklaşık) → spec", `modelleme_plani` onay kapısında, analysis.md'de ve `/model-part` kapısında (+1 test); `docs/spec-hizli.md`, `docs/part-spec.md` malzeme bölümü, `docs/verification.md` kodları.
    - [x] C.2m.9 (11-26, kullanıcı kararı) Malzeme ADIYLA atanır, yoğunluk tablosu/kopya/belge yoğunluğu kaldırıldı:
      - spec `material {name, fusion?, solidworks?}`; SolidWorks birebir ad, 4 veritabanı (probe_16); Fusion bütün kütüphaneler;
      - yoksa atanmaz → `V_MATERIAL` + yakın adlar; çizimde yoksa atanmaz, ajan sorar;
      - Fusion kataloğu `specs/material_library/fusion.json` (356) → `W_MATERIAL_FUSION`;
      - kanıt: `pirinc_flans` iki CAD `OK`; dişli `spec_v7` SolidWorks `OK` (Cast Carbon Steel, `V_MASS` OK), Fusion `V_MATERIAL` (ad yok); 276 test OK.
      - Kullanıcı düzeltmesi: dişlide kollar arası tamamen açık olmalı (v6'daki 5.7 mm ağ kütleden uydurulmuştu) → ajan kuralı + ders.
    - [x] C.2m.10 (11-26) Arayüz denemesi `gear_wheel2` (Opus 340 s, plan + malzeme kapıda): build `E_BODY_COUNT @ Gobek`.
      - Kök neden: jant ve göbek kollardan önce iki ayrı gövde.
      - Düzeltmeler: `E_BODY_COUNT` spec kaynaklı sayılır (ajana geri döner), builder mesajı sıralama ipucu verir, ajan kuralı "tek gövde sırası".
      - Sıra düzeltilmiş `spec_v2`: SolidWorks `OK (0 hata, 0 uyarı)`, 637.05 g (çizim 636.48), kollar arası açık; 276 test OK.
    - [x] C.2m.11 (11-26) Kullanıcı: diş yamuğu janta taşıyordu → `spec_v3`: diş `profile`, tabanı Ø96 yayına oturur (yan kenar ∩ daire, sqrt ifadesi). Fusion: hacim v2 ile birebir (81673.080057 mm³), yalnızca `V_MATERIAL` (Fusion'da ad yok). SolidWorks build'i SolidWorks kapalı olduğu için bekliyor. Ajan kuralı "tabana oturt" + ders.
    - [x] C.2m.13 (11-26) Arayüz yeniden deneme (`gear_wheel2/spec_v4`, Opus 302 s): ajan tek gövde sırasını kendisi kurdu; SolidWorks `OK (0 hata, 0 uyarı)`, 637.05 g, Cast Carbon Steel. Diş hâlâ gömülü (`Dis_Gomme`): "tabana oturt" kuralı bu analizden sonra eklendi → sonraki denemede kontrol. Verifier kullanım sınırına takıldı (görsel kontrol yapılmadı).
    - [ ] C.2m.7 Kanıt: Fusion'da `pirinc_flans` ve dişli; kullanıcı dişliyi arayüzden yeniden dener (plan + malzeme).
    - [x] C.2m.12 (11-26) Commit `3031584` (C.2a Fusion + C.2m + H; "Fushion 360 Eğitim/" dışarıda: faz E için `inputs/egitim/`'e taşınacak).
    - [ ] C.2m.8 Regresyon (11-26): Fusion 20/20, SolidWorks 9/9 (11 atlandı: kapsam dışı + C.2a parçaları şimdilik FUSION); 278 test OK. Kalan: kullanıcı denemesi (C.2m.7), Review, commit önerisi.
  - **(11-25) Malzeme ve kütle öne alındı → C.2m** (C.2a'dan hemen sonra; önce plan): malzeme ataması, kütle/ağırlık merkezi/atalet, çizimdeki kütleyle doğrulama; kanıt CSWA dişlisi (636.48 g).
  - A SolidWorks eşitliği (plan onayı 11-28): DXF sabit geometri, spline kesit/kanat/nokta, loft, iç loft kabuk, montaj 1.0; ölçüt SW regresyonunda atlanan 8 vaka → 0.
    - [x] A.1 (11-28) DXF sabit geometri: `sw/sketcher.fixed_loop` (çizgi/yay + Fix, uç noktalar dahil), sabit delik noktaları (Hole Wizard ve kesme), Hole Wizard düzlemde orijin malzeme dışındaysa düzlemdeki gövde yüzüne konur (`_wizard_face`); `sabit_plaka`, `havsali_plaka` SolidWorks'te `OK` → BOTH; delikli referanslar değişmedi.
    - [x] A.2 (11-28) Spline kesit + loft + iç loft kabuk (`probe_24`, `probe_24b`): fit noktaları kesit çapasından `Veter * k` / `En * k` ölçüleriyle (tam tanımlı, düzenleme izler); loft kesitleri başlangıç noktasından seçilir (yoksa burulma, −%28); `inner_loft` SolidWorks'ün kendi kabuğuyla. fvs60_kanat (569 s), govde_valid, govde_ic_valid SolidWorks'te beklenen kodlarla → BOTH; loft hacmi Fusion'dan ~%0.1–1.4 farklı (spline parametrizasyonu); 294 test OK.
    - [x] A.3 (11-28) Montaj mate tabanlı (kullanıcı kararı; `docs/assembly-spec.md` 1.1):
      - **Spec ve çözücü:** assembly_spec 1.1 (parça koordinatında yüz/silindir referansları, coincident ± offset, concentric). `specs/mates.py` çözücüsü CAD'den önce `E_ASM_UNDERDEFINED` / `E_ASM_MATE_CONFLICT` / `E_ASM_MATE_AMBIGUOUS` / `W_ASM_REDUNDANT_MATE` verir; podracer mate'leri 1.0'ın STEP ile doğrulanmış konumlarını birebir verir.
      - **Fusion:** rigid joint, flip/açı plana göre (probe_31).
      - **SolidWorks:** `AddMate5` mate'leri (probe_25: SolidWorks bir kez çöktü, güvenli yol belgelendi).
      - **İki CAD'de sonuçlar:** iki plaka `OK`, düzenlemede üst plaka +1.000 mm; iç içe `V_INTERFERENCE` 2198.1 mm³ (ikisinde aynı); çatışma `E_ASM_MATE_CONFLICT`; podracer 6 bileşen `OK`. Regresyonda montaj vakaları BOTH. Commit `c9afee3`, `817ce2b`, `5766c29` + belgeler.
    - [x] A.4 (11-28) SolidWorks skill'inden "kuramadıkları" kalktı, Fusion skill'i ve arayüz CAD metni ("all part types"), feature_kapsami (`d47c9a7`).
    - [x] A.5 (11-28) Regresyonlar:
      - **Fusion:** 26/26 beklendiği gibi, 0 atlandı.
      - **SolidWorks:** 26/26, 0 atlandı (önceden 8 atlanıyordu). Fusion regresyonuyla PARALEL çalışan tam koşuda 3 vaka düştü:
        - `kademeli_delikli_flans`, `c15_karma`: Hole Wizard `E_FEATURE_HEALTH`;
        - `montaj_podracer`: SolidWorks çöktü; kullanıcı ekranında "running low on memory" (16 GB RAM, 2 GB boş).

        Üçü tek başına çalıştırılınca `OK`; SolidWorks belleği 450–490 MB'ta sabit kaldı → ders: regresyonlar sırayla.
    - **Review (Faz 10 A):**
      - **Sonuç:** SolidWorks, Fusion'daki her parça öğesini ve montajı kuruyor (DXF sabit geometri, spline kesit, loft, iç loft kabuk); montaj kullanıcı kararıyla mate tabanlı (1.1) oldu ve iki CAD'de parametrik (düzenlemeyi izliyor).
      - **Maliyet:**
        - SolidWorks Fusion'dan yavaş: parça 20–50 s (Fusion 4 s), fvs60 kanadı 665 s, podracer montajı 164 s.
        - Loft hacmi CAD'ler arasında %0.1–1.4 farklı.
        - SolidWorks iki kez çöktü (biri None argümanı, biri bellek); ikisi de ders oldu.
      - **Kalan:**
        - C.2a belgeler/Review;
        - D fazı (montaj ajanı `assembly-analyst`, alt montaj, açı/paralel mate);
        - Fusion rib hatası → `E_RIB`.
  - C.2b (plan onayı 11-28): sweep, draft, rib, extrude `taper_angle` ve `two_sides`, iki CAD, part_spec 1.6.
    - [x] C.2b.1 (11-28) Probe'lar: Fusion `probe_29_c2b`, SolidWorks `probe_20_c2b`; beş deneyin beşi iki CAD'de analitik hacimle birebir (taper 80149.5333 / 64401.5739, iki yönlü 72000, draft = taper, sweep π r² L 7628.0925, rib 111800). İşaretler `docs/environment.md`.
    - [x] C.2b.2 (11-28) Şema 1.6 (`taper_angle`, `two_sides`, `sweep`, `draft`, `rib`; açık profil tek parça olabilir), doğrulayıcı (`E_TAPER`, `E_SWEEP_PROFILE/PATH/RADIUS`, `E_DRAFT`, `E_RIB`, sürüm kapısı), `profiles.path_*`, expectations (taper kutusu kesin, two_sides, dairesel sweep kutusu kesin = probe ölçümü), spec-hizli sözdizimi; `tests/test_spec_16.py` (8), 293 test OK.
    - [x] C.2b.3 + C.2b.5 (Fusion) (11-28): `fusion/features` taper/two_sides/sweep/draft/rib, builder işleyicileri, `FUSION_DEFAULTS` AlongDistance (sweep oranı 1); 4 referans parça (`egimli_kutu` 104050.196733, `draftli_kutu` 64401.573868, `boru_dirsek` 7628.092467, `nervurlu_kose` 111800) Fusion'da `OK (0 hata, 0 uyarı)`, düzenleme testleriyle; regresyonda FUSION.
    - [x] C.2b.4 (11-28) SolidWorks builder (`probe_21` ölçü adları): taper (`Ddir1`, D3), iki yönlü (D1/D2), sweep (mark 1/4), draft (`InsertMultiFaceDraft`, D1), rib (hacim artmazsa ters malzeme yönü); 4 referans parça SolidWorks'te ilk denemede `OK`, hacimler Fusion ve analitikle birebir; regresyonda BOTH.
    - [x] C.2b.6 (11-28) Ajan/belgeler: spec-hizli tarifleri (draft/taper/sweep/rib; geçici loft/konik çözümleri kalktı), skill'ler, image-analyst 1.6, part-spec 1.6 bölümü, feature_kapsami ✓; içi boş boru (sweep + sweep cut) iki CAD'de `OK` (`outputs/bos_boru`), sweep kesmesinin düz kısmı delik olarak türetilir (+1 test).
    - [x] C.2b.8 (11-28, kullanıcı) Hatalı model de verilir: son turda / değişiklik bulunamayınca / builder tarafı hatada koşu durur ve model `_dogrulanmadi` adıyla dışa aktarılır (build hatasında o ana kadar kurulan kısım); `build_part --export-failed`, `sw/build_spec --export-failed`, export `tag`. İki CAD'de denendi (`outputs/hatali_boru`, `outputs/yarim_kose`). Fusion'da köprü belgesi her build sonunda kapanır (`close_owned --only`, `build_part --keep-open`); birikmiş 32 belge kapatıldı.
    - [x] C.2b.9 (11-28) Direksiyon (arayüz): yapı ve kutu CATIA ile aynı, hacim −%23 (531807 / 693076): kollar Ø12 silindir, CATIA'da kalın ve incelen (B-spline) kollar; ajan "Ø35" çelişkisini sordu, yanıtlanmadı. Rapor eğik düzlemde çöküyordu → düzeltildi. Açık: ifadelerde `atan/asin/acos` yok (ajan açıyı ölçmek zorunda kaldı); incelen kol için SW loft (A partisi).
    - [x] C.2b.10 (11-28, kullanıcı) İfadelerde `asin/acos/atan` (derece döndürür; birim denetimi oranı serbest bırakır): Fusion aynı adlar (probe_30), SolidWorks `arcsin/arccos/atn` (probe_22); `outputs/atan_kutu` iki CAD'de `OK` (eğim = atan(Cekme / Kule_Yukseklik), düzenleme testiyle); belgeler + 2 test.
    - [x] C.2b.11 (11-28) Direksiyon kolları (plan onayı 11-28):
      - **Doğru cevap ölçümü** (`probe_32`, CATIA STEP kesitleri): kollar "incelen" değil, 35 × 15 ELİPS kesitli düz çubuk; göbek Ø70 × 20 düz silindir; kol göbeğin içinden başlayıp jant borusu merkezinde bitiyor.
      - **Kullanıcı kararı:** çizimdeki Ø12 kalınlık (CATIA 15).
      - **spec_v2:** `section` superellipse 2 (35 × 12) eğik düzlemde extrude, açı `atan` ile türetildi, kol başlangıcı göbeğin içinde.
      - **Sonuç:**
        - Fusion `OK` 648473.9 mm³, SolidWorks `OK` 648525.3 (+%0.008), düzenleme testi `Jant_R=220` iki CAD'de;
        - CATIA'ya göre kutu aynı, hacim −%6.43: hedef farkı, tamamı kalınlıktan (vekil: 35 × 15 → +%0.04);
        - eski model −%23.
      - **Ajan:** `docs/spec-hizli.md` basık kol tarifi.
      - **Düzeltme (11-29):** çizim aslında **Ø15** diyor (vektör PDF büyütülerek okundu); "12" kol ekseninin göbek kenarındaki yüksekliği. "Çizimde 12" benim yanlış okumamdı, kullanıcıya yanlış seçenek sunuldu; −%6.43 hedef farkı değil, okuma hatası. `spec_v2` (12) geçersiz.
      - **Arayüz denemesi (11-29, `outputs/direksiyon`):**
        - v1: tarif (Ø12 yazıyordu) → kalınlık 12, "12" kalınlık sanıldı, "100" jant üstüne okundu, açı 22.7°;
        - tarife açı ve jant yüksekliği maddeleri eklendi → v2: 35 × 15, açı 28.07°, `OK`, verifier `uyumlu`, `compare_to_step` ↔ CATIA: hacim 693016.9 / 693019.5, kutu 110 × 420 × 420 → "cevapla aynı".
    - [x] C.2b.7 Regresyon (11-28): Fusion 25/25, SolidWorks 17/17 (8 atlandı; Faz 10 A'da 26/26 oldu); direksiyon C.2b.11 ile kapandı.
  - C.2a (plan onayı 11-24): ince cidar (`thin`, açık `profile`), kör/kademeli delik (`tip_angle`, `counterbore`), SW havşa, açılı revolve/desen iki CAD (pozitif = +eksen sağ el). part_spec 1.5.
    - [x] C.2a.1 (11-25) Fusion `probe_27_c2a` + SW `probe_14_c2a`, hacimler analitik değerle ve iki CAD arasında birebir (`docs/environment.md`):
      - ince extrude iki CAD'de; köşeler keskin (miter); Fusion açık profil tarafı çizim yönüne bağlı değil → nokta içerme testiyle;
      - ince revolve Fusion API'de yok → offset kısıtı (`createOffsetInput` + `addOffset2`, ifadeli); SW `FeatureRevolve2` IsThin (0 = ilerlemenin sağı);
      - kör/kademeli/havşalı delik: Fusion hole + `tipAngle`/`isDefaultDirection`; SW Hole Wizard ölçüleri sonradan standart dışı değere sürülür (kesme yolu gerekmez);
      - açılı revolve/desen iki CAD'de sağ el kuralı.
      - Bulunan hata: uç konisinin tepe kenarı Fusion ölçümünü çökertiyordu → `fusion/measure.cone_faces` düzeltildi (yarıçap 0).
    - [x] C.2a.2 (11-25):
      - şema 1.5 (`thin`, `profile.closed`, `tip_angle`, `counterbore`); doğrulayıcıda genel sürüm kapısı (`check_versions`) ve kodlar `E_THIN_PROFILE`, `E_THIN_THICKNESS`, `E_HOLE_TIP`, `E_HOLE_COUNTERBORE` (açık profil thin'siz → `E_PROFILE_OPEN`);
      - `specs/profiles`: açık zincir, `closed_loop`, `thin_bbox` (miter; probe kutularıyla birebir);
      - `verify`: ince kutu, boru deliği, kör delik derinliği (`V_HOLE_DEPTH`) ve uç konisi (`V_HOLE_TIP`), kademe ikinci delik, açılı revolve kutusu kesin, açılı desen kopyaları türetiliyor (eski "türetilmedi" testleri güncellendi);
      - `tests/test_spec_15.py` + `spec_cases/c15_valid.json`; 265 test OK.
    - [ ] C.2a.3 Fusion builder — DURAKLATILDI (11-25, kullanıcı ajanı denemek istedi):
      - yapılan: açık profil çizimi, ince extrude (kapalı: konum sabit; açık: gövdede nokta testiyle taraf), ince revolve = sketch offset kısıtı + dik uç kapakları (`thin_wall`), kör/kademeli delik, "tam tanımlı değil" hatasında serbest eğri/nokta listesi;
      - kanıt: `ince_kolon`, `ince_kase`, `kademeli_delikli_flans` Fusion'da `OK (0 hata, 0 uyarı)`, hacimler formülle birebir;
      - bulunan: Fusion revolve açısı profili SKETCH NORMALİNE doğru döndürür (sağ el kuralı değil) → `features._revolve_against_normal` ile açı gerekirse eksi verilir;
      - devam: (1) bu kuralı XZ/YZ/XY sketch'lerinde doğrula (scratchpad'deki `make_rev_specs.py` spec'leri `save_spec` ile `outputs/`'a kaydedilip kurulacak; save_spec çıktısındaki yol okunamadı, elle bakılacak), (2) Fusion regresyonu, (3) lessons'a revolve yönü kuralı.
      - (11-27) Revolve yönü kuralı XZ/Z, YZ/Y, XY/X'te doğrulandı (`outputs/rev_*/spec_v2.json`, 90°, düzenleme dahil `OK`). Fusion builder TAMAM.
    - [x] C.2a.4 (11-27) SolidWorks builder:
      - açık profil; ince extrude (`FeatureExtrusionThin2` + `ThinWallType`), ince revolve (`ThinType`); taraf: kapalıda sabit (probe_17), açıkta sketch çerçevesi aynalıysa sol/sağ değişir;
      - açılı revolve / desen: eksen feature'ı −yöndeyse ters (probe_18);
      - kör / kademeli / havşalı delik Hole Wizard + ölçüler denklemle (`features.hole_binds`), uç açısı yoksa 118 (CAD varsayılanı);
      - ölçüm düzeltmesi: uç konisi içbükeyliği (`specs/faces.concave_of`) + test.
    - [x] C.2a.5 (11-27) `ince_kolon`, `ince_kase`, `kademeli_delikli_flans` SolidWorks'te `OK (0 hata, 0 uyarı)`; `c15_valid` iki CAD'de hacim birebir (175333.348158, düzenlemede 191114.978658) → regresyonda `c15_karma` BOTH. `havsali_plaka` SW'de `fixed_loop` (1.1) yüzünden A partisine kaldı.
    - [x] C.2a.R (11-27) Regresyon: Fusion 21/21, SolidWorks 13/13 (8 atlandı: 1.1 sabit geometri, loft, montaj); 277 test OK.
    - [ ] C.2a.6 Traktör 03 ön göbek, 04 ön jant (CATPart ile hacim/kutu).
      - (11-28) Sonuç (arayüz; Fusion + Fusion skill + Medium):
        - 03 ön göbek: hacim CATIA ile BİREBİR (855657.341), 180×105×180, `OK`, görsel uyumlu; analiz 162 s / 0.61 $; plan revolve → pim → desen ×6 → pah.
        - 04 ön jant: biçim aynı (oluklu jant, 6 pencereli disk, 6 bulon), kutu birebir, hacim +%6.2 (658385 / 619693). 5 ölçü görünüşten (kuyu derinlik/genişlik/konum, disk konumu, yaka); CATIA 2 gövde, bizde 1. Kesit karşılaştırması açık.
        - Jant farkının kaynağı (11-28, `scripts/sw/probe_19_catia_bodies.py` → `outputs/traktor_kesif/part04_on_jant_govdeler.json` + `.step`): CATIA'nın 2 gövdesi jantın eksen boyunca iki yarısı (206074 + 413619). Bizim halka 436489 (`outputs/traktor_on_jant_halka`); disksiz yarı ≈ 204300 ↔ CATIA 206074 (%0.9); disk tarafı yarıçapsız/keskin çizilmiş ≈ +21600, disk ≈ +19000 (görünüşten kalınlık/konum). Ajan kuralı: tek tarafta ölçülen özellik simetrik tarafa da (spec-hizli). Açık: kurallı yeniden analiz (kullanıcı).
        - Simetri kuralıyla yeniden analiz (`spec_v4`, 209 s): hacim 614216 ↔ CATIA 619693 (**−%0.88**, önce +%6.24), `OK` (`report_v2.md`).
        - Arayüz (11-28): eski kodlu sunucu yanlış hatayla 3 tur döndü (~2.7 $) → build/doğrulama her seferinde ayrı süreçte (`pipeline.build_process`, `build_part --ui-info`), düzeltme turu değişiklik bulamazsa koşu durur ve yeni sürüm yazılmaz (+1 test, 285).
        - Bulunan: revolve eksenindeki iç koni "fazla havşa" sayılıyordu → `I_REVOLVE_CONE` (+1 test). Arayüzün ikinci örneği VS Code terminali kapanınca öldü (ayrı terminal / exe).
      - (11-28) Arayüz PDF teknik resim kabul eder (`DRAWING_EXT`, +1 test). Hedef (CATIA, `catia_olcum_v2.json`): 03 = 855657.341 mm³, 180×180×105; 04 = 619692.95 mm³, 100×460×460, 2 gövde. Kullanıcı arayüzden kurar (Fusion, Fusion skill, Medium); karşılaştırma `compare_to_step.py`.
    - [ ] C.2a.7 Belgeler (11-27 yapıldı: `docs/part-spec.md` 1.5 bölümü, `spec-hizli` thin/kör/kademeli sözdizimi, ajan talimatındaki "1.5 ince/kademeli henüz kullanma" yasağı kaldırıldı), Review.
- [ ] D Montaj ajanı (11-29 genişletildi; sıra: önce sketch önizlemesi, sonra D; önce plan mode). Bugün yalnız motor var (`build_assembly.py`, 1.1 mate'ler, iki CAD); spec elle yazılıyor, arayüz yok, yalnızca kendi `build_log`'lu parçalarımız giriyor.
  - **Arayüz:** Model'in yanında Assembly sekmesi. Parçalar yüklenir: STEP (iki CAD), f3d (yalnız Fusion), SLDPRT (yalnız SolidWorks) ya da kendi kurduğumuz parçalar. Seçilen CAD'e uymayan dosya için STEP istenir.
  - **Dışarıdan parça:** CAD'e aktarılır, yüz listesi (düz yüz nokta + normal, silindir eksen + çap) parça koordinatında ölçülür. Ajan mate'leri bu listeden ve görsellerden seçer. Düzenleme testi yalnız parametrik parçalarımızda yapılır.
  - **`assembly-analyst` + `/model-assembly`:** girdiler montaj spec'ine çevrilir. Çözücü kodları (`E_ASM_UNDERDEFINED` vb.) ajana geri döner; eksik konum onay kapısında sorulur.
  - **assembly_spec:** çoklu örnek (tekerlek ×2, far ×2…), alt montaj, açı/paralel mate.
  - **Traktör montaj testi:** parçalar CATIA STEP'leri (30 CATPart okunuyor), böylece montaj, parça modellemeden bağımsız test edilir. Konum için kullanıcı montaj resmini ya da montaj dosyasını yeri gelince verecek; yoksa yalnızca girişim + görsel kıyas.
- [ ] E Skill'ler (öne alındı 11-27, plan onaylı; kullanıcı: "skill olsun ki ajan bir adımı kurarken kendi kafasına göre yol aramasın"):
  - [x] E.1 Eğitim v1/v2 + modül 2 → tarif çıkarımı (ajan): (a) 20 genel kural + 16 şekil tarifi, (b) Fusion'a özgü, (c) feature bekleyenler, (d) çelişenler (alınmadı).
  - [x] E.2 `docs/spec-hizli.md` "Modelleme stratejisi" (sıra, kurallar, 15 şekil tarifi).
  - [x] E.3 `skills/fusion/fusion_modelleme.md` (yalnız-Fusion öğeleri, loft'lu eğimli hazne `outputs/egimli_hazne` Fusion'da `OK`, malzeme ad eşlemesi, parametre adı tuzağı, elle düzeltme), `skills/solidworks/solidworks_modelleme.md` (kuramadıkları + alternatif, Hole Wizard, malzeme adları).
  - [x] E.4 Arayüz: koşu başında Skills onay kutuları (CAD uyumsuzsa uyarı), Ayarlar'da yükle/görüntüle/kaldır (`skills_local/`, kaldırılan `_kaldirilan/`); `ui/skills.py`, `/api/skills*`, `/api/start skills`; istemde skill satırı, yalnızca eklenen skill okunabilir, `kosu_gunlugu` + `kullanim.jsonl` `skills`.
  - [x] E.5 `tests/test_ui_skills.py` (5 test); 282 test OK.
  - [x] E.6 `.gitignore` `Egitim/`, `skills_local/`; CLAUDE.md klasörler; ders.
  - [x] E.8 (11-28) Fusion skill'li dişli (`gear_wheel_fushion`): geometri v2 ile birebir (81673.080057 mm³), ama analiz 753 s / 80.8 bin çıktı token'ı / 2.46 $ (skill'siz 302 s / 32 bin) ve kütle 641.13 g (Fusion "Steel, Cast" 7850) → `V_MASS` ajanı düzeltme turuna soktu.
    - Düzeltme: çizim kütlesi `W_MASS` uyarısı (export durmaz, ajana gitmez); `expected.json` kütlesi hata kalır.
    - Hız: arayüzde koşu başına "Thinking depth" (`claude --effort`), ajana "önce hepsini oku, kısa çıktı" kuralı; kullanim.jsonl'de `effort`. Ölçüm: medium ile dişli (kullanıcı).
  - [x] E.9 (11-28) Medium ölçümü (`gear_wheel_fushion2`): 184 s / 20 bin token / 0.79 $ (varsayılan 753 s / 81 bin / 2.46 $), aynı geometri, ilk denemede `OK`; arayüz varsayılanı Medium. Devam: traktör için paralel analiz + standart parça şablonları (D fazı planında).
  - [ ] E.7 Kullanıcı denemesi: dişli Fusion skill'iyle (süre/token `kullanim.jsonl`), Review, commit.
  - Sonra: GD (v3) ve CAM (v4, v5) modülleri ileride ayrı skill olarak; feature bekleyen tarifler (draft, taper, rib, split, combine, coil, çok gövde) C.2b / C.3 / D ile.
- [ ] F Gerçek sınavlar: kahve (parça + montaj, f3d ile), Boeing 787 (görünüşlerden), traktör (alt montajlar → bütün; CATPart doğru cevap, `.CATProduct` yoksa konum teknik resimden).
- [ ] G Kaynaklı konstrüksiyon değerlendirmesi (Weld+Design, SW Weldments) → ayrı faz önerisi.

### Sonraya kalanlar
- [ ] Ölçülü teknik resim (PDF) girdisi.
- [ ] Kör delik (`pixhawk_6c`).
- [ ] Gövde (pod) ve kuyruk; burulmalı kanat; montajda ayna ve vida.
- [ ] Asimetrik gövde kesiti (üst/alt yarıya ayrı en ya da üs); kesmeli gövde (kanat oturağı, açıklıklar).

## Gereksiz dosyalar (silinmedi; karar kullanıcının)
- **tests:** `tests/verify_cases/kanat_naca.result.json`, `montaj_hizali.result.json`, `montaj_kaydirilmis.result.json` (11-24 .gitignore'da).
- **outputs:**
  - `outputs/fvs60_kanat/` ilk set (`spec.json`, `report.md`, `build_log.json`, f3d/step);
  - `outputs/tomstanton_kesif_shell/`;
  - `outputs/tomstanton_kesif/teshis_*.json`;
  - `outputs/_probe_assembly/`, `outputs/_probe_views`, `outputs/_test`, `outputs/_smoke` (kutu_v2/v3);
  - `outputs/_bridge/results/` ve `done/`;
  - `outputs/traktor_kesif/catia_olcum.json` ve `views/` (tek parçalık deneme; tam set `_v2`).
- **inputs (kopya):** `inputs/traktor/arka_aks_1.pdf` = `arka_aks.pdf` (aynı SHA-256).
- **inputs:** `inputs/tomstanton_govde/images/` ve ZIP (kopyaları `girdi/` altında); `inputs/fvs60/fvs60-main/` (boş klasörler).
- **diğer:** `fusion_addin/CadAgentBridge/.vscode/`; `Example/` (taşıma sonrası boş klasörler).
