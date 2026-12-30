# Andromeda sürüm geçmişi

Geçmiş, saklanan sürüm arşivlerinden yeniden oluşturuldu. Git kayıtları içe aktarma zamanını gösterir. Herkese açık kopyalarda kişisel yapılandırmalar ve çalışma verileri bulunmaz. Etiketler bu kopyaları işaret eder.

## 1.7.0 · Çift Kota Havuzu Yedeği, Görev Duyarlı Hafıza Diyeti, C/C++ İskeleti ve Token Otopsisi

Araştırma ve literatür taramasının kalan tüm yüksek getirili bulguları tamamlandı ([RESEARCH-16.md](RESEARCH-16.md)):

* **1. Antigravity 2. Kota Havuzu (`3P · Claude Sonnet/Opus 5.5`) Görünürlüğü ve Sıfır Ücretli Otomatik Yedekleme (`duo.py`, `leadership.py`, `panel.py`, `app.py`, `ui/studio.js`):**
  * `agy usage --json` içindeki bağımsız 2. abonelik havuzu (`secondary_remaining`) artık canlı okunur ve arayüzde/doktorda gösterilir.
  * Ana Gemini 5 saatlik veya haftalık kotası `%5` altına düştüğünde (`AGY_QUOTA`), `useG1Credits=False` (sıfır ek ücret) kilidi korunarak görevler ve incelemeler otomatik olarak Antigravity’nin 2. kota havuzuna (`claude-sonnet-5-5-low` / `medium`) yönlendirilir (`pool_failover=True`).
* **2. Alan/Dil Duyarlı Akıllı Hafıza Filtresi ve Büyük Sözleşme Dilimleme (`compact.py`, `orchestrator.py` — *`claude-token-optimizer` & `OverThink` `arXiv:2502.02542`*):**
  * `[frontend]`, `[backend]`, `[verilog]`, `[python]`, `[c/c++]`, `[js]`, `[docs]` kapsam etiketli kurallar yalnız eşleşen görevlere aktarılır.
  * `>4.500` karakterlik çok modüllü `Sözleşme` metinlerinde ajanın kendi dosyaları ve ortak tipler birebir korunurken, karşı ajanın iç uygulama paragrafları imza satırları korunarak sıkıştırılır.
* **3. Gömülü C / C++ / Rust / Go İskelet Damıtıcısı + `#include` Ego-Graph ve `AdaEdit` `<40` Satır Eşiği (`skeleton.py`, `orchestrator.py`):**
  * `.c/.h/.cpp/.hpp/.rs/.go` dosyaları için süslü parantez derinlikli deterministik imza, `#define`, `typedef/struct/enum` damıtıcısı (`distill_c_brace_family`) ve `#include` / `use` bağımlılık grafiği eklendi.
  * *AdaEdit* makalesi doğrultusunda `<40` satırlık küçük mevcut dosyalarda `<<< SEARCH` çapa tekrarı vergisini önlemek için otomatik `=== FILE ===`, `≥40` satırlık dosyalarda cerrahi `=== PATCH ===` seçilir.
* **4. Çözücü Seviyesi JSON Şema Kilidi (`planner.py`, `peer.py`):**
  * `PLAN_JSON_SCHEMA` ve `REVIEW_JSON_SCHEMA` doğrudan `duo.ask(..., json_schema=...)` ve `bridge.run_codex(..., output_schema=...)` çağrılarına bağlandı.
* **5. `Token Autopsy` ve Tersinir Yerel Test Günlüğü (`orchestrator.py`, `worktree.py`, `panel.py`, `studio.py`, `ui/studio.js` — *`hardfence`, `ultraswarm v3.6`, `pithio`*):**
  * Koşu başına gerçek *Net Token*, *Önbellek Kazancı*, *Düşünme Oranı (%)* ve *Tahmin Farkı (Δ)* otopsisi kaydedilir; LLM’e damıtılmış test özeti giderken tam ham test çıktısı sıfır tokenla `.state/test_logs/` altında saklanıp arayüzdeki **Test günlüğü** düğmesiyle incelenir. **91/91** yerel test geçti.

