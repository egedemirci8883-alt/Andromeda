# Andromeda · 22 Aralık 2026 · 1.2.0

Ege ile Türkçe konuş. Bu dosya yerel projenin giriş noktasıdır. Her çalışma sonunda yapılanı, testleri ve sıradaki işi buraya, kalıcı kararları `KARARLAR.txt` sonuna ekle. Sohbet geçmişini varsayma. Yalnız bu projeyle ilgili dosyalara dokun.

## Durum
- Etkin Windows proje klasörü `Andromeda-0.9`, sürüm **1.2.0**, Python 3.12, yerel port `18769`. Kardeş `Andromeda` (0.8), `18766` portu ve mevcut eski arşivler korunur. Yeni sürümlerde yerelde ek ZIP üretilmez; her önemli sürüm gizlilik taramasıyla GitHub’a (`egedemirci8883-alt/Andromeda`) kaydedilir (`v1.2.0` yayımlandı). `.state` ve kişisel oturum verilerine dokunulmaz.
- **1.2.0 yenilikleri:**
  - **Doğal Dil Planlayıcı (`andromeda/planner.py`, `panel.py`, `ui/studio.js`):** Proje Merkezi üstündeki tek satırlık doğal dil kutusuna ne istediğini yazarak proje, güvenli yerel Git çalışma alanı, test önayarı, Genel/Proje Ortak Hafıza sözleşmeleri (`G*`/`M*`) ve paralel çalışabilecek ayrık dosya sahiplikli Codex + Gemini görevleri en hafif modelle (`gemini-4-hydrogen-medium`) tek seferde hazırlanır; SHA-256 `digest` onayından sonra tek tıkla uygulanır.
  - **Zorluk ve Alana Göre En Az Tokenlı Model Seçimi (`leadership.py`, `orchestrator.py`, `studio.py`):** Her görev için `(ajan, alan, zorluk)` üçlüsüne göre yeterli en hafif model/efor otomatik seçilir (`gemini-4-hydrogen-low` → `neon-low` → `neon-medium` → `neon-high`; Codex `low` → `medium` → `high`). Kalan kota `%25` altındaysa otomatik kota koruma düşürmesi (`quota_downshift`) devreye girer; kullanıcı isterse elle geçersiz kılabilir.
  - **Görev Yönetimi & Windows İyileştirmeleri:** `edit_task` artık ön koşul (`deps`), zorluk ve model seçimi düzenleyebilir; sıradaki görevler güvenle iptal edilebilir (`cancel_task`); Windows CMD pencere yanıp sönmeleri `CREATE_NO_WINDOW` + `STARTF_USESHOWWINDOW` ile kapatıldı.
- **Doğrulama:** `Andromeda.cmd test` **60/60** (`test_planner.py` 8/8 dahil) ve `node --check ui/studio.js` geçti.
- **Canlı ölçüm (`KERVANGRID-10.md`):** 24 modüllü, 1.716 gizli testli KervanGrid projesinde Andromeda Paralel, Yalnız Codex’e göre **%42,73 daha hızlı**, **%34,85 daha az toplam Codex tokenı** (**%47,20 net**, **%56,89 çıktı**) ve 3 puan yerine 1 puan Codex 5s kotası harcadı.

## Sıradaki adımlar
- Doğrudan Andromeda 1.2 masaüstü uygulamasından (Windows Arama → **Andromeda**) doğal dil kutusunu kullanarak yeni projeleri tek seferde planlayıp paralel koşturabilirsin.
- Mevcut abonelikler dışında harcama yok: Google ek kredileri kapalı, ücretli API, otomatik ödeme ve ana dala doğrudan birleştirme yasak.
