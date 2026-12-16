# 60 Türkçe komutla yönlendirme deneyi

Altı konuda onar komut üretildi. Tekil satırlar 9–22 kelime, konu sözcüğü, tek zorunlu ifade ve çalışan yönlendiricinin seçtiği model üzerinden kontrol edildi. Her iki tarafa aynı yerel kurallar uygulandı. Serbest metnin doğallığı otomatik olarak puanlanmadı.

| Ölçüm | Doğrudan Codex | Andromeda ve Codex |
|---|---:|---:|
| Codex girdi | 9.559 | 10.002 |
| Girdideki önbellekli bölüm | 7.552 | 7.552 |
| Codex çıktı | 1.559 | 238 |
| Codex toplam | 11.118 | 10.240 |
| Önbellek hariç girdi ve çıktı | 3.566 | 2.688 |
| NVIDIA Super tokenı | 0 | 3.334 |
| Geçen satır | 56/60 | 60/60 |
| Ölçülen çalışma süresi | 42,42 sn | 54,17 sn |

Toplam Codex kullanımı 878 token (%7,90) azaldı. Önbellekli girdi çıkarıldığında azalma %24,62 oldu. Toplam sağlayıcı token sayısı yükseldi. Modellerin token birimleri, ücretleri ve abonelik kotaları farklı olabileceğinden bu fark fiyat veya kota tasarrufu olarak yorumlanamaz.

**Deney kapsamı.** Codex CLI üzerinden iki ayrı geçici oturum, aynı varsayılan model ayarı ve düşük akıl yürütme düzeyi kullanıldı. İlkinde Codex bütün komutları üretti. İkincisinde yerel Python istemcisi kayıtlı Codex uygulama sunucusu üzerinden altı grubu Andromeda’ya gönderdi. Bu dağıtım adımında bir dil modeli çalıştırılmadı. Super altı üretim ve iki düzeltme isteği aldı. Yerel düzenlemeler 28 satıra uygulandı, model üç satırı düzeltti. 59 satır kontrolden geçti. Son aşamada Codex altı örneği ve eksik sıra numaralarını gördü. Bir eksik satırı tamamladı ve altı örneği yeniden yazdı. Tam dil denetimi yapılmadı.

İlk grup kaydedildikten sonra sonuç bildiriminde bir alan hatası oluştu. Onarım sonrasında aynı grup önbellekten okundu. İlk üretimin 23,609 saniyesi ve 841 tokenı karşılaştırmaya bir kez eklendi. Süreler hata ayıklama, geliştirme, bu belgeyi hazırlama ve operatör bekleme zamanını kapsamaz. Her yöntem yalnızca bir kez denendi.

## Tekrarlama

Önce uygulamayı kur ve Codex’in MCP kaydını yerel kontrolle doğrula. Ayrı bir deneme kopyası kullan. Sonuçlar proje klasörünün yanındaki `Andromeda-05-karsilastirma` dizinine yazılır. Canlı denemeler kota tüketir. `direct` ve `review` birer Codex çağrısı yapar. `mcp` en fazla sekiz NVIDIA isteği yapar. `report` yerelde çalışır.

```powershell
.\.venv\Scripts\python.exe benchmark.py direct
.\.venv\Scripts\python.exe benchmark.py mcp
.\.venv\Scripts\python.exe benchmark.py review
.\.venv\Scripts\python.exe benchmark.py report
```

Önbellek durumu ve model sürümleri yeni sonuçları değiştirebilir. 0.4 sürümünün daha küçük, on satırlık pilotunda Codex kullanımı %2,57 artmıştı. Görev boyutu ve doğrulama yükü yönlendirme kararında birlikte değerlendirilmelidir.
