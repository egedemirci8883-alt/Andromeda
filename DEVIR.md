# Andromeda · 22 Aralık 2026 · 1.0.0

Ege ile Türkçe konuş. Bu dosya yerel projenin giriş noktasıdır. Her çalışma sonunda yapılanı, testleri ve sıradaki işi buraya, kalıcı kararları `KARARLAR.txt` sonuna ekle. Sohbet geçmişini varsayma. Yalnız bu projeyle ilgili dosyalara dokun.

## Durum
- Etkin Windows proje klasörü `Andromeda-0.9`, sürüm **1.0.0**, Python 3.12, yerel port `18769`. Kardeş `Andromeda` (0.8), `18766` portu ve mevcut eski arşivler korunur. Yeni sürümlerde yerelde ek ZIP üretilmez; her önemli sürüm gizlilik taramasıyla GitHub’a (`egedemirci8883-alt/Andromeda`) kaydedilir (`v1.0.0` yayımlandı). `.state` ve kişisel oturum verilerine dokunulmaz.
- **1.0.0 sadeleştirmesi:** Eski modeller (Ollama/Qwen, NVIDIA, Cline, OpenCode Free) ve eski sohbet arayüzü (`index.html`/`panel.js`/`work.js`) 1.0’dan çıkarıldı (0.8 klasöründe ve GitHub `v0.9.5` etiketinde korunur).
- **Başlatıcı:** `Andromeda.pyw` tek sürüm kaynağını (`andromeda/version.py`) dinamik denetler; Windows Başlat Menüsü kısayolu (`Start Menu\Programs\Andromeda.lnk`) doğrudan son sürümü açar. `Andromeda.cmd doctor` Python, Git, Codex, Antigravity SHA-512, iki sağlayıcının kotasını ve `studio.db` durumunu raporlar.
- **Çekirdek modüller:** `version.py`, `core.py`, `bridge.py` (`winreg` Codex keşfi + `run_codex`), `duo.py` (`useG1Credits=False`, salt okunur 0–100% kota gösterimi + çalıştırmada katı kota koruması), `wire.py`, `worktree.py`, `sessions.py`, `leadership.py`, `review.py`, `orchestrator.py` (canlı paralel worktree + çapraz inceleme + test kapılı entegrasyon), `studio.py` (arşivleme, görev düzenleme, canlı kota→liderlik, ölçüm özeti), `panel.py`, `andromeda_mcp.py`.
- **Doğrulama:** `Andromeda.cmd test` **50/50** (yalnız 1.0 çekirdek testleri), `node --check ui/studio.js`, `Andromeda.cmd doctor` geçti.
- **Canlı ölçüm (`KERVANGRID-10.md`):** 24 modüllü, 1.716 gizli testli KervanGrid projesinde Andromeda 1.0 Paralel, Yalnız Codex’e göre **%42,73 daha hızlı** (`239,14 sn → 136,95 sn`), **%34,85 daha az toplam Codex tokenı** (**%47,20 net**, **%56,89 çıktı**) ve 3 puan yerine 1 puan Codex 5s kotası harcadı; iki sağlayıcı birleşik ham tokenı ise %109,9 arttı.

## Kullanım kuralı ve sıradaki adımlar
- Küçük ve tek dosyalı görevlerde tek ajan (doğrudan Codex veya Gemini) kullan; büyük, çok modüllü, dosya sahipliği ayrılabilen işlerde hız ve Codex kotası tasarrufu için Andromeda 1.0 paralel akışını kullan.
- Sıradaki isteğe bağlı 1.1 geliştirme adayları: Proje Merkezi arayüzünden kontrollü tek-tık önizlemeli `orchestrator` çalıştırma paneli, 1.0 MCP kaydının kullanıcı onayıyla güncellenmesi ve başarısız test sonrası tek turlu hedefli çapraz-onarım ölçümü.
- Mevcut abonelikler dışında harcama yok: Google ek kredileri kapalı, ücretli API, otomatik ödeme ve ana dala doğrudan birleştirme yasak.
