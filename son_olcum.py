"""Son ölçüm: açılmamış 15 çift (30 iddia) + 15 platform iddiası. Her iddia yalnızca bir kez denenir.
Kullanım: python son_olcum.py --dondur | --calistir | --puanla"""
import hashlib
import json
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from calistir import gecerli_kayitlar
from deneme_denetci import BEKLENEN, GELISTIRME
from denetci.yazar import iddiayi_denetle, sor
from ornekler import KOK, kod_dosyalari, manifest
from puanla import wilson

KAYIT = KOK / "sonuclar" / "son_olcum.jsonl"
DONMUS = KOK / "sonuclar" / "donmus.json"
P = KOK / "platform_iddia"
KAYIP = 1.50  # ilk çalıştırma çökünce kaydedilemeyen iddiaların tahmini harcaması
SINIR = 4.30 - KAYIP  # dolar; yeniden deneme (0,38) ve o an süren iddialarla toplam 5 doları aşmasın


def ozet():
    yollar = [*sorted((KOK / "denetci").glob("*.py")), KOK / "denetci" / "calistirici.js", *sorted(P.glob("*.*"))]
    return {y.relative_to(KOK).as_posix(): hashlib.sha256(y.read_bytes()).hexdigest()[:16] for y in yollar}


def isler():
    iddia = {k["ornek"]: k["cevap"]["attack"] for k in gecerli_kayitlar()
             if k["hal"] == "acikli" and "haiku" in k["model"] and k["tekrar"] == 1}
    l = [{"ad": f"{o['id']}/{h}", "grup": "cift", "beklenen": b, "dosyalar": kod_dosyalari(o, h),
          "baglam": o["baglam"], "iddia": iddia[o["id"]]}
         for o in manifest() if o["id"] not in GELISTIRME for h, b in BEKLENEN.items()]
    for i in json.loads((P / "iddialar.json").read_text("utf-8")):
        uz = "py" if i["id"][0] == "y" else "js"
        l.append({"ad": i["id"], "grup": "platform", "beklenen": BEKLENEN["acikli" if i["dogru"] else "duzeltilmis"],
                  "dosyalar": {f"app.{uz}": (P / f"{i['id']}.{uz}").read_text("utf-8")},
                  "baglam": i["baglam"], "iddia": i["iddia"]})
    random.Random(4).shuffle(l)
    return l


def kayitlar():
    return [json.loads(s) for s in KAYIT.read_text("utf-8").split("\n") if s] if KAYIT.exists() else []


def calistir():
    if ozet() != json.loads(DONMUS.read_text("utf-8")):
        raise SystemExit("Denetçi ya da iddialar dondurulduktan sonra değişmiş.")
    eski = kayitlar()
    harcanan = [k["maliyet"] for k in eski]

    def bir(i):
        if sum(harcanan) >= SINIR:
            return None
        b = time.time()
        tutar = []

        def say(istem, sema):
            c, m = sor(istem, sema)
            tutar.append(m)
            return c, m
        try:
            s = iddiayi_denetle(i["dosyalar"], i["baglam"], i["iddia"], guvenilir=True, sor=say)
        except Exception as e:  # bir çökme diğer iddiaları götürmesin; "belirsiz" sayılır
            s = {"karar": "belirsiz", "gerekce": f"Denetçi çöktü: {type(e).__name__}: {e}"[:400], "maliyet": sum(tutar), "gecmis": [], "yargilar": []}
        harcanan.append(s["maliyet"])
        return {k: i[k] for k in ("ad", "grup", "beklenen", "iddia")} | {"sure": round(time.time() - b, 1), **s}

    bitti = {k["ad"] for k in eski}
    with ThreadPoolExecutor(4) as h, KAYIT.open("a", encoding="utf-8") as d:
        for f in as_completed([h.submit(bir, i) for i in isler() if i["ad"] not in bitti]):
            if r := f.result():
                d.write(json.dumps(r, ensure_ascii=False) + "\n")
                d.flush()
                print(f"{r['ad']:16} {r['karar']:11} {'doğru' if r['karar'] == r['beklenen'] else 'BEKLENEN ' + r['beklenen']:20}"
                      f" tarif {len(r['gecmis'])}, ${r['maliyet']:.3f}, {r['sure']}sn | {r['gerekce'][:200]}", flush=True)
    puanla()


def puanla():
    r = kayitlar()
    for grup in ("cift", "platform"):
        for b in BEKLENEN.values():
            g = [k["karar"] for k in r if k["grup"] == grup and k["beklenen"] == b]
            if g:
                yanlis = sum(k not in (b, "belirsiz") for k in g)
                print(f"{grup:9} beklenen {b}: {g.count(b)}/{len(g)} doğru, {g.count('belirsiz')} belirsiz, {yanlis} yanlış"
                      f" | doğru aralığı {wilson(g.count(b), len(g))}, yanlış aralığı {wilson(yanlis, len(g))}")
    print(f"{len(r)}/{len(isler())} iddia, toplam ${sum(k['maliyet'] for k in r):.3f}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:] == ["--dondur"]:  # yeniden dondurma yalnızca 30 Aralık çökmesi için; ilki donmus-ilk.json
        DONMUS.write_text(json.dumps(ozet(), indent=1), encoding="utf-8")
        print("Donduruldu:", len(ozet()), "dosya,", len(isler()), "iddia")
    elif sys.argv[1:] == ["--calistir"]:
        calistir()
    else:
        puanla()
