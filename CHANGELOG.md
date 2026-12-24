# Andromeda sürüm geçmişi

Geçmiş, saklanan sürüm arşivlerinden yeniden oluşturuldu. Git kayıtları içe aktarma zamanını gösterir. Herkese açık kopyalarda kişisel yapılandırmalar ve çalışma verileri bulunmaz. Etiketler bu kopyaları işaret eder.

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
