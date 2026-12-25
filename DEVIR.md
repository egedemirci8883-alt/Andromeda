# Andromeda · 25 Aralık 2026 · 1.5.0

Ege ile Türkçe konuş. Bu dosya yerel projenin giriş noktasıdır. Her çalışma sonunda yapılanı, testleri ve sıradaki işi buraya, kalıcı kararları `KARARLAR.txt` sonuna ekle. Sohbet geçmişini varsayma. Yalnız bu projeyle ilgili dosyalara dokun.

## Durum
- Etkin Windows proje klasörü `Andromeda-1.3`, sürüm **1.5.0**, Python 3.12, yerel port `18770`. Windows Arama kısayolu (`Andromeda`) doğrudan `1.5.0` sürümünü açar. Eski sürümler (`Andromeda` 0.8 port `18766` ve `Andromeda-0.9` 1.2.0 port `18769`) korunur. Yeni sürümlerde yerelde ek ZIP üretilmez; her önemli sürüm gizlilik taramasıyla GitHub’a (`egedemirci8883-alt/Andromeda`) kaydedilir (`v1.5.0` yayımlandı). `.state` ve kişisel oturum verilerine dokunulmaz.
- **1.5.0 Sıfır İsraf Motoru yenilikleri:**
  - **Sözleşme Farkındalıklı Düşük Düşünme Yönlendirmesi (`leadership.py`, `orchestrator.py`, `studio.py`):** Ortak hafızada `Sözleşme` bulunan görevlerde Gemini `Neon Medium` yerine `Neon Low` (test/statik/örnek veri dosyalarında `Hydrogen Low`) seçilir; `duo.py` `thinking_tokens` ve `cache_read_tokens` telemetrisini kaydeder ve sonekli modellerde çakışan `--effort` bayrağını bastırır.
  - **Cerrahi Yama (`=== PATCH ===`) Motoru (`andromeda/patcher.py`):** Onarım ve mevcut dosya güncellemelerinde tüm dosyayı baştan üretmek yerine `<<< SEARCH ... === ... >>> REPLACE` yaması uygular (canlı RTL onarımında **%98,17** daha az çıktı tokenı: `2.407 → 44` token, `55,8 sn → 5,7 sn`).
  - **Sıfır Tokenlı AST & Verilog İskelet Damıtıcısı (`andromeda/skeleton.py`):** Python `ast` ve Verilog `module (...)` ayrıştırıcısıyla mevcut modül gövdelerini %80–95 sıkıştırıp yalnız kesin imzaları sonraki dalgalara ekler.
- **Canlı Ölçümler:**
  - **[PulsaFPGA](PULSAFPGA-14.md) (10 Verilog modülü, 239 kontrol):** Andromeda 1.5.0 **239/239 (%100)** doğrulukla **72,39 sn**’de tamamladı — Yalnız Codex’ten **%40,00**, Yalnız Gemini’den **%37,74**, 1.4.1’den **%27,35 daha hızlı**; Cerrahi `PATCH` onarımı **44 çıktı tokenı / 10,34 sn** sürdü.
  - **[KervanGrid](KERVANGRID-10.md) (24 Python modülü, 1.716 test):** Yalnız Codex’ten **%42,73 daha hızlı**, **%34,85 daha az Codex tokenı**.

## Sıradaki adımlar
- Sistem hem yazılım (Python/JS) hem donanım (Verilog/FPGA, Icarus Verilog 12 kurulu) projelerinde üretime hazır.
- Mevcut abonelikler dışında harcama yok: Google ek kredileri kapalı, ücretli API, otomatik ödeme ve onaysız `main` birleştirmesi yasak.
