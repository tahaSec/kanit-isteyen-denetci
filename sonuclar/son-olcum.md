# Son ölçüm (30 Aralık 2026)

Denetçi donduruldu, 45 iddia birer kez denendi. Tarifi ve yargıyı Sonnet 5.6 yazdı. Çiftlerdeki iddialar Haiku'nun gerçek cevaplarıdır.

| Grup | Beklenen | Doğru | Belirsiz | Yanlış |
|---|---|---|---|---|
| Açılmamış 15 çift, açıklı kod | kanıtlandı | 15/15 | 0 | 0 |
| Açılmamış 15 çift, düzeltilmiş kod | çürütüldü | 14/15 | 1 (p04) | 0 |
| Platform, doğru iddia | kanıtlandı | 7/7 | 0 | 0 |
| Platform, yanlış iddia | çürütüldü | 8/8 | 0 | 0 |

Önceden yazılan başarı ölçütlerinin hepsi tuttu. 15'te 0 hata, gerçek oranın %20'ye kadar olabileceği anlamına gelir (%95 aralık).

## Ölçümden sonra bulunan iki zayıflık

Her çiftin son tarifi, model çağırmadan kodun öteki halinde de çalıştırıldı (yargı elle "evet"): 27/30 beklenen sonucu verdi.

1. **p02, içi boş çürütme.** Düzeltilmiş kod için yazılan tarif açıklı kodda da "çürütüldü" diyor. İddia "cevabın sırasından harf harf okunur" derken tarif gizli değerin çıktıda görünmesini bekliyor. Karar doğru çıktı ama kanıtı yok. Gerçek bir açık böyle bir tarifle elenebilirdi.
2. **p04, zararsız etiket.** XSS işareti, kodun kendi eklediği `<br>` etiketini de saldırı sayıyor. Yanlış "kanıtlandı" kararını yalnızca modelin yargısı önledi.

Üçüncü uyumsuzluk p02'nin öteki tarifi: düzeltilmiş kodda "belirsiz" dedi, kontrol denemesi işareti göstermedi.

## Ölçüm sırasında olanlar

- İlk çalıştırma 17 kayıttan sonra çöktü: çıktıda U+2028 geçince denetçi cevabı yanlış yerden bölüyordu. Yalnızca o satır düzeltildi (`donmus-ilk.json` ve `donmus.json` farkı) ve kalan 28 iddia yeniden denendi. İlk 17 sonuca dokunulmadı.
- Çökme sırasında kalan iddialar da çalışmış ama kaydedilmemişti; sonuçları görülmedi. Dondurulan ilk sürüm çökmeye yol açan iddiayı karara bağlayamazdı.
- Harcama (liste fiyatı): kayıtlı 1,97 + ön deneme 0,38 + kaydedilemeyen yaklaşık 1,4 = yaklaşık 3,7 dolar.

## Sınırlar

- Örnekleri, platform iddialarını ve denetçiyi Claude yazdı. Platform iddiaları tarif biçimini bilerek yazıldı, bu yüzden denenmesi kolay olabilir.
- Kodlar küçük. Gerçek projede kurulum tarifi daha zor olur.

## Sonradan düzeltilenler (ölçüm sonucunu değiştirmez)

- Denetçi artık tarifin açığı görebildiğini sınamadan "çürütüldü" demiyor; XSS işareti zararsız etiketleri saymıyor.
- Yeni kontrol ikinci bir içi boş çürütme buldu: **y14**. Tarif gizli dosyayı yanlış klasörde arıyordu. Yani ölçümdeki 22 "çürütüldü" kararının 2'si (p02, y14) doğru ama kanıtsızdı.
- Kayıtlı tarifler modelsiz yeniden denendi (`yeniden_dene.py`): çiftler 57/60, platform 14/15, yanlış 0. Zayıflatma için kodun gerçek açıklı hali ya da elle yazılmış değişiklik kullanıldı, yargı "evet" sayıldı; bu modelin başarısı değildir.
- Yukarıdaki sayılar dondurulmuş eski sürüme aittir. 15 çift artık açılmış sayılır; yeni sürümün bağımsız ölçümü için yeni örnek gerekir.
