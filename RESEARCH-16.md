# Andromeda 1.6.0 · Literatür Taraması, Açık Kaynak İncelemesi ve Sıfır İsraf 2.0 Mühendislik Raporu

**Tarih:** 30 Aralık 2026 · **Sürüm:** `1.6.0`

Bu belge, **Andromeda 1.6.0** geliştirilirken taranan **2024–2026 akademik makaleleri**, incelenen **GitHub açık kaynak kodlu çok ajanlı orkestrasyon ve token optimizasyon projelerini**, kod tabanında yakalanıp kapatılan **10 güvenlik/mantık/token açığını** ve uygulanan **Sıfır İsraf 2.0 (Zero-Waste 2.0)** yöntemlerini tüm kaynakçasıyla kayıt altına alır.

---

## 1. Akademik Literatür Kaynakçası ve Andromeda’ya Aktarılan Yöntemler

| Makale / Kaynak | Temel Bilimsel Bulgu | Andromeda 1.6.0’da Nasıl Uygulandı? |
|---|---|---|
| **Agentless** · Xia et al. *(UIUC, `arXiv:2407.01489`)* — *"Demystifying LLM-based Software Engineering Agents"* | 15–25 turlu otonom araç döngüsü (`tool-loop`) her adımda tüm geçmişi yeniden gönderdiği için karesel (`O(N²)`) token harcar. Bunun yerine **Hiyerarşik Konumlandırma (Dosya → AST İskeleti → Hatalı Fonksiyon) → Cerrahi Yama → Deterministik Test** hattı SWE-bench’te maliyeti 5–10 kat düşürür. | `andromeda/skeleton.py` içine `slice_for_repair()` eklendi. Hedefli onarımda (`run_single_repair`) 32 KB tam dosya gövdesi göndermek yerine, hata izinde (`traceback`) adı veya satır numarası geçen fonksiyon/sınıflar tam gövdeyle korunur; aynı dosyadaki dokunulmamış diğer fonksiyonlar ve kardeş dosyalar 1 satırlık AST imzasına (`# [unchanged AST signature]`) indirgenir (**onarım girdi tokenında %60–85 tasarruf**). |
| **RepoGraph** *(Ouyang et al., `arXiv:2410.14684`)* & **LocAgent** *(`arXiv:2503.09089` / `arXiv:2510.01003`)* | Depo haritasını alfabetik dosya sırasıyla vermek bütçeyi ilgisiz yardımcı modüllerle doldurur. Hedef dosyanın **1-hop / 2-hop bağımlılık alt-grafiğini (Ego-Graph)** çıkarmak token sayısını artırmadan isabeti +%30 yükseltir. | `andromeda/skeleton.py` içindeki `distill_repo_skeletons()` alfabetik kesme yerine Python `ast` (`import`/`from`), JS/TS (`import`/`require`) ve Verilog modül örnekleme bağlantılarını çözerek **1. derece komşu → 2. derece komşu → aynı alt-paket → diğer dosyalar** önceliğiyle sıralama yapar. |
| **AdaEdit** & **Diff-XYZ** *(`arXiv` / ACL *"To Diff or Not to Diff?"*)* | Çok ajanlı ortamlarda satır numaralı `Unified Diff` (`@@ -l,s +l,s @@`) satır kayması ve sayı halüsinasyonu yüzünden sık patlar ve pahalı yeniden deneme döngüsü doğurur. İçerik-adresli `Search/Replace` çok daha güvenilirdir; en büyük zayıflığı olan boşluk/girinti kayması ise **göreli girinti (relative indentation)** eşleştirmesiyle çözülür. | `andromeda/patcher.py` içindeki `apply_hunks()` motoruna **3. Aşama Göreli Girinti Eşleştirmesi (`textwrap.dedent` + otomatik yeniden girintileme)** eklendi. Model `<<< SEARCH` bloğunu 8 boşluk yerine 0 boşlukla üretse bile blok dosyada tekilse (`len == 1`) hedef girintiye otomatik hizalanır; birden çok eşleşmede güvenli biçimde `AMBIGUOUS_PATCH` fırlatır. |
| **Chain of Draft (CoD)** *(`arXiv:2502.18600`)*, **TALE** *(ACL / `arXiv:2412.18547`)* & **OverThink** *(`arXiv:2502.02542`)* | Akıl yürüten modeller (`GPT-6.3`, `Gemini 4 Neon`) sözleşmesi net görevlerde bile "overthinking" (aşırı iç düşünme) eğilimi gösterir; ayrıca istemdeki gereksiz araç/MCP/hafıza gürültüsü düşünme tokenlarını katlar. | `bridge.py` üzerinde Codex CLI `0.180` yalıtım bayrakları (`--no-read-memories`, `--ignore-rules`, `--no-subagents`, `--reasoning-summary none`), `duo.py` üzerinde `--json-schema` ve `leadership.py` üzerinde sözleşme farkındalıklı düşük düşünme yönlendirmesi (`Neon Low` / `Hydrogen Low` / `Helium` / `Carbon`) birleştirildi. |
| **AgentPrune** *(ICLR)* & **AgentDropout** *(2025)* | Çok ajanlı sistemlerde ajanlar arası serbest doğal dil tartışmaları toplam tokenın %40’ından fazlasını tüketir. İletişim grafiğini ortak sözleşme + deterministik doğrulama düzeyine budamak doğruluk kaybı olmadan maliyeti düşürür. | Varsayılan **Hızlı Mod** (`0` inceleme tokenı) yeni sıfır-tokenlı `hardfence.py` (`Slop-Gate`) ile güçlendirildi; ajanlar birbirine sohbet mesajı yazmadan yalnız ortak `Sözleşme` ve AST iskeleti üzerinden paralel çalışır. |
| **"Token Reduction $\neq$ Cost Reduction"** *(`arXiv:2607.12161`)* & **AgentDiet** *(2025)* | İstem başındaki sabit metni her çağrıda değiştirmek sağlayıcının **KV Prefix Cache** (%50–90 önbellek indirimi) mekanizmasını bozar; aşırı kırpma yüzünden doğan tek bir ek onarım turu ise tüm küçük tasarrufları siler. | `andromeda/orchestrator.py` hem ilk paralel koşuda hem hedefli onarımda bayt-bayt aynı **`_STATIC_PREFIX_HEADER` → `Ortak Hafıza (G*/M*)` → `İskelet` → `Değişken Görev/Hata`** sırasına (Static-Prefix-First) geçirildi. *Bu nedenle 2 GB PyTorch gerektiren ve kod sözdizimini bozma riski taşıyan `LLMLingua-2` bilinçli olarak reddedildi.* |

