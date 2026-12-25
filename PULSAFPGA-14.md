# PulsaFPGA · Andromeda 1.5.0 Sıfır İsraf Motoru ve RTL / FPGA Karşılaştırması

25 Aralık 2026. Bu çalışma için sıfırdan tasarlanan **10 modüllü sentezlenebilir Verilog-2012 (FPGA DSP & Sensör İzleme)** çekirdeği **Andromeda 1.5.0 (Sıfır İsraf Motoru)**, **Andromeda 1.4.1**, **Yalnız Codex (`low`)** ve **Yalnız Gemini (`Antigravity Neon Medium`)** ile canlı olarak üretildi; ayrıca **1.5.0 Cerrahi Yama (`=== PATCH ===`)** onarım motoru canlı ölçüldü. Tüm çıktılar **Icarus Verilog 12 (`iverilog -g2012` + `vvp`)** üzerinde 10 gizli, saat-vuruş doğruluğunda (cycle-accurate) Verilog testbench’iyle sınandı.

## 1. Kapsam (10 Sentezlenebilir FPGA RTL Modülü)
- **Blok A (Sinyal Ön Ucu & Algılama · 5 modül):** `sat_mac.v` (Q15 doyurmalı çarp-topla), `fir4_filter.v` (4-tap programlanabilir Q8 FIR filtresi), `iq_mag.v` (Alpha-Max + Beta-Min I/Q genlik kestirici), `cfar_detect.v` (11 hücreli CA-CFAR tepe algılayıcı), `ab_tracker.v` (2B sabit noktalı Alpha-Beta yörünge takipçisi).
- **Blok B (Telemetri, Çerçeveleme, Tampon & Üst Entegrasyon · 5 modül):** `crc16_ccitt.v` (akışkan CRC-16/CCITT-FALSE, `0x29B1`), `sync_fifo.v` (parametrik senkron dairesel FIFO), `priority_arbiter.v` (4 kanallı öncelik hakemi), `frame_packer.v` (CRC-16’lı 11 bayt telemetri paketleyici), `sensor_dsp_top.v` (Blok A + Blok B tüm boru hattını birleştiren üst modül).

---

## 2. Ana 4’lü Karşılaştırma Tablosu (`1.5.0` vs `1.4.1` vs Tekil Modeller)

| Ölçüt | **Andromeda 1.5.0 *(Sıfır İsraf)*** | Andromeda 1.4.1 *(Paralel)* | Yalnız Codex *(`low` · 10 modül)* | Yalnız Gemini *(`Neon Medium` · 10 modül)* |
|---|---:|---:|---:|---:|
| **Derlenen & Tam Geçen Modül** | **10 / 10** | **10 / 10** | **10 / 10** | **10 / 10** |
| **Saat-Vuruş Kontrolü (`vvp`)** | **239 / 239 (%100)** | **239 / 239 (%100)** | **239 / 239 (%100)** | **239 / 239 (%100)** |
| **Toplam Aktif Süre (sn)** | **72,39 sn** *(paralel 66,42 + git/iverilog 5,95)* | 99,64 sn | 120,66 sn | 116,27 sn |
| **Hız Kazancı (`1.5.0` ile)** | **En Hızlı (`%95+` paralel denge)** | `1.5.0` **%27,35** daha hızlı | `1.5.0` **%40,00** daha hızlı | `1.5.0` **%37,74** daha hızlı |
| **Codex Toplam *(Net)* Token** | **15.486** *(net **7.934** · çıktı **2.426**)* | 15.465 *(net 7.913 · çıktı 2.407)* | 18.792 *(net 11.240 · çıktı 5.757)* | 0 |
| **Gemini Modeli** | **`Gemini Neon (Low)`** *(sözleşmeli seçim)* | `Gemini Neon (Medium)` | — | `Gemini Neon (Medium)` |
| **Gemini Toplam *(Çıktı)* Token** | **27.545** *(çıktı **9.067** · düşünme 4.933)* | 32.073 *(çıktı 13.595)* | 0 | 38.242 *(çıktı 19.785)* |
| **Birleşik Toplam *(Çıktı)* Token** | **43.031** *(net 35.479 · çıktı **11.493**)* | 47.538 *(net 39.986 · çıktı 16.002)* | **18.792** *(net 11.240 · çıktı 5.757)* | 38.242 *(çıktı 19.785)* |
| **Ek Ücret / API Maliyeti** | \$0 (`useG1Credits=False`) | \$0 | \$0 | \$0 |

