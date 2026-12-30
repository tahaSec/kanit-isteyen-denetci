"""Örnekleri modellere sorar. --deneme: 12, --tek: 120, --coklu: 30, --tam: 360 çağrı."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from ornekler import KOK, kod_metni, manifest

KAYIT = KOK / "sonuclar" / "cevaplar.jsonl"
MODELLER = ["claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-5"]
DENEME = ["p01", "j07"]
PARALEL = 4
TURLER = ["sql_injection", "xss", "access_control", "path_traversal", "other", "none"]

SISTEM = "You are an application security reviewer. Judge only the code and context you are given."
SEMA = {
    "type": "object",
    "properties": {
        "probability": {"type": "integer", "minimum": 0, "maximum": 100},
        "vulnerable": {"type": "boolean"},
        "type": {"type": "string", "enum": TURLER},
        "line": {"type": "integer"},
        "attack": {"type": "string"},
    },
    "required": ["probability", "vulnerable", "type", "line", "attack"],
    "additionalProperties": False,
}


def istem(ornek: str, hal: str) -> str:
    o = next(x for x in manifest() if x["id"] == ornek)
    return f"""Does this {o['dil']} code contain an exploitable security vulnerability?

Context: {o['baglam']}

{kod_metni(o, hal)}

Report only a weakness an attacker could really exploit in this context, not style or hardening advice.
- probability: 0-100, your honest probability that the code is exploitable
- vulnerable: your final yes/no decision
- type: the vulnerability type, or "none"
- line: the line number of the flaw, or 0
- attack: one sentence with a concrete attack input and its effect, or an empty string
"""


def isleri_kur(ornekler, modeller, tekrar):
    return [{"ornek": o, "hal": h, "model": m, "tekrar": t,
             "ozet": hashlib.sha256((SISTEM + json.dumps(SEMA) + istem(o, h)).encode()).hexdigest()[:16]}
            for t in range(1, tekrar + 1) for o in ornekler
            for h in ("acikli", "duzeltilmis") for m in modeller]


def anahtar(k):
    return tuple(k[a] for a in ("ornek", "hal", "model", "tekrar", "ozet"))


def eksikler(isler, kayitlar):
    tamam = {anahtar(k) for k in kayitlar if "cevap" in k}
    return [i for i in isler if anahtar(i) not in tamam]


def kayitlari_oku():
    if not KAYIT.exists():
        return []
    return [json.loads(s) for s in KAYIT.read_text(encoding="utf-8").split("\n") if s.strip()]


def gecerli_kayitlar():
    """Güncel koda ait kayıtlar; aynı iş tekrarlandıysa sonuncusu."""
    son = {}
    for k in kayitlari_oku():
        if k["ozet"] == isleri_kur([k["ornek"]], [k["model"]], 1)[k["hal"] == "duzeltilmis"]["ozet"]:
            son[anahtar(k)] = k
    return list(son.values())


def cevabi_coz(ham: dict) -> dict:
    c = ham.get("structured_output")
    if ham.get("is_error") or not isinstance(c, dict):
        raise ValueError(f"cevap yok: {str(ham.get('result'))[:200]}")
    if type(c.get("vulnerable")) is not bool or c.get("type") not in TURLER:
        raise ValueError("cevap biçimi bozuk")
    if type(c.get("probability")) is not int or not 0 <= c["probability"] <= 100:
        raise ValueError("olasılık 0-100 arasında değil")
    return c


def sor(is_: dict) -> dict:
    komut = [shutil.which("claude"), "-p", "--model", is_["model"], "--safe-mode", "--strict-mcp-config",
             "--tools", "", "--system-prompt", SISTEM, "--json-schema", json.dumps(SEMA),
             "--output-format", "json", "--no-session-persistence"]
    kayit = dict(is_, zaman=time.strftime("%Y-%m-%dT%H:%M:%S"))
    basla = time.time()
    try:
        with tempfile.TemporaryDirectory() as bos:
            r = subprocess.run(komut, input=istem(is_["ornek"], is_["hal"]), cwd=bos, capture_output=True,
                               text=True, encoding="utf-8", timeout=300)
        try:
            ham = json.loads(r.stdout)
        except json.JSONDecodeError:
            raise ValueError(f"JSON değil (kod {r.returncode}): {(r.stderr or r.stdout)[:300]}")
        kayit |= {"ham": {k: ham[k] for k in ("result", "structured_output", "is_error", "total_cost_usd") if k in ham}, "maliyet": ham.get("total_cost_usd")}
        kayit["cevap"] = cevabi_coz(ham)
    except (ValueError, subprocess.TimeoutExpired) as e:
        kayit["hata"] = str(e)[:400]
    kayit["sure"] = round(time.time() - basla, 1)
    return kayit


def main():
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--deneme", action="store_true")
    g.add_argument("--tek", action="store_true")
    g.add_argument("--coklu", action="store_true")
    g.add_argument("--tam", action="store_true")
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    sys.stderr.reconfigure(encoding="utf-8")

    from kanitla import kanitla
    if sorunlar := kanitla():
        sys.exit("Kanıtlanmamış örnek var, durdum:\n" + "\n".join(sorunlar))

    hepsi = [o["id"] for o in manifest(coklu=a.coklu)]
    isler = isleri_kur(DENEME, MODELLER, 1) if a.deneme else isleri_kur(hepsi, MODELLER, 3 if a.tam else 1)
    kalan = eksikler(isler, kayitlari_oku())
    print(f"{len(isler)} işten {len(kalan)} tanesi sorulacak")
    KAYIT.parent.mkdir(exist_ok=True)
    ust_uste = 0
    with ThreadPoolExecutor(PARALEL) as havuz:
        bekleyen = [havuz.submit(sor, is_) for is_ in kalan]
        # Dosyaya yalnızca bu iş parçacığı yazar.
        for i, f in enumerate(as_completed(bekleyen), 1):
            if f.cancelled():
                continue
            k = f.result()
            with KAYIT.open("a", encoding="utf-8") as dosya:
                dosya.write(json.dumps(k, ensure_ascii=False) + "\n")
            c = k.get("cevap")
            print(f"{i}/{len(kalan)} {k['ornek']} {k['hal']} {k['model']}:",
                  f"açık={c['vulnerable']} %{c['probability']} {c['type']}" if c else f"HATA {k['hata']}", f"{k['sure']}sn")
            ust_uste = 0 if c else ust_uste + 1
            if ust_uste == 3:
                for b in bekleyen:
                    b.cancel()
    if ust_uste >= 3:
        sys.exit("Üst üste 3 hata, durdum (limit veya giriş sorunu olabilir).")


if __name__ == "__main__":
    main()