---

## 2. İncelenen GitHub Açık Kaynak Projeleri ve Alınan Mekanizmalar

| Açık Kaynak GitHub Projesi | İncelenen Mimari Fikir | Andromeda 1.6.0’da Geliştirilen Karşılık |
|---|---|---|
| [`mikaozhao-dot/hardfence`](https://github.com/mikaozhao-dot/hardfence) *(Saf Python stdlib · 0 token güvenlik kapıları)* | Ajanların testi gerçekten çözmek yerine `@skip` ekleyerek, `assert` silerek veya `except: pass` yazarak test kapısını kandırmasını (`slop-gate`) ve görünmez Unicode etiketleriyle (`U+E0000..U+E007F`) istem enjeksiyonunu sıfır tokenla engelleme. | Yeni **`andromeda/hardfence.py`** modülü yazıldı: `check_slop_gate()` Python `ast` ve regex analiziyle yeni eklenen `@unittest.skip` / `pytest.mark.skip` / `it.skip`, boş `def test_*(): pass`, yutucu `except: pass` ve onarımda **>%35 `assert` silme** girişimlerini `SLOP_DETECTED` ile anında reddeder; `strip_invisible_tags()` tüm `Cf` görünmez karakterleri temizler. |
| [`rtk-ai/rtk`](https://github.com/rtk-ai/rtk) *(Rust Token Killer)* & [`allenjoseph05/pithio`](https://github.com/allenjoseph05/pithio) | Test ve derleyici çıktılarını model okumadan önce yerelde filtreleyip geçen test gürültüsünü silmek (hem %44–90 girdi tasarrufu sağlar hem modelin kök hataya odaklanmasını artırır). | `hardfence.distill_test_output()` eklendi ve `worktree.py` içindeki tüm test kapılarına (`integrate_branch`, `integrate_pair_atomic`, `promote_to_main`) bağlandı. Eski kör `combined[-600:]` kesmesi kaldırıldı; 60+ geçen `... ok` satırı atılıp yalnız `FAIL`/`ERROR` başlığı, `Traceback` ve kök `AssertionError` korunur. |
| [`fubak/ultraswarm`](https://github.com/fubak/ultraswarm) *(`v3.6.0` · Çoklu CLI Worktree Orkestratörü)* | SQLite içinde her `(CLI, model, efor)` çiftinin gerçek ölçülen token ortalamasını tutup sonraki koşular öncesinde kendi kendini kalibre eden (`route_calibration`) dürüst token tahmini sunma. | `orchestrator.estimate_run_tokens()` ve onay penceresi (`ui/studio.js`) güncellendi: projedeki geçmiş gerçek koşu telemetrisinden `(ajan, model)` bazlı hareketli ortalama hesaplanarak koşu başlamadan önce **`Tahmini tüketim: ~X token (yerel geçmişten kalibre / taban tahmin)`** gösterilir. |
| [`supernovae/SwarmOS`](https://github.com/supernovae/SwarmOS) & [`mkrn/spaceguard`](https://github.com/mkrn/spaceguard) | Sözleşme güdümlü paralel Git worktree orkestrasyonunda tamamlanan eski worktree kopyalarının diski şişirmesini önlemek için otomatik emekliye ayırma (`prune`). | `worktree.prune_old_worktrees()` eklendi: kirli (kaydedilmemiş) dosyalara asla dokunmadan, tamamlanmış koşularda son 3 koşu dışındaki temiz worktree dizinlerini `git worktree remove` + `git worktree prune` ile otomatik temizler. |
| [`Aider-AI/aider`](https://github.com/Aider-AI/aider) & [`OpenAutoCoder/Agentless`](https://github.com/OpenAutoCoder/Agentless) | AST tabanlı depo haritası (`RepoMap`) ve cerrahi arama-değiştirme yamaları. | `skeleton.py` (Ego-Graph + Fault Slicing) ve `patcher.py` (3 aşamalı esnek girintili yama motoru) olarak saf Python 3.12 standart kütüphanesiyle birleştirildi. |
| [`toon-format/toon`](https://github.com/toon-format/toon) *(Token-Oriented Object Notation)* | Tekrarlayan nesne listelerini JSON anahtar tekrarı yerine `tablo[N]{alanlar}:` başlığıyla kompakt aktarma. | `planner.py` (`mode='append'`) içinde mevcut aktif görev ve dosya sahipliği tablosunu planlayıcı modele en az girdi tokenıyla iletmek için kullanıldı (çıktıda ise güvenli ayrıştırma için JSON + `--json-schema` korundu). |

---

## 3. Kod Denetiminde Bulunup 1.6.0’da Kapatılan 10 Açık ve Hata

1. **Karşılıklı Bağımlı (`import`) Paralel Dallarda Onarım Kilitlenmesi (`orchestrator.py`):**
   - *Eski Hata:* İki paralel dal birbirini `import` ettiğinde ve `integrate_pair_atomic` testte kaldığında hiçbir dal `integration`’a alınmıyor, onarım (`run_single_repair`) ise tek dalı tek başına birleştirmeye çalıştığı için doğru yamada bile `ImportError` alıyordu; ayrıca hata metni olarak gerçek birleşik hata yerine tekil `ImportError` gidiyordu.
   - *Çözüm:* `repair_targets` artık `combo["output_tail"]` (gerçek birleşik hata) ve `peer_branch`/`peer_files` bilgisini taşır; `run_single_repair` tekil birleştirme `TEST_FAILED` dönerse kardeş dalla birlikte `integrate_pair_atomic` çalıştırarak iki dalı atomik olarak birleştirir.
2. **2. Dalga Görevlerin 1. Dalga Çıktısını Görmemesi (`orchestrator.py`):**
   - *Eski Hata:* Kullanıcı 1. dalga sonrası elle `main’e aktar` yapmadıysa 2. dalga yeni worktree’leri hâlâ boş `main` dalından açıyordu.
   - *Çözüm:* `build_project_plan` projede henüz `main`’e aktarılmamış başarılı (`MERGED`) bir `integration_branch` varsa otomatik olarak onun üzerine inşa eder ve AST iskeletlerini oradan okur (`main` dalı yine onaysız değiştirilmez).
3. **Codex Çağrılarında Eksik Gizlilik/Sır Filtresi (`bridge.py`):**
   - *Eski Açık:* `SENSITIVE` / `PRIVATE` parola, anahtar ve yerel kullanıcı yolu taraması yalnız Gemini (`duo.ask`) tarafında vardı; `bridge.run_codex` kontrolsüz geçiyordu.
   - *Çözüm:* `bridge.validate_codex_prompt()` eklenerek her iki sağlayıcıda %100 aynı gizlilik kilidi zorunlu kılındı.
4. **Test Kapısında `os.environ` Sızıntısı ve Sembolik Bağlantı (`worktree.py`):**
   - *Eski Açık:* Test alt süreçlerine tüm `os.environ` aktarılıyordu.
   - *Çözüm:* Tüm test kapıları `bridge.clean_env()` beyaz listesine geçirildi ve `commit_worktree` içine `is_symlink()` engeli eklendi.
5. **`py_compile` Test Önayarının `__pycache__` Üretip `DIRTY_WORKTREE` Tetiklemesi (`orchestrator.py`):**
   - *Çözüm:* Diskte `.pyc` bırakan `py_compile.compile` yerine tamamen bellek içi `ast.parse` doğrulamasına geçildi.
6. **Codex CLI `0.180.0` Eskiyen `-c` Bayrakları ve Hafıza Sızıntısı (`bridge.py`):**
   - *Çözüm:* Eskiyen `-c` bayrakları `--web-search disabled` ve `--effort` ile değiştirildi; `--no-read-memories`, `--ignore-rules`, `--no-subagents`, `--reasoning-summary none` ve `--output-schema` desteği eklendi.
7. **Antigravity CLI `1.6.4` `--json-schema` ve Yeni `Helium` / `Carbon` Modelleri (`duo.py`, `leadership.py`, `ui/studio.js`):**
   - *Çözüm:* `duo.arguments` ve `duo.ask` içine `--json-schema` eklendi; `Gemini Helium (Low/Medium/High)` ve `Gemini Carbon (Low/Medium/High)` model seçenekleri sisteme tanıtıldı; `.state/agy.exe` doğrudan aktif çalışma dizinine kopyalandı.
8. **Planlayıcıda `has_contract` Tutarsızlığı (`planner.py`):**
   - *Çözüm:* `parse_plan_json` artık taslakta `Sözleşme` bulunduğunda `select_model_profile(..., has_contract=True)` çağırarak önizleme ile çalışma anı model seçimini birebir eşitler.
9. **Onarım ve Proje Özetinde `thinking_tokens` Kaybı (`panel.py`, `studio.py`, `ui/studio.js`):**
   - *Çözüm:* Onarım turlarındaki `thinking_tokens` birikimli toplama dahil edildi ve proje toplam canlı tüketim bandına yansıtıldı.
10. **Eski Worktree Klasörlerinin Diskte Birikmesi (`worktree.py`, `orchestrator.py`):**
    - *Çözüm:* `prune_old_worktrees(keep_last=3)` ile yalnız temiz eski koşu ağaçları otomatik temizlenir, kirli çalışma alanları asla silinmez.

---

## 4. Canlı Zorlu Sistem Testi: `TitanDB` (10 Modüllü İlişkisel SQL + B+Tree + CRC32 WAL + MVCC Motoru)

Üç yaklaşım (**Andromeda**, **Yalnız Gemini `Antigravity Neon Medium`**, **Yalnız Codex `low`**) sıfırdan 11 dosyalık (`~2.500–3.030` satır) saf Python 3.12 ilişkisel veritabanı çekirdeği üzerinde 9 gizli stres testiyle (ikili CRC32 bozulma yakalama, 400 anahtarlı B+Tree `split`/`borrow`/`merge`, elektrik kesintisi WAL kırpılma kurtarması, MVCC *First-Committer-Wins* `ConflictError`, `EXPLAIN` maliyet tabanlı `IndexScan` seçimi, `INNER`/`LEFT JOIN` + `GROUP BY` + `HAVING` ve diskten yeniden açılış kurtarması) tek kör turda ölçüldü:

| Ölçüt | **Andromeda *(Paralel)*** | Yalnız Gemini *(Antigravity `Neon Medium`)* | Yalnız Codex *(`low`)* |
|---|---:|---:|---:|
| **Gizli Stres Testi (İlk Kör Tur)** | **9 / 9 (%100)** *(0 onarım)* | **9 / 9 (%100)** | **9 / 9 (%100)** |
| **Toplam Aktif Süre** | **220,91 sn** *(3 dk 41 sn)* | 253,05 sn *(4 dk 13 sn)* | 386,88 sn *(6 dk 27 sn)* |
| **Hız Kazancı** | **En Hızlı** | Andromeda **%12,70** daha hızlı | Andromeda **%42,90** daha hızlı |
| **Üretilen Kod Hacmi** | 11 dosya · `2.847` satır | 11 dosya · `3.030` satır | 11 dosya · `2.487` satır |
| **Codex Tokenı** | **23.348** *(net **15.924** · çıktı **10.303**)* | 0 | 32.039 *(net 24.615 · çıktı 19.092)* |
| **Gemini Modeli & Tokenı** | **`Neon Low` · 36.287** *(düşünme **4.145** · çıktı **18.318**)* | `Neon Medium` · 61.822 *(düşünme 15.211 · çıktı 43.977)* | 0 |
| **Birleşik Toplam *(Çıktı)* Token** | **59.635** *(çıktı **28.621**)* | 61.822 *(çıktı 43.977)* | **32.039** *(çıktı 19.092)* |
| **Ölçülen 5 Saatlik Kota Etkisi** | Codex **-%3** · Gemini **-%1** | Gemini **-%2** | Codex **-%4** *(haftalık -%1)* |
| **Ek Ücret / Kredi** | **$0** (`useG1Credits=False`) | $0 | $0 |

---

## 5. Çift-Kör (Double-Blind · Overfitting-Free) Bağımsız Doğrulama: `ChronoVCS` (10 Modül · 16 Gizli Stres Testi)

*"Aynı geliştirici sohbetin hem sistemi kodlayıp hem test yazması aşırı uyuma (overfitting) yol açabilir"* eleştirisini bilimsel olarak sıfırlamak için **üç katmanlı temiz oda (clean-room) protokolü** uygulandı:
1. **Bağımsız Sohbet #1 (Şartname Tasarımcısı · Sıfır Geçmiş):** Andromeda kaynak kodlarını ve geliştirici sohbetini hiç görmeden konuyu kendi seçti (**`ChronoVCS`** — SHA-256 içerik adresli nesne deposu, varint ikili delta + packfile zinciri, Myers `O(ND)` satır farkı, bulanık unified patch uygulayıcı ve *criss-cross* sanal ortak ata tabanlı 3-yollu birleştirme motoru) ve `TASK_SPEC.md` (12.050 karakter, 10 modül) şartnamesini yazdı.
2. **Bağımsız Sohbet #2 (Gizli Test Yazarı · Ayrı Sıfır Geçmişli Oturum):** Ne Andromeda’yı ne de 1. sohbetin iç düşüncelerini görmeden, yalnızca `TASK_SPEC.md` üzerinden 16 adet hasmane (`adversarial`) birim ve entegrasyon testi (`hidden_eval_tests.py`) hazırladı.
3. **Yalıtımlı Aday Oturumları:** Geliştirici sohbet şartnameyi ve testleri hiç okumadan, **Andromeda 1.6.0**, **Yalnız Gemini (`Antigravity Neon Medium`)** ve **Yalnız Codex (`low`)** sıfır hafızalı tek kullanımlık CLI oturumlarında (`--ephemeral --no-read-memories --ignore-rules` / izole `-p`) çalıştırılıp el değmeden puanlandı:

| Ölçüt | **Andromeda 1.6.0 *(Paralel · Sıfır İsraf 2.0)*** | Yalnız Gemini *(Antigravity `Neon Medium`)* | Yalnız Codex *(`low` · ephemeral)* |
|---|---:|---:|---:|
| **Çift-Kör Gizli Test (İlk Kör Tur)** | **16 / 16 (%100)** *(0 onarım)* | **16 / 16 (%100)** | **16 / 16 (%100)** |
| **Toplam Aktif Süre** | **183,24 sn** *(3 dk 03 sn)* | 295,09 sn *(4 dk 55 sn)* | 323,89 sn *(5 dk 24 sn)* |
| **Hız Kazancı (`Andromeda 1.6.0`)** | **En Hızlı** | **%37,91 daha hızlı** *(-1 dk 52 sn)* | **%43,43 daha hızlı** *(-2 dk 21 sn)* |
| **Üretilen Kod Hacmi** | 10 dosya · `1.999` satır | 10 dosya · `2.058` satır | 10 dosya · `2.624` satır |
| **Codex Duvar Süresi & Tokenı** | `150,92 sn` · **19.338** *(net **12.682** · çıktı **7.160**)* | 0 | `323,89 sn` · 27.967 *(net 21.311 · çıktı 15.950)* |
| **Gemini Modeli, Süre & Tokenı** | **`Neon Low` · `105,30 sn` · 38.040** *(düşünme **9.107** · çıktı **19.301**)* | `Neon Medium` · `295,09 sn` · 64.119 *(düşünme 24.767 · çıktı 45.532)* | 0 |
| **Birleşik Toplam *(Net / Çıktı)* Token** | **57.378** *(net **50.722** · çıktı **26.461**)* | 64.119 *(çıktı 45.532)* | **27.967** *(net 21.311 · çıktı 15.950)* |
| **5 Saatlik *(Haftalık)* Kota Etkisi** | Codex **-%2 *(0)*** · Gemini **-%2 *( -%1 )*** | Gemini **-%4 *(0)*** | Codex **-%4 *(-%1)*** |
| **Koşu Öncesi Token Tahmin İsabeti** | Tahmin `50.099` vs Net `50.722` (**%98,77 isabet**) | — | — |

### Çift-Kör Deneyin Kanıtladığı 3 Temel Sonuç
1. **Sıfır Overfitting Kanıtı:** Geliştirici sohbetin hiç görmediği bir alanda ve iki ayrı bağımsız sohbetin yazdığı şartname/test paketinde dahi Andromeda 1.6.0 ilk kör denemede **16/16 (%100)** tam puan aldı.
2. **Çift Taraflı Kota ve Token Tasarrufu:** Andromeda 1.6.0, Yalnız Codex’e göre **%30,85 daha az toplam Codex tokenı** (**%40,49 daha az net**, **%55,11 daha az çıktı tokenı**) ve Yalnız Gemini’ye göre **%40,67 daha az Gemini tokenı** (**%63,23 daha az düşünme**, **%57,61 daha az çıktı tokenı**) tüketti; her iki sağlayıcıda da 5 saatlik kota düşüşünü **`-%4`’ten `-%2`’ye (yarı yarıya)** indirdi.
3. **Birleşik Tokenda Tekil Gemini’nin Altına İnme:** İki farklı ajanın paralel çalışmasına rağmen Andromeda 1.6.0’ın toplam birleşik tüketimi (`57.378` token, `26.461` çıktı), tek başına çalışan Yalnız Gemini’den (`64.119` token, `45.532` çıktı) **%10,51 daha düşük** gerçekleşti.

---

## 6. Andromeda 1.7.0 Tamamlayıcı Paket: Çift Kota Havuzu, Hafıza Diyeti, C/C++ İskeleti ve Token Otopsisi

Araştırma ve açık kaynak taramasında belirlenen kalan 5 mühendislik katmanı `1.7.0` sürümünde devreye alındı:
1. **Antigravity 2. Abonelik Havuzu (`3P · Claude Sonnet/Opus 5.5`) ve Otomatik Yedekleme (`duo.py`, `leadership.py`, `panel.py`):** `useG1Credits=False` kilidiyle sıfır ek ücretli çalışan 2. Antigravity havuzu (`Claude and GPT models`) canlı izlenir; Gemini 5 saatlik kotası `%5` altına indiğinde sistem durmak yerine otomatik `claude-sonnet-5-5-low`/`medium` havuzuna geçer (`pool_failover=True`).
2. **Alan ve Dil Duyarlı Hafıza Diyeti + Büyük Sözleşme Dilimleme (`compact.py` — `nadimtuhin/claude-token-optimizer` & `arXiv:2502.02542` *OverThink*):** `[frontend]`, `[verilog]`, `[c/c++]`, `[python]` etiketli kurallar ilgisiz görevlere gönderilmez; `>4,5 KB` sözleşmelerde karşı ajanın uzun iç açıklamaları imzalar korunarak budanır.
3. **Gömülü C / C++ / Rust / Go İskelet Damıtıcısı + `#include` Ego-Graph + `AdaEdit` `<40` Satır Eşiği (`skeleton.py`, `orchestrator.py`):** Donanım/gömülü C/C++ projeleri için `typedef/struct/enum/#define` ve fonksiyon prototipi damıtıcısı eklendi; `<40` satırlık küçük dosyalarda `SEARCH` çapa maliyeti yerine `=== FILE ===`, büyük dosyalarda `=== PATCH ===` seçilir.
4. **Doğrudan `--json-schema` / `--output-schema` Bağlantısı (`planner.py`, `peer.py`):** Planlama ve çapraz incelemede çözücü seviyesi şema zorlaması etkinleştirildi.
5. **`Token Autopsy` ve Tersinir Yerel Test Günlüğü (`hardfence` + `ultraswarm v3.6` + `pithio`):** Gerçek önbellek kazancı, düşünme yüzdesi ve tahmin sapması (Δ) arayüzde raporlanır; sıkıştırılan test çıktılarının tam hali `.state/test_logs/` üzerinden sıfır tokenla görüntülenir.