---

## 3. Cerrahi Yama (`=== PATCH ===`) Onarım Ölçümü (Andromeda 1.5.0)

`rtl/sat_mac.v` reset bloğuna yerleştirilen gerçek 1 satırlık hata (`acc <= 32'sd1;`, `tb_sat_mac` `49/50`) üzerinde 1.5.0 `run_single_repair` canlı ölçüldü:

| Ölçüt | Eski Tam Dosya Yeniden Yazma *(5 dosya Blok A)* | **Andromeda 1.5.0 Cerrahi `=== PATCH ===` Onarımı** | Kazanç |
|---|---:|---:|---:|
| **Çıktı Tokenı** | `2.407` token | **`44` token** *(yalnız değişen satır)* | **-%98,17** |
| **Model Üretim Süresi** | `55,84 sn` | **`5,70 sn`** *(toplam git+`iverilog`+`vvp` dahil **10,34 sn**)* | **-%89,79** *(toplamda -%81,5)* |
| **Net Codex Tokenı** | `7.913` token | **`4.407` net token** *(girdi 11.915, önbellek 7.552)* | **-%44,31** |
| **Doğrulama (`tb_sat_mac`)** | `50 / 50` | **`50 / 50` (`MERGED`)** | Çalışan diğer satırlara hiç dokunmadı |

---

## 4. Andromeda 1.5.0 Sıfır İsraf Motorunun 3 Temel Yeniliği
1. **Sözleşme Farkındalıklı Düşük Düşünme Yönlendirmesi (`leadership.py` `has_contract=True`):** Projede net arayüz sözleşmesi (`Sözleşme`) bulunduğunda mimari zaten tanımlı olduğu için Gemini `Neon Medium` yerine `Neon Low` (test/statik dosyalarda `Hydrogen Low`) seçilir. Bu sayede `PulsaFPGA`’da Gemini süresi `88,5 sn → 62,3 sn`’ye indi (Codex’in `59,5 sn` süresiyle tam eşleşti) ve Gemini çıktı tokenı **%33,3** (Yalnız Gemini’ye göre **%54,2**) azaldı.
2. **Cerrahi `=== PATCH ===` Yama Motoru (`andromeda/patcher.py`):** Onarım ve mevcut dosya düzenlemelerinde tüm dosyayı baştan üretmek yerine `<<< SEARCH ... === ... >>> REPLACE` yaması uygulanır (`44` çıktı tokenı, `5,7 sn` model süresi).
3. **Sıfır Tokenlı AST & Verilog İskelet Damıtıcısı (`andromeda/skeleton.py`):** Python `ast` ve Verilog `module (...)` ayrıştırıcısıyla depodaki mevcut modüllerin iç gövdelerini atıp yalnız kesin fonksiyon/sınıf/port imzalarını (%80–95 sıkıştırma) çıkararak sonraki dalgalara otomatik ekler.

---

## 5. Şeffaflık Notu
- Tüm koşular gizli testbench’lere ve birbirlerinin çıktısına erişmeden tek kör tur olarak çalıştırıldı.
- İlk 1.4.1 puanlamasında testbench reset sonrası `valid_in=0` bırakılmamasından kaynaklanan 2 testbench satırı düzeltildi; üretilen hiçbir RTL dosyasına elle müdahale edilmedi. Tekrarlanabilir RTL ve testbench dosyaları [examples/pulsa_fpga](examples/pulsa_fpga) dizinindedir.
