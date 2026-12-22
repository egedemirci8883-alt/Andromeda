# Andromeda 1.1.0 · Codex ve Gemini Eş Düzey Mühendislik Merkezi

Andromeda 1.1, **Codex** ve **Gemini (Antigravity)** aboneliklerini ek ücretli API veya ek kredi olmadan, yerel **Proje Merkezi** üzerinden doğrudan **Önizle → Paralel Çalıştır**, canlı token/kota izleme, tüm projelerde paylaşılan **Genel Hafıza (`G1..`) + Proje Ortak Hafızası (`M1..`)**, ayrı **Git Worktree** alanları, **çapraz inceleme**, **test kapılı entegrasyon** ve **tek turlu hedefli onarım** ile yönetir.

> Eski 0.1–0.8 dönemindeki Ollama/Qwen, NVIDIA, Cline ve OpenCode Free modülleri 1.0.0’da çıkarılmıştır (arşiv olarak `v0.9.5` etiketinde korunur).

## Temel Mimari
- **Yerel Proje Merkezi (`andromeda/studio.py`, `ui/studio.*`, `127.0.0.1:18769`):** Projeler, arşivleme, görev düzenleme, iş alanları, dosya sahipliği, paralel oturumlar, çapraz inceleme kayıtları, ortak hafıza, kısa mesaj protokolü ve gerçek ölçüm özeti. Alt süreç veya otomatik ücretli model çağrısı yapmaz.
- **Kısa Mesaj Protokolü (`andromeda/wire.py`):** `T1 REQ M1 | açıklama` biçiminde `REQ`/`READY`/`BLOCK`/`REVIEW`/`DONE` kanonik mesajlar (en fazla 8 referans, 240 karakter).
- **Yerel Git Worktree Altyapısı (`andromeda/worktree.py`):** Tam Git kök doğrulaması, özel dosya engeli (`.state`, `.env*`, `*.db`, `*.key`, `*.log`), tek sahip kuralı, kirli çalışma alanı koruması, ayrı `andromeda/<run_id>/{codex,gemini,integration}` dalları; `main`/`master` dala doğrudan birleştirme yasaktır.
- **Paralel Oturumlar (`andromeda/sessions.py`):** SQLite `BEGIN IMMEDIATE` kilitli `SessionManager`, eşzamanlı Codex ve Gemini oturumları, kalp atışı, kirli dosyaları koruyan `LEASE_EXPIRED` kurtarma ve hata/ihlal yalıtımlı `run_parallel`.
- **Alana Göre Dönüşümlü Liderlik (`andromeda/leadership.py`):** Uydurma skor yok; `%5` altı kota koruması, ajan başına en az 3 yerel doğrulama sonucu (doğruluk → ilk denemede başarı → medyan süre), açık kaynaklı karşılaştırılabilir yayımlanan ölçütler ve aksi halde açık `Doğrulanmadı · varsayılan` dönüşümü + otomatik eş düzey inceleyici eşleştirmesi.
- **Çapraz İnceleme ve Kontrollü Entegrasyon (`andromeda/review.py`):** Kendi kendini onaylama yasağı (`SELF_REVIEW_FORBIDDEN`), kabul koşulu onayı, commit SHA sabitleme (`STALE_REVIEW`) ve test kapılı birleştirme (`controlled_integrate`).
- **Canlı Paralel Orkestratör (`andromeda/orchestrator.py`):** `Codex` (`bridge.py`) ve `Gemini` (`duo.py`, `useG1Credits=False`) çalışanlarını kendi worktree’lerinde eşzamanlı koşup çapraz inceleme + test kapısından geçirerek entegrasyon dalında birleştirir.

## Çalıştırma ve Doğrulama (Windows · Python 3.12)
- Masaüstü arayüzü: `Andromeda.pyw` (veya Windows Arama’da **Andromeda**).
- Sistem sağlığı ve kota kontrolü: `Andromeda.cmd doctor`
- Çevrimdışı birim ve geçici Git depo testleri: `Andromeda.cmd test` (50 test)

## Ölçüm Raporları
- [KervanGrid 1.0 canlı karşılaştırması (24 modül, 1.716 test)](KERVANGRID-10.md)
- [RasatNet 0.8 ölçümü](RASATNET-08.md) · [RasatNet 0.7 ölçümü](RASATNET.md) · [PazarLab 0.6 ölçümü](PAZARLAB-06.md) · [0.5 yönlendirme ölçümü](BENCHMARK.md)
- [Karar Defteri](KARARLAR.txt) · [Sürüm Geçmişi](CHANGELOG.md) · [Devir Özeti](DEVIR.md)
