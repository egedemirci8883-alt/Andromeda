# RasatNet · Andromeda 0.7 karşılaştırması

18 Aralık 2026 · 20 Python modülü · Üç bağımsız üretim

0.7, yalnız Codex ile aynı 1.300 testten geçti ve 700 daha az Codex tokenı tüketti. Üretimi 13,206 saniye daha uzun sürdü. İki sağlayıcının toplamı 2.318 token arttı. Bu görevde en hızlı ve en düşük toplam tüketimli seçenek doğrudan Codex oldu. Codex kullanımını sınırlamak öncelikliyse gruplu mod tercih edilebilir.

| Ölçüm | Yalnız Codex | Andromeda 0.6 | Andromeda 0.7 |
|---|---:|---:|---:|
| Ana testler | 1.200/1.200 | 1.200/1.200 | 1.200/1.200 |
| Sonradan eklenen stres testleri | 100/100 | 50/100 | 100/100 |
| Tüm testler | 1.300/1.300 | 1.250/1.300 | 1.300/1.300 |
| Codex girdi | 10.765 | 10.633 | 10.433 |
| Önbellekteki girdi | 7.552 | 7.552 | 7.552 |
| Codex çıktı | 1.406 | 1.215 | 1.038 |
| Codex toplam | 12.171 | 11.848 | 11.471 |
| Önbellekteki girdi çıkarıldığında | 4.619 | 4.296 | 3.919 |
| Super | 0 | 2.735 | 3.018 |
| İki sağlayıcının aritmetik toplamı | 12.171 | 14.583 | 14.489 |
| Üretim süresi | 31,219 sn | 40,375 sn | 44,425 sn |
| Super isteği | 0 | 7 | 5 |
| Super’dan kabul edilen modül | 0 | 4 | 8 |
| Codex’in yazdığı modül | 20 | 16 | 12 |

## Deney düzeni

RasatNet yeni bir kurgusal gözlemevi planlayıcısı. Bakım aralıklarını çıkarıyor, gözlem pencerelerini birleştiriyor, teleskop ve filtre seçiyor, tekrarlanan talepleri ayıklıyor ve doluluk raporu hazırlıyor. Önceki deneylerden hazır modül kullanılmadı. Yeni sözleşmeler, model üretiminden önce sabitlenen test kodu ve SHA-256 özetleri deney paketinde bulunuyor.

Her yöntem ayrı, boş bir klasörde başladı. Her biri aynı gpt-6.3-astra modeli ve düşük akıl yürütme ayarıyla bir Codex çağrısı yaptı. 0.6 arşivinin SHA-256 özeti `3f2c6aba8bc982ed4bc1d8f6548f4de9ff017f3875804e3e920190c7ced45aac`. 0.6 ve 0.7 aynı görev sözleşmelerini kullandı. NVIDIA Super isteklerinin tamamı yeni çıktı üretti. Test kaynakları ve önceki çözümler üretim istemlerine verilmedi. 0.6 çıktılarının kabul durumu 0.7’ye aktarılmadı.

- 0.6 yedi bağımsız modülü ayrı ayrı istedi. Dördü kabul edildi.
- 0.7 önce yedi işlevi üç grupta, ardından doğrulanmış bağımlılıkları kullanan beş işlevi iki grupta istedi. Sekiz işlev kabul edildi. Öncelik, en uzun aralık, bakım aralığı çıkarma ve yük toplamı ön kontrollerde kaldı. Codex toplam 12 modülü tamamladı. İstemde hazır modüllerden yalnız doğrudan kullanılan beşinin arayüzü yer aldı.
- Ana testler her modül başına 60 kontrol içeriyor. 1.200 denemede 1.087 farklı modül ve girdi çifti var. Bunların 24’ü ön kontrol havuzunda da bulunuyor. Dar değer kümeleri bazı girdilerin tekrarlanmasına yol açtı. Ön kontroller ana puana ayrıca eklenmedi.
- Ana testlerin ardından daha zor bir koşul için 100 farklı gece eklendi. Her gecede 24 istasyon ve 250 istek var. İlk 50 gece standart filtreler, sonraki 50 gece benzer adlar içeriyor. 25.000 istek toplam 100 senaryo olarak puanlandı.

## Filtre hatasının doğrulanması

0.6’nın ürettiği filtre işlevi, filtre adında IR dizisinin geçmesini yeterli saydı. FIR ve IRX de bu koşulu sağladı. FIR’dan V’ye geçiş için gereken 3 dakika yerine 7 dakika ayırdı. Bu hata 50 geceyi etkiledi. 0.6’nın bir kontrol kopyasında yalnız filters.py dosyası 0.7’nin dosyasıyla değiştirildiğinde sonuç 100/100 oldu. Ana tabloda ilk üretimler korunuyor. Tek çalışmada görülen bu fark, modelin sonraki üretimlerinde aynı hatanın tekrarlanacağını veya 0.7'nin her zaman önleyeceğini göstermez.

## Yorum

Yalnız Codex’e göre 0.7, Codex toplamını %5,75 ve yalnız çıktı tokenlarını %26,17 azalttı. 7.552 önbellek girdisini her iki taraftan çıkarınca azalma %15,15. Önceki %25–40 toplam Codex tasarrufu hedefi karşılanmadı. 0.6’ya göre 377 Codex tokenı ve iki sağlayıcı toplamında 94 token azalma var. Süre 4,05 saniye arttı.

Süreler yalnız kayıtlı üretim aşamalarını ve hibrit modlarda MCP bağlantılarını kapsıyor. Geliştirme, sohbet, el ile inceleme, yerel testler ve raporlama hariç. Sayaçlar hesap kotasını veya parasal maliyeti ölçmez. Farklı sağlayıcıların tokenları birebir eşdeğer olmayabilir. Her yöntem bir kez çalıştırıldı.

## Yerel tekrar

Deney arşivini açtıktan sonra RasatNet klasöründe her aday için ayrı Python 3.12 işlemi kullan. Aşağıdaki direct adayını v06 ve v07 için de tekrarla. Model kodunu önce incele ve kısıtlı bir ortamda çalıştır. Python seçenekleri tek başına güvenlik sınırı sağlamaz.

```text
python -I -B -S -X utf8 score.py direct final
python -I -B -S -X utf8 stress.py direct
python -I -B -S -X utf8 report.py
```

Bu komutlar model çağırmaz. Üç adayı da sınadıktan sonra report.py tabloları yeniden oluşturur. Andromeda 0.7 klasörü aynı üst dizindeyse ve uygulamanın bağımlılıkları kuruluysa `python -I -B -X utf8 replay.py` ayrıca planları, kabul edilen dosya özetlerini ve son istemi doğrular. Canlı üretim sürücüsü run.py ağ isteği yapabilir. Çevrimdışı karşılaştırma için gerekli değildir.
