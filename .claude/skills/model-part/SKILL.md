---
name: model-part
description: Görseller + ölçülerden parametrik parça modeller. Akış analiz → onay kapısı → Fusion'da kurma → ölçüm ve görsel doğrulama. Kullanım /model-part <parca> [girdi_klasoru]
argument-hint: <parca> [girdi_klasoru]
disable-model-invocation: true
---

# /model-part

Argümanlar: parça = `$0`; girdi klasörü = `$1` (boşsa `inputs/$0/`). Kullanıcı rehberi: `docs/workflow.md`.
Tüm kurallar CLAUDE.md'deki gibi geçerlidir:
- `inputs/` salt okunur.
- Kayıt yalnızca `outputs/$0/` altına yapılır; hiçbir dosyanın üzerine yazılmaz.
- Fusion'da yalnızca köprünün kendi belgeleri kullanılır.
- Python komutları `.venv/Scripts/python.exe` ile çalışır.

Dosya yazmayı ve komut çalıştırmayı **yalnızca sen** (ana oturum) yaparsın. `image-analyst` ve `verifier` ajanları salt okunurdur; JSON döndürürler.
Kullanıcıyla Türkçe konuş. Her adımda bir-iki satırla nerede olduğunu söyle.

## 0. Ön kontrol
- `$0` ASCII küçük harf ve alt çizgi olmalı (ör. `taban_plaka`). Değilse dur ve sor.
- Girdi klasöründe en az bir görsel (png/jpg/pdf) ya da boş olmayan bir tarif metni (`olculer.md` / `.txt`) olmalı; ikisi de yoksa dur ve kullanıcıdan iste. Ölçü metni yoksa ajana "ölçüleri görseldeki yazılı ölçülerden al, yazmayanı görünüşten ölç ya da VARSAYIM yap" de. Görsel yoksa (11-30) "Görsel YOK: biçimi ve ölçüleri metinden çıkar, ölçüm isteme, eksik ölçü VARSAYIM, açık olmayan biçim kararı uncertainties" de; görsel kontrolde verifier'a da "girdi görseli yok, tarif metnine göre değerlendir" de. Girdi dosyalarını değiştirme.
- `.venv/Scripts/python.exe scripts/fusion_run.py --status` → çıkış 0 olmalı. Değilse kullanıcıdan Fusion'ı açmasını ve CadAgentBridge add-in'ini Run yapmasını iste ve bekle. Fusion'ı kendin başlatma.
- Tur sayacı = 0.

## 1. Analiz
`Agent(subagent_type="image-analyst")`'a şunları ver: parça klasör adı `$0`, girdi klasörünün proje köküne göre yolu, girdi dosyalarının listesi ve "çıktı biçimine uy" hatırlatması. Ajan çıktısındaki JSON'u yanıt metninden al; transkript dosyasını okuma.
Dönen JSON'daki `okunan_dosyalar`'ı kontrol et. Ajan yasak bir yeri okuduysa (`tests/reference_parts`, `outputs/` — ölçüm turunun `outputs/$0/olcum/` dosyaları hariç —, başka girdi) sonucu kullanma, kullanıcıya bildir ve dur.

## 1b. Ölçüm turu (ajan `olcum_istekleri` döndürdüyse; en fazla 2 tur)
- Her istek için: resim girdi klasöründe olmalı; `.venv/Scripts/python.exe scripts/measure_views.py <image> --part $0 --known width=<mm> | --known height=<mm> | --known-points x1,y1,x2,y2=<mm> [--crop x0,y0,x1,y1] [--stations N] [--axis x|y]`.
- Çıktıyı (özet + `outputs/$0/olcum/` sonuç ve bindirme yolları) aynı ajana `SendMessage` ile gönder: "bindirmelere bak; doğruysa spec'i yaz, değilse düzeltilmiş istek ver".
- 2 turdan sonra hâlâ istek gelirse dur ve kullanıcıya sor.

## 2. Doğrula ve kaydet
- `spec`'i oturumun scratchpad klasörüne bir JSON dosyası olarak yaz.
- `.venv/Scripts/python.exe scripts/save_spec.py $0 <o dosya>` çalıştır. Sonuç `outputs/$0/spec{ek}.json` olarak kaydedilir; çıktıda sürüm eki yazar.
- **Geçersizse:** hata satırlarını (kod + yol + mesaj) aynı ajana `SendMessage` ile gönder ve düzeltilmiş tam JSON'u iste. En fazla 3 deneme; sonra dur ve kullanıcıya özetle.
- **Geçerliyse:** ajanın özetini, `gorsel_bulgular`'ını ve `notlar`'ını `outputs/$0/analysis{ek}.md` olarak yaz (aynı ek, yeni dosya).

## 3. ONAY KAPISI — build'den önce, atlanamaz
Kullanıcıya şunları göster:
- Ajanın `modelleme_plani`'ı (numaralı adımlar) ve varsa malzeme adı (CAD kütüphanesinden adıyla atanır) ile `checks.mass`.
- `save_spec` çıktısı: değişken tablosu, kaynaklar, uyarılar, belirsizlikler.
- Önizleme: `.venv/Scripts/python.exe scripts/sketch_preview.py outputs/<parca>/spec{ek}.json --show <VARSAYIM ve belirsiz değişkenler>`. 3 görünüşlü tel kafes çizer; `--show` ile verilen her değişken için ölçüsünün nerede olduğunu gösteren ayrı bir resim üretir. Yazdırdığı yolları kullanıcıya ver.
- Her feature için tek satırlık özet (id, tip, temel ölçüler).
- Düzenleme testi önerisi.

