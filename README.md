# Andromeda 1.6.0 · Sıfır İsraf 2.0 Motorlu Codex ve Gemini Mühendislik Merkezi

Andromeda 1.6, **Codex** ve **Gemini (Antigravity)** aboneliklerini ek ücretli API veya ek kredi olmadan, yerel **Proje Merkezi** (`127.0.0.1:18770`) üzerinden **Sıfır İsraf 2.0 Motoru** ve **Deterministik Güvenlik Kapıları (`Hardfence`)** ile birleştirir: doğal dille tek dalga 2 blok planlama, **Ego-Graph AST/Verilog İskelet Damıtıcısı**, **`Agentless` Fonksiyon-Seviyesi Onarım Dilimleme**, **Girinti-Toleranslı Cerrahi `=== PATCH ===` protokolü**, **Sıfır-Tokenlı `Slop-Gate` & `RTK` Test Damıtıcısı**, **Sabit Önek KV-Cache sıralaması**, **Öz-Kalibrasyonlu Token Tahmini**, ayrı **Git Worktree** alanları ve açık onaylı **`main`’e aktarım** sunar.

> Eski 0.1–0.8 dönemindeki Ollama/Qwen, NVIDIA, Cline ve OpenCode Free modülleri 1.0.0’da çıkarılmıştır (arşiv olarak `v0.9.5` etiketinde ve 0.8 klasöründe korunur).

## Temel Mimari
- **Yerel Proje Merkezi (`andromeda/studio.py`, `andromeda/panel.py`, `ui/studio.*`, `127.0.0.1:18770`):** Projeler, arşivleme, görev/ön koşul/model düzenleme, Genel Hafıza (`G1..`) + Proje Ortak Hafızası (`M1..`, düzenle/sil), canlı token ve inceleme tüketimi izleme, **Farkı gör**, **Klasörü aç** ve onaylı **`main`’e aktarım**.
- **Doğal Dil Planlayıcı (`andromeda/planner.py`):** Tek Türkçe/İngilizce açıklamayla yeni proje + temiz yerel Git deposu kurabilir (`mode='new'`) veya mevcut projeye çakışmasız yeni görevler ekleyebilir (`mode='append'`); en hafif sağlıklı modelle (`gemini-4-hydrogen-medium`) çalışır ve SHA-256 `digest` onayıyla uygulanır.
- **En Az Tokenlı Model ve İnceleme Seçimi (`andromeda/leadership.py`):** Görev zorluğu (`simple`/`standard`/`complex`) ve alanına göre en hafif yeterli Gemini modelini (`hydrogen-low` → `neon-high`) veya Codex eforunu (`low` → `high`) seçer; kalan kota `%25` altında otomatik düşürür (`quota_downshift`). Derin incelemede `select_review_profile` ile düşük tokenlı inceleme profili kullanılır.
- **Hızlı Mod vs Derin İnceleme + Birleşik Test Kapısı (`andromeda/orchestrator.py`, `andromeda/peer.py`, `andromeda/worktree.py`):**
  - **Hızlı Mod (varsayılan):** Sıfır ek inceleme tokenıyla yapı, dosya sahipliği ve test kapısı.
  - **Derin İnceleme:** Commit bazlı karşı model incelemesi, önizlemede `REVIEWER_QUOTA` denetimi ve en fazla 2 onaylı hedefli onarım turu.
  - **Çoklu Test Önayarları:** `unittest`, `pytest`, `py_compile`, `node_test`, `verilog` (`iverilog`+`vvp`) ve dil bağımsız `none`.
  - **Birleşik Test Kapısı (`integrate_pair_atomic`):** Birbirini `import` eden iki paralel onaylı dal izole geçici ağaçta birlikte sınanır; ana dala (`main`/`master`) yalnızca kullanıcı onaylı `promote` akışıyla aktarılır.
- **Sıfır İsraf 2.0 & Deterministik Güvenlik Kapıları (`andromeda/skeleton.py`, `andromeda/patcher.py`, `andromeda/hardfence.py`):** Ego-Graph komşuluk sıralamalı Python `ast` / Verilog `module` imza damıtıcısı (%80–95 sıkıştırma), `Agentless` tarzı fonksiyon-seviyesi onarım dilimlemesi (-%60–85 onarım girdisi), 3 aşamalı esnek girintili `<<< SEARCH ... === ... >>> REPLACE` cerrahi yama motoru (-%98,17 çıktı tokenı), sahte test geçirmeyi engelleyen sıfır-tokenlı `Slop-Gate` ve `RTK`/`pithio` tarzı test hata damıtıcısı.
- **MCP Sunucusu (`andromeda_mcp.py`):** Codex içinden `andromeda_status`, zorluk/alan destekli `andromeda_antigravity`, genel+proje hafızalı `andromeda_studio_summary` ve `andromeda_wire_post`.

## Çalıştırma ve Doğrulama (Windows · Python 3.12)
- Masaüstü arayüzü: `Andromeda.pyw` (veya Windows Arama’da **Andromeda**).
- Sistem sağlığı ve kota kontrolü: `Andromeda.cmd doctor`
- Çevrimdışı birim ve geçici Git depo testleri: `Andromeda.cmd test` (**86 test**)

## Ölçüm Raporları ve Kayıtlar
- [Andromeda 1.6.0 Literatür Taraması, Açık Kaynak Kaynakçası ve TitanDB 3’lü Veritabanı Karşılaştırması](RESEARCH-16.md)
- [PulsaFPGA 1.5.0 Sıfır İsraf Motoru ve RTL / FPGA 4’lü karşılaştırması (10 Verilog modülü, 239 simülasyon kontrolü)](PULSAFPGA-14.md)
- [RotaCold 1.3 karşılaştırması](ROTACOLD-13.md) · [KervanGrid 1.0 karşılaştırması (24 modül, 1.716 test)](KERVANGRID-10.md)
- [RasatNet 0.8 ölçümü](RASATNET-08.md) · [RasatNet 0.7 ölçümü](RASATNET.md) · [PazarLab 0.6 ölçümü](PAZARLAB-06.md) · [0.5 yönlendirme ölçümü](BENCHMARK.md)
- [Karar Defteri](KARARLAR.txt) · [Sürüm Geçmişi](CHANGELOG.md) · [Devir Özeti](DEVIR.md)
