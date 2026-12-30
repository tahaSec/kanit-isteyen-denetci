"""Deneme tarifinin biçimini denetler. Tarif güvenilmez girdi sayılır."""
import re
from collections import Counter
from pathlib import PurePosixPath

ISARETLER = {"sizinti", "kahin", "degisiklik", "xss", "donma"}
ORTAMLAR = {"windows", "linux", "farketmez"}
ADIMLAR = {"dosya": {"icerik"}, "sqlite": set(), "deger": set(), "olustur": {"args"}, "cagir": {"args"}}
OZEL = {"$gizli", "$girdi", "$kayit", "$yol", "$buffer", "$map"}
YASAK_UYE = {"constructor", "prototype", "__proto__"}
# JavaScript bu bilgisayarda çalıştığı için zayıflatma, koda yeni yetenek katamaz: yalnızca koddaki ve buradaki sözcükler.
SERBEST = set("""const let var for of in if else return true false null undefined typeof instanceof new throw try catch
Object Array String Number JSON Math assign keys values entries parse stringify includes startsWith endsWith indexOf slice split join
replace replaceAll trim toLowerCase toUpperCase test match exec push pop map filter some every length normalize NFC NFD NFKC NFKD
amp lt gt quot""".split())
HASSAS = {"require", "import", "module", "process", "global", "globalThis", "eval", "Function", "constructor", "prototype", "__proto__"}
SOZCUK = re.compile(r"[\w$]+")
KACIS = re.compile(r"\\[0-9xu]")
AD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class TarifHatasi(ValueError):
    pass


def _iste(kosul, mesaj):
    if not kosul:
        raise TarifHatasi(mesaj)


def _yol(y):
    _iste(isinstance(y, str) and y and not re.search(r'[\\:\0]', y), f"geçersiz yol: {y!r}")
    p = PurePosixPath(y)
    _iste(not p.is_absolute() and ".." not in p.parts, f"yol dışarı çıkıyor: {y!r}")


def _uye(ad):
    _iste(AD.fullmatch(ad) and not ad.startswith("__") and ad not in YASAK_UYE, f"izin verilmeyen üye: {ad!r}")


def _deger(x, gizli_olur, girdi_olur=True):
    if isinstance(x, str):
        _iste(gizli_olur or "{{GIZLI}}" not in x, "gizli değer yalnızca kurulumda kullanılabilir")
    elif isinstance(x, list):
        for y in x:
            _deger(y, gizli_olur, girdi_olur)
    elif isinstance(x, dict):
        ozel = {k for k in x if k.startswith("$")}
        if ozel:
            _iste(len(x) == 1 and ozel <= OZEL, f"bilinmeyen işaretleme: {sorted(x)}")
            _iste(gizli_olur or "$gizli" not in x, "gizli değer yalnızca kurulumda kullanılabilir")
            _iste(girdi_olur or not ozel & {"$girdi", "$kayit"}, "girdi başka değere bağlanamaz")
            if "$yol" in x:
                _yol(x["$yol"])
            if ozel & {"$girdi", "$kayit"}:
                _iste(isinstance(next(iter(x.values())), str), "ad metin olmalı")
        for y in x.values():
            _deger(y, gizli_olur, girdi_olur)


def _adimlar(liste, dosyalar, gizli_olur, alan):
    _iste(isinstance(liste, list), f"{alan} liste olmalı")
    for a in liste:
        _iste(isinstance(a, dict), f"{alan}: adım nesne olmalı")
        tur = set(a) & set(ADIMLAR)
        _iste(len(tur) == 1, f"{alan}: tek bir adım türü olmalı: {sorted(a)}")
        tur = tur.pop()
        _iste(set(a) <= {tur, "sakla"} | ADIMLAR[tur], f"{alan}: fazla alan: {sorted(a)}")
        if "sakla" in a:
            _iste(isinstance(a["sakla"], str) and AD.fullmatch(a["sakla"]), "geçersiz sakla adı")
        if tur == "dosya":
            _yol(a["dosya"])
            _deger(a.get("icerik"), gizli_olur)
        elif tur == "sqlite":
            _iste(isinstance(a["sqlite"], str) and gizli_olur, "sqlite yalnızca kurulumda olabilir")
        elif tur == "deger":
            _deger(a["deger"], gizli_olur)
        else:
            hedef = a[tur]
            _iste(isinstance(hedef, str), "hedef metin olmalı")
            if hedef.startswith("$"):
                parca = hedef[1:].split(".")
            else:
                parca = hedef.split("#")
                _iste(parca[0] in dosyalar, f"kodda olmayan dosya: {parca[0]!r}")
            _iste(len(parca) == 2, f"geçersiz hedef: {hedef!r}")
            if hedef.startswith("$"):
                _uye(parca[0])
            _uye(parca[1])
            _iste(isinstance(a.get("args", []), list), "args liste olmalı")
            _deger(a.get("args", []), gizli_olur)


