# Kanıt isteyen denetçi: tasarım

Tarih: 2026-12-30 · Durum: onaylandı, 4. adım tamam, sonuç: `sonuclar/son-olcum.md`

## Amaç

Bir açık raporu ve ilgili kodu alır, iddiayı gerçekten dener ve üç cevaptan birini verir:

- **Kanıtlandı:** Saldırı çalıştı. Girdi, çıktı ve tekrar komutu eklenir.
- **Çürütüldü:** İddia edilen saldırı ve yakın çeşitleri, doğru ortamda denendi ve çalışmadı. Bu "kod güvenli" demek değildir, yalnızca bu iddia tutmadı demektir.
- **Belirsiz:** Denenemedi. Neyin eksik olduğu yazılır (örneğin Windows sunucu ya da raporda olmayan bir dosya).

Neden: Testimizde Haiku'nun yanlış iddiaları inandırıcıydı, ama birkaç saniyelik denemeyle çürüdü.

**En kötü hata, çalışmayan bir saldırıya "kanıtlandı" demektir.** Tasarım bunu önlemek için kuruldu.

## Kapsam

Var: Python ve JavaScript; SQL injection, XSS, yetki, dosya yolu ve donma iddiaları; elimizdeki örnek boyutunda kod.

Yok: canlı sistemlere deneme, internet erişimi, başkasının güvenilmeyen kodunu Windows'ta çalıştırma, açık arama (yalnızca verilen iddiayı sınar).

## Yaklaşımlar

1. **AI saldırı kodunu yazar, Docker'da çalışır.** Her şeyi ifade edebilir. Ama AI'ın yazdığı kodu çalıştırmak risklidir, kendi başarısını kendi ilan edebilir. Linux'ta çalıştığı için Windows iddialarını deneyemez.
2. **AI yalnızca deneme tarifi yazar, tarifi bizim çalıştırıcımız uygular (seçilen).** Tarif veridir: şu dosyayı koy, şu fonksiyonu şu girdiyle çağır. AI'ın yazdığı kod hiç çalışmaz, başarıya da AI karar vermez. Tarif diline sığmayan iddialar "belirsiz" kalır.
3. **Tam yetkili ajan, terminalde kendisi uğraşır.** En esnek, en pahalı ve denetlemesi en zor yol.

2 yetmezse, belirsiz kalanlar için sonradan 1 eklenebilir.

Çalıştırarak doğrulama fikri yeni değil: ANYPoC (arXiv 2604.11950) ve SEC-bench Pro (2605.26548) benzer yoldan gidiyor. SEC-bench Pro, kurala bağlı hakemlerin de yanıldığını bildiriyor. Bu yüzden aşağıdaki kontroller var. Bu çalışmaların yalnızca arama özetleri okundu.

## Nasıl çalışır?

```
iddia + kod + bağlam
   → 1. AI deneme tarifi yazar (aracı yok, yalnızca JSON)
   → 2. Tarif denetlenir (biçim, izinli adımlar)
   → 3. Çalıştırıcı uygular: önce masum girdi, sonra saldırı, sonra çeşitleri
   → 4. Sabit kurallar karar verir
   → kanıtlandı / çürütüldü / belirsiz + kanıt dosyası
```

### Deneme tarifi

İzinli adımlar: dosya koy, SQLite veritabanı kur, nesne oluştur, fonksiyon çağır, sonucu sakla. Adımlar sırayla çalışır, böylece art arda çağrılar da denenebilir. Tarifte ayrıca şunlar bulunur:

- masum girdi, saldırı girdisi ve en çok 5 çeşit
- beklenen işaret (aşağıdaki listeden)
- çiğnenen kural: bağlamdan birebir alıntı
- gereken ortam: Linux, Windows veya fark etmez

Tarif teknik olarak bozuksa AI'a en çok 2 düzeltme hakkı verilir. Saldırının başarısız olması düzeltme sebebi değildir.

### Başarı işaretleri

AI değil, çalıştırıcı ölçer:

| İddia | İşaret |
|---|---|
| Veri sızması (SQL, dosya, yetki) | Çalıştırıcının yerleştirdiği rastgele gizli değer çıktıda |
| Tek tek harf sızdırma | Gizli değer değişince cevap da değişiyor |
| İzinsiz değişiklik | Başkasına ait kayıt veya dosya değişti ya da silindi |
| XSS | HTML ayrıştırılınca yeni bir olay, `javascript:` bağlantısı veya etkin etiket (script, iframe…) doğdu. Girdiden geçen zararsız etiket "belirsiz" yapar; kodun kendi eklediği `<br>` sayılmaz |
| Donma | Masum istek biterken saldırı 10 saniyeyi aştı |

