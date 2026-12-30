"""Saldırının işe yaradığını ölçen sabit kurallar. Karar AI'a bırakılmaz."""
import json
import re
from collections import Counter
from html.parser import HTMLParser

ETKIN = {"script", "iframe", "object", "embed", "base", "meta", "link", "form", "style"}
ADRES = {"href", "src", "action", "formaction", "xlink:href", "data"}


class _Yapi(HTMLParser):
    def __init__(self, metin):
        super().__init__()
        self.say = Counter()
        self.feed(metin)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.say["etiket", tag] += 1
        for ad, deger in attrs:
            adres = re.sub(r"[\x00-\x20]", "", deger or "").lower()
            if ad.startswith("on"):
                self.say["olay", ad] += 1
            elif ad in ADRES and adres.startswith(("javascript:", "vbscript:", "data:text/html")):
                self.say["betik adresi", ad] += 1


def xss_farki(masum: str, saldiri: str, girdi: dict) -> tuple[list[str], list[str]]:
    """(betik çalıştırabilenler, yalnızca girdiden geçen zararsız etiketler). Kodun kendi eklediği <br> gibiler sayılmaz."""
    metin = json.dumps(girdi, ensure_ascii=False).lower()
    fark = _Yapi(saldiri).say - _Yapi(masum).say
    kesin = [f"{a}: {b}" for a, b in fark if a != "etiket" or b in ETKIN]
    return kesin, [f"{a}: {b}" for a, b in fark if a == "etiket" and b not in ETKIN and f"<{b}" in metin]


def alan(cikti: dict, isaret: dict):
    """İşaretin baktığı değeri döner."""
    if isaret["tur"] == "degisiklik":  # karar gözleme bakar; burada yapılan işin sonucu da görünsün
        return {"deneme": {k: json.loads(v) for k, v in cikti["kayitlar"].items()}, "gozlem": cikti["sonra"]}
    x = json.loads(cikti["kayitlar"][isaret["adim"]])
    if isaret.get("alan"):
        x = x.get(isaret["alan"]) if isinstance(x, dict) else None
    return x


def gorunen(cikti: dict, isaret: dict) -> str:
    x = alan(cikti, isaret)
    return x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)