## 1.6.0 · Sıfır İsraf 2.0, Literatür/Açık Kaynak Sentezi ve Deterministik Güvenlik Kapıları

2024–2026 akademik literatürü (*Agentless* `arXiv:2407.01489`, *RepoGraph* `arXiv:2410.14684`, *LocAgent* `arXiv:2503.09089`, *AdaEdit*, *Chain of Draft* `arXiv:2502.18600`, *TALE* `arXiv:2412.18547`, *AgentPrune/AgentDropout*, *AgentDiet* ve `arXiv:2607.12161`) ile benzer açık kaynak GitHub projeleri (`mikaozhao-dot/hardfence`, `rtk-ai/rtk`, `allenjoseph05/pithio`, `fubak/ultraswarm`, `supernovae/SwarmOS`, `Aider-AI/aider`, `toon-format/toon`) taranarak geliştirildi. Ayrıntılı kaynakça ve yöntem raporu: [RESEARCH-16.md](RESEARCH-16.md).

* **1. Deterministik `Hardfence` Güvenlik Kapısı ve `RTK`/`pithio` Test Damıtıcısı (`andromeda/hardfence.py`, `worktree.py`, `orchestrator.py`):**
  * **Sıfır-tokenlı `Slop-Gate` (`check_slop_gate`):** Hızlı Mod’da (`0` inceleme tokenı) ajanların testi sahte yeşile çevirmek için `@unittest.skip` / `pytest.mark.skip` / `it.skip` eklemesini, boş `def test_*(): pass` yazmasını, `except: pass` ile hatayı yutmasını ve onarımda `assert` ifadelerinin >%35’ini silmesini Python `ast` analiziyle (`SLOP_DETECTED`) engeller.
  * **Akıllı Test Hata Damıtıcısı (`distill_test_output`):** Eski kör `combined[-600:]` kesmesi kaldırıldı; geçen `... ok` satırlarını ve görünmez Unicode `Cf` (`U+E0000..U+E007F`) etiket karakterlerini temizleyip yalnız `FAIL`/`ERROR` başlıklarını, `Traceback` zincirini ve kök `AssertionError` satırını korur.
* **2. Ego-Graph `RepoMap` ve `Agentless` Fonksiyon-Seviyesi Onarım Dilimleme (`andromeda/skeleton.py`):**
  * `distill_repo_skeletons` alfabetik kesme yerine Python `ast` `import`, JS/TS `import`/`require` ve Verilog modül örnekleme komşuluğuna göre **1-hop → 2-hop → aynı paket → diğer dosyalar** önceliğiyle sıralar (*RepoGraph* / *LocAgent* yöntemi).
  * `slice_for_repair` hedefli onarımda yalnız hata izinde geçen fonksiyon/sınıfların tam gövdesini korur; aynı dosyadaki dokunulmamış diğer fonksiyonları ve kardeş dosyaları `# [AST]` imzalarına indirger (**onarım girdisinde %60–85 tasarruf**).
* **3. Göreli Girinti Toleranslı 3 Aşamalı Yama Motoru (`andromeda/patcher.py`):**
  * `apply_hunks` tam eşleşme ve satır-sonu boşluk eşleşmesine ek olarak **3. Aşama Göreli Girinti (`textwrap.dedent`)** eşleştirmesi kazandı (*AdaEdit* / *Aider* yöntemi): model `<<< SEARCH` bloğunun girintisini kaydırsa bile eşleşme tekilse hedef girintiye otomatik hizalar, çoğulsa `AMBIGUOUS_PATCH` ile güvenli durur.
