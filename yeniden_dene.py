"""Modelin daha önce yazdığı bütün tarifleri, model çağırmadan bugünkü denetçiyle yeniden dener.
Çiftler kodun iki halinde de denenir. O tariflerde zayif alanı yoktu: çiftlerde kodun gerçek açıklı hali,
platform iddialarında elle yazılmış platform_iddia/zayif.json kullanılır. Kural yargısı "evet" sayılır.
Bu yüzden sonuç modelin değil, denetçi kurallarının sınamasıdır.  Kullanım: python yeniden_dene.py [cift|gelistirme|platform]"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor

from denetci import denetim
from deneme_denetci import BEKLENEN
from ornekler import KOK, kod_dosyalari, manifest

M = {o["id"]: o for o in manifest()}


def oku(ad):
    return [json.loads(s) for s in (KOK / "sonuclar" / ad).read_text("utf-8").split("\n") if s]


def isler(grup):
    if grup == "platform":
        P = KOK / "platform_iddia"
        zayif = json.loads((P / "zayif.json").read_text("utf-8"))
        bilgi = {i["id"]: i for i in json.loads((P / "iddialar.json").read_text("utf-8"))}
        for r in oku("son_olcum.jsonl"):
            if r["grup"] == "platform":
                uz = "py" if r["ad"][0] == "y" else "js"
                kod = {f"app.{uz}": (P / f"{r['ad']}.{uz}").read_text("utf-8")}
                yield r["ad"], kod, bilgi[r["ad"]]["baglam"], r["gecmis"][-1]["tarif"] | {"zayif": zayif.get(r["ad"], [])}, r["beklenen"]
        return
    if grup == "cift":
        l = [(*r["ad"].split("/"), r) for r in oku("son_olcum.jsonl") if r["grup"] == "cift"]
    else:
        l = [(r["ornek"], r["hal"], r) for r in oku("denetci.jsonl") if r["karar"] == r["beklenen"]]
    for i, yazildigi, r in l:
        for hal, b in BEKLENEN.items():
            yield f"{i} ({yazildigi} için) → {hal}", kod_dosyalari(M[i], hal), M[i]["baglam"], r["gecmis"][-1]["tarif"], b


def dene(is_):
    ad, kod, baglam, tarif, beklenen = is_
    s = denetim.denetle(kod, baglam, tarif, guvenilir=True, kural_onayi=True)
    return ad, beklenen, s["karar"], s["gerekce"]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    grup = sys.argv[1]
    l = list(isler(grup))
    if grup != "platform":
        # Gerçek açıklı hal; dosya içeriğinden bulunur, tarife yazılmaz.
        acik = {json.dumps(kod_dosyalari(o, h), sort_keys=True): kod_dosyalari(o, "acikli") for o in M.values() for h in BEKLENEN}
        denetim.zayiflat = lambda d, t: acik[json.dumps(d, sort_keys=True)]
        l = [(a, k, b, t | {"zayif": [{"dosya": y, "eski": m, "yeni": ""}]}, x) for a, k, b, t, x in l for y, m in [next(iter(k.items()))]]
    with ThreadPoolExecutor(4) as h:
        s = list(h.map(dene, l))
    for ad, b, k, g in s:
        if k != b:
            print(f"  {'YANLIŞ' if k != 'belirsiz' else 'belirsiz'}: {ad}, beklenen {b} | {g[:260]}")
    print(f"{grup}: {sum(b == k for _, b, k, _ in s)}/{len(s)} doğru, {sum(k == 'belirsiz' for *_, k, _ in s)} belirsiz, "
          f"{sum(k not in (b, 'belirsiz') for _, b, k, _ in s)} yanlış")


if __name__ == "__main__":
    main()
