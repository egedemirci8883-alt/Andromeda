# Andromeda · 22 Aralık 2026 · Antigravity (0.9.2)

Ege ile Türkçe konuş. Codex kotası düşükken devam sorumlusu Gemini. Aynı işi iki modele tekrar yaptırma. Bu dosya yerel projenin giriş noktası. Her çalışma sonunda yapılanı, testleri ve sıradaki işi buraya, kalıcı kararları KARARLAR.txt sonuna ekle. Sohbet geçmişini varsayma.

## Durum
- Etkin Windows proje klasörü Andromeda-0.9, sürüm 0.9.2, Python 3.12, yerel port 18769. Kardeş Andromeda klasöründeki 0.8, 18766 portu ve eski arşivler (Andromeda-0.9.1.zip dahil) korundu. .state, kişisel ayarlar, erişim bilgileri, Ollama modelleri ve Open WebUI hafızasına dokunulmadı.
- Kök ve GitHub doğrulaması yapıldı: Andromeda-0.9 ve üst klasörlerinde `.git` yok (üst klasör depoya alınmadı). GitHub `egedemirci8883-alt/Andromeda` deposu salt okunur denetlendi (`ADMIN` yetkisi doğrulandı, uzak yayın son sürümü `v0.5.0`). Yayın, push, force, silme veya ana dala birleştirme yapılmadı.
- Masaüstü Andromeda 0.9 kısayolu Andromeda.pyw ile açılır. andromeda/studio.py ve ui/studio.* proje, görev, bağımlılık, kabul koşulu, doğrulama, ortak hafıza, kısa mesaj protokolü (`andromeda/wire.py`) ve görev bazlı dosya sahipliği + deterministik worktree dal planını yönetiyor. Yerel SQLite kaydı .state/studio.db. `studio.py` alt süreç veya model çağırmaz.
- 0.9.2 ile `andromeda/worktree.py` eklendi: tam Git kök doğrulaması (`GIT_PARENT_REPO` reddi), özel dosya koruması (`.state`, `.env*`, `*.db`, `*.key`, `*.log`, `secrets.json` vb.), iki ajana ortak/örtüşen dosya atama engeli (`FILE_OWNERSHIP_CONFLICT`), kirli çalışma alanını koruma (`DIRTY_WORKTREE`), ayrı `andromeda/<run_id>/{codex,gemini,integration}` çalışma ağaçları, tekrarlanabilir (idempotent) hazırlık/entegrasyon ve çakışmada ya da test başarısızlığında `git merge --abort` ile duran test kapılı entegrasyon.
- andromeda_mcp.py, andromeda/codex_link.py ve duo.py mevcut 0.8 MCP uyumluluğunu korur.
- Doğrulama: 119 yerel test geçti (`Andromeda.cmd test`, gerçek geçici Git depolarında 10 yeni `test_worktree.py` testi dahil) ve `node --check ui/studio.js` geçti. Önceki RasatNet 1300/1300 sonucu 0.8'e aittir; önceki deneyleri yeniden üretme.

## Sıradaki aşama · 0.9.3
Kullanıcı devam dediğinde paralel oturumlar (0.9.3) katmanını geliştir; ardından 0.9.4 alana göre dönüşümlü liderlik ve 0.9.5 çapraz inceleme + kontrollü entegrasyon.
- 0.9.3'te `andromeda/worktree.py` üzerindeki ayrı Codex/Gemini çalışma ağaçlarıyla uyumlu, eşzamanlı oturum yaşam döngüsü, kilit/durum takibi, dosya sahipliği çakışma engeli ve oturum kapanışı/kurtarma testlerini geçici depoda sına. Otomatik ücretli çağrı veya kullanıcı onaysız yayın/ana dal birleştirmesi açma.
- Lider seçimi (0.9.4) karşılaştırılabilir yayımlanmış testler ve proje sonuçlarıyla yapılacak. Uydurma skor kullanma.
- Mevcut abonelikler dışında harcama istemiyoruz. Google ek kredileri kapalı tut, ücretli API, otomatik ödeme ve alternatif sağlayıcı kullanma. Kota veya izin belirsizse yerel işlemlerle sınırlı kal. Yalnız gerekli dosyaları oku. Kısa durum bildirimleri, görev kimlikleri ve değişiklik farkları kullan. Proje bilgilerini gereksiz yere dışarı gönderme.

