# PazarLab · 18 Aralık 2026

Andromeda 0.6, 360 testin tümünü geçti. Önceki hibrit sürümün düzeltme turuna ihtiyaç kalmadı. Yalnız Codex’e göre Codex tüketimi 1.266 token (%9,99) düştü. Super dahil bildirilen toplam 139 token (%1,10) arttı.

| Çalışma | Önceki 210 | Yeni 150 | Toplam | Codex | Super | Üretim süresi |
|---|---:|---:|---:|---:|---:|---:|
| Yalnız Codex | 210 | 150 | 360 | 12.676 | 0 | 37,937 sn |
| 0.5 ilk tur | 163 | 83 | 246 | 11.586 | 6.362 | 83,590 sn |
| 0.5 düzeltmeler dahil | 210 | 150 | 360 | 22.626 | ≥6.362 | 198,676 sn |
| **0.6** | **210** | **150** | **360** | **11.410** | **1.405** | **32,306 sn** |

Süreler kaydedilen üretim adımlarının toplamı. 0.6’da MCP hazırlığı ve iki Super görevi 9,470 saniye, Codex üretimi 22,836 saniye sürdü. 0,683 saniyelik yerel test ve düzeltme adımı eklenince 32,989 saniye oldu. Sürümlerin ortak kabul testleri, geliştirme ve insan incelemesi bu sürelerin dışında. 0.5’in son satırı ilk turu ve zaman aşımına uğrayan iki isteği içeriyor. Bu iki isteğin token sayısı bilinmiyor.

## Hangi hatalar değişti?

| Test grubu | Adet | Yalnız Codex | 0.5 ilk | 0.5 son | 0.6 tip kontrolü olmadan | 0.6 son |
|---|---:|---:|---:|---:|---:|---:|
| Birim | 80 | 80 | 77 | 80 | 80 | 80 |
| Entegrasyon | 40 | 40 | 39 | 40 | 40 | 40 |
| Olay akışı | 80 | 80 | 43 | 80 | 80 | 80 |
| Ek sınır | 10 | 10 | 4 | 10 | 8 | 10 |
| Yeni sınır | 80 | 80 | 72 | 80 | 80 | 80 |
| Yeni sipariş teklifi | 20 | 20 | 10 | 20 | 20 | 20 |
| Yeni olay akışı | 50 | 50 | 1 | 50 | 50 | 50 |

Yeni 50 akışın her biri 80 olay içeriyor. 4.000 olay 50 test olarak sayıldı. Stok işlevi yön için True ve -1.0 değerlerini kabul ediyordu. Açık tür kuralı uygulanıp 12 stok testi tekrar koşuldu. Aynı nihai projede ham stok dosyası geri konarak yapılan ayrı kontrol 358/360 verdi. Böylece iki testlik fark bu düzeltmeye bağlanabiliyor.

## İş paylaşımı ve karşılaştırma sınırları

- 0.6, 0.5’ten vergi, satış sıralama ve CSV dışa aktarma modüllerini aynen aldı. İş tanımı ve kaynak özetleri doğrulandı. Super, sepet ve stok modüllerini önbelleksiz üretti. Codex kupon, kargo, paylaştırma, teklif ve sipariş akışını tek çağrıda yazdı.
- Önceki 210 test biliniyordu. 0.6 ilk 210 içindeki kuralları yerel denetimde kullandı. Önceden sabitlenen 150 yeni test üretime ve onarıma verilmedi. Aynı sentetik görevdeki bu testler bağımsız projelerin yerini tutmaz.
- Önceki kodlar yeniden sınandı. Önceki üretimlerin süreleri ve tokenları kayıtlı ölçümlerden alındı. 0.6 canlı ölçüldü. Üç hazır bileşen ve kısaltılmış istem 0.6’ya avantaj sağlıyor. Sıfırdan üretim maliyeti ayrıca ölçülmedi.
- Tüm Codex üretimleri gpt-6.3-astra, düşük akıl yürütme ayarıyla yapıldı. Girdi ve çıktı toplamına önbellekteki girdi dahildir. Önbellek çıkarıldığında sırasıyla 5.124, 4.034, 7.522 ve 3.858 token kaldı. Bu sayılardan hesap kotası veya maliyet oranı çıkarılamaz. Sohbet, geliştirme ve raporlama tüketimi hariçtir.
- Tam puan alan 0.5’e kıyasla 0.6 aynı doğruluğu %49,57 daha az Codex tokenıyla korudu. İki sağlayıcı farklı token sayıcıları kullanabilir. Toplamlar yalnızca aritmetik karşılaştırmadır.

## Yeniden sınama

Deney arşivindeki Andromeda-modul-testi klasöründe Python 3.12 ile her aday için ayrı bir süreçte `python -I -B -S -X utf8 v06/score.py build` komutunu kullan. Diğer aday adları `codex`, `hybrid`, `final` ve `raw`. Sonuçları birleştirmek için `python -I -B -S -X utf8 v06/report.py` çalıştır. Testler yereldir. Paketli kaynakları çalıştırmadan önce kontrol et ve kısıtlı bir çalışma alanı kullan. Python bayrakları tek başına güvenlik sınırı sağlamaz.

Ek doğrulama için Andromeda ve Andromeda-modul-testi klasörlerini yan yana aç. Andromeda bağımlılıklarının kurulduğu ortamda `python -I -B -X utf8 v06/replay.py` beş bileşeni yeniden denetler. Üretim sürücüsü canlı istekler içindir. Eski kayıtların üzerine yazmaz.
