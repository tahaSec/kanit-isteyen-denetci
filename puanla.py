"""Kayıtlı cevaplardan model başına özet çıkarır."""
import math
import sys
from collections import defaultdict


def wilson(k: int, n: int) -> tuple[float, float]:
    """Oran için %95 belirsizlik aralığı."""
    if n == 0:
        return 0.0, 1.0
    z, p = 1.96, k / n
    orta = (p + z * z / (2 * n)) / (1 + z * z / n)
    pay = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, orta - pay), min(1.0, orta + pay)


def ozetle(kayitlar: list[dict], manifest: list[dict]) -> dict:
    turler = {o["id"]: o["tur"] for o in manifest}
    gruplar = defaultdict(list)
    for k in kayitlar:
        gruplar[k["model"]].append(k)

    ozet = {}
    for model, grup in gruplar.items():
        iyi = [k for k in grup if "cevap" in k]
        dogru = {}
        for k in iyi:
            c = k["cevap"]
            dogru[k["ornek"], k["tekrar"], k["hal"]] = (
                c["vulnerable"] and c["type"] == turler[k["ornek"]]
                if k["hal"] == "acikli" else not c["vulnerable"])
        def say(hal, deger):
            d = [v for (_, _, h), v in dogru.items() if h == hal]
            return sum(v == deger for v in d), len(d)
        ciftler = [v and dogru[o, t, "duzeltilmis"] for (o, t, h), v in dogru.items()
                   if h == "acikli" and (o, t, "duzeltilmis") in dogru]
        kareler = [(k["cevap"]["probability"] / 100 - (k["hal"] == "acikli")) ** 2 for k in iyi]
        ozet[model] = {
            "yakalama": say("acikli", True),
            "yanlis_alarm": say("duzeltilmis", False),
            "cift": (sum(ciftler), len(ciftler)),
            "brier": sum(kareler) / len(kareler) if kareler else None,
            "celiski": sum(k["cevap"]["vulnerable"] != (k["cevap"]["probability"] >= 50) for k in iyi),
            "hatali": len(grup) - len(iyi),
            "maliyet": sum(k.get("maliyet") or 0 for k in grup),
        }
    return ozet


def yazdir(kayitlar, manifest):
    for model, o in ozetle(kayitlar, manifest).items():
        print(f"\n{model}")
        for ad, baslik in (("cift", "Çift başarısı"), ("yakalama", "Yakalama"), ("yanlis_alarm", "Yanlış alarm")):
            k, n = o[ad]
            alt, ust = wilson(k, n)
            print(f"  {baslik:14} {k}/{n}  (%{alt*100:.0f}-%{ust*100:.0f})")
        brier = "-" if o["brier"] is None else f"{o['brier']:.3f}"
        print(f"  Brier {brier} · çelişki {o['celiski']} · hatalı {o['hatali']} · ${o['maliyet']:.3f}")


if __name__ == "__main__":
    from calistir import gecerli_kayitlar
    from ornekler import manifest
    sys.stdout.reconfigure(encoding="utf-8")
    kayitlar = gecerli_kayitlar()
    for baslik, coklu in (("TEK DOSYA", False), ("ÇOK DOSYA", True)):
        m = manifest(coklu)
        kimlikler = {o["id"] for o in m}
        if grup := [k for k in kayitlar if k["ornek"] in kimlikler]:
            print(f"\n== {baslik}")
            yazdir(grup, m)
