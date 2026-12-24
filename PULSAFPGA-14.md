# PulsaFPGA · Andromeda 1.4.1 RTL / FPGA 3’lü Karşılaştırması

25 Aralık 2026. Bu çalışma için sıfırdan tasarlanan **10 modüllü sentezlenebilir Verilog-2012 (FPGA DSP & Sensör İzleme)** çekirdeği **Andromeda 1.4.1 Paralel (Hızlı Mod)**, **Yalnız Codex (`low`)** ve **Yalnız Gemini (`Antigravity Neon Medium`)** ile birebir aynı şartname ve aynı modellerle canlı olarak üretildi ve tüm çıktılar **Icarus Verilog 12 (`iverilog -g2012` + `vvp`)** üzerinde 10 gizli, saat-vuruş doğruluğunda (cycle-accurate) Verilog testbench’iyle sınandı.

## 1. Kapsam (10 Sentezlenebilir FPGA RTL Modülü)
- **Blok A (Sinyal Ön Ucu & Algılama · 5 modül):** `sat_mac.v` (Q15 doyurmalı çarp-topla), `fir4_filter.v` (4-tap programlanabilir Q8 FIR filtresi), `iq_mag.v` (Alpha-Max + Beta-Min I/Q genlik kestirici), `cfar_detect.v` (11 hücreli CA-CFAR tepe algılayıcı), `ab_tracker.v` (2B sabit noktalı Alpha-Beta yörünge takipçisi).
- **Blok B (Telemetri, Çerçeveleme, Tampon & Üst Entegrasyon · 5 modül):** `crc16_ccitt.v` (akışkan CRC-16/CCITT-FALSE, `0x29B1`), `sync_fifo.v` (parametrik senkron dairesel FIFO), `priority_arbiter.v` (4 kanallı öncelik hakemi), `frame_packer.v` (CRC-16’lı 11 bayt telemetri paketleyici), `sensor_dsp_top.v` (Blok A + Blok B tüm boru hattını birleştiren üst modül).
- **Çapraz entegrasyon testi:** Andromeda 1.4.1 koşusunda **Gemini**’nin yazdığı `sensor_dsp_top.v`, aynı anda **Codex**’in paralel yazdığı 4 DSP modülünü (`fir4_filter`, `iq_mag`, `cfar_detect`, `ab_tracker`) çağırır ve uçtan uca gürültülü radar/sensör darbesi → algılama → yörünge güncelleme → CRC-16 telemetri çerçevesi simülasyonundan geçer.

---

## 2. Ana Karşılaştırma Tablosu

| Ölçüt | Andromeda 1.4.1 Paralel *(Codex Blok A ∥ Gemini Blok B)* | Yalnız Codex *(`low` · 10 modül)* | Yalnız Gemini *(`Neon Medium` · 10 modül)* |
|---|---:|---:|---:|
| **Derlenen Modül (`iverilog -g2012`)** | **10 / 10** | **10 / 10** | **10 / 10** |
| **Tam Geçen Modül (`vvp` simülasyon)** | **10 / 10** | **10 / 10** | **10 / 10** |
| **Saat-Vuruş Doğrulama Kontrolü** | **239 / 239 (%100)** | **239 / 239 (%100)** | **239 / 239 (%100)** |
| **Toplam Aktif Süre (sn)** | **99,64 sn** *(paralel 92,91 + git/iverilog 6,72)* | 120,66 sn | 116,27 sn |
| **Hız Farkı (Andromeda’ya göre)** | **En Hızlı (Referans)** | `%17,42` daha yavaş *(+21,02 sn)* | `%14,30` daha yavaş *(+16,62 sn)* |
| **Codex Toplam Token** | **15.465** *(önbellek 7.552)* | 18.792 *(önbellek 7.552)* | 0 |
| **Codex Net Token *(önbellek hariç)*** | **7.913** | 11.240 | 0 |
| **Codex Çıktı Tokenı** | **2.407** | 5.757 | 0 |
| **Gemini Toplam Token** | **32.073** *(girdi 18.478 · çıktı 13.595)* | 0 | 38.242 *(girdi 18.457 · çıktı 19.785)* |
| **Birleşik Ham Token *(Codex + Gemini)*** | 47.538 *(net 39.986 · çıktı 16.002)* | **18.792** *(net 11.240)* | 38.242 |
| **5 Saatlik / Haftalık Kota Etkisi** | Codex `-1 / 0` · Gemini `-1 / 0` | Codex `-1 / 0` · Gemini `0 / 0` | Codex `0 / 0` · Gemini `-2 / -1` |
| **Ek Ücret / API Maliyeti** | \$0 (`useG1Credits=False`) | \$0 | \$0 |

