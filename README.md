# Andromeda 1.4.0 · Birleşik Codex ve Gemini Mühendislik Merkezi

Andromeda 1.4, **Codex** ve **Gemini (Antigravity)** aboneliklerini ek ücretli API veya ek kredi olmadan, yerel **Proje Merkezi** (`127.0.0.1:18770`) üzerinden tek çatıda birleştirir: doğal dille yeni proje kurma veya mevcut projeye görev ekleme, zorluk ve alana göre **en az tokenlı model seçimi**, **Hızlı Mod / Derin Çapraz İnceleme** seçimi, ayrı **Git Worktree** alanları, birleşik test kapısı, **Farkı gör** ve açık onaylı **`main`’e aktarım** sunar.

> Eski 0.1–0.8 dönemindeki Ollama/Qwen, NVIDIA, Cline ve OpenCode Free modülleri 1.0.0’da çıkarılmıştır (arşiv olarak `v0.9.5` etiketinde ve 0.8 klasöründe korunur).

## Yapay zekâ katkısı ve ölçülen kullanım

Andromeda'nın geliştirilmesinde **Codex ve Antigravity üzerinden Gemini yoğun biçimde kullanıldı**. Proje sahibi hedefleri, öncelikleri, bütçe sınırlarını ve sürüm kararlarını belirledi. Modeller mimari öneriler hazırladı, uygulama ve test kodu yazdı, hataları araştırdı ve belgeleri oluşturdu. Örneğin 1.3'te Gemini ortak notları ve kod farklarını kısaltan modüle katkı verdi. Codex bu modülü görev yürütücüsüne bağladı, inceleme akışını ve karşılaştırma araçlarını geliştirdi. Bu açıklama da Codex tarafından hazırlandı.

Depo genelinde her satırın kim tarafından yazıldığı kaydedilmedi. Bu yüzden güvenilir bir yapay zekâ katkı yüzdesi veremiyoruz. Aşağıdaki sayılar **iki örnek projede ajanların üstlendiği işi** gösteriyor. Modül sayısı, modüllerin zorluğunu veya Andromeda'nın kendi kaynak kodundaki yazarlık payını ölçmez.

| Proje ve yöntem | Codex / Gemini modülleri | Codex tokenı | Gemini tokenı | Toplam token | Süre | İlk test seti |
|---|---:|---:|---:|---:|---:|---:|
| [KervanGrid](KERVANGRID-10.md) · Tek Codex | 24 / 0 | 28.866 | 0 | 28.866 | 239,14 sn | 1.714/1.716 |
| KervanGrid · 1.0 | 8 / 16 | 18.806 | 41.797 | 60.603 | 136,95 sn | 1.714/1.716 |
| [RotaCold](ROTACOLD-13.md) · Tek Codex | 24 / 0 | 12.193 | 0 | 12.193 | 44,55 sn | 2.700/2.700 |
| RotaCold · 1.2 | 12 / 12 | 10.788 | 22.058 | 32.846 | 67,17 sn | 2.700/2.700 |
| RotaCold · 1.3 | 12 / 12 | 44.905 | 75.336 | 120.241 | 163,44 sn | 2.700/2.700 |

KervanGrid'de paralel çalışma süreyi %42,7 kısalttı ve toplam token tüketimini yaklaşık 2,1 katına çıkardı. RotaCold'da tek Codex en kısa sürede ve en az toplam tokenla tamamladı. 1.3'te incelemeler ve iki onarım, 120.241 tokenın 88.631'ini kullandı. İncelemede bulunan hassasiyet hatası üzerine eklenen 12 kontrolde tek Codex ve 1.3 tüm kontrolleri geçti, 1.2 hiçbirini geçemedi.

**1.4'te Hızlı Mod** ek bir model incelemesi çağırmaz. Otomatik onay kaydı, bir modelin kodu okuduğu anlamına gelmez. Testin neyi doğruladığı seçilen komuta ve proje testlerine bağlıdır. **Derin İnceleme** diğer modele kod farkını gönderir ve ek kota kullanır.

