"""Deneme tarifini konteyner içinde uygular. Yalnızca Docker'da çalışır; bkz. denetim._python."""
import asyncio
import dataclasses
import importlib
import inspect
import json
import os
import re
import sqlite3
import sys
from pathlib import Path

KOK = Path("/is")
HEDEF, VERI = KOK / "hedef", KOK / "veri"
g = globals()["GIREN"]
kayit, durum = {}, {"engellendi": False}
ulasilan, izle = set(), False
yaz = os.write


def denetim_kancasi(olay, a):
    """Sınıra çarpan işleri not eder; hedef kod hatayı yutsa bile görünür."""
    if olay in ("socket.connect", "socket.getaddrinfo", "socket.bind", "subprocess.Popen", "os.system", "os.exec",
                "os.posix_spawn", "os.fork", "ctypes.dlopen"):
        durum["engellendi"] = True
    elif olay == "open" and isinstance(a[0], (str, bytes)):
        yazma = any(c in (a[1] or "") for c in "wax+") if isinstance(a[1], str) else bool((a[2] or 0) & (os.O_WRONLY | os.O_RDWR | os.O_CREAT))
        if yazma and not Path(os.path.realpath(os.fsdecode(a[0]))).is_relative_to(KOK):
            durum["engellendi"] = True


def profil(cerceve, olay, _):
    if izle and olay == "call":
        k = cerceve.f_code
        if k.co_filename.startswith("/is/hedef/"):
            ulasilan.add((k.co_filename[len("/is/hedef/"):], k.co_name))


def ac(x):
    if isinstance(x, str):
        return x.replace("{{ILK}}", g["ilk"])
    if isinstance(x, list):
        return [ac(y) for y in x]
    if not isinstance(x, dict):
        return x
    if "$gizli" in x:
        return g["gizli"]
    if "$girdi" in x:
        return ac(g["girdi"][x["$girdi"]])
    if "$kayit" in x:
        return kayit[x["$kayit"]]
    if "$yol" in x:
        return str(VERI / x["$yol"])
    if "$buffer" in x:
        return ac(x["$buffer"]).encode()
    if "$map" in x:
        return {k: v for k, v in ac(x["$map"])}
    return {k: ac(v) for k, v in x.items()}


def bul(ad):
    if ad.startswith("$"):
        nesne, uye = ad[1:].split(".")
        return getattr(kayit[nesne], uye)
    dosya, uye = ad.split("#")
    return getattr(importlib.import_module(dosya.removesuffix(".py").replace("/", ".")), uye)


def uygula(a):
    if "dosya" in a:
        y = VERI / a["dosya"]
        y.parent.mkdir(parents=True, exist_ok=True)
        icerik = ac(a.get("icerik") or "")
        return y.write_bytes(icerik if isinstance(icerik, bytes) else str(icerik).encode()) and None
    if "sqlite" in a:
        db = sqlite3.connect(":memory:")
        db.executescript(a["sqlite"].replace("{{GIZLI}}", g["gizli"]))
        return db
    if "deger" in a:
        return ac(a["deger"])
    r = bul(a.get("olustur") or a["cagir"])(*ac(a.get("args", [])))
    return asyncio.run(r) if inspect.iscoroutine(r) else r


def sade(x, derinlik=0):
    if derinlik > 20:
        return "[derin]"
    if x is None or isinstance(x, (str, bool, int, float)):
        return x
    if isinstance(x, (bytes, bytearray)):
        return bytes(x).decode("utf-8", "replace")
    if dataclasses.is_dataclass(x) and not isinstance(x, type):
        return {f.name: sade(getattr(x, f.name), derinlik + 1) for f in dataclasses.fields(x)}
    if isinstance(x, dict):
        return {str(k): sade(v, derinlik + 1) for k, v in x.items()}
    if isinstance(x, (set, frozenset)):
        return sorted((sade(y, derinlik + 1) for y in x), key=str)
    if isinstance(x, (list, tuple)):
        return [sade(y, derinlik + 1) for y in x]
    return re.sub(r" at 0x[0-9a-f]+", "", repr(x))


def metin(x):
    return json.dumps(sade(x), ensure_ascii=False)


def sirayla(adimlar, yut):
    for a in adimlar:
        try:
            r = uygula(a)
        except (Exception, SystemExit) as e:
            if not yut:
                raise
            r = {"hata": f"{type(e).__name__}: {e}"}
        if a.get("sakla"):
            kayit[a["sakla"]] = r


def gozle():
    return [metin(uygula(a)) for a in g["gozlem"]]


def main():
    global izle
    for yol, icerik in g["dosyalar"].items():
        p = HEDEF / yol
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(icerik, encoding="utf-8")
    VERI.mkdir()
    sys.path.insert(0, str(HEDEF))
    sys.addaudithook(denetim_kancasi)
    c = {"kurulum": False}
    try:
        sirayla(g["kurulum"], False)
        c["once"] = gozle()
        c["kurulum"] = not durum["engellendi"]
    except (Exception, SystemExit) as e:
        c["hata"] = f"{type(e).__name__}: {e}"[:600]
    if c["kurulum"]:
        sys.setprofile(profil)
        izle = True
        sirayla(g["adimlar"], True)
        izle = False
        sys.setprofile(None)
        c["kayitlar"] = {a["sakla"]: metin(kayit[a["sakla"]]) for a in g["adimlar"] if a.get("sakla")}
        try:
            c["sonra"] = gozle()
        except Exception as e:
            c["sonra"] = [f"hata: {e}"]
    c["engellendi"], c["ulasilan"] = durum["engellendi"], sorted(ulasilan)
    veri = ("\n" + g["isaret"] + json.dumps(c) + "\n").encode()
    while veri:
        veri = veri[yaz(1, veri):]


main()