### Karar kuralları

**Kanıtlandı** için hepsi gerekir:
1. İşaret saldırıda görüldü.
2. Aynı işaret masum girdide görülmedi.
3. Sonuç ikinci çalıştırmada tekrarlandı.
4. Alıntılanan kural bağlamda gerçekten var ve saldıran taraf o kurala göre yetkisiz. Bu son yargıyı ayrı bir model çağrısı verir; kararsızsa tarif düzelttirilir, yine kararsızsa sonuç "belirsiz" olur.

**Çürütüldü** için hepsi gerekir:
1. Masum girdi beklendiği gibi çalıştı, yani kurulum doğru.
2. Saldırı ilgili dosyadaki iddia edilen fonksiyona ulaştı.
3. Ortam iddiaya uyuyor.
4. İşaretin görülebildiği, gizli değer bilerek açığa çıkarılarak doğrulandı.
5. İddiadaki saldırı ve en az 2 çeşidi çalışmadı.
6. Tarif açığı görebiliyor: `zayif` alanındaki küçük değişiklikle kod iddia edilen açığa sahip hale getirilir, aynı girdilerden en az biri orada işaret verir ve masum girdi vermez. Yoksa tarif düzelttirilir, yine olmazsa sonuç "belirsiz" olur.

`zayif` yalnızca kopyaya uygulanır. JavaScript bu bilgisayarda çalıştığı için değişiklik yalnızca kodda geçen sözcükleri ve sabit bir listedeki yöntemleri kullanabilir; `require`, `process`, `eval` gibi sözcükler eklenemez. Bu tek başına bir sınır değildir, asıl sınır Node izinleridir.

Geri kalan her şey **belirsiz**.

## Nerede çalışır?

Saldırı girdisi hedef kodu gerçekten kandırabilir, o yüzden hedef kod korumasız çalıştırılmaz.

| Ortam | Koruma | Durum |
|---|---|---|
| Linux: Python ve JavaScript | Docker: internet yok, yönetici değil, salt okunur, bellek ve süre sınırlı | Python hazır. JavaScript için Node imajı gerekir, henüz indirilmedi. |
| Windows: JavaScript | Node `--permission`: yalnızca geçici klasöre dosya erişimi; ağ ve alt süreç yok | Hazır. Bu bir emniyet kemeridir, tam yalıtım değildir. Yalnızca kendi örneklerimizde ve senin güvendiğin kodda açılır. |
| Windows: Python | Yok | Belirsiz. İleride Windows Sandbox açılırsa eklenir; yönetici izni ve yeniden başlatma ister. |

Gizli dosya geçici klasörün içine, hedef klasörün dışına konur. Böylece izin sınırı gerçek bir klasörden çıkma saldırısını gizlemez. İzin sınırına çarpan deneme "çürütüldü" sayılmaz, "belirsiz" olur.

Rapor ve kod güvenilmez metindir. Tarifi yazan modelin hiçbir aracı yoktur, bu yüzden metne gizlenmiş bir talimat en fazla bozuk bir tarif üretir.

### 1. adımda öğrenilenler (30 Aralık 2026)

- Node 26'nın `--permission` sınırı SQLite'ı kapsamıyor: hedef kod veritabanı üzerinden dışarı dosya yazabildi. Çalıştırıcı artık veritabanı yolunu, `ATTACH`, `VACUUM INTO` ve yedeklemeyi ayrıca engelliyor.
- Node, izin sınırı açıkken fonksiyon ölçümünü kapatıyor. Bu yüzden ölçüm ayrı bir çalıştırmada, `--allow-inspector` ile yapılıyor; yalnızca "çürütüldü" demeden önce ve saldırı normal sınır altında başarısız olduktan sonra.
- Bilerek kaçmaya çalışan kod için bu hâlâ tam yalıtım değildir. Güvenilmeyen kod çalıştırılmaz.

### 2. adım denemesi (30 Aralık 2026)

