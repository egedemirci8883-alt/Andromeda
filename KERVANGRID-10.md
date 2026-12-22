# KervanGrid · Andromeda 1.0 Canlı Karşılaştırma · 22 Aralık 2026

24 modüllü, 4 katmanlı mikro şebeke, batarya dağıtımı, çift taraflı piyasa takası, çift kayıtlı kuruş mutabakatı, radyal topoloji arıza izolasyonu ve SHA-256 denetim zinciri projesi (**KervanGrid**), aynı şartname ve aynı **1.716 gizli kontrol** (1.316 birim/sınır/özellik + 400 adet 100 günlük 96-slot stres simülasyonu) üzerinde üç yöntemle canlı ölçüldü.

- **Yalnız Codex:** `gpt-6.3-astra` (düşük akıl yürütme), tek oturum, 24 modül.
- **Yalnız Gemini:** Antigravity CLI `gemini-4-neon-medium` (`useG1Credits=False`), tek oturum, 24 modül.
- **Andromeda 1.0 Paralel:** `andromeda/orchestrator.py` — ayrı Git worktree’lerde eşzamanlı çalışma (`Gemini` 16 temel/fizik modülü ∥ `Codex` 8 kritik piyasa/dağıtım/simülasyon modülü) + çapraz inceleme + test kapılı entegrasyon.

| Ölçüt | Yalnız Codex | Yalnız Gemini | Andromeda 1.0 Paralel |
|---|---:|---:|---:|
| Gizli birim testi | 1.314 / 1.316 | 1.314 / 1.316 | 1.314 / 1.316 |
| 100 günlük stres testi | 400 / 400 | 400 / 400 | 400 / 400 |
| Toplam doğruluk | %99,88 | %99,88 | %99,88 |
| **Toplam süre (duvar saati)** | **239,14 sn** | **165,48 sn** | **136,95 sn** |
| ↳ Paralel üretim / Entegrasyon ek yükü | — | — | 133,06 sn / 3,88 sn |
| Codex girdi (önbellek dahil) | 17.220 | 0 | 13.786 |
| Codex önbellekli girdi | 7.552 | 0 | 7.552 |
| **Codex çıktı tokenı** | **11.646** | 0 | **5.020** |
| **Codex toplam token** | **28.866** | 0 | **18.806** |
| **Codex önbellek hariç net token** | **21.314** | 0 | **11.254** |
| Gemini girdi tokenı | 0 | 23.280 | 19.054 |
| Gemini çıktı tokenı | 0 | 30.553 | 22.743 |
| **Gemini toplam token** | 0 | **53.833** | **41.797** |
| **İki sağlayıcı toplam token** | **28.866** | **53.833** | **60.603** |
| Codex 5 saat / haftalık kota düşüşü | -3 puan / -1 puan | 0 / 0 | -1 puan / 0 puan |
| Gemini 5 saat / haftalık kota düşüşü | 0 / 0 | -1 puan / 0 puan | -2 puan / -2 puan |
| Ek ücret / ek kredi | $0 | $0 | $0 |

## Temel Bulgular
- **Gerçek hız kazancı:** Andromeda 0.8 sıralı çalıştığı için Yalnız Codex’ten %105 daha yavaştı. Andromeda 1.0’da gerçek paralel Git worktree çalıştırması duvar saati süresini Yalnız Codex’e göre **%42,73 kısalttı** (`239,14 sn → 136,95 sn`, 1,75× hız), Yalnız Gemini’ye göre de **%17,24 kısalttı** (`165,48 sn → 136,95 sn`). Worktree + çapraz inceleme + test kapısı toplam ek yükü yalnızca **3,88 sn (%2,8)**.
- **Codex kota ve token tasarrufu:** Andromeda 1.0, Yalnız Codex’e göre **%34,85 daha az toplam Codex tokenı**, **%47,20 daha az önbellek hariç net Codex tokenı** ve **%56,89 daha az Codex çıktı tokenı** harcadı. Plus 5 saatlik kota düşüşü 3 puandan 1 puana indi.
- **Toplam token maliyeti (eksi yönü):** İki sağlayıcıya ortak arayüz sözleşmesi gönderildiği ve Gemini çıktı tokenı daha yüksek olduğu için iki sağlayıcının birleşik ham token toplamı Yalnız Codex’e göre **%109,9 arttı** (`28.866 → 60.603`).
- **2 ortak başarısız test notu (`battery.full_clip`, `battery.min_clip`):** Üç bağımsız çalıştırmanın tamamı şartnamedeki en büyük `actual_w` banker yuvarlama kuralını harfiyen uyguladığı (`round_half_even(2*15*950, 60000) == 0 <= 0` → `actual_w=2`) için kâhin testin `actual_power_w == 0` varsayımıyla aynı iki noktada ayrıştı. Andromeda 1.0’ın test kapısı bu uyuşmazlığı gerçek zamanlı yakalayıp entegrasyon birleştirmesini otomatik geri aldı (`TEST_FAILED`, ana dal korunarak).
- **Sınır:** Tek büyük sentetik projede tek koşudur; küçük/orta tek dosyalı görevlere genellenmez.
