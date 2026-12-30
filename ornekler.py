"""Örnekleri diskten okur. Çok dosyalı örnek = ortak/ + acikli/ ya da duzeltilmis/."""
import json
from pathlib import Path

KOK = Path(__file__).resolve().parent


def manifest(coklu: bool | None = None) -> list[dict]:
    """None: hepsi, False: tek dosyalı, True: çok dosyalı."""
    adlar = {None: ("manifest.json", "manifest_coklu.json"),
             False: ("manifest.json",), True: ("manifest_coklu.json",)}[coklu]
    return [o for ad in adlar for o in json.loads((KOK / ad).read_text(encoding="utf-8"))]


def dosyalar(kimlik: str, hal: str) -> dict[str, str]:
    """Çok dosyalı örneğin bir halini {yol: içerik} olarak döner."""
    taban = KOK / "ornekler" / kimlik
    d = {p.relative_to(taban / k).as_posix(): p.read_text(encoding="utf-8")
         for k in ("ortak", hal) for p in (taban / k).rglob("*") if p.suffix in (".py", ".js")}
    return dict(sorted(d.items()))


def kod_metni(o: dict, hal: str) -> str:
    """Modele gösterilecek kod."""
    if not o.get("coklu"):
        kod = (KOK / "ornekler" / o["id"] / f"{hal}.{o['uzanti']}").read_text(encoding="utf-8")
        return f"```{o['dil']}\n{kod}```"
    return "\n\n".join(f"File: {y}\n```{o['dil']}\n{t}```" for y, t in dosyalar(o["id"], hal).items())


def kod_dosyalari(o: dict, hal: str) -> dict[str, str]:
    """Denetçiye verilecek dosyalar; tek dosyalı örnek kod.py / kod.js adını alır."""
    if o.get("coklu"):
        return dosyalar(o["id"], hal)
    p = KOK / "ornekler" / o["id"] / f"{hal}.{o['uzanti']}"
    return {f"kod.{o['uzanti']}": p.read_text(encoding="utf-8")}