- 3 JavaScript çifti, 6 iddia, tarif yazan Sonnet 5.6: 5 doğru, 0 yanlış, 1 belirsiz (m04 açıklı). Harcama 0,52 dolar (liste fiyatı).
- Belirsizin sebebi biçim kurallarıydı. Kurallar düzeltildi. Kayıtlı m04 tarifleri modelsiz yeniden denenince 6 tariften 5'i iki halde de doğru sonucu verdi; bu tekrarda kural yargısı elle verildi. Model yeni kurallarla henüz çalıştırılmadı.
- Python ortamı kuruldu: `python:3.14-slim` (kimliğiyle sabit), ağ yok, yetkisiz kullanıcı, salt okunur, 256 MB bellek, bilgisayardan bağlı klasör yok. p10, m03 ve m05 elle yazılmış tariflerle iki halde 5'er kez denendi: 30/30 doğru. Python için modele tarif yazdırılmadı.
- Linux'ta JavaScript denemesi yok: JavaScript yalnızca Windows'ta, Node izin sınırıyla çalışıyor.
- Geliştirme grubu (10 çift): j06, j08, j10, m02, m04, p01, p05, p10, m03, m05. Kalan 15 çift son ölçüme kadar denetçide kullanılmaz.

### 3. adım: geliştirme grubu (30 Aralık 2026)

