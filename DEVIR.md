# Andromeda · 25 Aralık 2026 · 1.4.1

Ege ile Türkçe konuş. Bu dosya yerel projenin giriş noktasıdır. Her çalışma sonunda yapılanı, testleri ve sıradaki işi buraya, kalıcı kararları `KARARLAR.txt` sonuna ekle. Sohbet geçmişini varsayma. Yalnız bu projeyle ilgili dosyalara dokun.

## Durum
- Etkin Windows proje klasörü `Andromeda-1.3`, sürüm **1.4.1**, Python 3.12, yerel port `18770`. Windows Arama kısayolu (`Andromeda`) doğrudan `1.4.1` sürümünü açar. Eski sürümler (`Andromeda` 0.8 port `18766` ve `Andromeda-0.9` 1.2.0 port `18769`) korunur. Yeni sürümlerde yerelde ek ZIP üretilmez; her önemli sürüm gizlilik taramasıyla GitHub’a (`egedemirci8883-alt/Andromeda`) kaydedilir (`v1.4.1` yayımlandı). `.state` ve kişisel oturum verilerine dokunulmaz.
- **1.4.1 token optimizasyonu ve canlı yamalar:**
  - **Tek dalga · 2 büyük paralel blok (`planner.py`):** Planlayıcı gereksiz 5–6 görev yerine mümkün olduğunca **1 Codex + 1 Gemini** olarak 2 büyük bloğa böler; her Gemini çağrısındaki ~15,6k sabit açılış girdisini tek sefere indirir.
  - **Gemini `--effort` / `--conversation` + hafif test/arayüz yönlendirmesi (`duo.py`, `leadership.py`, `orchestrator.py`):** Test/örnek veri/statik arayüz görevlerinde `gemini-4-hydrogen-medium` (`--effort low`) seçilir ve kısa/öz kod talimatı eklenir.
  - **Canlı AcilNobet yamaları:** `agy.exe` otomatik güncellemelerine dayanıklı PE doğrulaması, 540/420 sn zaman aşımı ve onarım traceback yol maskeleme (`_sanitize_feedback`).
- **1.4.0 yenilikleri ve düzeltmeleri:**
  - **Hızlı Mod vs Derin İnceleme (`orchestrator.py`, `panel.py`, `leadership.py`):** Varsayılan **Hızlı Mod** 1.2 hızında ve sıfır ek inceleme tokenıyla test+sahiplik kapısı uygular; **Derin İnceleme** ise kritik işler için `select_review_profile` ile en hafif inceleme modelini (`gemini-4-hydrogen-medium`/`low` veya `Codex low`) seçer ve önizlemede karşı inceleyici kotasını (`REVIEWER_QUOTA`) önceden kontrol eder.
  - **Kritik Hata Düzeltmeleri:** `SENSITIVE` gizlilik filtresindeki kod/JSON/sayı yanlış alarmları giderildi (`core.py`), Windows Python 3.12.0 `TemporaryDirectory` `RecursionError` yarış hatası `_safe_tempdir` ile çözüldü (`duo.py`, `bridge.py`), paralel birbirini `import` eden dallar için birleşik test kapısı (`integrate_pair_atomic`) eklendi, hedefli onarımın sahipli kardeş dosyayı reddetmesi ve panelin `record_run`/`BUSY` yarışı kapatıldı.
  - **Yeni Günlük Kullanım Özellikleri:** Mevcut projeye doğal dil ile çakışmasız görev ekleme (`planner.py mode='append'`), **Farkı gör** (`inspect-run`), **Klasörü aç**, test kapılı ve açık onaylı **`main`’e aktar** (`promote-preview`/`promote-apply`), **Verilog / Node.js / Dil bağımsız** test önayarları, Proje Ortak Hafızası (`M*`) düzenle/sil, inceleyici token görünürlüğü, tam Türkçe hata sözlüğü ve sadeleştirilmiş görev kartları (`ui/studio.js`).
- **Doğrulama:** `Andromeda.cmd test` **75/75** (`test_v14.py` 7/7 dahil), `node --check ui/studio.js` ve `Andromeda.cmd doctor` geçti.

## Sıradaki adımlar
- Windows Arama’da **Andromeda** yazarak doğrudan **1.4.0** Proje Merkezi’ni açıp hem yeni projeleri hem mevcut projeleri doğal dil kutusuyla yönetebilirsin.
- Mevcut abonelikler dışında harcama yok: Google ek kredileri kapalı, ücretli API, otomatik ödeme ve onaysız `main` birleştirmesi yasak.
