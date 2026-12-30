# Andromeda · 30 Aralık 2026 · 1.6.0

Ege ile Türkçe konuş. Bu dosya yerel projenin giriş noktasıdır. Her çalışma sonunda yapılanı, testleri ve sıradaki işi buraya, kalıcı kararları `KARARLAR.txt` sonuna ekle. Sohbet geçmişini varsayma. Yalnız bu projeyle ilgili dosyalara dokun.

## Durum
- Etkin Windows proje klasörü `Andromeda-1.3`, sürüm **1.6.0**, Python 3.12, yerel port `18770` (`.state/agy.exe` yerel kopyası mevcut). Windows Arama kısayolu (`Andromeda`) doğrudan `1.6.0` sürümünü açar. Eski sürümler (`Andromeda` 0.8 port `18766` ve `Andromeda-0.9` 1.2.0 port `18769`) korunur. Yeni sürümlerde yerelde ek ZIP üretilmez; her önemli sürüm gizlilik taramasıyla GitHub’a (`egedemirci8883-alt/Andromeda`) kaydedilir (`v1.6.0` yayımlandı). `.state` ve kişisel oturum verilerine dokunulmaz.
- **1.6.0 Sıfır İsraf 2.0 & Deterministik Güvenlik Kapıları ([RESEARCH-16.md](RESEARCH-16.md)):**
  - **Sıfır-Tokenlı `Hardfence` (`andromeda/hardfence.py`):** AST tabanlı `Slop-Gate` (`@skip`, boş test, `except: pass` ve `assert` silme engeli), görünmez Unicode `Cf` temizliği ve `RTK`/`pithio` tarzı test hata damıtıcısı (`distill_test_output`).
  - **Ego-Graph `RepoMap` + `Agentless` Fonksiyon Dilimleme (`andromeda/skeleton.py`) + Esnek Girintili `PATCH` (`andromeda/patcher.py`):** 1-hop/2-hop `import` yakınlığıyla iskelet sıralaması, onarımda yalnız hatalı fonksiyonun tam gövdesini gönderip kardeşleri `# [AST]` imzasına indirme (%60–85 onarım girdi tasarrufu) ve 3 aşamalı göreli girinti (`dedent`) yaması.
  - **10 Denetim Yaması & CLI Modernizasyonu:** `bridge.run_codex` gizlilik filtresi + Codex `0.180` bayrakları (`--no-read-memories`, `--ignore-rules`, `--no-subagents`, `--effort`, `--reasoning-summary none`), `duo.py` `--json-schema` + `Helium`/`Carbon` modelleri, `worktree.py` `clean_env()` + `is_symlink()` + `prune_old_worktrees`, `orchestrator.py` Static-Prefix-First KV-cache + karşılıklı bağımlı birleşik onarım + 2. dalga `integration` sürekliliği + öz-kalibrasyonlu token tahmini (`estimate_run_tokens`).
- **Canlı Ölçümler:**
  - **[ChronoVCS Çift-Kör (Overfitting-Free)](RESEARCH-16.md) (10 Python modülü, Git benzeri SHA-256 Nesne Deposu + Delta Packfile + Myers `O(ND)` Diff + Criss-Cross 3-Way Merge, 16 gizli test — ayrı bağımsız sohbetlerce tasarlandı):** Andromeda 1.6.0 **16/16 (%100)** ilk kör turda **183,24 sn** — Yalnız Codex’ten (`323,89 sn`) **%43,43**, Yalnız Gemini’den (`295,09 sn`) **%37,91 daha hızlı**; her iki sağlayıcının 5 saatlik kota kaybını yarıya (`-%4 → -%2`) ve birleşik toplam tokenı bile Yalnız Gemini’nin **%10,51 altına** (`57.378` vs `64.119`) indirdi.
  - **[TitanDB](RESEARCH-16.md) (10 Python modülü, SQL + B+Tree + CRC32 WAL + MVCC, 9 gizli stres testi):** Andromeda **9/9 (%100)** ilk kör turda **220,91 sn** — Yalnız Codex’ten (`386,88 sn`) **%42,90**, Yalnız Gemini’den (`253,05 sn`) **%12,70 daha hızlı**; birleşik tokenda bile Yalnız Gemini’nin altında (`59.635` vs `61.822`).
  - **[PulsaFPGA](PULSAFPGA-14.md) (10 Verilog modülü, 239 kontrol):** **239/239 (%100)** **72,39 sn** (Yalnız Codex’ten **%40,00**, Yalnız Gemini’den **%37,74** daha hızlı; Cerrahi `PATCH` onarımı **44 çıktı tokenı / 10,34 sn**).
  - **[KervanGrid](KERVANGRID-10.md) (24 Python modülü, 1.716 test):** Yalnız Codex’ten **%42,73 daha hızlı**, **%34,85 daha az Codex tokenı**.

## Sıradaki adımlar
- **86/86** çevrimdışı birim/entegrasyon testi geçiyor; yazılım (Python/JS) ve donanım (Verilog/FPGA) projelerinde üretime hazır.
- Mevcut abonelikler dışında harcama yok: Google ek kredileri kapalı, ücretli API, otomatik ödeme ve onaysız `main` birleştirmesi yasak.