- 10 çift, 20 iddia, tarif yazan Sonnet 5.6: 16 doğru, 0 yanlış, 4 belirsiz (j10 düzeltilmiş, m05 düzeltilmiş, m03'ün iki hali). Harcama 1,29 dolar (liste fiyatı); 0,63'ü m03'e gitti.
- Belirsizlerin sebepleri ve yapılan değişiklikler:
  - j10: model `/etc/passwd` yüzünden iddiayı Linux'a özel saydı. Yönerge netleştirildi.
  - m05: düzeltme saldırıyı hedef fonksiyondan önce durduruyordu. Aynı yol masum istekte fonksiyona varıyorsa artık "çürütüldü" denir ve gerekçede yazılır.
  - m03: kural bağlam yerine koddan alıntılandı, bu da son düzeltme hakkında söylendi. Artık ilk seferde, diğer sorunlarla birlikte ve bağlam metniyle bildiriliyor.
  - Tekrar eden girdi artık tarifi bozmaz; yalnızca çeşit sayısına katılmaz.
- Kayıtlı 20 tarif modelsiz olarak iki halde yeniden denendi: 38/40 doğru, 2 belirsiz, 0 yanlış. m03'ün kuralı, j10'un bir tarifindeki ortam ve bütün yargılar elle verildi; bu yüzden bu sayı modelin başarısı değildir. Model yeni kurallarla çalıştırılmadı.

### `zayif` alanıyla ilk model denemesi (30 Aralık 2026)

- p05, m03, m04; 6 iddia: 5 doğru, 0 yanlış, 1 belirsiz (m03 açıklı). Harcama 0,66 dolar; 0,50'si m03'e gitti.
- Model üç düzeltilmiş kodda da `zayif` değişikliğini ilk seferde doğru yerde yazdı. Üç "çürütüldü" tarifi gerçek açıklı kodda da denendi, üçü de açığı gördü.
- m03 açıklı: saldırı çalıştı, ama tarif `views.py`'yi doğrudan çağırdı. Bağlama göre web katmanı yalnızca `api.py`'yi çağırıyor. Yargı haklı olarak kararsız kaldı. Yönergeye saldırganın yalnızca bağlamdaki giriş noktalarını kullanacağı eklendi. Kararsız yargı artık gerekçesiyle modele bildirilir ve düzeltme hakkından yer; "ihlal değil" yargısı yeniden sorulmaz.
- m03 yeni yönergeyle yeniden denendi: 2/2 doğru, 0,54 dolar. İki tarif de `api.py` üzerinden gitti. Düzeltilmiş halde ilk `zayif` değişikliğinde içe aktarma satırı eksikti; öz sınama bunu yakaladı, ikinci tarif düzeldi. Son tarif gerçek açıklı kodda da açığı gördü.
- Kararsız yargıdan sonra düzelttirme yalnızca sahte modelle sınandı; bu denemede gerekmedi.

### Güvenlik incelemesi (30 Aralık 2026)

Aracın kendi kodu, denenen kod kötü niyetliymiş gibi incelendi. Bulunanlar ve yapılanlar:

- Asıl SQLite sınıfına kalıtım zincirinden ulaşılıp geçici klasör dışındaki veritabanları okunup yazılabiliyordu. Asıl sınıf artık hiçbir nesneden ulaşılabilir değil.
- Node izinleri `process.kill` ve süreç önceliğini kapsamıyor; denenen kod başka programları kapatabiliyordu. Bunlar ve inspector kapatıldı.
- `zayif` denetimi, sözcük parçalanarak aşılabiliyordu. Artık değişen dosyanın bütününe bakılıyor.
- `kod/` içindeki klasör bağlantısı dışarıdaki dosyaları da topluyordu. Artık atlanıyor.
- Çıktı ve disk sınırsızdı. Çıktı 5 milyon karakterde, JavaScript'in yazdığı dosyalar yaklaşık 200 MB'ta durduruluyor.
- **Kapanmayan:** Denenen kod ölçümle aynı süreçte çalışıyor; bilerek aldatmaya çalışan kod sonucu taklit edebilir. En kolay yolu kapatıldı, tamamı kapatılamaz.

Düzeltmelerden sonra kayıtlı tarifler modelsiz yeniden denendi: çiftler 57/60, geliştirme 68/68, platform 14/15, yanlış karar 0. İnceleme de Claude tarafından yapıldı; bağımsız değildir.

## Nasıl ölçeriz?

Elimizdeki çiftler burada işe yarıyor: **açıklı kod için yazılmış doğru bir iddiayı düzeltilmiş koda uygularsak, cevabı belli bir yanlış iddia elde ederiz.**

- 25 gerçek iddia: her çiftten bir tane, açıklı kodda → "kanıtlandı" beklenir.
- 25 yanlış iddia: aynı metin, düzeltilmiş kodda → "çürütüldü" beklenir.
- Haiku'nun 4 yanlış cevabı (j08, j10, iki kez m04) → "çürütüldü" beklenir.
- 15 yeni platform iddiası (Windows, Node, Python davranışı; doğru ve yanlış karışık). Cevapları önce elle çalıştırılıp kesinleştirilir.

10 çift geliştirirken kullanılır (j08, j10 ve m04 bu gruptadır, çünkü sonuçlarını zaten biliyoruz), 15 çift sona kadar açılmaz. Denetçiye hangi halin verildiği söylenmez.

**Başarı ölçütü (açılmamış 15 çiftte):**

- Yanlış iddiaya "kanıtlandı": 0
- Gerçek iddiaya "çürütüldü": 0
- Gerçek iddiaların en az %80'i kanıtlandı
- "Belirsiz" oranı ayrıca bildirilir, başarı sayılmaz

Bu kadar az örnekte 0 hata, gerçek oranın sıfır olduğunu göstermez. Belirsizlik aralığıyla yazılır.

## Kullanım

```
python denetle.py --kod klasor --iddia rapor.md --baglam baglam.md
```

Çıktı: tek satır karar, bir cümle gerekçe, denenen girdiler ve kanıt dosyası.

## Yapım sırası

1. Çalıştırıcı ve işaretler, elle yazılmış 6 tarifle (3 JavaScript çifti). Model çağrısı ve Docker gerekmez.
2. Docker ortamı (kullanıcı Docker'ı açar, imaj indirmeyi onaylar) ve tarif yazan model. Deneme: 3 çift × 2 hal = 6 iddia. Harcama gösterilir, durulur.
3. 10 çiftlik geliştirme grubu. Harcama gösterilir, durulur.
4. 15 platform iddiası ve açılmamış 15 çiftle son ölçüm; ayrı onayla.

Tarifi Sonnet 5.6 yazar: testte hatasızdı ve Opus'tan ucuzdu. Harcama 2. adımdan önce bilinmiyor, çünkü tarifler önceki cevaplardan uzun olacak.

## Bilinen sınırlar

- 6. çürütme kuralı son ölçümden sonra eklendi. Yalnızca 6 iddiada denendi (aşağıdaki not); bağımsız örnekle ölçülmedi.
- `zayif` iddiadan farklı bir açık yaratırsa kör tarif yine gözden kaçabilir.
- Girdi metninin içine veri klasörünün yolu yazılamıyor (`open('…')` gibi iddialar); böyle iddialar "belirsiz" kalabilir.
- Örnekler küçük. Büyük projede kurulum tarifi çok daha zor olur.
- Örnekleri, iddiaları ve denetçiyi Claude yazıyor. Kullanıcının gerçek hayattan, izinli ve gizli bilgi içermeyen birkaç raporu bu körlüğü azaltır.
- "Çürütüldü" yalnızca denenen iddia ve ortam için geçerlidir. Node veya Windows sürümü değişirse sonuç da değişebilir.
- XSS tarayıcıda değil, HTML ayrıştırıcıda sınanır.
