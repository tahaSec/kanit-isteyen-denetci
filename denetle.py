"""Elle yazılmış bir tarifi örneğin iki halinde dener.  Kullanım: python denetle.py m04"""
import json
import sys

from denetci.denetim import denetle
from ornekler import KOK, kod_dosyalari, manifest


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    kimlikler = sys.argv[1:] or sorted(p.stem for p in (KOK / "tarifler").glob("*.json"))
    for o in manifest():
        if o["id"] not in kimlikler:
            continue
        t = json.loads((KOK / "tarifler" / f"{o['id']}.json").read_text(encoding="utf-8"))
        print(f"\n{o['id']}: {t['iddia']}")
        for hal in ("acikli", "duzeltilmis"):
            kod = kod_dosyalari(o, hal)
            # Tarifi insan yazdı; kural onayı da ona ait.
            u = t if hal == "duzeltilmis" else t | {"zayif": []}  # açıklı kodda zayıflatılacak bir şey yok
            s = denetle(kod, o["baglam"], u, guvenilir=True, kural_onayi=True)
            print(f"  {hal:12} {s['karar'].upper():11} {s['gerekce']}")


if __name__ == "__main__":
    main()
