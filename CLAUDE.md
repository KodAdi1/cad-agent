# cad-agent

Görseller + ölçülerden SolidWorks'te **düzenlenebilir feature ağacına sahip** parametrik parça modelleyen ajan. Python (pywin32) → SolidWorks COM API; **MCP kullanılmaz**. SolidWorks kullanılabilir olana kadar test ortamı Fusion: proje içi köprü `fusion_addin/CadAgentBridge`, iş kuyruğu `outputs/_bridge/`.
Kullanıcıyla Türkçe konuş. Kod, değişken ve fonksiyon adları İngilizce; CAD feature ve global değişken adları ASCII Türkçe (`Taban_Plaka`).

## Komutlar (hepsi `.venv/Scripts/python.exe` ile; ayrıntı `docs/workflow.md`, kodlar `docs/verification.md`)
| İş | Komut |
|---|---|
| Fusion işi (yalnızca `scripts/fusion/` altındakiler) | `scripts/fusion_run.py <is> [--arg k=v]` / `--status` / `--diagnose` (teşhis, iş göndermez) |
| Parça kur, doğrula, export | `scripts/build_part.py <spec.json> [--cad solidworks] [--edit Degisken=deger] [--export] [--until <feature>]` (en yavaş adımları yazar; SolidWorks alt süreçte, `E_SW_TIMEOUT`) |
| Fusion'sız yeniden doğrula | `scripts/verify_part.py <build_log.json>` |
| Spec kaydet | `scripts/save_spec.py <parca> <spec.json>`; ajanın değişiklik listesi: `scripts/apply_spec_changes.py <parca> <spec> <liste.json>` |
| Önizleme (CAD'siz) | `scripts/sketch_preview.py <spec.json> [--edit Ad=deger] [--show Ad …]` → `outputs/<parca>/onizleme{ek}/*.png` (arayüzde onay kapısında) |
| DXF → plaka spec'i | `scripts/dxf_to_spec.py <dxf> <parca> --thickness <mm> [--countersink bottom|top]` |
| Görünüşten ölçü | `scripts/measure_views.py <resim> --part <parca> --known width=<mm> [--crop x0,y0,x1,y1] [--stations N]` (bindirme PNG'si `outputs/<parca>/olcum/`) |
| STEP ile karşılaştır | `scripts/compare_to_step.py <build_log> <step|olcum.json> [--body AD] [--sections …]` |
| Gövde dış yüzeyi ↔ doğru cevap | `scripts/compare_surface.py <build_log> <cevap.f3d|olcum.json> [--truth-before Shell2] [--criteria altin|ajan] [--align bbox|none]` |
| Montaj (1.1 mate'ler) | `scripts/build_assembly.py <montaj.json> [--cad solidworks] [--export]`; `scripts/compare_assembly_to_step.py` |
| Uçtan uca | kullanıcı `/model-part <parca> [girdi]` yazar (`.claude/skills/model-part/SKILL.md`) |
| Testler | `-m unittest discover -s tests` |
| Regresyon (her faz sonunda) | `scripts/regression.py [--cad solidworks] [--only …]` (varsayılan fusion) (CAD kapalıysa çıkış 2) |

## Oturum başında
1. Aşağıdaki tasks/lessons.md kurallarını uygula.
2. tasks/todo.md'den fazı, açık maddeleri ve devam noktasını belirle.

## Çalışma şekli
- 3+ adımlı ya da mimari karar içeren iş: önce plan mode; plan tasks/todo.md'ye işaretlenebilir maddelerle; onaysız uygulama yok.
- Ters giderse DUR, nedenini yaz, yeniden planla. Aynı hata 2 kez tekrarlarsa deneme-yanılmayı bırak, kullanıcıya danış.
- Kök nedeni bul; geçici yama yok; değişiklik minimal. Önemsiz olmayan değişiklikte "daha zarif çözüm var mı?" diye sor.
- Her adım sonunda kısa özet (ne yapıldı, nasıl doğrulandı). Kullanıcı düzeltmesi → lessons.md'ye tek kural.
- Araştırma/keşif subagent'a (her birine tek görev). API imzasından emin değilsen probe ile doğrula ya da sor.
- **Bitti** = çalıştırılan komut + çıktısı (ölçülen değerler, hatasız rebuild, dosya yolları). Faz sonunda kısa Review.

## Güvenlik (kesin kurallar)
- Yalnızca bu proje klasöründe çalış. Dışarıdaki dosyalara erişmeye çalışma.
- SolidWorks'te yalnızca KENDİ oluşturduğun yeni belgelerle çalış. Kullanıcının açık belgelerini kapatma, kaydetme, değiştirme. CloseAllDocuments ve benzeri toplu komutlar YASAK.
- SolidWorks çalışmıyorsa kendin başlatma; kullanıcıdan açmasını iste.
- Fusion'da da yalnızca köprünün KENDİ oluşturduğu belgelerle çalış; kullanıcı belgelerine dokunma. Buluta kaydetme yok; yalnızca outputs/ altına yerel export (f3d, STEP, PNG). Fusion'ı kendin başlatma.
- Kayıt yalnızca outputs/<parca_adi>/ altına; tek istisna (kullanıcı kararı 2026-11-22): kullanıcının arayüzde ya da `--model-dir` ile açıkça seçtiği f3d/STEP klasörü. Var olan dosyanın üzerine yazma; yeni sürüm adı ver (_v2, _v3).
- Paket kurma (pip), ağ erişimi (curl, wget, Invoke-WebRequest) ve git push yapma. Gerekirse kullanıcıdan iste. İstisna (kullanıcı kararı 2026-11-29/30): skill ve API notu çıkarmak için help.solidworks.com ve help.autodesk.com yalnızca WebFetch ile okunur (help.solidworks.com JS ile yüklendiği için pratikte okunmuyor; SolidWorks içeriği PDF olarak `inputs/egitim/solidworks/`).
- Dosya silme; gereksiz dosyaları kullanıcıya bildir.
- .claude/ ayarlarını (settings*.json) değiştirmeye çalışma. `.claude/agents/` ve `.claude/skills/` kullanıcı izniyle (2026-11-09) düzenlenir: ajanlar salt okunur (`tools: Read, Grep, Glob`), skill'lerde `allowed-tools` kullanılmaz, `/model-part` yalnızca kullanıcı başlatır (`disable-model-invocation: true`).
- inputs/ salt okunurdur; oradaki dosyaları değiştirme.

## Ortam
Git (kullanıcı kararı 11-30): herkese açık dal `public` → GitHub `KodAdi1/cad-agent` `main` (MIT); geliştirme bu dalda, commit e-postası GitHub no-reply (depo ayarı). `master` yayından önceki tam geçmişin özel arşivi; ona commit atılmaz, push edilmez. Push'u kullanıcı yapar.
Windows, native Claude Code, Git Bash sözdizimi. Python 3.13.5 venv, her zaman `.venv/Scripts/python.exe` (aktivasyon yok); bağımlılıklar requirements.txt (kurulumu kullanıcı yapar). SolidWorks arayüzü İngilizce (farklıysa uyar). Keşfedilen API davranışları: docs/environment.md. Dosya/klasör adlarında Türkçe karakter ve boşluk yok.

## Klasörler
`sw/` SolidWorks yardımcıları · `skills/<cad>/` ajanın koşuya eklenen CAD tarifleri (arayüzden seçilir; yüklenenler `skills_local/`, .gitignore) · `fusion/` Fusion yardımcıları (Fusion Python'u, iç birim cm) · `fusion_addin/CadAgentBridge/` köprü · `scripts/` araçlar (ortak yardımcılar `_common.py`; `scripts/fusion/` Fusion işleri, tek seferlik probe'lar `scripts/fusion/_arsiv/` (çalıştırmak için üst klasöre alınır); `scripts/sw/`) · `specs/` part_spec ve assembly_spec şemaları, doğrulayıcılar, ifadeler, geometri, DXF okuyucu, `airfoil.py`, `sections.py`, `assembly.py` · `verify/` CAD'den bağımsız doğrulama ve karşılaştırmalar · `inputs/<proje>/` (kullanıcı; salt okunur) · `outputs/<parca>/` · `tests/` (referans parçalar, spec ve doğrulama kayıtları) · `.claude/agents/`, `.claude/skills/model-part/` · `docs/` · `tasks/` (todo, lessons, archive).

## SolidWorks builder kuralları
@docs/solidworks-builder-rules.md

## Öğrenilen dersler
@tasks/lessons.md