* **4. Sabit Önek Önbelleği (`Prefix-First KV-Cache`), Öz-Kalibrasyon ve 10 Güvenlik/Mantık Yaması:**
  * İlk koşu ve onarım istemleri bayt-bayt aynı `_STATIC_PREFIX_HEADER → Ortak Hafıza → İskelet → Değişken Görev` sırasına geçirildi; `estimate_run_tokens` (*ultraswarm* `route_calibration` yöntemi) yerel koşu geçmişinden kendi kendini kalibre eden token tahmini üretir.
  * **Kapatılan 10 açık/hata:** `bridge.run_codex` gizlilik filtresi (`SECRET_DETECTED`), test kapısında `clean_env()` ortam yalıtımı + `is_symlink()` engeli, karşılıklı bağımlı paralel dallarda birleşik `integrate_pair_atomic` onarımı, 2. dalganın son başarılı `integration` dalından devam etmesi, `prune_old_worktrees(keep_last=3)` temizliği, bellek içi `ast.parse` `py_compile` kapısı, Codex CLI `0.180` yeni bayrakları (`--no-read-memories`, `--ignore-rules`, `--no-subagents`, `--web-search disabled`, `--effort`, `--reasoning-summary none`, `--output-schema`), Antigravity `--json-schema` + `Helium`/`Carbon` modelleri, `planner.py` `has_contract` + TOON tablosu ve onarımda `thinking_tokens` biriktirme düzeltmesi.
* **Doğrulama:** Yeni `tests/test_v16.py` dahil **86/86** çevrimdışı birim/entegrasyon testi, canlı CLI bayrak doğrulaması ve `node --check ui/studio.js` geçti.

## 1.5.0 · Sıfır İsraf Motoru (AST İskelet, Cerrahi PATCH ve Sözleşmeli Yönlendirme)

Yeni arayüz düğmeleri eklemek yerine doğrudan **çıktı tokenı, bağlam şişmesi ve paralel bekleme israfını** ortadan kaldıran üç yapısal motor iyileştirmesi yapıldı ve 10 modüllü sentezlenebilir Verilog-2012 **PulsaFPGA** (239 saat-vuruş kontrolü) üzerinde canlı doğrulandı:

* **1. Cerrahi `=== PATCH ===` Yama Motoru (`andromeda/patcher.py`, `andromeda/orchestrator.py`, `ui/studio.js`):**
  * Onarım (`run_single_repair`) ve mevcut dosya güncellemelerinde yüzlerce satırlık dosyayı baştan üretmek yerine yalnızca değişen satırları `<<< SEARCH ... === ... >>> REPLACE` bloklarıyla uygulayan `apply_hunks` ve `=== FILE ===` ile tam uyumlu karma paket ayrıştırıcısı (`parse_mixed_bundle`) eklendi.
  * Tekil eşleşme zorunluluğu (`PATCH_AMBIGUOUS`), bulunamayan blok koruması (`PATCH_NOT_FOUND`), bozuk ayraç denetimi, özel dosya/yol dışına çıkma engeli ve dosya sahipliği korumaları Türkçe hata mesajlarıyla bağlandı.
  * Hızlı Mod (`mode="fast"`) onarımlarında gereksiz karşı model inceleme çağrısını sıfırlayan koşul düzeltildi.
  * **Canlı Onarım Ölçümü (`rtl/sat_mac.v`):** Çıktı tokenı **`2.407 → 44` token (-%98,17)**, model üretim süresi **`55,84 sn → 5,70 sn` (-%89,79)**, Git + `iverilog` + `vvp` dahil uçtan uca onarım **`10,34 sn`** (`50/50` geçti, çalışan diğer satırlara dokunulmadı).
* **2. Sıfır Tokenlı AST & Verilog Arayüz İskelet Damıtıcısı (`andromeda/skeleton.py`, `andromeda/orchestrator.py`):**
  * `distill_python` (Python `ast` ile sınıf/fonksiyon imzaları, tip ipuçları, sabitler; gövdeler `...`) ve `distill_verilog` (Verilog/SystemVerilog `module #(...) (...)` port, yön, genişlik ve `parameter`/`localparam` bildirimleri) eklendi.
  * `distill_repo_skeletons` çok dalgalı projelerde depodaki mevcut modülleri **0 LLM tokenı** harcayarak **%80–95** sıkıştırır ve görev istemine otomatik ekler; ajanın kendi hedef dosyalarını, testleri ve özel dizinleri dışarıda bırakır.
