# Andromeda · 22 Aralık 2026 · 1.1.0

Ege ile Türkçe konuş. Bu dosya yerel projenin giriş noktasıdır. Her çalışma sonunda yapılanı, testleri ve sıradaki işi buraya, kalıcı kararları `KARARLAR.txt` sonuna ekle. Sohbet geçmişini varsayma. Yalnız bu projeyle ilgili dosyalara dokun.

## Durum
- Etkin Windows proje klasörü `Andromeda-0.9`, sürüm **1.1.0**, Python 3.12, yerel port `18769`. Kardeş `Andromeda` (0.8), `18766` portu ve mevcut eski arşivler korunur. Yeni sürümlerde yerelde ek ZIP üretilmez; her önemli sürüm gizlilik taramasıyla GitHub’a (`egedemirci8883-alt/Andromeda`) kaydedilir (`v1.1.0` yayımlandı). `.state` ve kişisel oturum verilerine dokunulmaz.
- **1.1.0 yenilikleri:**
  - **Canlı Orkestrasyon & Token İzleme (`panel.py`, `orchestrator.py`, `ui/studio.js`):** Proje Merkezi’nden Git depo kökü + izin listeli test komutu (`unittest`/`pytest`/`py_compile`) ayarlanıp `Önizle → Onayla ve Paralel Başlat` ile Codex ve Gemini ayrı Git worktree’lerde eşzamanlı koşturulur; canlı süre, ajan başına girdi/önbellek/çıktı/toplam token ve koşu öncesi/sonrası kota değişimi izlenir ve `studio.db`’ye kaydedilir.
  - **Genel Hafıza (`global_notes`, `G1..`) + Proje Ortak Hafızası (`M1..`):** Yeni proje açıldığında da kalıcı olan genel kurallar ile proje kararları her canlı çalıştırmada hem Codex hem Gemini’ye otomatik eklenir.
  - **Tek turlu hedefli onarım (`orchestrate-repair`):** Test kapısı `TEST_FAILED` dönerse kullanıcı onayıyla yalnız bozuk ajanın dosyalarına tek bir onarım turu çalıştırılabilir (`REPAIR_LIMIT` ile sonsuz döngü engellenir).
- **Doğrulama:** `Andromeda.cmd test` **51/51** (panel canlı orkestrasyon + genel hafıza + tek turlu onarım testi dahil), `node --check ui/studio.js` ve `Andromeda.cmd doctor` geçti.
- **Canlı ölçüm (`KERVANGRID-10.md`):** 24 modüllü, 1.716 gizli testli KervanGrid projesinde Andromeda Paralel, Yalnız Codex’e göre **%42,73 daha hızlı**, **%34,85 daha az toplam Codex tokenı** (**%47,20 net**, **%56,89 çıktı**) ve 3 puan yerine 1 puan Codex 5s kotası harcadı.

## Sıradaki adımlar
- Sistem artık günlük projelerde doğrudan kullanılabilir durumda. İsteğe bağlı sonraki adım: Codex uygulamasındaki MCP kaydını 1.1 `andromeda_mcp.py`’ye geçirmek veya doğrudan gerçek bir kullanıcı projesini Andromeda 1.1 üzerinden geliştirmek.
- Mevcut abonelikler dışında harcama yok: Google ek kredileri kapalı, ücretli API, otomatik ödeme ve ana dala doğrudan birleştirme yasak.
