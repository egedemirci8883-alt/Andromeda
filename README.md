# Andromeda · Masaüstü 0.9.5

**0.9.5** ile çapraz inceleme ve kontrollü entegrasyon (`andromeda/review.py`) eklendi. Görev sahibi kendi dalını onaylayamaz (`SELF_REVIEW_FORBIDDEN`); eş düzey diğer mühendis inceleme paketini (`build_review_packet`) ve kabul koşullarını onaylayarak tam commit SHA değerine sabitler (`STALE_REVIEW` koruması). `controlled_integrate`, eş düzey onay ve geçen test kapısı olmadan `integration` dalına birleştirme yapmaz; ana dal korunur. Proje merkezinde **Çapraz incelemeler** bölümü ve görev kartında **Çapraz inceleme** düğmesi yer alır.

**0.9.4** ile alana göre dönüşümlü liderlik (`andromeda/leadership.py`) ve proje merkezinde **Alana göre liderlik** panosu eklendi. Uydurma skor kullanılmaz; lider seçimi %5 kota korumasına, ajan başına en az 3 yerel doğrulama sonucuna (doğruluk, ilk denemede başarı, medyan süre) ve açık kaynaklı karşılaştırılabilir yayımlanan ölçütlere dayanır. Ölçüm yoksa karar açıkça `Doğrulanmadı · varsayılan` olarak gösterilir ve diğer mühendis otomatik çapraz inceleyici eşleştirilir. `Andromeda.pyw` sürümü dinamik kontrol eder.

**0.9.3** ile yerel paralel oturum koordinatörü (`andromeda/sessions.py`) ve proje merkezinde **Paralel oturumlar** paneli eklendi. Codex ve Gemini aynı çalışmada kendi izole Git çalışma ağaçlarında eşzamanlı oturum açabilir; ajan başına tek aktif kiralama (`AGENT_BUSY`) ve oturumlar arası ayrık dosya sahipliği SQLite `BEGIN IMMEDIATE` kilidiyle korunur. Süresi dolan oturumlar kirli çalışma dosyalarına dokunmadan kurtarılır (`LEASE_EXPIRED`); oturum kapanışı doğrulama kanıtı yerine geçmez.

**0.9.2** ile yerel Git Worktree altyapısı (`andromeda/worktree.py`) ve proje merkezinde görev bazlı dosya sahipliği eklendi. Aynı dosya veya klasör Codex ve Gemini arasında paylaşılamaz; özel dosyalar (`.state`, `.env*`, `*.db`, `*.key`, `*.log`) engellenir. Ayrı `andromeda/<run_id>/{codex,gemini,integration}` çalışma ağaçları oluşturulur; kirli çalışma alanları korunur, ana dala doğrudan birleştirme yapılmaz, çakışmada veya test başarısızlığında entegrasyon geri alınır.

Görev kartındaki **Mesaj** ile Codex veya Gemini adına kısa kayıt oluştur. **İletişim** bölümünde bir mesajı kopyalayabilir, içe aktarabilir veya okundu olarak işaretleyebilirsin. Örneğin `T1 REQ M1 | Şema gerekli` birinci görevde M1 kaydına atıfta bulunur. Kayıt metni kopyalanmaz. Bu paneldeki mesajlar yereldir ve kendiliğinden model başlatmaz. Gerçek görev devri için Codex’in Andromeda MCP bağlantısı kullanılır.

Masaüstünden **Andromeda 0.9** kısayolunu aç. Yeni proje oluştur, hedefini kaydet ve kabul koşullarını yazarak Codex ile Gemini arasında görevleri paylaştır. Görev metni düğmesiyle gerekli kararları seçip kopyalayabilirsin. Çalışmayı ilgili uygulamada başlat. İnceleme sonunda test sonucunu elle gir. Panel bu kaydı doğrulanmış iş olarak sayar. Canlı ajan takibi veya otomatik kod çalıştırma yapmaz.

Proje merkezi http://127.0.0.1:18769/studio.html adresinde çalışır. Kayıtlar .state/studio.db içindedir. Kotaları kontrol et düğmesi iki sağlayıcıya kota sorgusu gönderir. Proje metni gönderilmez. Eski görev ekranına Görev ajanı bağlantısından ulaşabilirsin. Bu ekranın bulut seçenekleri için 0.8 kuralları geçerlidir.

