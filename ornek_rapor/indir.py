"""mistune 0.8 ve 0.8.1'i PyPI'dan indirir, özetini doğrular, mistune.py'yi kod/ klasörlerine koyar. Paketi kurmaz."""
import hashlib
import io
import json
import re
import sys
import urllib.request
import zipfile
from pathlib import Path

BURASI = Path(__file__).parent
SURUMLER = {
    "acikli": ("0.8", "78f5d7f4850c0df94aeec64f994bb8390ca0bc717034bff8d63452815695f02f"),
    "duzeltilmis": ("0.8.1", "511f11b307b061136b2aaa99854fa078d688c79426ee9c5857ba784f7a2fad40"),
}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    for klasor, (surum, ozet) in SURUMLER.items():
        ad = f"mistune-{surum}-py2.py3-none-any.whl"
        with urllib.request.urlopen(f"https://pypi.org/pypi/mistune/{surum}/json", timeout=30) as r:
            adres = next(d["url"] for d in json.load(r)["urls"] if d["filename"] == ad)
        with urllib.request.urlopen(adres, timeout=30) as r:
            veri = r.read()
        if hashlib.sha256(veri).hexdigest() != ozet:
            raise SystemExit(f"{ad}: özet tutmuyor, kullanılmadı")
        kod = zipfile.ZipFile(io.BytesIO(veri)).read("mistune.py").decode("utf-8").replace("\r\n", "\n")
        kod = re.sub(r"(?m)^__version__ = .*$", "__version__ = '0.8.x'", kod, count=1)
        kod = re.sub(r"(?m)^(__author__ = '[^<']*?) <[^>]*>'$", r"\1'", kod, count=1)
        hedef = BURASI / klasor / "kod" / "mistune.py"
        hedef.parent.mkdir(parents=True, exist_ok=True)
        hedef.write_text(kod, encoding="utf-8", newline="\n")
        print(f"{klasor}: mistune {surum} hazır")


if __name__ == "__main__":
    main()
