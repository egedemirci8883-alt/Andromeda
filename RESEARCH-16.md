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