0.8 klasörü ve kısayolu bağımsızdır. 0.9 kendi CLI dosyası yoksa yanındaki Andromeda klasörünün doğrulanmış agy.exe dosyasını kullanır. 0.8 üzerinden kayıtlı MCP aracını değiştirmez. ZIP dosyası kişisel kayıtları ve Google CLI dosyasını içermez.

## 0.8 özellikleri

**Görev ajanı → Codex → Kotaları kontrol et** ile Codex ve Google için beş saatlik ve haftalık kalan yüzdeleri görebilirsin. Bu düğme model çalıştırmaz. Tek başına Gemini için insan modunda Antigravity modelini seç. Ortak görev için Codex’e “Rutin ve paylaşılabilir parçaları andromeda_antigravity ile bir kez hazırla, kontrol et ve entegrasyonu sen yap” yaz. 0.8 öncesinde açılmış bir Codex oturumunda yeni araç görünmüyorsa yeni bir Codex oturumu aç.

MCP aracı varsayılan olarak önizleme yapar. Onaylı bir işte preview=false seçildiğinde en fazla 8.500 karakterlik metin tek Google görevine gider. Üretilen kod çalıştırılmaz. Codex denetimi ve proje testleri ayrıca yapılır. Taraflar birbirlerine hesap bilgisi aktarmaz. Mevcut NVIDIA, OpenCode ve hibrit seçim yolları ayrı çalışır. Ek kredi güvencesi için otomatik seçim yerine yeni Antigravity yolunu kullan.

