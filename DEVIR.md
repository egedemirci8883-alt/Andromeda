# Andromeda · 22 Aralık 2026 · Antigravity (0.9.3)

Ege ile Türkçe konuş. Codex kotası düşükken devam sorumlusu Gemini. Aynı işi iki modele tekrar yaptırma. Bu dosya yerel projenin giriş noktası. Her çalışma sonunda yapılanı, testleri ve sıradaki işi buraya, kalıcı kararları KARARLAR.txt sonuna ekle. Sohbet geçmişini varsayma.

## Durum
- Etkin Windows proje klasörü Andromeda-0.9, sürüm 0.9.3, Python 3.12, yerel port 18769. Kardeş Andromeda klasöründeki 0.8, 18766 portu ve eski arşivler (`Andromeda-0.9.1.zip`, `Andromeda-0.9.2.zip` dahil) korundu. `.state`, kişisel ayarlar, erişim bilgileri, Ollama modelleri ve Open WebUI hafızasına dokunulmadı.
- Yayın durumu: Kullanıcı onayıyla `v0.9.2` gizlilik taramasından geçirilen `outputs/GitHub/Andromeda` deposundan `egedemirci8883-alt/Andromeda` (main + tag `v0.9.2` + Türkçe release notları) olarak yayımlandı. `0.9.3` henüz yerelde; kullanıcı istemeden GitHub'a push edilmeyecek.
- Masaüstü Andromeda 0.9 kısayolu `Andromeda.pyw` ile açılır. `andromeda/studio.py` ve `ui/studio.*` proje, görev, bağımlılık, kabul koşulu, doğrulama, ortak hafıza, kısa mesaj protokolü (`andromeda/wire.py`), görev bazlı dosya sahipliği, deterministik worktree dal planı ve yerel paralel oturum takibini (`session_start`/`session_end`) yönetiyor. `studio.py` alt süreç veya model çağırmaz.
- `andromeda/worktree.py` (0.9.2): tam Git kök doğrulaması, özel dosya engeli, tek sahip kuralı, kirli çalışma alanı koruması, ayrı `codex`/`gemini`/`integration` çalışma ağaçları ve test kapılı entegrasyon.
- `andromeda/sessions.py` (0.9.3): SQLite `BEGIN IMMEDIATE` kilitli `SessionManager` — aynı çalışmada Codex ve Gemini eşzamanlı paralel oturumları, ajan başına tek aktif kiralama (`AGENT_BUSY`), oturumlar arası ayrık dosya sahipliği, kalp atışı ve kirli dosyaları koruyan kira kurtarma (`LEASE_EXPIRED`), eşzamanlı iş parçacığı koşucusu (`run_parallel`), hata/ihlal yalıtımı ve isteğe bağlı test kapılı entegrasyon.
- Doğrulama: **126 yerel test** geçti (`Andromeda.cmd test`, 7 yeni `test_sessions.py` ve 10 `test_worktree.py` testi dahil) ve `node --check ui/studio.js` geçti. Önceki RasatNet 1300/1300 sonucu 0.8'e aittir; önceki deneyleri yeniden üretme.

## Sıradaki aşama · 0.9.4
Kullanıcı devam dediğinde **0.9.4 · Alana göre dönüşümlü liderlik** katmanını geliştir; ardından **0.9.5 · Çapraz inceleme ve kontrollü entegrasyon**.
- 0.9.4 lider seçimi yalnızca karşılaştırılabilir yayımlanmış ölçütler ve doğrulanmış yerel proje sonuçlarıyla (ilk denemede başarı, doğruluk, süre, kalan kota) yapılacak. Uydurma skor kullanma; ölçüm yoksa açıkça "doğrulanmadı / varsayılan" olarak işaretle.
- Mevcut abonelikler dışında harcama istemiyoruz. Google ek kredileri kapalı tut, ücretli API, otomatik ödeme ve alternatif sağlayıcı kullanma. Kota veya izin belirsizse yerel işlemlerle sınırlı kal. Yalnız gerekli dosyaları oku. Kısa durum bildirimleri, görev kimlikleri ve değişiklik farkları kullan. Proje bilgilerini gereksiz yere dışarı gönderme.

