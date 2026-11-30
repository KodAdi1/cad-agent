# SolidWorks Builder Kuralları

Amaç: Kullanıcının SolidWorks'te açıp küçük düzeltmeleri kendisi yapabileceği temiz, parametrik bir feature ağacı.

## 1. Parametrik yapı
- Her anlamlı ölçü bir global değişkene bağlanır (Equations), ör. `"Taban_Genislik" = 120`. Sketch ölçüleri bu değişkenlere denklemle bağlanır; hiçbir ölçü çıplak sayı olarak kalmaz.
- Değişken adları ASCII ve `Kelime_Kelime` biçiminde: `Taban_Genislik`, `Delik_Cap`, `Delik_Aralik_X`.
- Spec'te türetilmiş olarak tanımlanan ölçüler denklemle yazılır (ör. `Delik_Kenar = Taban_Genislik / 2 - 10`), elle hesaplanmış sabit olarak değil.
- Belge birim sistemi açıkça MMGS (mm, g, s) yapılır.

## 2. İsimlendirme
- Her feature ve sketch oluşturulduktan hemen sonra yeniden adlandırılır: `Taban_Plaka`, `Taban_Plaka_Sketch`, `M8_Delikler`, `Kenar_Pah`.
- Kod, SolidWorks'ün otomatik adlarına (Sketch1, Boss-Extrude1) dayanmaz; bu adlar oluşturma sırasına göre değişir ve kullanıcı için anlamsızdır. Ölçü referansları (`D1@...`) bizim verdiğimiz adlarla kurulur.

## 3. Sketch
- Her sketch TAM TANIMLI olmalı. Sketch kapatılmadan önce durumu API'den kontrol et; tam tanımlı değilse feature oluşturma, hatayı raporla.
- Sketch'ler orijine ve referans düzlemlere bağlanır. Simetrik parçalar orijine göre ortalanır.
- Bir sketch = bir tasarım amacı. Karmaşık profilleri tek sketch'e yığma.
- Geometri eklerken otomatik ilişki/yakalama kapalı olmalı; aksi halde API istenmeyen ilişkiler ekleyebilir.
- Ölçü eklerken "Modify" penceresinin açılmasını engelle: ilgili kullanıcı tercihini geçici kapat, iş bitince ESKİ DEĞERİNE geri al.

## 4. Feature sırası
1. Temel gövde (en büyük, en basit form)
2. Ek gövdeler (boss)
3. Kesmeler ve cepler
4. Delikler: tercih Hole Wizard (standart delik bilgisi taşır). API'de güvenilir çalışmazsa dairesel kesme kullan, feature adında delik tipini belirt (`M8_Delikler`) ve durumu tasks/lessons.md'ye yaz.
5. Desenler ve aynalar: tekrarlanan özellik kopyalanmaz, desenlenir.
6. Fillet ve pahlar EN SONA.
- Uygun yerde mid-plane / simetrik ekstrüzyon kullan.

## 5. Seçim
- Varsayılan düzlemler isimle değil, feature ağacındaki RefPlane sırasıyla bulunur (1: Front, 2: Top, 3: Right). Arayüz İngilizce olsa da düzlem adları şablonda değiştirilmiş olabilir; sıra değişmez.
- Kenar/yüz seçiminde önce API'nin döndürdüğü nesneler kullanılır. Koordinatla seçim gerekiyorsa koordinat spec'ten hesaplanır ve seçimden sonra seçilen nesne sayısı ile tipi doğrulanır.
- Standart görünüşler isimle değil ID ile açılır.

## 6. Birimler ve pywin32
- SolidWorks API SI birimi kullanır: metre ve radyan. Spec mm ve derece tutar. Çeviri TEK bir yardımcı modülde yapılır (`sw/units.py`); kodun başka yerinde `/1000` yazılmaz.
- Varsayılan parça şablonu yolu sabit yazılmaz; kullanıcı tercihlerinden okunur.
- pywin32 bilinen tuzakları (Faz 0'da doğrula, sonucu docs/environment.md'ye yaz):
  - Bazı parametreler VARIANT ister (ör. SelectByID2'nin Callout parametresi için boş dispatch VARIANT).
  - byref çıktılı metotlar (ör. kaydetme hata/uyarı kodları) `VARIANT(VT_BYREF | VT_I4, 0)` ister.

## 7. Her feature sonrası kontrol
- Dönen feature nesnesi None değil mi?
- Rebuild sonrası hata veya uyarı var mı?
- Hata varsa DUR: hatayı ve son başarılı adımı raporla. Parametreleri rastgele değiştirerek tekrar deneme.

## 8. Doğrulama ve çıktı
- Build bitince hacim, bounding box ve kritik ölçüler API'den okunur, spec ile karşılaştırılır. Tolerans: uzunluk ±0.01 mm, hacim bağıl ±%0.01.
- Ön, üst, sağ ve izometrik görünüş görüntüleri `outputs/<parca>/views/` altına.
- Kayıt: `outputs/<parca>/<parca>.SLDPRT` ve `<parca>.step`. Üzerine yazma yok.
- `outputs/<parca>/report.md`: global değişkenler, feature listesi, ölçülen ve beklenen değer tablosu, varsayımlar.
- Düzenlenebilirlik testi: en az bir global değişken değiştirilir → rebuild → beklenen yeni hacim doğrulanır → değer eski haline getirilir.

## 9. Tekrarlanabilirlik
- Builder spec dosyasını okur ve modeli SIFIRDAN kurar. Aynı spec → aynı model.
- Builder açık bir belgeyi "yamamaya" çalışmaz: spec düzeltilir, model yeniden kurulur.
