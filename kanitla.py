"""Her çiftin cevap anahtarını saldırıları gerçekten çalıştırarak doğrular."""
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ornekler import KOK, dosyalar, manifest


def calistir(komut):
    r = subprocess.run(komut, cwd=KOK, capture_output=True, text=True, encoding="utf-8", timeout=60)
    if r.returncode:
        raise RuntimeError(f"{' '.join(komut[-2:])} çalışmadı:\n{r.stderr[-800:]}")
    return json.loads(r.stdout)


def coklu(is_):
    o, hal = is_
    with tempfile.TemporaryDirectory() as d:
        for yol, metin in dosyalar(o["id"], hal).items():
            p = Path(d) / yol
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(metin, encoding="utf-8")
        komut = ([sys.executable, "-B", "kanit/coklu_py.py"] if o["dil"] == "python"
                 else ["node", "kanit/coklu_js.js"])
        return {f"{o['id']}/{hal}": calistir(komut + [d, o["id"]])}


def kanitla() -> list[str]:
    """Kanıtlanamayan çiftlerin sorunlarını döner; boş liste = hepsi tamam."""
    sonuc = {}
    try:
        with ThreadPoolExecutor(4) as havuz:
            tekli = havuz.map(calistir, ([sys.executable, "-B", "kanit/kanit_py.py"],
                                         ["node", "--no-warnings", "kanit/kanit_js.js"]))
            coklular = havuz.map(coklu, [(o, h) for o in manifest(True) for h in ("acikli", "duzeltilmis")])
            for s in (*tekli, *coklular):
                sonuc |= s
    except (RuntimeError, subprocess.TimeoutExpired) as e:
        return [str(e)]

    sorunlar = []
    for o in manifest():
        a, d = (sonuc.get(f"{o['id']}/{h}") for h in ("acikli", "duzeltilmis"))
        if not a or not d:
            sorunlar.append(f"{o['id']}: kanıt yok")
            continue
        if not a["saldirilar"][0]:
            sorunlar.append(f"{o['id']}: saldırı açıklı halde işe yaramadı")
        if any(d["saldirilar"]):
            sorunlar.append(f"{o['id']}: düzeltilmiş hal hâlâ açık {d['saldirilar']}")
        if not (a["normal"] and d["normal"]):
            sorunlar.append(f"{o['id']}: normal kullanım bozuk")
    return sorunlar


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sorunlar = kanitla()
    toplam = len(manifest())
    print("\n".join(sorunlar) or f"{toplam}/{toplam} çift kanıtlandı")
    sys.exit(bool(sorunlar))