Her satır tek bir koşuya dayanır. Sürelere dahil edilen adımlar raporlarda açıklanmıştır. Toplamlar sağlayıcıların bildirdiği token sayılarını toplar. Fatura tutarı, kalan abonelik kotası veya projenin tüm geliştirme maliyeti bu sayılardan çıkarılamaz. 1.4'ün iki modu için aynı işte tek Codex ile karşılaştırılabilir sonuç henüz yayımlanmadı.

## Temel Mimari
- **Yerel Proje Merkezi (`andromeda/studio.py`, `andromeda/panel.py`, `ui/studio.*`, `127.0.0.1:18770`):** Projeler, arşivleme, görev/ön koşul/model düzenleme, Genel Hafıza (`G1..`) + Proje Ortak Hafızası (`M1..`, düzenle/sil), canlı token ve inceleme tüketimi izleme, **Farkı gör**, **Klasörü aç** ve onaylı **`main`’e aktarım**.
- **Doğal Dil Planlayıcı (`andromeda/planner.py`):** Tek Türkçe/İngilizce açıklamayla yeni proje + temiz yerel Git deposu kurabilir (`mode='new'`) veya mevcut projeye çakışmasız yeni görevler ekleyebilir (`mode='append'`); en hafif sağlıklı modelle (`gemini-4-hydrogen-medium`) çalışır ve SHA-256 `digest` onayıyla uygulanır.
- **En Az Tokenlı Model ve İnceleme Seçimi (`andromeda/leadership.py`):** Görev zorluğu (`simple`/`standard`/`complex`) ve alanına göre en hafif yeterli Gemini modelini (`hydrogen-low` → `neon-high`) veya Codex eforunu (`low` → `high`) seçer; kalan kota `%25` altında otomatik düşürür (`quota_downshift`). Derin incelemede `select_review_profile` ile düşük tokenlı inceleme profili kullanılır.
- **Hızlı Mod vs Derin İnceleme + Birleşik Test Kapısı (`andromeda/orchestrator.py`, `andromeda/peer.py`, `andromeda/worktree.py`):**
  - **Hızlı Mod (varsayılan):** Sıfır ek inceleme tokenıyla yapı, dosya sahipliği ve test kapısı.
  - **Derin İnceleme:** Commit bazlı karşı model incelemesi, önizlemede `REVIEWER_QUOTA` denetimi ve en fazla 2 onaylı hedefli onarım turu.
  - **Çoklu Test Önayarları:** `unittest`, `pytest`, `py_compile`, `node_test`, `verilog` (`iverilog`+`vvp`) ve dil bağımsız `none`.
  - **Birleşik Test Kapısı (`integrate_pair_atomic`):** Birbirini `import` eden iki paralel onaylı dal izole geçici ağaçta birlikte sınanır; ana dala (`main`/`master`) yalnızca kullanıcı onaylı `promote` akışıyla aktarılır.
- **MCP Sunucusu (`andromeda_mcp.py`):** Codex içinden `andromeda_status`, zorluk/alan destekli `andromeda_antigravity`, genel+proje hafızalı `andromeda_studio_summary` ve `andromeda_wire_post`.

## Çalıştırma ve Doğrulama (Windows · Python 3.12)
- Masaüstü arayüzü: `Andromeda.pyw` (veya Windows Arama’da **Andromeda**).
- Sistem sağlığı ve kota kontrolü: `Andromeda.cmd doctor`
- Çevrimdışı birim ve geçici Git depo testleri: `Andromeda.cmd test` (**75 test**)

## Ölçüm Raporları ve Kayıtlar
- [RotaCold 1.3 karşılaştırması](ROTACOLD-13.md) · [KervanGrid 1.0 karşılaştırması (24 modül, 1.716 test)](KERVANGRID-10.md)
- [RasatNet 0.8 ölçümü](RASATNET-08.md) · [RasatNet 0.7 ölçümü](RASATNET.md) · [PazarLab 0.6 ölçümü](PAZARLAB-06.md) · [0.5 yönlendirme ölçümü](BENCHMARK.md)
- [Karar Defteri](KARARLAR.txt) · [Sürüm Geçmişi](CHANGELOG.md) · [Devir Özeti](DEVIR.md)