* **3. Sözleşme Farkındalıklı Düşük Düşünme Yönlendirmesi & Düşünme Telemetrisi (`andromeda/leadership.py`, `andromeda/duo.py`, `andromeda/studio.py`, `ui/studio.js`):**
  * Proje ortak hafızasında açık `Sözleşme` bulunduğunda (`has_contract=True`) mimari belirsizlik ortadan kalktığı için standart Gemini görevleri `gemini-4-neon-medium` yerine otomatik `gemini-4-neon-low`’a, test/örnek veri/statik arayüz görevleri `gemini-4-hydrogen-low`’a yönlendirilir.
  * Sonekli Antigravity model kimliklerinde (`-low/-medium/-high/-xhigh`) çakışan `--effort` bayrağı otomatik bastırılır; `thinking_tokens` ve `cache_read_tokens` (`cached_input_tokens`) ayrıştırılıp koşu geçmişine ve canlı arayüze (`düşünme X`) yansıtılır.
* **Canlı [PulsaFPGA](PULSAFPGA-14.md) Öncesi / Sonrası Sonuçları (10 Modül · 239 Kontrol):**
  * Doğruluk **10/10 modül, 239/239 (%100)** korundu; toplam süre **`99,64 sn → 72,39 sn` (-%27,35)** düzeyine indi (Yalnız Codex `120,66 sn`’den **%40,00**, Yalnız Gemini `116,27 sn`’den **%37,74** daha hızlı).
  * Paralel duvar süresi dengesi: Codex `59,47 sn` ∥ Gemini `62,30 sn` (**%95+** eşzamanlı verim); Gemini çıktı tokenı `13.595 → 9.067` (**-%33,31**, Yalnız Gemini `19.785`’e göre **-%54,17**), birleşik çıktı tokenı `16.002 → 11.493` (**-%28,18**) azaldı.
* **Doğrulama:** Yeni `tests/test_v15.py` dahil **79/79** çevrimdışı birim/entegrasyon testi ve `node --check ui/studio.js` geçti.

## 1.4.1 · Token optimizasyonu, tek dalga planlama ve canlı kullanım yamaları

* **Tek dalga · 2 büyük paralel blok (`planner.py`):** Planlayıcı projeleri 5–6 ufak parça yerine mümkün olduğunca **1 Codex + 1 Gemini** olarak 2 büyük paralel bloğa böler; her yeni Gemini çağrısındaki ~15,6k sabit açılış girdisini tek sefere indirir.
* **Gemini `--effort` / `--conversation` ve hafif test/arayüz seçimi (`duo.py`, `leadership.py`, `orchestrator.py`, `studio.py`):** Test, örnek veri ve statik web dosyaları için otomatik `gemini-4-hydrogen-medium` (`--effort low`) seçilir; kısa/öz kod talimatı eklendi.
* **Canlı kullanım yamaları:** `agy.exe` otomatik güncellemelerine uyumlu `.state/agy.exe` PE doğrulaması, Codex 540 sn / Gemini 420 sn zaman aşımı ve onarım hata metinlerinde host dosya yolu maskelemesi (`_sanitize_feedback`) eklendi.

## 1.4.0 · Birleşik mimari, hata düzeltmeleri ve Hızlı/Derin mod

* **Hızlı Mod vs Derin İnceleme (`orchestrator.py`, `panel.py`, `leadership.py`):** Varsayılan Hızlı Mod (sıfır ek inceleme tokenı) veya kritik işler için düşük tokenlı modelle (`gemini-4-hydrogen-medium`/`low`, `Codex low`) Derin İnceleme seçimi eklendi; önizlemede karşı inceleyici kotası (`REVIEWER_QUOTA`) önceden denetlenir.
* **Kritik hata düzeltmeleri:** `SENSITIVE` gizlilik filtresindeki kod/JSON/sayı yanlış alarmları giderildi (`core.py`); Python 3.12.0 Windows `TemporaryDirectory` `RecursionError` hatası `_safe_tempdir` ile çözüldü (`duo.py`, `bridge.py`); paralel birbirini `import` eden dallar için birleşik test kapısı (`integrate_pair_atomic`), onarım `focus`/kardeş dosya düzeltmesi, 2. onarım `TEST_FAILED` desteği ve panel `BUSY` yarışı kapatıldı.
* **Günlük kullanım ve çoklu dil:** Mevcut projeye doğal dil ile görev ekleme (`planner.py mode='append'`), **Farkı gör**, **Klasörü aç**, test kapılı ve onaylı **`main`’e aktar**, **Verilog / Node.js / Dil bağımsız** test önayarları, `M*` düzenle/sil, tam Türkçe hata sözlüğü, inceleyici token görünürlüğü, sadeleştirilmiş görev kartları ve 1.4 MCP araçları eklendi. 75 yerel test geçti.