def denetle_tarif(t: dict, dosyalar: dict) -> None:
    _iste(isinstance(t, dict), "tarif nesne olmalı")
    zorunlu = {"iddia", "ortam", "kural", "fonksiyon", "isaret", "kurulum", "deneme",
               "masum", "masum_beklenen", "saldiri", "cesitler"}
    _iste(zorunlu <= set(t) <= zorunlu | {"kontrol", "gozlem", "zayif"}, f"alanlar uymuyor: {sorted(set(t) ^ zorunlu)}")
    _iste(all(isinstance(t[a], dict) for a in ("fonksiyon", "isaret", "masum", "saldiri")), "nesne olması gereken alan var")
    _iste(t["ortam"] in ORTAMLAR, "bilinmeyen ortam")
    for alan in ("iddia", "kural", "masum_beklenen"):
        _iste(isinstance(t[alan], str) and t[alan].strip(), f"{alan} boş olamaz")
    i, sorunlar = t["isaret"], []

    def bak(f, *a):
        try:
            f(*a)
        except TarifHatasi as e:
            sorunlar.append(str(e))

    # Bütün sorunlar bir arada bildirilir; model hepsini tek seferde düzeltebilsin.
    bak(_iste, t["fonksiyon"].get("dosya") in dosyalar and isinstance(t["fonksiyon"].get("ad"), str),
        f"fonksiyon.dosya şunlardan biri olmalı: {sorted(dosyalar)}")
    bak(_iste, i.get("tur") in ISARETLER, "bilinmeyen işaret")
    bak(_adimlar, t["kurulum"], dosyalar, True, "kurulum")
    for alan in ("deneme", "kontrol", "gozlem"):
        bak(_adimlar, t.get(alan, []), dosyalar, False, alan)
    bak(_isaret, t)
    bak(_girdiler, t)
    bak(_zayif, t.get("zayif", []), dosyalar)
    if sorunlar:
        raise TarifHatasi("; ".join(sorunlar))


def _isaret(t):
    tur = t["isaret"].get("tur")
    adlar = {a.get("sakla") for a in t["deneme"] if isinstance(a, dict)} - {None}
    _iste(tur == "degisiklik" or t["isaret"].get("adim") in adlar, f"isaret.adim deneme'de saklanan bir ad olmalı: {sorted(adlar)}")
    _iste(tur != "degisiklik" or adlar, "deneme'deki işin sonucu sakla ile saklanmalı")
    _iste(tur not in ("sizinti", "kahin", "degisiklik") or t.get("kontrol"), "bu işaret için kontrol gerekli")
    _iste(tur != "degisiklik" or t.get("gozlem"), "degisiklik için gozlem gerekli")


def _girdiler(t):
    _iste(isinstance(t["cesitler"], list) and len(t["cesitler"]) <= 5, "en çok 5 çeşit olabilir")
    for g in (t["masum"], t["saldiri"], *t["cesitler"]):
        _iste(isinstance(g, dict) and set(g) == set(t["masum"]), "girdilerin alanları aynı olmalı")
        for v in g.values():
            _deger(v, False, False)
    _iste(t["masum"] != t["saldiri"], "masum ile saldiri aynı")


def _zayif(liste, dosyalar):
    _iste(isinstance(liste, list) and len(liste) <= 5, "zayif en çok 5 değişiklik içeren bir liste olmalı")
    kod = dict(dosyalar)
    bilinen = SERBEST | set(re.findall(r"[\w$]+", " ".join(dosyalar.values())))
    for z in liste:
        _iste(isinstance(z, dict) and set(z) == {"dosya", "eski", "yeni"} and all(isinstance(v, str) for v in z.values()),
              "zayif: her değişiklikte dosya, eski ve yeni metinleri olmalı")
        _iste(z["dosya"] in kod, f"zayif: kodda olmayan dosya: {z['dosya']!r}")
        _iste(z["eski"] and kod[z["dosya"]].count(z["eski"]) == 1, f"zayif: eski metin dosyada tam bir kez geçmeli: {z['eski'][:80]!r}")
        _iste(z["eski"] != z["yeni"] and len(z["yeni"]) <= 400, "zayif: yeni metin farklı ve en çok 400 karakter olmalı")
        if not z["dosya"].endswith(".py"):  # Python internetsiz Docker'da çalışır
            # Değişen dosyanın bütününe bakılır: yalnızca yeni metne bakmak, sözcüğü parçalayarak aşılabiliyordu.
            once = Counter(SOZCUK.findall(kod[z["dosya"]]))
            sonra_metin = kod[z["dosya"]].replace(z["eski"], z["yeni"])
            sonra = Counter(SOZCUK.findall(sonra_metin))
            fazla = sorted({s for s in sonra - once if s in HASSAS or s not in bilinen and len(s) > 1 and not s.isdigit()})
            kacis = len(KACIS.findall(sonra_metin)) > len(KACIS.findall(kod[z["dosya"]]))
            _iste(not fazla and not kacis, f"zayif: JavaScript'te yalnızca koddaki sözcükler kullanılabilir, fazla: {fazla}")
        kod[z["dosya"]] = kod[z["dosya"]].replace(z["eski"], z["yeni"])
