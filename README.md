# prove-the-vuln (Kanıt isteyen denetçi)

Yapay zekâ "bu kodda güvenlik açığı var" dediğinde ona inanmak yerine saldırıyı gerçekten deneyen küçük bir araç. Kararı **kanıtlandı**, **çürütüldü** ya da **belirsiz** olur.

*English: a small experiment that checks AI-written vulnerability claims by running them. A model writes a test recipe as data; a fixed runner executes it in a restricted environment and measures the effect. Code comments and docs are in Turkish.*

> **Uyarı**
> - `ornekler/` ve `platform_iddia/` içinde **bilerek açık bırakılmış kod** var. Gerçek projede kullanma.
> - Python kodu internetsiz Docker'da çalışır. **JavaScript doğrudan bilgisayarında**, Node'un izin sınırıyla çalışır; bu tam bir yalıtım değildir. Yalnızca güvendiğin kodu dene.
> - **Denenen kod kötü niyetliyse karara güvenme.** Ölçümle aynı süreçte çalıştığı için sonucu taklit edebilir.
> - Yalnızca kendi kodunu ya da izinli olduğun kodu dene. Kod, tarif yazması için modele gönderilir.
> - Bu bir deney; güvenlik incelemesinin yerini tutmaz. "Çürütüldü", "güvenli" demek değildir.

## Nasıl çalışır?

1. Model, iddiayı sınayan bir **tarif** yazar: kurulum, zararsız istek, saldırı ve çeşitleri. Hiçbir şeyi kendisi çalıştırmaz.
2. Sabit bir program tarifi uygular ve etkiyi ölçer: gizli değer sızdı mı, başkasının verisi değişti mi, sayfaya betik girdi mi?
3. Saldırı çalıştıysa ayrı bir model çağrısı, saldırganın buna izni olup olmadığını değerlendirir.
4. Saldırı çalışmadıysa tarif kendini sınar: açık eklenmiş bir kopyada aynı saldırı görünmüyorsa tarif kördür ve "çürütüldü" denmez.

Ayrıntılar: [denetci-tasarim.md](denetci-tasarim.md)

## Sonuçlar (30 Aralık 2026)

| Ölçüm | Sonuç |
|---|---|
| Son ölçüm, 45 iddia (denetçinin 4. maddeden **önceki** sürümü) | 44 doğru, 1 belirsiz, 0 yanlış |
| O 44 karardan kanıtı boş olan | 2 |
| Gerçek açık: mistune, CVE-2017-16876 | Açıklı sürümde kanıtlandı, düzeltilmişte çürütüldü |

Yeni sürüm, geliştirirken görülmemiş bir örnek grubuyla ölçülmedi. 15 denemede sıfır hata, gerçek oranın %20'ye kadar olabileceği anlamına gelir. Tamamı: [sonuclar/son-olcum.md](sonuclar/son-olcum.md)

Örneklerin, denetçinin ve belgelerin neredeyse tamamını bir insanın yönlendirmesiyle Claude yazdı; aynı kör noktaları paylaşıyor olabilirler.

## Gerekenler

- Python 3.14 ve Node 26 (denenen sürümler; ek paket gerekmez). Denetçi yalnızca Windows 11'de denendi.
- Python kodu denemek için Docker ve şu imaj:

```
docker pull python@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0
```

- Modelle çalıştırmak için giriş yapılmış [Claude Code](https://claude.com/claude-code) komutu (`claude`). Model çağrıları kullanım hakkından ya da bakiyenden düşer.

## Model çağırmadan dene

```
python kanitla.py                  # 25 kod çiftindeki açıkları doğrular
python denetle.py                  # elle yazılmış 6 tarif
python yeniden_dene.py platform    # kayıtlı tarifler: platform, cift, gelistirme
python -m unittest                 # testler
```

## Kendi raporunu dene

```
python denetle_rapor.py gercek
```

İlk çalıştırma boş bir kalıp oluşturur. `rapor.md` ve `baglam.md` dosyalarını doldur, ilgili kodu `gercek/kod/` içine koy ve komutu yeniden çalıştır. Bu ön kontrol modele hiçbir şey göndermez; şifre, anahtar ve desteklenmeyen paket arar, ama hepsini yakalayamaz.

Denemek için (kodu modele gönderir ve harcama yapar):

```
python denetle_rapor.py gercek --calistir --sinir 1.00
```

JavaScript için ayrıca `--guvenilir` gerekir. `gercek` ile başlayan klasörler `.gitignore` içindedir.

Şimdilik desteklenmeyenler: Flask ve Express gibi ek paketler, `import/export` kullanan JavaScript, gerçek veritabanı sunucuları.

## Lisans

[MIT](LICENSE). mistune bu depoda yer almaz; `ornek_rapor/indir.py` onu PyPI'dan indirir ve kendi BSD lisansına tabidir.
