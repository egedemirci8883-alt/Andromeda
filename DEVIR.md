# Andromeda · 22 Aralık 2026 · Antigravity (0.9.4)

Ege ile Türkçe konuş. Codex kotası düşükken devam sorumlusu Gemini. Aynı işi iki modele tekrar yaptırma. Bu dosya yerel projenin giriş noktası. Her çalışma sonunda yapılanı, testleri ve sıradaki işi buraya, kalıcı kararları KARARLAR.txt sonuna ekle. Sohbet geçmişini varsayma. Yalnız bu projeyle ilgili dosyalara dokun.

## Durum
- Etkin Windows proje klasörü `Andromeda-0.9`, sürüm **0.9.4**, Python 3.12, yerel port `18769`. Kardeş `Andromeda` (0.8), `18766` portu ve mevcut eski ZIP arşivleri korunur; kullanıcı kararıyla yeni sürümlerde yerelde ek ZIP biriktirilmez, her önemli sürüm temizlenip Türkçe notlarla GitHub'a (`egedemirci8883-alt/Andromeda`) kaydedilir (`v0.9.2`, `v0.9.3` ve `v0.9.4` yayımlandı). `.state`, kişisel ayarlar, erişim bilgileri, Ollama modelleri ve Open WebUI hafızasına dokunulmaz.
- Başlatıcı: `Andromeda.pyw` artık `andromeda.hybrid.VERSION` değerini dinamik denetler; Windows Başlat Menüsü kısayolu (`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Andromeda.lnk`) doğrudan `Andromeda-0.9\Andromeda.pyw` açar (Windows Arama'da "Andromeda" ile her zaman son sürüm).
- `andromeda/studio.py` ve `ui/studio.*`: proje, görev (alan, dosya sahipliği, yeniden çalışma/rework), bağımlılık, kabul koşulu, doğrulama, ortak hafıza, kısa mesaj protokolü (`wire.py`), worktree dal özeti, yerel paralel oturumlar (`session_start`/`session_end`) ve alana göre liderlik panosunu yönetir (`studio.py` alt süreç veya model çağırmaz).
- `andromeda/worktree.py` (0.9.2): yerel Git kök doğrulaması, özel dosya koruması, tek sahip kuralı, kirli alan koruması, ayrı `codex`/`gemini`/`integration` çalışma ağaçları ve test kapılı entegrasyon.
- `andromeda/sessions.py` (0.9.3): SQLite `BEGIN IMMEDIATE` kilitli `SessionManager`, eşzamanlı Codex/Gemini oturumları, kalp atışı, kirli dosyaları koruyan `LEASE_EXPIRED` kurtarma ve hata/ihlal yalıtımlı `run_parallel`.
- `andromeda/leadership.py` (0.9.4): uydurma skor olmadan %5 kota koruması, en az 3 yerel doğrulama sonucu (doğruluk -> ilk denemede başarı -> medyan süre), açık kaynaklı karşılaştırılabilir yayımlanan ölçütler ve aksi halde açık `unverified_default` dönüşümü + otomatik eş düzey `reviewer` eşleştirmesi.
- Doğrulama: **132 yerel test** geçti (`Andromeda.cmd test`, 6 yeni `test_leadership.py` testi dahil) ve `node --check ui/studio.js` geçti.

## Sıradaki aşama · 0.9.5
Kullanıcı devam dediğinde **0.9.5 · Çapraz inceleme ve kontrollü entegrasyon** katmanını geliştir (ardından 1.0 birleşik doğrulama).
- 0.9.5'te 0.9.4'ün atadığı eş düzey inceleyici (`reviewer != owner`) için yapılandırılmış çapraz inceleme kaydı (kabul koşulu + değişiklik özeti + onay/düzeltme kararı), inceleme onayı ve geçen test kapısı olmadan `integration` dalına birleştirme engeli ve geçici Git deposunda uçtan uca `worktree + sessions + leadership + cross-review + controlled integration` testleri eklenecek.
- Ana dala doğrudan birleştirme, otomatik ücretli çağrı, ek kredi veya kullanıcı onaysız dış servis kapalı kalacak. Yalnız gerekli dosyaları oku; kısa durum bildirimleri, görev kimlikleri ve değişiklik farkları kullan.

