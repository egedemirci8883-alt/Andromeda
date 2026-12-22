# RasatNet · 22 Aralık 2026

| Ölçüm | Yalnız Codex | 0.7 | 0.8 |
|---|---:|---:|---:|
| Ana test | 1.200 | 1.200 | 1.200 |
| Stres testi | 100 | 100 | 100 |
| Codex girdi | 10.765 | 10.433 | 10.059 |
| Önbellekte | 7.552 | 7.552 | 7.552 |
| Codex çıktı | 1.406 | 1.038 | 514 |
| Codex toplam | 12.171 | 11.471 | 10.573 |
| Önbellek hariç | 4.619 | 3.919 | 3.021 |
| NVIDIA Super | 0 | 3.018 | 0 |
| Gemini Neon Medium | 0 | 0 | 21.269 |
| Sağlayıcı toplamı | 12.171 | 14.489 | 31.842 |
| Üretim | 31,219 sn | 44,425 sn | 64,140 sn |

0.8 doğrudan Codex’e göre 1.598 (%13,13), 0.7’ye göre 898 (%7,83) daha az Codex tokenı kullandı. Önbelleği çıkarınca ilk fark %34,60. Bu oranlar kota veya ücret tasarrufunu doğrudan göstermez. Toplam token ve hız açısından doğrudan Codex daha iyi sonuç verdi. Tek proje, tek üretim.

0.8’de Codex MCP sunucusu tek bir Google çağrısıyla 16 modül aldı. Andromeda bağımlılıkları ve işlev imzalarını doğruladı. 192 ön kontrolün ardından Codex, calendarx, choose, scheduler ve night modüllerini yazdı. Google girdisi 14.718, çıktı 6.551 token. Düşünme sayacı ayrıca toplanmadı. Google aşaması 49,827 sn, Codex 14,313 sn. Hesap kontrollerinin bir kısmı, testler, geliştirme, sohbet ve inceleme süresi toplamın dışında.

Tüm Codex üretimlerinde gpt-6.3-astra ve düşük akıl yürütme ayarı kullanıldı. 18 Aralık’taki iki arşivin kodu yeniden test edildi, üretim maliyetleri eski kayıtlardan alındı. İlk 1.200 kontrolde 1.087 farklı modül ve girdi çifti var. 24 çift ön kontrollerde de bulunuyor. Aynı 100 stres senaryosu 24 istasyondaki 25.000 isteği kapsıyor. Kabul ve stres girdileri üretim istemlerine verilmedi.

Deney ZIP’inde RasatNet klasöründen Python 3.12 ile çevrimdışı doğrulama için her adayı ayrı süreçte çalıştır. Kaynakları önce incele ve kısıtlı bir çalışma ortamı kullan.

```
python -I -B -S -X utf8 v08/evaluate.py direct
python -I -B -S -X utf8 v08/evaluate.py v07
python -I -B -S -X utf8 v08/evaluate.py v08
python -I -B -S -X utf8 v08/compare.py
```

generate8.py canlı üretim yapar. Tekrar sınamak için gerekmez.