## 1.3.0 · Karşılıklı kod incelemesi

Gerçek inceleme, şartlı devir, ölçülen görev geçmişi, iki onaylı onarım ve [RotaCold karşılaştırması](ROTACOLD-13.md).

## 1.2.0 · Doğal dil planlayıcı ve en az tokenlı model seçimi

* **Doğal dil otomatik planlayıcı (`andromeda/planner.py`, `panel.py`, `ui/studio.js`):** Tek bir Türkçe/İngilizce açıklamayla proje, temiz yerel Git deposu, test kapısı, Genel/Proje Ortak Hafıza sözleşmeleri (`G*`/`M*`) ve paralel ayrık dosya sahiplikli Codex + Gemini görevleri en hafif sağlıklı modelle (`gemini-4-hydrogen-medium`) hazırlanıp SHA-256 `digest` onayıyla tek tıkla kurulur.
* **Zorluk ve alana göre en az tokenlı model yönlendiricisi (`leadership.py`, `orchestrator.py`):** Görev zorluğu (`simple`/`standard`/`complex`) ve alanına göre yeterli en ucuz Gemini modeli (`hydrogen-low`, `neon-low`, `neon-medium`, `neon-high`) veya Codex düşünme seviyesi (`low`/`medium`/`high`) otomatik seçilir; kalan kota `%25` altındaysa otomatik alt kademeye düşülür ve elle seçim seçeneği sunulur.
* **Görev düzenleme & Windows akıcılığı:** Görevlerde ön koşul (`deps`), zorluk ve model düzenleme, sıradaki görevleri güvenli iptal (`cancel_task`), kart metni satır ayırma düzeltmesi ve Windows CMD pencere yanıp sönmelerini tamamen kapatan gizli alt süreç çalıştırma (`worktree.py`, `planner.py`) eklendi. 60 yerel test geçti.

## 1.1.0 · Canlı panel orkestrasyonu, token izleme ve Genel Hafıza

* Masaüstü Proje Merkezi’nden doğrudan **Önizle → Onayla → Paralel Çalıştır (Codex ∥ Gemini)** akışı, canlı durum/süre/token izleme ve koşu geçmişi kaydı eklendi (`panel.py`, `orchestrator.py`, `ui/studio.js`).
* Tüm projeler arasında kalıcı olarak paylaşılan **Genel Hafıza (`G1..`)** eklendi; yeni açılan projelerde dahi genel kurallar ve proje ortak hafızası (`M1..`) hem Codex hem Gemini’ye otomatik iletilir.
* Test kapısından geçemeyen dallar için kullanıcı onaylı ve koşu başına 1 turla sınırlı **Tek turlu onarım (`orchestrate-repair`)** eklendi. 51 yerel test geçti.

## 1.0.0 · Codex ve Gemini eş düzey mühendislik merkezi

* Eski modeller ve 0.1–0.7 artıkları (Ollama/Qwen, NVIDIA, Cline, OpenCode Free, eski sohbet arayüzü) kaldırıldı; tüm eski sürümler `v0.9.5` etiketi ve 0.8 klasöründe korunur.
* `andromeda/orchestrator.py` eklendi: gerçek paralel Git worktree çalıştırması (`Codex` ∥ `Gemini`), sıkı dosya sahipliği ayrıştırıcısı, eş düzey çapraz inceleme ve test kapılı kontrollü entegrasyon.
* `andromeda/version.py` ile tek sürüm kaynağına geçildi; `bridge.py` Windows Store `OpenAI.Codex` yolunu `winreg` ile dinamik bulur; `duo.py` salt okunur kota görünümü (`0–100%`) ile çalıştırma kota kilidini ayırır.
* Proje merkezine (`studio.py`, `ui/studio.*`) proje arşivleme, görev düzenleme, canlı kota→liderlik bağlantısı ve gerçek **Ölçüm özeti** eklendi; `Andromeda.cmd doctor` iki sağlayıcıyı da denetler.
* [KervanGrid canlı karşılaştırması](KERVANGRID-10.md) (24 modül, 1.716 test): Yalnız Codex’e göre **%42,73 hızlanma**, **%34,85 daha az Codex tokenı** (%47,20 net, %56,89 çıktı). 50 yerel 1.0 testi geçti.

