"""Haiku'nun gerçek iddialarını kodun iki halinde denetçiye verir.  Kullanım: python deneme_denetci.py [--sinir 0.85] [m02 m04 ...]
Ad verilmezse geliştirme grubunun tamamı denenir. Harcama sınırı geçince yeni model çağrısı yapılmaz."""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from calistir import gecerli_kayitlar
from denetci.yazar import ModelHatasi, iddiayi_denetle, sor
from ornekler import KOK, kod_dosyalari, manifest

KAYIT = KOK / "sonuclar" / "denetci.jsonl"
GELISTIRME = ["j06", "j08", "j10", "m02", "m04", "p01", "p05", "p10", "m03", "m05"]
SINIR = 2.50  # dolar, API liste fiyatı
BEKLENEN = {"acikli": "kanıtlandı", "duzeltilmis": "çürütüldü"}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    iddialar = {k["ornek"]: k["cevap"]["attack"] for k in gecerli_kayitlar()
                if k["hal"] == "acikli" and "haiku" in k["model"] and k["tekrar"] == 1}
    arg = sys.argv[1:]
    sinir = SINIR
    if arg[:1] == ["--sinir"]:
        sinir, arg = float(arg[1]), arg[2:]
    secilen = arg or GELISTIRME
    isler = [(o, h) for o in manifest() if o["id"] in secilen for h in BEKLENEN]
    tur = time.strftime("%Y-%m-%dT%H:%M")
    harcanan = []

    def say(istem, sema):
        if sum(harcanan) >= sinir:
            raise ModelHatasi("harcama sınırı")
        c, m = sor(istem, sema)
        harcanan.append(m)
        return c, m

    def bir(is_):
        o, hal = is_
        if sum(harcanan) >= sinir:
            return None
        b = time.time()
        # Denetçiye hangi halin verildiği söylenmez.
        s = iddiayi_denetle(kod_dosyalari(o, hal), o["baglam"], iddialar[o["id"]], guvenilir=True, sor=say)
        return {"tur": tur, "ornek": o["id"], "hal": hal, "beklenen": BEKLENEN[hal], "iddia": iddialar[o["id"]],
                "sure": round(time.time() - b, 1), **s}

    dogru = atlanan = 0
    with ThreadPoolExecutor(4) as havuz, KAYIT.open("a", encoding="utf-8") as dosya:
        for f in as_completed([havuz.submit(bir, i) for i in isler]):
            r = f.result()
            if r is None:
                atlanan += 1
                continue
            dosya.write(json.dumps(r, ensure_ascii=False) + "\n")
            dosya.flush()
            iyi = r["karar"] == r["beklenen"]
            dogru += iyi
            print(f"{r['ornek']} {r['hal']:12} {r['karar']:11} {'doğru' if iyi else 'BEKLENEN ' + r['beklenen']:20}"
                  f" tarif {len(r['gecmis'])}, ${r['maliyet']:.3f}, {r['sure']}sn | {r['gerekce'][:230]}", flush=True)
    print(f"{dogru}/{len(isler)} doğru, {atlanan} atlandı, toplam ${sum(harcanan):.3f}")


if __name__ == "__main__":
    main()
