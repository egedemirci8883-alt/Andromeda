# Andromeda

Windows için Türkçe görev uygulaması. Kısa metinleri yerel Qwen ile düzenler, bağımsız taslakları NVIDIA modellerine verebilir ve sonuçları Codex’in denetimine sunar.

[Sürüm geçmişi](CHANGELOG.md) · [Ölçüm yöntemi ve sonuçlar](BENCHMARK.md) · [Yönlendirme kuralları](andromeda/hybrid.py)

## Hangi iş nereye gider?

| Örnek istek | Varsayılan yol |
|---|---|
| “Bu metindeki yazım hatalarını düzelt.” | Qwen 4B, Ollama üzerinden yerel |
| “Bu notları özetle.” | Nemotron Lightning |
| “Bu işlev için birim test senaryoları hazırla.” | Nemotron Super |
| “Veri taşıma planını gözden geçir.” | Codex’e geri dönüş |

**İnsan** sekmesinde bir hedef yazıp **Planı göster** ile içeriğin nereye gideceğini kontrol et. **Görevi çalıştır** seçilen modeli çağırır. Yerel çalışma için Qwen seç. Buluta kişisel bilgi, gizli kod veya anahtar gönderme. Otomatik filtreler tüm hassas bilgileri tanıyamaz.

**Codex** sekmesi görev kabulünü duraklatır, son 24 saatin çıktılarını listeler ve bağlantıyı test eder. Pencere kapalıyken de MCP çalışabilir. Codex karmaşık bir işi bölüp yalnızca bağımsız parçaları devredebilir. Andromeda’nın ürettiği kod kendiliğinden çalıştırılmaz.

## Kurulum

Windows, Python 3.12 ve PowerShell ile proje klasöründe çalıştır.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s tests
.\.venv\Scripts\pythonw.exe -I -B -X utf8 Andromeda.pyw
```

Masaüstü paneli yalnızca bilgisayarındaki `127.0.0.1:18766` adresini kullanır. Son pencere kapandığında boşta kalan hizmet yaklaşık 30 dakika içinde durur. İnternete açık bir sunucu olarak çalıştırma.

* **Yerel model** için Ollama’yı başlat ve `ollama pull qwen3.5:4b` ile modeli kur. Model adı ve özeti `config.json` ile eşleşmelidir. Farklı bir derleme kullanıyorsan özetini doğruladıktan sonra profilini güncelle. Özel kod modeli varsayılan olarak kapalıdır. Kullanmak için kendi model adını ve doğrulanmış özetini ayarlayıp profili etkinleştir. İkinci yerel model bellekteyken yeni bir üretim başlatılmaz.
* **Bulut** için isteğe bağlı `NVIDIA_API_KEY` ortam değişkenini kullan. Anahtarı dosyalara yazma. Kullanım sağlayıcının ücret ve limitlerine tabidir. Bu dağıtım başka uygulamaların anahtarlarını okumaz.
* **Codex** entegrasyonu için CLI, ChatGPT oturumu ve aşağıdaki kayıt gerekir. Aynı ada sahip mevcut kaydı değiştirmeden önce `codex mcp get andromeda` ile kontrol et.

```powershell
$python = (Resolve-Path '.\.venv\Scripts\python.exe').Path
$server = (Resolve-Path '.\andromeda_mcp.py').Path
codex mcp add andromeda -- $python -I -B -X utf8 $server
.\.venv\Scripts\python.exe -m andromeda.codex_link
```

## Araçlar

| MCP aracı | Davranış |
|---|---|
| `andromeda_status` | Model çağırmadan sürüm ve görev kabulünü bildirir. |
| `andromeda_task` | Bir bağımsız işi işler. `preview=true` yalnızca karar verir. |
| `andromeda_cases` | Açıkça istenen bir Türkçe test grubunu üretir. `repair=true` yalnızca hatalı satırlar için bir ek isteğe izin verir. |
| `andromeda_reply` | Kaydedilmiş dosyanın seçilen bölümünü okur. |

Görevler, çıktılar ve önbellek yerelde `.state/` altında tutulur. Önbellek süresi 24 saattir. Süre dolduğunda çıktı dosyaları kendiliğinden silinmez. Araçlar diğer sohbetleri izlemez. Görev çıkışı güvenilmeyen veri olarak ele alınmalı ve özellikle kod, kullanım öncesinde incelenmelidir.

## Esin kaynakları

* [RTK](https://github.com/rtk-ai/rtk) başarılı testleri sayıya indirip hatalara odaklanıyor. Andromeda da ayrıntılı dosyayı yerelde tutar.
* [Aider](https://aider.chat/docs/usage/lint-test.html) test sonuçlarından yararlanarak düzeltme yapıyor. Burada eksik örnekler için bir ek tur sınırı var.
* [RouteLLM](https://github.com/lm-sys/RouteLLM) maliyet ve kalite dengesini farklı görevlerde ölçüyor. Andromeda, metin kuralları ve Codex’in verdiği zorluk düzeyini kullanıyor.

Bu projeler fikir kaynağıdır. Kurulum için bunların paketleri gerekmez.