Sonra `AskUserQuestion` ile sor:
1. Her `VARSAYIM` değişken ve her `uncertainties` maddesi için bir soru (bir çağrıda en fazla 4).
   - Seçenekler: "Önerilen değer doğru (<değer>)" ve "Farklı — değeri/cevabı yazacağım". Kullanıcı "Other" ile yazabilir.
   - Kullanıcının verdiği değerler `source: "verildi"` olur ve not'a "onay kapısında kullanıcı verdi" yazılır.
2. Ardından: "Spec'i onaylıyor musunuz?" — seçenekler "Onayla ve kur", "Düzeltme yapacağım", "İptal".

Kullanıcı değişiklik isterse:
- Basit değer değişikliğini değişiklik listesi olarak (scratchpad'e küçük bir JSON) yaz ve `.venv/Scripts/python.exe scripts/apply_spec_changes.py $0 <son spec> <liste>` ile kaydet (kullanıcının verdiği değer `source: "verildi"`). Zaten `verildi` olan bir değeri değiştirmek gerekiyorsa JSON'u elle düzelt ve 2. adımdaki gibi kaydet.
- Yapısal değişiklik (feature ekle/çıkar, konum mantığı) için `image-analyst`'e gönder.
- Yeni sürümü 2. adımdaki gibi kaydet ve kapıyı **yeniden** göster.

"İptal" → dur. **"Onayla ve kur" cevabı gelmeden 4. adıma geçme.**

## 4. Kurma (tur sayacı +1)
`.venv/Scripts/python.exe scripts/build_part.py outputs/$0/spec{ek}.json --no-expected --edit <edit_test.variable>=<edit_test.value> --export --keep-last`
(`--keep-last`: model CAD'de açık kalır; bir sonraki build önce onu kapatır, kullanıcı değiştirdiyse dokunmaz.)
- `BUILD HATASI E_EDGE_SELECT / E_EDGE_COUNT / E_FACE_NOT_FOUND / E_SKETCH_* / E_PROFILE_COUNT / E_BODY_COUNT` → spec kaynaklı. Hata satırını ve son başarılı adımı ajana gönder; yeni sürüm → 3. adım (kısa kapı: yalnızca değişenleri göster ve onay iste).
- `E_NOT_IMPLEMENTED`, `E_FUSION_API`, `E_CAD_PARAM_NAME` → nedeni kullanıcıya açıkla. `E_CAD_PARAM_NAME` için ajandan ad değişikliği iste; diğerlerinde dur.
- Köprü hatası (çıkış 2/3) → kullanıcıdan Fusion ekranına bakmasını iste (açık diyalog?); tekrar dene.

## 5. Ölçüm doğrulaması
`build_part.py` çıktısındaki `SONUÇ` satırına ve hata kodlarına bak (ayrıntı: `docs/verification.md`).
- `V_HOLE_*`, `V_BBOX_*` gibi spec ile CAD arasındaki farklar: önce spec'in görsellerle tutarlı olup olmadığını düşün.
  - Spec kaynaklıysa ajana gönder → yeni sürüm → 3.
  - Builder kaynaklı görünüyorsa dur, kullanıcıya açıkla.
- Hata yoksa ve export yapıldıysa çıktıdaki `rapor:` yolunu (`outputs/$0/report{e}.md`) al.

## 6. Görsel doğrulama
`Agent(subagent_type="verifier")`'a rapor yolunu ve girdi klasörünü ver; 2. ve sonraki turlarda önceki turun bulgularını ve açması gereken girdi görsellerini de say. Dönen özeti ve JSON'u `outputs/$0/visual_review{e}.md` olarak yaz (raporla aynı ek `{e}`, yeni dosya). İçeriği: verdict, madde tablosu, ek bulgular (önemiyle), önerilen spec değişiklikleri.
- `uyumlu` → 8 (küçük ek bulgular varsa özette göster; yeni tur açmaz).
- `farklı` → bulguları ve önerileri kullanıcıya göster. Sonra **düzeltme turu** → yeni sürüm → 3 (tur sayacı devam eder):
  - image-analyst'e verifier bulgularını (yalnızca görsel kısım; doğru cevap bilgisi asla), önceki turun `gorsel_bulgular`'ını ve açması gereken görselleri ver.
  - Yalnızca değerler değişiyorsa **değişiklik listesi** iste ve `apply_spec_changes.py $0 <son spec> <liste>` ile kaydet. "Açıklaması eski değeri anıyor" uyarısı çıkarsa ajandan o feature'ların `features` açıklamalarını iste ve listeyi yeniden uygula.
  - Yapısal değişiklikte (feature ekle/çıkar) tam JSON iste → 2.
- `belirsiz` → kullanıcıya hangi bilginin eksik olduğunu söyle ve sor.

## 7. Tur sınırı
Başarısız tur sayılanlar: build hatası, ölçüm hatası, görsel `farklı`. Tur sayacı 3'e ulaşırsa **DUR**:
- Ne denendiğini ve kalan sorunları özetle.
- Kullanıcıya nasıl ilerleneceğini sor.
- Kendiliğinden 4. tura geçme.

## 8. Son özet
- Kullanılan spec sürümü, `report{e}.md`, `visual_review{e}.md`, f3d/STEP/görünüş yolları.
- Düzenleme testi sonucu ve açık sorular.
- `VARSAYIM` olarak kalan değer varsa vurgula.
- Girdi klasörünün bir üstünde `truth.json` varsa (sentetik test) şunu çalıştır ve sonucu özete ekle: `.venv/Scripts/python.exe scripts/compare_to_truth.py outputs/$0/build_log{e}.json <truth.json içindeki "truth" yolu>`