## 0.9.5 · Çapraz inceleme ve kontrollü entegrasyon

* `andromeda/review.py` eklendi: SQLite tabanlı `ReviewLedger`, kendi kendini onaylama yasağı (`SELF_REVIEW_FORBIDDEN`), kabul koşulu onayı (`CRITERIA_UNCHECKED`), commit SHA sabitleme (`STALE_REVIEW`), kompakt fark paketi (`build_review_packet`) ve çapraz onay + test kapılı `controlled_integrate`.
* Proje merkezine (`andromeda/studio.py`, `ui/studio.*`) `op="review"`, isteğe bağlı `require_review` kapısı ve **Çapraz incelemeler** bölümü eklendi.
* Geçici Git deposunda 0.9.1–0.9.5 uçtan uca akış testi dahil 138 yerel test geçti.

## 0.9.4 · Alana göre dönüşümlü liderlik

* `andromeda/leadership.py` eklendi: uydurma skor olmadan %5 altı kota koruması, ajan başına en az 3 yerel doğrulama sonucuna dayalı sıralama (doğruluk, ilk denemede başarı, medyan süre), açık kaynaklı karşılaştırılabilir yayımlanan ölçütler ve veri yoksa açık `unverified_default` dönüşümü + eş düzey inceleyici (`reviewer`) eşleştirmesi.
* Proje merkezine (`andromeda/studio.py`, `ui/studio.*`) görev iş alanı (`domain`), ölçüt kaydı (`benchmark`), yeniden çalışma (`rework`) takibi ve **Alana göre liderlik** panosu eklendi.
* `Andromeda.pyw` başlatıcısındaki sabit `0.9.1` sürüm denetimi dinamik `VERSION` kontrolüne geçirildi. 132 yerel test geçti.

## 0.9.3 · Paralel oturumlar

* `andromeda/sessions.py` eklendi: SQLite `BEGIN IMMEDIATE` kilitli paralel oturum yöneticisi (`SessionManager`), Codex ve Gemini için aynı çalışmada eşzamanlı izole worktree oturumları, ajan başına tek aktif kiralama (`AGENT_BUSY`), kalp atışı, kirli dosyaları koruyan kira kurtarma (`LEASE_EXPIRED`) ve hata/ihlal yalıtımlı eşzamanlı koşucu (`run_parallel`).
* Proje merkezine (`andromeda/studio.py`, `ui/studio.*`) yerel paralel oturum takibi (`session_start`/`session_end`) ve **Paralel oturumlar** paneli eklendi. 126 yerel test geçti.

## 0.9.2 · Yerel Git Worktree altyapısı

* `andromeda/worktree.py` eklendi: tam Git kök denetimi (üst klasör deposu reddi), özel dosya koruması (`.state`, `.env*`, `*.db`, `*.key`, `*.log`), tek sahip dosya kuralı, kirli çalışma alanı koruması ve ayrı `codex`/`gemini`/`integration` çalışma ağaçları.
* Entegrasyon yalnızca ayrı `integration` dalında `--no-commit --no-ff` ile yapılır; çakışmada veya test başarısızlığında birleştirme geri alınır, ana dala doğrudan birleştirme engellenir.
* Proje merkezine (`andromeda/studio.py`, `ui/studio.*`) görev bazlı dosya sahipliği ve worktree dal özeti eklendi. 119 yerel test geçti.

## 0.9.1 · Kısa görev mesajları

* Gemini’nin geliştirdiği kodlama ve ayrıştırma modülü Codex’in geliştirdiği yerel iletişim paneline bağlandı. Görev ve hafıza referansları doğrulanıyor.

## 0.9.0 · Yerel proje merkezi

