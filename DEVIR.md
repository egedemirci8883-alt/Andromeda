# Andromeda · 22 Aralık 2026 · Antigravity (0.9.5)

Ege ile Türkçe konuş. Codex kotası düşükken devam sorumlusu Gemini. Aynı işi iki modele tekrar yaptırma. Bu dosya yerel projenin giriş noktası. Her çalışma sonunda yapılanı, testleri ve sıradaki işi buraya, kalıcı kararları KARARLAR.txt sonuna ekle. Sohbet geçmişini varsayma. Yalnız bu projeyle ilgili dosyalara dokun.

## Durum
- Etkin Windows proje klasörü `Andromeda-0.9`, sürüm **0.9.5**, Python 3.12, yerel port `18769`. Kardeş `Andromeda` (0.8), `18766` portu ve mevcut eski ZIP arşivleri korunur; yeni sürümlerde yerelde ek ZIP biriktirilmez, her önemli sürüm temizlenip Türkçe notlarla GitHub'a (`egedemirci8883-alt/Andromeda`) kaydedilir (`v0.9.2`, `v0.9.3`, `v0.9.4`, `v0.9.5` yayımlandı). `.state`, kişisel ayarlar, erişim bilgileri, Ollama modelleri ve Open WebUI hafızasına dokunulmaz.
- Başlatıcı: `Andromeda.pyw` `andromeda.hybrid.VERSION` değerini dinamik denetler; Windows Başlat Menüsü kısayolu (`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Andromeda.lnk`) doğrudan `Andromeda-0.9\Andromeda.pyw` açar (Windows Arama'da "Andromeda" ile her zaman son sürüm).
- 0.9.x çekirdek katmanları tamamlandı ve uçtan uca bağlandı:
  - `andromeda/wire.py` (0.9.1): kısa görev mesajı protokolü (`REQ`/`READY`/`BLOCK`/`REVIEW`/`DONE`).
  - `andromeda/worktree.py` (0.9.2): yerel Git kök doğrulaması, özel dosya koruması, tek sahip kuralı, kirli alan koruması, ayrı `codex`/`gemini`/`integration` çalışma ağaçları ve test kapılı entegrasyon.
  - `andromeda/sessions.py` (0.9.3): SQLite `BEGIN IMMEDIATE` kilitli `SessionManager`, eşzamanlı Codex/Gemini oturumları, kalp atışı, kirli dosyaları koruyan `LEASE_EXPIRED` kurtarma ve hata/ihlal yalıtımlı `run_parallel`.
  - `andromeda/leadership.py` (0.9.4): uydurma skor olmadan %5 kota koruması, en az 3 yerel doğrulama sonucu (doğruluk → ilk denemede başarı → medyan süre), karşılaştırılabilir yayımlanan ölçütler, açık `unverified_default` dönüşümü ve otomatik eş düzey `reviewer` eşleştirmesi.
  - `andromeda/review.py` (0.9.5): `ReviewLedger`, kendi kendini onaylama yasağı (`SELF_REVIEW_FORBIDDEN`), commit SHA sabitleme (`STALE_REVIEW`), kompakt inceleme paketi (`build_review_packet`) ve çapraz onay + test kapılı `controlled_integrate`.
  - `andromeda/studio.py` & `ui/studio.*`: yerel SQLite proje merkezi (görev, bağımlılık, dosya sahipliği, paralel oturumlar, çapraz inceleme, liderlik panosu, iletişim, ortak hafıza — alt süreç/model çağırmaz).
- Doğrulama: **139 yerel test** (`Andromeda.cmd test` + `test_duo.py` kısmi kota testi) ve `node --check ui/studio.js` geçti. `bridge.binary()` artık Windows Store `OpenAI.Codex` güncellemelerini `winreg` ile dinamik bulur; canlı kota sorgusu iki sağlayıcı için doğrulandı.

## Sıradaki aşama · 1.0 hazırlığı
0.9.1–0.9.5 altyapısı tamamlandı. Kullanıcı devam dediğinde **Andromeda 1.0** için:
- İsteğe bağlı tek proje akışında (yerel çalışma alanı + proje merkezi) gerçek CLI/oturum köprüsü, iletişim token/bekleme süresi ölçüm özeti ve 1.0 kabul/regresyon kontrol listesini planla ve doğrula.
- Kullanıcı onayı olmadan ek ücretli servis, ek kredi, otomatik yayın veya ana dala doğrudan birleştirme açma. Yalnız gerekli dosyaları oku; kısa durum bildirimleri, görev kimlikleri ve değişiklik farkları kullan.

