# Lessons
Her kullanıcı düzeltmesinden ya da tekrarlayan hatadan sonra **tek kural cümlesi** eklenir (tarih ile); aynı hata tekrarlarsa kural güçlendirilir. "Ne oldu / kök neden" anlatımı: `tasks/archive/lessons_2026-11-16.md`.

## Süreç ve kullanıcı
- (11-11, 11-15) Hedef parça sınıfından gerçek bir örnek seç; kullanıcının adını koyduğu parça planın merkezindedir. Zor kısmı kapsam dışı bırakmak yalnızca açık onayla olur; plan özetinin ilk satırı "istenen ↔ yapılacak".
- (11-11) Bağlantı verirken projenin asıl alan adını yaz; doğrulamadıysan "doğrulanmadı" de.
- (11-14) Dosya, katman ve gövde adları içeriğin kanıtı değildir. Çizimde yazmayan değer onay kapısında sorulur; doğru cevap varsa önce yüz listesi ve kesitleriyle ne olduğu doğrulanır.
- (11-15) Aralıklı sorunlarda tek gözlem kanıt değildir: önce uygulamanın kendi günlüğü ve tekrarlı ölçüm. Düzeltmenin etkisi ölçülerek doğrulanır, ayarın kaydedilmesi yetmez. Fusion "Server Verification" uyarısı bu makinede IPv6 kaynaklıydı: `SSLVerifyPeer`/`curlcode` günlüğüne bak, `curl.exe -4/-6 %{remote_ip}` ile test et.
- (11-16, 11-28 tekrar) Arayüzde görünen HER metin İngilizce (Türkçe seçeneği sonra): yeni eklenen öğelerin adı, açıklaması ve etiketleri de (ör. skill adı/açıklaması, "genel" etiketi); kullanıcıyla konuşma Türkçe; rapor dosyaları Türkçe kalır, arayüz gösterirken çevirir.
- (11-30) Ajan iki dilde çalışır (arayüz "Agent language"): ajan tanımı (`.claude/agents/*-en.md`), analistin okuduğu belge (`docs/en/`), proje skill'i (`*_en.md`, `lang: en`) ya da `ui/pipeline.py` `PROMPTS` metni değişince öbür dildeki eşi AYNI commit'te güncellenir; JSON anahtarları ve spec değerleri (`ozet`, `verildi`…) iki dilde aynı tanımlayıcıdır (`tests/test_agent_languages.py`).
- (11-25) Modelde çizimde ölçüsü verilen geometri çizilir (dişli kolu `C*2` + desen), ölçüsü verilmeyen boşluğun biçimi uydurulmaz; analiz modeli Opus kalır (Sonnet dişlide şemayı ve ölçüleri tutturamadı).
- (11-26) Malzeme CAD kütüphanesinden ADIYLA atanır (yoğunluğa göre değil); çizimde/kullanıcıda yoksa atanmaz, kütüphanede yoksa "yok" denir. Kütleden geri hesapla görünmeyen geometri (kollar arası ağ) uydurulmaz: görünüşte açık olan yer açık çizilir.
- (11-26) Eklenen çıkıntı (diş) gövdeye gömülerek değil, tabanı gövdenin yayına oturtularak çizilir; birbirine başka feature ile bağlanan gövdeler o feature'dan sonra eklenir (her adımda tek gövde).
- (11-27) Skill'ler CAD'e özel tariflerdir (Fusion ve SolidWorks ayrı) ve kişi arayüzde koşuya ekler; CAD'den bağımsız kurallar `spec-hizli` "Modelleme stratejisi"ne girer. Eğitim içeriğinden alınmayanlar: "asla varsayma" (bizde sor, yanıt yoksa yaklaşık), parçada çok gövde (yalnızca montajda).
- (11-28) Çizimdeki kütleyle fark uyarıdır (`W_MASS`), hata değil: aynı adlı malzemenin CAD yoğunluğu farklı olabilir ve kütle için geometri asla değiştirilmez; analiz süresi düşünme derinliğinden gelir (`--effort`, 32–80 bin çıktı token'ı).
- (11-28) Çizim simetrik profilin yarıçap/eğimini tek tarafta ölçülendirir; ajan karşı tarafa da uygular (traktör ön jantı: tek taraf yarıçapsız çizildi, +%6 hacim). Çok gövdeli doğru cevapta önce gövdelerin ne olduğu ölçülür (`probe_19`: jantın iki yarısı).
- (11-28, 11-29 değişti) Koşu hatayla da bitse kullanıcıya model verilir (`_dogrulanmadi` eki, rapor hataları listeler); arayüz/`/model-part` koşusunun son modeli CAD'de açık kalır ve yalnızca bir sonraki build'de, kullanıcı değiştirmemişse kapanır (`--keep-last`); diğer build'ler (regresyon, montaj) kendi belgesini iş bitince kapatır (Fusion her belge için kaydetme sorar).
- (11-28) Montaj, parçaların seçilen yüz ve eksenleri arasındaki mate'lerle kurulur (SolidWorks mate, Fusion joint); konum CAD'in çözümünden gelir ve mate çözücüsünün matrisiyle karşılaştırılır, dünya koordinatında yerleşim ölçülmez.
- (11-26) Ajan önce bütün ölçüler varmış gibi en kısa modelleme planını yazar, sonra ölçüleri arar (yoksa sorar, yanıt yoksa yaklaşık değerle kurar), en son spec'i plana birebir uyarak yazar.
- (11-25, 11-30 genişledi) Girdi için bir görsel YA DA bir tarif metni yeter: görselde ölçü metni isteğe bağlıdır (eksik ölçü görünüşten ölçülür ya da kapıda sorulur); yalnızca metinde biçim metinden çıkarılır, ölçüm istenmez, açık olmayan biçim kararı kapıda sorulur.
- (11-29) Çizimdeki küçük ölçü etiketi düşük çözünürlükten okunup kullanıcıya "çizimdeki değer" diye sunulmaz: vektör PDF büyütülüp kırpılarak okunur (direksiyon kolu "Ø15" → "Ø12" okundu, kullanıcıya yanlış seçenek sunuldu; kullanıcı doğruladı: simit Ø20, kol 15).
- (11-29) Önizlemede bir değerin üstüne gelince yalnızca o değerin kendi ölçüsü gösterilir (türetilmiş zincirle bütün feature'lar yakılmaz) ve etiket çizimi kapatmaz, görünüşün dışında durur; ayrı sketch çizimleri istenmedi.
- (11-15) Kayıtlar kısa tutulur: kanıt madde başına 1–3 satır, biten fazın ayrıntısı `tasks/archive/`'e, ders tek cümle.

## Test ve doğrulama
- (11-08) Hata kodu testinde kodların tamamı karşılaştırılır (`assertEqual(codes, {…})`); ilk denemede geçen testin çıktısı bir kez ayrıntılı incelenir.
- (11-08) Ölçü karşılaştırması her zaman toleransla (±0.01 mm, bağıl %0.01), asla `==`.
- (11-08) Probe deneyleri birbirinden bağımsızdır (ayrı ad ve geometri); başarısız deneye dayanan sonuç izole bir deneyle yeniden doğrulanmadan hüküm sayılmaz.
- (11-09) Probe geometrisi aranan etkiyi üretebilmeli; sonuç boşsa API'den önce geometri sorgulanır.
- (11-11) Okuyucu, eldeki bütün gerçek dosyalarla çalıştırılır ve bağımsız bir bilgiyle karşılaştırılır. DXF'te CIRCLE/ARC/LWPOLYLINE OCS'tedir (normal −Z → x aynalı).
- (11-16) Doğru cevapla karşılaştırmadan önce hedefin, girdinin gösterdiği hal olduğu doğrulanır (kabuk öncesi yüzey ≠ kesmeli son parça); uyuşmayan bölge raporda hedef farkı olarak ayrılır.
- (11-15) Pahalı bir CAD build'inden önce sonuç çevrimdışı bir vekille tahmin edilir. Örneklenmiş eğri kutusuna gerilmez; uç noktalar kırılma noktası olur. Hata kesit sayısıyla azalmıyorsa kesitin kendisi ölçülür.

## Fusion API
- (11-08) API dikdörtgeni kısıtsız gelir: kısıtlar açıkça eklenir; `isFullyConstrained` kontrolü ve düzenleme testi yapılır.
- (11-08) İç birim cm/rad; çeviri yalnızca `fusion/units.py`; ifadeler birimli string.
- (11-08) Hacim `VeryHighCalculationAccuracy` ile ölçülür; geçici gövdenin hacmi `body.volume` ile okunur (`getPhysicalProperties` 0 döner).
- (11-08) İşlerde modal pencere yok (`close(False)`, `messageBox` yok); zaman aşımında Fusion ekranına bakılmasını iste.
- (11-08) API yalnızca ana thread'de (köprü işleri); handler'lar global listede; `fusion.*` modülleri her işte temizlenir; Fusion içi kod stdlib + adsk.
- (11-08) Heartbeat yalnızca "köprü canlı mı" sorusunu yanıtlar; alınmış işin tek sınırı zaman aşımı.
- (11-08) Birim gibi okunan parametre adları reddedilir (A, N, Mm, Deg…) → `E_CAD_PARAM_NAME`.
- (11-08) SWIG `TypeError`'ında mesajdaki C++ türüne bak; imza önce probe'da doğrulanır.
- (11-08) Yeni feature'ın ölçü dışı ayar parametresi yalnızca varsayılan değeri ve kaynağıyla `FUSION_DEFAULTS`'a girer; kontrol gevşetilmez.
- (11-08) Yüz/öteleme sketch eksenleri varsayılmaz: `modelToSketchSpace` + `frames.sketch_axes`.
- (11-12) Sabit geometride eğrilerle birlikte uç noktaları da sabitlenir; "tam tanımlı değil"de nokta bazında teşhis işi çalıştırılır.
- (11-14) Önce eğriler, sonra ölçü ve kısıtlar.
- (11-23, 11-25 tekrar: polygon) Ölçü eklerken iki nokta aynı koordinattaysa Fusion çözücüsü aşırı kısıt sanar: köşe konumlayan HER çizim yolunda eğriler hedeften biraz kaydırılmış çizilir (`profiles.drawn_vertices`), ölçüler eklenir, değerler sonra yazılır.
- (11-25) Fusion revolve açısı profili sketch normaline doğru döndürür (sağ el kuralı değil): spec yönü (+eksen sağ el) her sketch düzleminde geometriyle hesaplanır; tek düzlemde doğru çıkan yön kuralı genellenmez.
- (11-14) Spline ölçekle biçim değiştirir: ölçekli kopyalar referans boyutta çizilip ölçeklenir. İfadeli girdinin `expression`'ı oluşturulduktan sonra okunup gerekirse yeniden yazılır.
- (11-14, 11-15) Montajda her occurrence'a `transform2` + hemen `snapshots.add()`; konum `computeAll`'dan sonra plandaki matrisle karşılaştırılır (`addExistingComponent` birim matrisle kaynağın konumunu kopyalar).

## Ortam
- (11-16, 11-22 tekrar) Geçici dosya yalnızca oturumun scratchpad klasörüne yazılır; `/tmp` ya da proje dışı yol kullanılmaz (kontrol komutlarında da çıktıyı dosyaya değil doğrudan ekrana ver).
- (11-08) COM kaydı tek alt anahtardan yargılanmaz; kurulu/kullanılabilir olduğuna kullanıcının beyanı karar verir; CAD açılmaz.
- (11-08) Türkçe yazdıran script `stdout.reconfigure(encoding="utf-8")`, stdin okuyan `stdin.reconfigure(encoding="utf-8")` çağırır.

## SolidWorks
- (11-22) Geç bağlamada argümansız metot özellik gibi gelir ya da "üye bulunamadı" verir: `sw/com.flag`; boş nesne argümanı `com.NOTHING` (None değil); global değişken `com.set_equation` ile değişir. Ayrıntı `docs/environment.md`.
- (11-22) Şablon Türkçe (düzlem adları "Ön/Üst/Sağ Düzlem"): düzlem ve feature adına güvenilmez, sırayla ve kendi verdiğimiz adlarla çalışılır.
- (11-22) `com.flag` yalnızca metotlara: özellikler (`Normal`, `PlaneParams`, `ModelToSketchTransform`, `CylinderParams`) flag'lenince metot nesnesi döner (3 kez tekrarladı); emin değilsen tip kütüphanesinden imzayı oku.
- (11-28) İki CAD'e aynı anda ağır iş (regresyon) verilmez: 16 GB RAM'de paralel Fusion + SolidWorks regresyonunda SolidWorks "running low on memory" verip çöktü; regresyonlar sırayla çalışır.
- (11-28) SolidWorks COM çağrısına asla None geçirilmez ve yeni API her adımı anında günlüğe yazan probe'la denenir (montaj probe'u SolidWorks'ü çökertti, günlük kayboldu).
- (11-22) SolidWorks gövde/yüz nesnesini feature eklendikten ya da silindikten sonra yeniden kullanma: eskir (yüz bulunmaz, "istemcilerinden ayrılmış"); her kullanımda modelden taze oku. Seçim gerektiren çağrıdan önce seçimi bozan her şey (referans eksen) hazırlanır.
