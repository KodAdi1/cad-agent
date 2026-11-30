# cad-agent kurulumu (arayüz)

cad-agent, görsellerden ve ölçülerden Autodesk Fusion'da ya da SolidWorks'te düzenlenebilir, parametrik bir parça modeli kurar. Sen girdileri yüklersin, programın çıkardığı ölçüleri onaylarsın; model Fusion'da kurulur, ölçülerek ve görsellerle karşılaştırılarak doğrulanır.

Bilmen gerekenler:
- **Claude hesabı:** Program, görselleri okumak için senin bilgisayarındaki Claude Code'u kendi Claude hesabınla kullanır. Program şifreni ya da oturum bilgini görmez ve saklamaz.
- **Bağlantı:** Arayüz yalnızca bu bilgisayardan (127.0.0.1) açılır; dışarıdan erişilemez.

## Gerekenler
| Ne | Not |
|---|---|
| Windows 10/11 | |
| Autodesk Fusion (autodesk.com) | kişisel kullanım lisansı yeterli |
| SolidWorks 2024 (isteğe bağlı) | Fusion ile aynı parça türleri (part_spec 1.0–1.6) ve montaj (assembly_spec 1.1); lisans VPN ile alınıyorsa VPN bağlı olmalı |
| Python 3.13 | [python.org](https://www.python.org/downloads/); kurarken "Add python.exe to PATH" işaretli olsun |
| Claude hesabı (Pro / Max) **ya da** Anthropic API anahtarı | API anahtarında kullanım başına ücret ödenir |

## 1. Proje klasörü
Klasörü (ör. `C:\cad-agent`) olduğu gibi kopyala. Klasör ve dosya adlarında Türkçe karakter ve boşluk olmasın.

## 2. Python ortamı (bir kez)
PowerShell'i proje klasöründe aç ve şunları çalıştır:
```
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 3. Fusion eklentisi (bir kez)
1. Fusion'da **Utilities › Add-Ins › Scripts and Add-Ins** penceresini aç.
2. **Add-Ins** sekmesinde **+** düğmesine bas ve proje klasöründeki `fusion_addin\CadAgentBridge` klasörünü seç.
3. **CadAgentBridge**'i seçip **Run**'a bas.

Aynı pencerede **Run on Startup** kutusunu işaretlersen eklenti Fusion her açıldığında kendiliğinden başlar (yoksa her açılışta yeniden **Run** gerekir). Fusion'da açık bir pencere (diyalog) kalmamalı, yoksa iş bekler.

## 3b. SolidWorks (isteğe bağlı)
Kurulum gerekmez; program SolidWorks'e bu bilgisayarda doğrudan bağlanır. Kurmadan önce SolidWorks'ü **sen aç** (lisans VPN ile geliyorsa önce VPN'e bağlan); program SolidWorks'ü kendisi başlatmaz ve yalnızca kendi açtığı yeni belgelerle çalışır. Arayüzde **⚙ › CAD for the build › SolidWorks** seç; sol alttaki gösterge "SolidWorks open" olmalı.

## 4. Claude Code (bir kez)
PowerShell'de (yönetici gerekmez):
```
irm https://claude.ai/install.ps1 | iex
```
Sonra **yeni** bir PowerShell penceresi aç:
1. `claude` yaz.
2. Açılan tarayıcıda kendi Claude hesabınla giriş yap.
3. `/exit` ile çık.

Kontrol için `claude --version` yaz; bir sürüm numarası görmelisin.

**API anahtarı ile kullanmak istersen:** Arayüzde **Mod** düğmesinden **API anahtarı**'nı seç, anahtarı yapıştır. Anahtar yalnızca o oturumun belleğinde tutulur, diske yazılmaz. Başka bir yol: Windows'ta `ANTHROPIC_API_KEY` ortam değişkenini tanımlamak.

## 5. Arayüzü açmak
- **`CadAgent.exe` ile:** dosyayı proje klasörüne koy (ya da yanına `cad-agent.json` dosyası koy, içeriği `{"root": "C:/cad-agent"}`) ve çift tıkla. Tarayıcıda arayüz açılır.
- **`.exe` yoksa:** proje klasöründe şunu çalıştır:
  ```
  .venv\Scripts\python.exe -m ui.server
  ```

Kapatmak için açılan siyah pencereyi kapat.

### Kullanım
Arayüz İngilizcedir; sol alttaki ◐ Theme düğmesiyle koyu ve açık tema arasında geçebilirsin.
1. **Part name** gir (küçük harf ve alt çizgi, ör. `motor_bracket`) ve **New run**'a bas.
2. Görselleri ve ölçü dosyalarını sürükle. Ölçüleri metin kutusuna da yazabilirsin; bilmediğin ölçüyü yazma, sana sorulur. Yanlış yüklediğin dosyayı **✕** ile kaldırabilirsin: dosya silinmez, `girdi_kaldirilan\` klasörüne taşınır ve **Restore** ile geri alınabilir.
3. **f3d ve STEP klasörü:** **Choose…** ile seç (boş kalırsa `outputs\<parca>\`). Rapor ve görünüşler her zaman `outputs\<parca>\` altında kalır. Son seçimin hatırlanır.
4. **Start analysis**'e bas. Program görselleri okur (birkaç dakika sürebilir).
5. **Onay kapısı:** tablodaki her değeri doğrudan değiştirebilirsin; turuncu işaretli satırlar programın tahmin ettiği (assumed) değerlerdir. Yapısal bir değişiklik istiyorsan notunu yazıp **Request a correction**'a bas. Hazır olunca **Approve and build**'e bas; onay vermeden hiçbir şey kurulmaz.
6. Model seçtiğin CAD'de (Fusion ya da SolidWorks) kurulur, ölçülerek ve görsellerle karşılaştırılarak doğrulanır. Fark bulunursa program kendisi düzeltme turu açar; en fazla 3 tur.
7. **Sonuç:** görünüşler, rapor ve seçtiğin klasördeki f3d (Fusion) ya da SLDPRT (SolidWorks) ile STEP dosyaları.

## CadAgent.exe'yi üretmek (yalnızca dağıtan kişi)
Proje klasöründe:
```
.venv\Scripts\python.exe -m pip install pyinstaller
.venv\Scripts\pyinstaller --onefile --name CadAgent ui\launcher.py
```
Çıkan dosya `dist\CadAgent.exe`. `dist\`, `build\` ve `*.spec` git'e girmez.

## Sorun giderme
| Belirti | Ne yapmalı |
|---|---|
| "Fusion köprüsü çalışmıyor" | Fusion'ı aç, eklentiyi **Run** yap; `.venv\Scripts\python.exe scripts\fusion_run.py --diagnose` |
| "Claude Code yok" | 4. adım; kurulumdan sonra yeni bir pencere ya da oturum aç |
| `E_CLAUDE_AUTH` | PowerShell'de `claude` yazıp yeniden giriş yap; API modunda anahtarı kontrol et |
| Fusion'da "Server Verification" uyarısı | ağ kaynaklı (ör. IPv6); eklentiyle ilgisi yok |
| "SolidWorks not open" / `E_SW_TIMEOUT` | SolidWorks'ü aç (VPN bağlı); SolidWorks ekranında açık bir pencere (lisans uyarısı) varsa kapat ve yeniden dene |
| `E_NOT_IMPLEMENTED` | istenen feature henüz spec'te yok (kapsam: `docs/feature_kapsami.md`); raporda hangi adım olduğu yazar |