### Tasarruf Özeti (Andromeda 1.4.1 Paralel)
- **Süre:** Yalnız Codex’e göre **%17,42**, Yalnız Gemini’ye göre **%14,30 daha hızlı** (1.4.1’in *tek dalga · 2 dengeli blok* kuralıyla).
- **Codex Tokenı:** Yalnız Codex’e göre **%17,70 daha az toplam**, **%29,60 daha az net**, **%58,19 daha az çıktı tokenı**.
- **Gemini Tokenı & Kotası:** Yalnız Gemini’ye göre **%16,13 daha az toplam**, **%31,28 daha az çıktı tokenı** ve Gemini 5s/haftalık kota tüketimi **yarı yarıya düştü** (`-1/0` vs `-2/-1`).
- **Maliyet Dengesi:** Birleşik ham token (iki model toplamı) her iki modelin de kendi sistem bağlamını (`13k` Codex + `18,5k` Gemini) ve 10 KB ortak RTL sözleşmesini birer kez okuması nedeniyle tekil Codex’in `2,53` katıdır.

---

## 3. Modül Bazlı Simülasyon Sonuçları (`iverilog` + `vvp`)

| Modül | Gizli Kontrol Sayısı | Andromeda 1.4.1 | Yalnız Codex | Yalnız Gemini |
|---|---:|---:|---:|---:|
| `sat_mac` | 50 | 50/50 | 50/50 | 50/50 |
| `fir4_filter` | 38 | 38/38 | 38/38 | 38/38 |
| `iq_mag` | 35 | 35/35 | 35/35 | 35/35 |
| `cfar_detect` | 16 | 16/16 | 16/16 | 16/16 |
| `ab_tracker` | 22 | 22/22 | 22/22 | 22/22 |
| `crc16_ccitt` | 4 | 4/4 | 4/4 | 4/4 |
| `sync_fifo` | 37 | 37/37 | 37/37 | 37/37 |
| `priority_arbiter` | 7 | 7/7 | 7/7 | 7/7 |
| `frame_packer` | 19 | 19/19 | 19/19 | 19/19 |
| `sensor_dsp_top` *(uçtan uca)* | 11 | 11/11 | 11/11 | 11/11 |
| **Toplam** | **239** | **239/239** | **239/239** | **239/239** |

---

## 4. Ölçüm Yöntemi ve Şeffaflık Notu
- Üç yöntem de tek kör koşu olarak art arda çalıştırıldı; hiçbir model gizli testbench’leri veya diğer koşuların çıktısını görmedi.
- Andromeda 1.4.1 koşusunda `orchestrator.run_coordinated(..., review_mode="fast")` ile gerçek Git worktree yalıtımı, dosya sahipliği denetimi ve `iverilog -g2012` test kapısı (toplam `6,72 sn` ek yük dahil) kullanıldı.
- İlk otomatik puanlamada üç yöntemin tamamı `tb_fir4_filter.v` (3 kontrol) ve `tb_cfar_detect.v` (1 kontrol) üzerinde özdeş `235/239` verdi; incelemede sorunun üretilen RTL’de değil testbench’lerin reset sonrası `valid_in=0` bırakmamasından kaynaklanan 1 fazladan saat vuruşu olduğu doğrulandı. Yalnız o 2 testbench satırı düzeltilip **üretilen RTL dosyalarına hiç dokunulmadan** yeniden puanlandığında üç yöntem de **239/239** geçti.
- Tekrarlanabilir örnek RTL ve testbench dosyaları [examples/pulsa_fpga](examples/pulsa_fpga) dizinindedir.