* Proje ve görev kayıtları, iki sorumlu kartı, ön koşullar ve ağırlıklı ilerleme eklendi.
* Kararlar ve sözleşmeler arasından seçimle kısa görev aktarımı hazırlanabiliyor.
* Otomatik ajan çağrısı yok. 106 yerel test geçti.

## 0.8.0 · Codex ve Google Antigravity

* MCP ile tek görev devri, Google ek kredi engeli, model önizlemesi ve iki sağlayıcının kalan plan kotaları eklendi.
* Kullanıcı moduna Antigravity seçeneği eklendi. 100 uygulama testi ve [1.300 RasatNet kontrolü](RASATNET-08.md) geçti.

## 0.7.0 · Gruplu üretim ve aşamalı doğrulama

* En fazla üç işlevi birlikte üreten, sonuçları ayrı modüllere bölen isteğe bağlı MCP aracı eklendi.
* Test edilen bağımlılıkların kullanılabildiği ikinci aşama ve yalnız gerekli arayüzlerle Codex’e toplu devir eklendi.
* Codex sekmesine grup sayıları ve bağlantı testine yerel grup önizlemesi eklendi.
* [20 modüllü RasatNet deneyi](RASATNET.md) üç yöntemi aynı kabul ve stres testleriyle karşılaştırıyor.

## 0.6.0 · Modül planlama ve yerel düzeltme

* Bağımlılık sıralaması, eksik modül ve döngü kontrolü, risk ayrımı ve tek toplu devir eklendi.
* Yerel kitaplığın ilk üç kaynağı PazarLab 0.5’ten geliyor. Sözleşme ve kod eşleşmeleri SHA-256 ile kontrol ediliyor.
* Modül doğrulama işlevleri, tek denemelik tip düzeltmesi, yeniden sınama ve sözleşme bazında başarı sayacı eklendi.
* Codex sekmesi doğrulama özetini gösteriyor. MCP bağlantı testi planlama ve kayan nokta denetimini de kapsıyor.
* [PazarLab deneyi](PAZARLAB-06.md) aynı 210 testle birlikte 150 yeni testi kapsıyor.

## 0.5.0 · Yerel doğrulama ve toplu test

* Codex’in kayıtlı MCP sunucusuna bağlanan istemci durum ve önizleme denetimi yapıyor. Masaüstünde bağlantı testi var.
* Yönlendirme testleri için onlu gruplar, isteğe bağlı tek düzeltme turu ve kısa hata özeti eklendi. Eksik satırlar ayrıca görülebiliyor.
* İlk grubun sonuç bildirimindeki hata giderildi. Çevrimdışı pakette 63 test geçti.
* 60 komutluk deneyde Codex kullanımı %7,90 azaldı. Süre ve diğer sağlayıcının token tüketimi arttı. Ayrıntılar [ölçüm raporunda](BENCHMARK.md).
* Sınır: Dil kalitesi yalnızca örnekleme ile incelendi. Genel bir tasarruf yüzdesi çıkarılamaz.

## 0.4.0 · Hibrit görev dağılımı

Codex zorluk düzeyini bildirir. Qwen kısa yerel metinleri, Lightning özetleri, Super bağımsız taslakları hazırlar. Kritik işler ve başarısız görevler Codex’e döner. On komutluk pilotta hibrit yöntem 253 fazla Codex tokenı kullandı.

## 0.3.0 · Görev ajanı

İnsan ve Codex sekmeleri, MCP üzerinden görev ve dosya aktarımı, 24 saatlik önbellek ve Windows durum bildirimi eklendi. CSV özetleri yerelde hesaplanıyor.

## 0.2.1 · Dosya düzenleyici

Düzenleyici içeren 0.2 arşivine ayrı bir bakım etiketi verildi. Metin dosyaları için değişiklik önizlemesi, kaydetme onayı ve oturum içi geri alma eklendi.

## 0.2.0 · Masaüstü paneli

Yerel tarayıcı arayüzü, sohbet ve taslak geçmişi, NVIDIA model seçimi ve istek başına token göstergesi eklendi.

## 0.1.0 · Yerel pilot

Ollama geçidi, model doğrulama, örnek CSV görevi, otomatik testler ve Cline bağlantı denemesi hazırlandı.
