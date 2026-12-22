# RotaCold · Andromeda 1.3.0

22 Aralık 2026. Bu çalışma için yeni yazılan 24 modüllü Python şartnamesi, soğuk zincir sevkiyatı, rota, stok, sıcaklık, tarife ve mutabakat hesaplarını içeriyor. Önceki eğitim verileri bilinmiyor. Üç yöntemde de çıktı dosyaları birbirinden ayrıldı. Modeller gizli testlere ve diğer koşuların çıktılarına erişmedi.

| Ölçüt | Codex | Andromeda 1.2 | Andromeda 1.3 |
|---|---:|---:|---:|
| Birim ve sınır kontrolleri | 2400/2400 | 2400/2400 | 2400/2400 |
| Modüller arası akışlar | 300/300 | 300/300 | 300/300 |
| Sonradan eklenen kesin medyan kontrolleri | 12/12 | 0/12 | 12/12 |
| Aktif süre (sn) | 44,55 | 67,17 | 163,44 |
| Codex tokenı | 12.193 | 10.788 | 44.905 |
| Gemini tokenı | 0 | 22.058 | 75.336 |
| Toplam token | 12.193 | 32.846 | 120.241 |
| Ajan oturumlarının çakışması (sn) | — | 23,00 | 24,80 |

## Ölçüm yöntemi

Tek koşu. Tek başına Codex düşük eforla 24 dosyayı üretti. İki hibrit yöntemde aynı Codex ayarı ve Antigravity gemini-4-neon-medium kullanıldı. İlk 12 modül Gemini'ye, son 12 modül Codex'e verildi. Dağılım sabit tutuldu. Bu çalışma otomatik lider seçimini veya kota devrini ölçmüyor. İlk modellerin geçmişte benzer problemler görüp görmediği bilinemez.

Hibrit koşular panelin Python yürütücüsünden başlatıldı. Git hazırlığı, derleme kontrolü, entegrasyon ve son kota sorgusu hibrit sürelere dahil. Tek Codex süresinde yalnız üretim ve dosyaları yazma var. Tüm yöntemlerde başlangıç kota kontrolü, geliştirme, insan bekleme süresi ve ayrı çevrimdışı puanlama hariç. Her sağlayıcının raporladığı toplamlar önbellek dahil toplandı. Bunlar fatura veya abonelik yüzdesi değil. Bağlantı gecikmesi ve model değişkenliği nedeniyle tek koşudan kalıcı hız farkı çıkarılamaz.

1.3 ilk turda 96,98 sn ve 63.045 token kullandı. Codex, Gemini'nin medyan fonksiyonunda hassasiyet kaybını buldu. İlk onarım ve inceleme 39,53 sn ve 29.030 token tuttu. İkinci incelemede sıfır kapasitede ilerlemeyen döngü bulundu. İlk şartnamede bu girdinin davranışı tanımlı değildi. İkinci onarım için ValueError istendi. Son tur 26,92 sn ve 28.166 token tuttu. İki onarım da aynı dallarda 1.3 onarım işlevi ayrı çağrılarla çalıştırılarak yapıldı. Beklemeler süreye dahil edilmedi. Son entegrasyon a5c6fd7. İnceleme sonrası eklenen 12 kontrol yalnız medyan hassasiyetini ölçüyor. Sıfır kapasite karşılaştırma puanına katılmadı.

Geliştirme sırasında JSON kaçışlarının gizlilik filtresine takıldığı ayrı 1.3 denemesi 33.742 token harcadı. Deneme birleştirilmedi. Bu miktar yukarıdaki karşılaştırmaya dahil edilmedi. Bu denemeden sonra aynı şartnameyle baştan çalıştırıldı. Bu yüzden 1.3 için tamamen kör tek deneme iddiası yok. Antigravity'nin geliştirme katkısı da karşılaştırma dışındadır.

## Sonuç

Bu projede tek Codex hem en hızlı hem toplam tüketimi en düşük yöntem oldu. 1.2 yalnız Codex kotasında %11,5 tasarruf sağladı. 1.3 gerçek inceleme ve düzeltme yaptı ancak toplam tüketimi artırdı. Kritik doğruluk ve ek inceleme gereken işlerde değerlendirilmesi uygun. Otomatik tasarruf varsayılmamalı.
