# prove-the-vuln (Kanıt isteyen denetçi)

[English](README.md) | Türkçe

Yapay zekâ "bu kodda güvenlik açığı var" dediğinde ona inanmak yerine saldırıyı gerçekten deneyen küçük bir araç. Kararı **kanıtlandı** (`proven`), **çürütüldü** (`refuted`) ya da **belirsiz** (`undecided`) olur. Program ve diğer belgeler İngilizcedir.

> **Uyarı**
> - `samples/` ve `platform_claims/` içinde **bilerek açık bırakılmış kod** var. Gerçek projede kullanma.
> - Python kodu internetsiz Docker'da çalışır. **JavaScript doğrudan bilgisayarında**, Node'un izin sınırıyla çalışır; bu tam bir yalıtım değildir. Yalnızca güvendiğin kodu dene.
> - **Denenen kod kötü niyetliyse karara güvenme.** Ölçümle aynı süreçte çalıştığı için sonucu taklit edebilir.
> - Yalnızca kendi kodunu ya da izinli olduğun kodu dene. Kod, tarif yazması için modele gönderilir.
> - Bu bir deney; güvenlik incelemesinin yerini tutmaz. "Çürütüldü", "güvenli" demek değildir.

## Nasıl çalışır?

1. Model, iddiayı sınayan bir **tarif** yazar: kurulum, zararsız istek, saldırı ve çeşitleri. Hiçbir şeyi kendisi çalıştırmaz.
2. Sabit bir program tarifi uygular ve etkiyi ölçer: gizli değer sızdı mı, başkasının verisi değişti mi, sayfaya betik girdi mi?
3. Saldırı çalıştıysa ayrı bir model çağrısı, saldırganın buna izni olup olmadığını değerlendirir.
4. Saldırı çalışmadıysa tarif kendini sınar: açık eklenmiş bir kopyada aynı saldırı görünmüyorsa tarif kördür ve "çürütüldü" denmez.

Ayrıntılar (İngilizce): [DESIGN.md](DESIGN.md)

## Sonuçlar (30 Aralık 2026)

| Ölçüm | Sonuç |
|---|---|
| Son ölçüm, 45 iddia (denetçinin 4. maddeden **önceki** sürümü) | 44 doğru, 1 belirsiz, 0 yanlış |
| O 44 karardan kanıtı boş olan | 2 |
| Gerçek açık: mistune, CVE-2017-16876 | Açıklı sürümde kanıtlandı, düzeltilmişte çürütüldü |

Yeni sürüm, geliştirirken görülmemiş bir örnek grubuyla ölçülmedi. Proje bu ölçümlerden sonra Türkçeden İngilizceye çevrildi; kayıtlı tarifler aynı kararları veriyor, İngilizce biçimle, bilinen 6 iddiada yapılan küçük model denemesi de 5 doğru, 1 belirsiz, 0 yanlış verdi. 15 denemede sıfır hata, gerçek oranın %20'ye kadar olabileceği anlamına gelir. Tamamı (İngilizce): [results/final-measurement.md](results/final-measurement.md)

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
python prove.py              # 25 kod çiftindeki açıkları doğrular
python check_samples.py      # elle yazılmış 6 tarif
python replay.py platform    # kayıtlı tarifler: platform, pair ya da development
python -m unittest           # testler
```

## Kendi raporunu dene

```
python check_report.py my-report
```

İlk çalıştırma boş bir kalıp oluşturur. `report.md` ve `context.md` dosyalarını doldur, ilgili kodu `my-report/code/` içine koy ve komutu yeniden çalıştır. Bu ön kontrol modele hiçbir şey göndermez; şifre, anahtar ve desteklenmeyen paket arar, ama hepsini yakalayamaz.

Denemek için (kodu modele gönderir ve harcama yapar):

```
python check_report.py my-report --run --limit 1.00
```

JavaScript için ayrıca `--trusted` gerekir. `my-report` ile başlayan klasörler `.gitignore` içindedir.

Şimdilik desteklenmeyenler: Flask ve Express gibi ek paketler, `import/export` kullanan JavaScript, gerçek veritabanı sunucuları.

## Lisans

[MIT](LICENSE). mistune bu depoda yer almaz; `example_report/download.py` onu PyPI'dan indirir ve kendi BSD lisansına tabidir.