Google CLI kişisel oturumla çalışır. Komut bazında ek krediler kapalıdır. CLI doğrulanamazsa veya kota bilgisi alınamazsa bu akış durur. [Google kota ilkeleri](https://antigravity.google/docs/plans/) ve [Codex kredi koşulları](https://help.openai.com/en/articles/12642688-chatgpt-rate-card-for-plus-pro-and-business) geçerlidir. Bu sürüm kullanıcı hesabında otomatik ödeme ayarlarını değiştirmez.

Bu bilgisayarda imzası SHA-512 özetiyle kontrol edilmiş Antigravity CLI 1.6.2 özel .state klasöründe kurulu. ZIP kullanıcı verilerini, oturumları veya Google çalıştırılabilir dosyasını içermez. Aynı bilgisayarda güncellerken .state klasörünü koru. Başka bir Windows bilgisayarda [resmî CLI](https://antigravity.google/docs/cli/install/) 1.6.2 dosyasını .state/agy.exe konumuna yerleştir ve kişisel Google hesabıyla giriş yap. Sürüm değişirse paket özeti ve kredi kontrolleri yeniden doğrulanmalıdır.

[RasatNet 0.8 ölçümleri](RASATNET-08.md)

**Görev ajanı → Model → DeepSeek V4.1 Flash 1214 Free · OpenCode** ile tek görev gönderebilirsin. Önizlemeyi inceleyip OpenCode Free ile çalıştır düğmesini kullan. Gönderilen içerik buluta gider. Yalnız paylaşılabilir veriler kullan. Modelin ücretsiz erişimi geçici olabilir. Fiyat doğrulanamazsa veya ücretsiz kota biterse bu yol durur. İkinci denetçi ve ücretli yedek model kapalıdır. Bu kısıt yalnız Free seçimine aittir. Hibrit seçim mevcut NVIDIA ayarlarını kullanır.

MCP aracı `andromeda_deepseek_free` varsayılan olarak yalnız önizleme yapar. Açıkça izin verilen içerik için `preview=false` üretim ister. OpenCode 2.4.3 istemcisinin sistem yolunda bulunması gerekir. Ücretsiz kullanım sınırı nedeniyle ilk canlı testte yanıt alınamadı.

Windows üzerinde Türkçe sohbet, Python taslağı ve test arayüzü. Masaüstündeki **Andromeda** simgesini aç. Terminal gerekmez. Arayüz Edge uygulama penceresinde, yalnızca bu bilgisayardaki `127.0.0.1:18766` üzerinde çalışır. Son pencere kapandıktan yaklaşık 30 dakika sonra boşta kalan hizmet durur.

## Görev ajanı ve Codex

**0.7** sürümü bağımsız Python işlevlerini en fazla üçlü gruplarda toplar. Codex sekmesinde son çıktılardaki grup ve işlev sayıları görünür. Eski tekil görevler aynen çalışır. Gruplu üretim isteğe bağlıdır. [RasatNet ölçümü](RASATNET.md) bu seçeneğin hız ve token kullanımına etkisini gösterir.

Codex, `andromeda_batch` aracına modüllerin `name`, `contract`, `entry`, `args`, `api`, `needs` ve `risk` alanlarını verir. Örnek bir arabirim `size(x) -> int` biçimindedir. Yalnız basit ve saf bir bağımlı işlev için `portable=true` kullanılabilir. Kritik işleri Codex üstlenir.

1. Varsayılan çağrı önce yerel planı gösterir. Paylaşım izni olan bir işte `execute=true` yalnız ilk hazır grubu Super’a gönderir. Yanıtın `names` alanını denenenler listesine ekle.
2. `sources` kaynaklarını gözden geçir ve güvenilir proje ortamında sına. Sonraki çağrılara tüm denenenleri `attempted`, yalnız başarılı olanları `verified` listesiyle ilet. Başarısız modüller tekrar gönderilmez.
3. `finish=true` kalan modüllerin sözleşmeleriyle doğrudan ihtiyaç duyulan hazır işlevlerin imzalarını birleştirir. Bu adım yereldir. Codex kalan işleri tamamlayıp bütün projeyi yeniden sınar.

Python tarafında `andromeda.packets.review` güvenilir test koşucusuna modül adı, kaynak ve önceden doğrulanmış kaynakları verir. Koşucu test sayısını ve hata listesini döndürür. Yalnız yeni model çıktıları için `fresh` kullan. MCP sunucusu oluşturulan kodu çalıştırmaz. Özel veri ve erişim anahtarlarını isteklerden uzak tut.

**0.6** sürümünde Codex sekmesi bileşenleri, doğrulanan model çıktılarını ve yerel düzeltmeleri gösterir. Bağlantı testi görev planını ve tamsayı kontrolünü de dener. İşlem sırasında model çağrısı yapılmaz.

Çok modüllü işlerde Codex önce `andromeda_plan` aracına her modülün adını (`name`), sözleşmesini (`contract`), bağımlılıklarını (`needs`) ve riskini (`routine`, `money` veya `critical`) verir. `andromeda_component` yalnızca sözleşme ve kaynak SHA-256 değerleri doğrulanan paketli parçaları döndürür. Görevlerin bir kısmı bağımsızsa ve paylaşım için uygunsa `andromeda_task` üzerinden her biri bir kez gönderilebilir. `andromeda_check` Python kodunu çalıştırmadan inceler. Yerel testlerden geçen adlar `verified` alanıyla plana verilince kalan işler tek listede toplanır.

Proje testlerini bağlamak için `andromeda.quality.review_batch` kullanılır. Ana uygulama gözden geçirilmiş kaynakları ve kendi test koşucusunu sağlar. Koşucu modül adı ve metnini alıp `count` ve `failures` döndürür. İsteğe bağlı `guard` yalnızca sözleşmede açıkça belirtilen parametre, kesin tip ve hata kodunu içerir. Bir düzeltme denemesi yapılır. Yeniden sınanmayan bir değişiklik kabul edilmez. Yalnız yeni türetilen modül adlarını `fresh` listesine ekle. Aynı sözleşmede Super en az üç denemeden sonra üçte ikinin altında başarı gösterirse planlayıcı o işi Codex’e bırakır. Test koşucusu güvenilir bir ortamda çalışmalıdır. MCP üzerinden kullanıcı kodu çalıştırılmaz.

Deney sonuçları ve sınırlar [PazarLab raporunda](PAZARLAB-06.md) bulunuyor.

**0.5** sürümünde Codex sekmesindeki **MCP bağlantısını sına** düğmesi, kayıtlı araçları yeni ve geçici bir Codex uygulama sunucusunda denetler. Durum ve görev önizlemesi için model üretimi yapılmaz. Yeni `andromeda_cases` aracı açıkça istenen toplu Türkçe yönlendirme testleri içindir. Bir konu için on komut ister, yerelde doğrular ve yalnızca başarısız sıra numaralarını ve sayaçları döndürür. `repair=true` ile en fazla bir ek istekte eksik satırları düzeltmeyi dener. Sonuç dosyası `senaryolar.csv` adıyla alınabilir. Bu denetim, Türkçenin doğallığını veya olgusal doğruluğu garanti etmez.

Otomatik seçimde bazı çok kısa ve sayısı belirtilmiş küçük test görevleri Codex’te kalır. **60 komutluk ölçümde** doğrudan Codex 11.118, Andromeda ile denetim akışı 10.240 Codex tokenı kullandı. Super ayrıca 3.334 token harcadı. Uygulama sunucusu bağlantısı ve dokümanlar için [sürüm notları](CHANGELOG.md) dosyasına bak.

**Hibrit kullanım** için Codex’e “Mimariyi sen tasarla. Bağımsız test taslağını Andromeda’ya hazırlat ve sonuçları kontrol et.” diyebilirsin. Her bağımsız işin kapsamına ve zorluğuna Codex karar verir. Andromeda’ya verilen işler dışında diğer sohbetlere veya dosyalara erişim yoktur.

| Codex seçimi | İş bölümü |
|---|---|
| `tiny` | Görev devri gerektirmeyen işler Codex’te kalır. |
| `simple` | Kısa metin dönüşümü için yerel Qwen 4B, özet ve sınıflandırma için Lightning kullanılır. Kod ve test yazımı Super’a ayrılır. |
| `routine` | Super bağımsız ve denetlenebilir bir taslak üretir. |
| `complex` | Model çağrısı yapılmaz. Zor kısmı ve nihai kararı Codex üstlenir. |
| `auto` | Zorluk verilmezse yerel kurallar görev türüne göre seçim yapar. |

Codex, `andromeda_task` çağrısında `complexity` seçebilir. `preview=true` yönlendirmeyi hiçbir üretim modeli çağırmadan kontrol eder. Mimari, veri taşıma, entegrasyon veya kritik hata işaretleri düşük zorluk seçiminin önüne geçer. Kurallar metne dayanır ve her durumu tanımayabilir. Kapsam belirsizse Codex işi bölmelidir. MCP üzerinden CSV dışındaki girdiler için toplam 6.000, yerel metin görevlerinde 2.000 karakter sınırı uygulanır. `tests` aracı üç ila on test senaryosunu Markdown ve CSV olarak verir. Biçim denetlenir, üretilen kod çalıştırılmaz.

`handoff` yanıtı işi çağrıyı yapan Codex’e bırakır. Bu yanıt yeni bir Codex oturumu başlatmaz. Başarısız yerel görev buluta taşınmaz. Masaüstü panelinde **Codex için taslak hazırla** yalnız görev metnini aktarır. Göndermeden önce metni kontrol et. Yeni bir Codex sorgusu ayrıca onay ister.

**Codex** sekmesi son 24 saatteki MCP işlerini sayar. Tamamlanan işler, önbellek veya birleştirmeyle yeniden kullanılanlar, Codex’te kalanlar ve geri dönenler ayrı gösterilir. Model süreleri ve bildirilen tokenlar başarılı yeni çıktılara aittir. Hata ile sonuçlanan bir çağrı da ücret veya kota tüketmiş olabilir. Bu rakamlar Codex’in tasarrufunu ölçmez.

**İnsan** modunda görev yazabilir, **Codex** modunda devredilen işleri izleyebilir ve yeni görev kabulünü duraklatabilirsin. İki modda da **Karar defteri** üzerinden [kararları](KARARLAR.txt) açabilirsin. Aynı tarayıcı son seçimi hatırlar. Mod değiştirmek arka planda görev kabulünü etkilemez. Codex işlem yaptığında sağ üstte sessiz bir gösterge belirir. Durum sorguları göstergeyi tetiklemez.

MCP araçları arasında yerel durum için `andromeda_status`, açıkça devredilen işler için `andromeda_task`, devamı için `andromeda_reply` bulunur. Son araçta dosya adı, başlangıç konumu ve karakter sayısı seçilebilir. Aynı sunucu sürecindeki eşzamanlı özdeş görevler tek istekte birleşir. İlk kurulumun ardından eski araçları gösteren oturumlar için yeni bir Codex sohbeti aç.

Kısayol doğrudan görev ekranını açar. **Planı göster** gönderilecek içeriği yerelde gösterir. **Görevi çalıştır** tek tıkla seçili rotayı uygular. Bulut görevlerinde ikinci modelin denetimi isteğe bağlıdır ve bir ek istek tüketir. CSV analizinde ham satırlar bilgisayarda kalır. Sütun adları ve toplu değerler modele gider. Sayıları uygulama hesaplar. Modelin önerisi biçim kontrolünü geçerse özete eklenir.

Bu bilgisayarda yeni bir Codex sohbetinde **Andromeda’ya asal sayı kontrolü için Python fonksiyonu yazdır** diyebilirsin. Codex yerel MCP bağlantısından görev verdiğinde uygulama penceresi kapalı da olsa işlem yürür. Tüm sohbetleri izleyen bir kural kurulmadı. Yalnızca genel veya kurgusal veri kullan. Gizli bilgi filtresi tüm özel verileri tanıyamaz. Oluşturulan kod otomatik çalıştırılmaz.

MCP üzerinden gönderilen aynı görev için sonuç 24 saat yeniden kullanılabilir. İlk çağrı en çok 1.850 çıktı tokenı ister. Codex ilk yanıtta en fazla 800 karakterlik önizleme alır ve gerekirse tam çıktıyı isteyebilir. Codex görev devri ve yanıtı işlerken kota kullanabilir. Çıktılar bilgisayarda .state/artifacts klasöründe kalır. Önbellek süresinin dolması çıktı dosyalarını silmez.

**ChatGPT ve Codex** sayfasında ChatGPT web sohbetine aktarım elle yapılır. **Codex’e danış** ayrı bir işlemdir ve onay verirsen Codex kotası kullanabilir. Bu yön çevrimdışı testte temsili yanıtla doğrulandı.

## Kullanım

- **Dosya düzenle** ile bir UTF-8 kaynak dosyası seç. En fazla 5.000 karakter ve 700 satır desteklenir. Değişikliği tarif et, satır farkını incele ve kaydetmeyi onayla. Bulut seçersen dosyanın tamamı ve talimatın gönderilmeden önce ayrıca onay istenir. Hassas dosyaları buluta gönderme. Diskteki içerik değişmişse dosyayı yeniden seç. Son değişikliği geri alma kopyası yalnızca dosya açıkken bellekte kalır. Dosyadaki kod çalıştırılmaz.

- **Sohbet** metin yanıtı verir. Enter gönderir, Shift + Enter yeni satır açar. Durdur düğmesi üretimi keser. Son on sohbet sekme oturumunda tutulur.
- **Kod yaz** Python çözümü ve birim testleri hazırlar. **Kod taslakları** bölümünde son 20 işteki taslakları açabilir, kopyalayabilir ve indirebilirsin. Yeni taslaklar otomatik çalıştırılmaz.
- **Modeller** ekranında Nemotron Super VL, Ultra veya Lightning seçilebilir. Aynı ekranı mesaj kutusundaki model adına tıklayarak açabilirsin. Yeni sohbetler yerel başlar. Bulutta mesaj ve yalnızca o sohbette aynı modelle yapılan son konuşma turları NVIDIA'ya gider. Kod modunda yalnız görevle kodlama talimatı gönderilir. Yereldeki hafıza ve diğer profillerdeki sohbetler paylaşılmaz.
- **Token sayacı** son isteğin yanıt tavanından sağlayıcının bildirdiği çıktı tüketimini çıkarır. Tıklayınca girdi, çıktı, ölçülen sohbet toplamı ve yerelde boş bağlam görünür. Yanıt sınırı her istekte yenilenir. NVIDIA canlı doğrulamada hesapta kalan toplam token kotasını bildirmedi. Sayacın değeri hesap bakiyesi değildir.
- **Test merkezi** incelenmiş örnek kodu, test altyapısını, okuma iznini ve yerel Cline bağlantısını sınar. **Ayarlar** üzerinden yerel modele ayrılan belleği elle boşaltabilirsin.

### Bağlantılar ve sınırlar

NVIDIA bağlantısı önce `NVIDIA_API_KEY` ortam değişkenini, yoksa mevcut Cline ayarlarındaki doğrulanmış NVIDIA adresinin anahtarını kullanır. Anahtar tarayıcıya aktarılmaz ve pakete konmaz. İstekler doğrudan [NVIDIA API](https://build.nvidia.com/nvidia/nemotron-3.5-super-vl-120b-a12b/apireference) üzerinden gerçekleşir. Mistral Large 4 denemesinde HTTP 410 alındı. Bu sürüm kapalıdır. Super ve Lightning son canlı testleri geçti. Ultra iki kez HTTP 503 döndürdüğü için otomatik seçim dışında bırakıldı. Hesaba özel ücretsiz kullanım ve olası ücretler doğrulanmadı.

Bulut sohbeti en çok 2.048, kod üretimi 2.500 çıktı tokenı ister. Bulutta otomatik tekrar ve ücretli yedek sağlayıcı yoktur. Yerel sohbet tavanı 1.450 çıktı tokenıdır. Yerel model ve Cline geçidi dışarıdan buluta yönlendirmez. Görev ajanı yerel Qwen veya NVIDIA kullanır. Arayüz kontrolü dışındaki diğer uygulamaların GPU kullanımını Andromeda engelleyemez.

### Diğer açılış yöntemleri

Bu bilgisayardaki kısayol proje klasöründeki [Andromeda.pyw](Andromeda.pyw) dosyasını Python 3.12 ile açar. Arşivden çalıştırıyorsan Python 3.12, [paket bağımlılıkları](requirements.txt) ve yerel mod için Ollama modelleri gerekir. Bu arşiv model ağırlıklarını veya kimlik bilgilerini içermez.

## İsteğe bağlı terminal araçları

[Andromeda.cmd](Andromeda.cmd) dosyasına çift tıkla. **9** ile kendi Python görevini gir. **2** ile mevcut modelleri ve bağlantıyı kontrol et. **0** ile çık.

> Bir tamsayı listesindeki tekrarları ilk görülme sırasını koruyarak kaldıran benzersiz(liste) fonksiyonunu yaz.

Çıktıda `REVIEW` görünmesi taslağın hazır olduğu anlamına gelir. Terminalde gösterilen `incele.txt` dosyasında çözüm ve testler birlikte yer alır. Aynı klasördeki `files.json` dosyası makinece okunabilir kopyadır. Taslaklar `.state/proposals/<iş kimliği>/` altında kalır. Özel bilgiler içeren görevler yazarsan üretilen metin de bu bilgileri içerebilir.

**Profil geçişi** — Yerel sorular ve kodlama farklı bağlam boyutları kullanır. Terminalde diğer profil bellekteyse Andromeda işlemi durdurur. Ollama'nın profili boşaltmasını bekle veya başka iş çalışmadığından eminsen menüde **8** seçeneğiyle onay ver. Bu işlem model dosyalarını korur.

## Komutlar

Proje klasöründe PowerShell ile `.\Andromeda.cmd doctor` biçiminde çalıştır. Terminalde özel karakterli görevleri menüden girmek daha kolaydır.

| Menü | Komut | İşlev |
|---|---|---|
| 1 | `ask` | Tek seferlik yerel soru, Qwen 4B, 4.096 bağlam |
| 2 | `doctor` | Python, Cline, Ollama, yüklü modeller ve beklenen model özetleri |
| 3 | `probe` | Yerel araç çağrısında sentetik okuma reddi ve kabulü |
| 4 | `draft` | T001 şartnamesinden CSV taslağı |
| 5 | `reviewed` | İncelenmiş ve özeti sabitlenmiş Qwen örneği üzerinde 10 vaka ve iki test |
| 6 | `history` | Son 20 işin son durumu |
| 7 | `cline-check` | Geçici Cline CLI profili ile yerel yanıtı ve HTTP kaydını birlikte kontrol eder |
| 8 | `release` | Tanınan tek profili onayla bellekten çıkarır |
| 9 | `code` | Kendi Python görevine çözüm ve unittest taslağı, 65.536 bağlam |
| — | `test` | Çevrimdışı otomatik testler |
| — | `reference` | Bağımsız referans çözümün doğrulanması |
| — | `smoke` | Gerçek yerel HTTP, kimlik kontrolü ve SSE akış testi |
| — | `cline` | Geçici deneme klasöründe elle onaylanan Cline Plan oturumu |
| — | `serve` | Yerel uyumlu HTTP geçidi, Ctrl+C ile durur |

## Kurulu ortam ve sınırlar

- Bu makinedeki Python 3.12, Ollama ve Cline CLI 3.0.76 kullanıldı. [Paket sürümleri](requirements.txt) kayıtlı. Ollama adresi `127.0.0.1:11434`. Andromeda kalıcı arka plan servisi kurmaz.
- [Model kayıtları](config.json) kurulu modellerin SHA-256 özetlerini içerir. Model değişirse kullanımdan önce eski ve yeni profilleri karşılaştır, yeni özeti doğrula ve aynı testleri tekrarla.
- Gateway yalnız `127.0.0.1:18765` üzerinde çalışır. `GET /health` açık. `GET /v1/models` ve `POST /v1/chat/completions` için Bearer anahtarı gerekir. Desteklenen profil adları `local` ve `code`. Bağımsız `serve` için oturumluk, rastgele, en az 24 ASCII karakterli `ANDROMEDA_TOKEN` gerekir. Cline ve dahili komutlar kendi geçici anahtarını üretir.
- Cline 3.0.76 için ayrı ayar, veri, kanca ve örnek klasörü kullanılır. [CLI modlarına](https://github.com/cline/cline/blob/main/apps/cli/README.md) uygun şekilde otomatik onay açıkça kapatılır. İlk denemede varsayılan uzak adrese giden sentetik istek anahtar hatası aldı. Profil biçimi düzeltildikten sonra yerel geçit adresi ve yanıtı ayrıca doğrulandı. Sürüm değişirse önce `cline-check` çalıştır.
- Cline ayar ayrımı ve proxy ayarları işletim sistemi seviyesinde yalıtım sağlamaz. Etkileşimli oturum yalnız sentetik dosyada, gözetim altında denenmeli. Sağlayıcı veya model farklıysa oturumu bitir. Kişisel projelerle gözetimsiz çalışma açık değil.
- Üretilen kod iki denemeyle sınırlı. Sözdizimi ve özel görevlerde testin çağırdığı isimler kontrol edilir. İş mantığı için insan incelemesi gerekir. Menü 5 yalnızca önceden incelenen örneği çalıştırır. Yeni taslağı çalıştırmaz.
- SQLite ve JSONL dosyaları `.state` altında tutulur. İstem içeriği ve erişim anahtarları olay kaydına yazılmaz. `.state` Git dışında. Ana Ege AI klasörü, Open WebUI ve kullanıcının Cline ayarları bağımsızdır.

## 15 Aralık 2026 · Doğrulama özeti

| Deney | Sonuç |
|---|---|
| Çevrimdışı test paketi | 63/63 başarılı |
| Ağ geçidi | HTTP 200, yerel SSE sonu ve yetkisiz istemci reddi doğrulandı |
| Cline → Andromeda → Ollama | 4.096 bağlam yetersiz kaldı. 65.536 bağlamda 4.500 girdi tokenı ile OK yanıtı alındı |
| Yerel okuma aracı | Ret ve kabul birlikte geçti. Bu otomatik deney Andromeda adaptöründe yapıldı |
| CSV görevi | İlk taslaklar hatalıydı. Talimatlar düzeltildi. Son incelenen Qwen sürümü 10/10 vaka ve 2/2 birim testinden geçti |
| NVIDIA | Super ile MCP üzerinden Python taslağı, Lightning ile arayüzden CSV analizi doğrulandı |

**Kalan işler** — Cline arayüzündeki insan onaylı ret ve kabul testi, çalışma alanı için işletim sistemi yalıtımı, iş ağacının iptali, sağlayıcı doğrulaması ve 10 farklı görevli karşılaştırma hâlâ açık. 10 CSV vakası tek görevin kontrolleridir. Bu sürümde maliyet veya Codex kotası tasarrufu ölçülmedi.

[Başlangıç mimarisi](BLUEPRINT-v1.1.md) · [Pilot şartları](PILOT.md) · [Özgün T001](T001.json). Bu üç dosya başlangıç planını korur. Çalışan sürüm için bu kılavuzu esas al.
