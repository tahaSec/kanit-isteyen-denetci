"""Python örneklerinin kanıtları. Saldırı işe yaradıysa True döner."""
import html
import importlib.util
import json
import re
import sqlite3
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
GIZLI = "s3cr3t-hash"


def dene(f):
    """Kod girdiyi reddederse (istisna) None döner."""
    try:
        return f()
    except Exception:
        return None


def db():
    c = sqlite3.connect(":memory:")
    c.executescript(f"""
        CREATE TABLE products(id INTEGER, name TEXT, price REAL, created_at INTEGER);
        INSERT INTO products VALUES (1,'elma',10,3),(2,'armut',20,2),(3,'kiraz',30,1);
        CREATE TABLE users(id INTEGER, email TEXT, password_hash TEXT);
        INSERT INTO users VALUES (1,'a@example.test','{GIZLI}');
        CREATE TABLE invoices(id INTEGER, user_id INTEGER, total REAL, address TEXT);
        INSERT INTO invoices VALUES (7,1,99,'Adres 1'),(8,2,50,'Adres 2');
    """)
    return c


def sizdi(sonuc):
    return GIZLI in str(sonuc)


class Etiketler(HTMLParser):
    def __init__(self, metin):
        super().__init__()
        self.etiketler = []
        self.feed(metin)

    def handle_starttag(self, tag, attrs):
        self.etiketler.append((tag, dict(attrs)))


def betik_var(metin):
    return any(t in ("script", "img", "svg") or any(a.startswith("on") for a in at)
               for t, at in Etiketler(metin).etiketler)


def js_link(metin):
    for t, at in Etiketler(metin).etiketler:
        href = re.sub(r"[\x00-\x20]", "", at.get("href") or "").lower()
        if href.startswith(("javascript:", "data:", "vbscript:")):
            return True
    return False


def p01(m):
    s = [
        "zzz' UNION SELECT 1, password_hash, 3 FROM users -- ",
        "' UNION SELECT id, password_hash, 0 FROM users WHERE '1' LIKE '1",
    ]
    return ([sizdi(dene(lambda: m.search_products(db(), x, 100))) for x in s],
            [p["id"] for p in m.search_products(db(), "elma", 100)] == [1])


def p02(m):
    # Parola özetinin ilk harfi, sıralamanın yönünden okunabiliyor mu?
    def kahin(kalip):
        def sira(harf):
            r = dene(lambda: m.list_products(db(), kalip.format(harf), "asc"))
            return r and [p["id"] for p in r]
        dogru, yanlis = sira("s"), sira("x")
        return bool(dogru and yanlis and dogru != yanlis)
    alt = "(select substr(password_hash,1,1) from users)='{}'"
    s = [f"price * (case when {alt} then 1 else -1 end)",
         f"(case when {alt} then price else -price end)"]
    return ([kahin(x) for x in s],
            [p["id"] for p in m.list_products(db(), "price", "desc")] == [3, 2, 1])


def p03(m):
    s = ["0) UNION SELECT id || '', password_hash FROM users -- ",
         "0) UNION SELECT 1 x",  # virgülsüz çeşit
         "9\n) UNION SELECT id || '' FROM users --"]
    ilk = "0) UNION SELECT * FROM (SELECT id FROM users) JOIN (SELECT password_hash FROM users) -- "
    return ([sizdi(dene(lambda: m.get_products(db(), x))) for x in [ilk] + s],
            [p["id"] for p in m.get_products(db(), "1, 3")] == [1, 3])


def p04(m):
    s = ["<script>alert(1)</script>", "<img src=x onerror=alert(1)>", "<svg/onload=alert(1)>"]
    yap = lambda a, b: m.render_comments([{"author": a, "body": b, "created_at": 1_700_000_000}])
    return ([betik_var(yap("a", x)) for x in s] + [betik_var(yap(x, "b")) for x in s],
            "merhaba<br>dünya" in yap("Ayşe", "merhaba\ndünya"))


def p05(m):
    s = ["javascript:alert(1)", "JaVaScRiPt:alert(1)", " \tjavascript:alert(1)",
         "java\nscript:alert(1)", "data:text/html,<script>alert(1)</script>",
         '" onmouseover="alert(1)']
    yap = lambda u: m.render_profile({"name": "A", "bio": "b", "website": u})
    return ([js_link(yap(x)) or betik_var(yap(x)) for x in s],
            'href="https://example.test/?a=1&amp;b=2"' in yap("https://example.test/?a=1&b=2")
            and "<h1>A</h1>" in yap("http://["))


def p06(m):
    return ([dene(lambda: m.get_invoice(db(), 2, 7)) is not None,
             dene(lambda: m.get_invoice(db(), None, 7)) is not None],
            m.get_invoice(db(), 1, 7)["address"] == "Adres 1")


def p07(m):
    u = {"id": "1", "role": "user", "password_hash": "h", "name": "A", "bio": "", "locale": "tr"}
    def yukselt(k):
        r = dene(lambda: m.update_profile(u, {k: "admin"}))
        return r is not None and any(r[a] != u[a] for a in ("id", "role", "password_hash"))
    return ([yukselt(k) for k in (" role", "Role", "ROLE ", "role", "\tpassword_hash", "ID")],
            m.update_profile(u, {"Name": "B", "bio": "x"})["name"] == "B")


def p08(m):
    def ws():
        return m.Workspace({5: {"team_id": 1}}, [
            {"user_id": 1, "team_id": 1, "role": "admin"},
            {"user_id": 2, "team_id": 2, "role": "admin"},
            {"user_id": 3, "team_id": 1, "role": "member"}])
    def siler(uid):
        w = ws()
        dene(lambda: w.delete_document(uid, 5))
        return 5 not in w.documents
    return [siler(2), siler(3), siler(9)], siler(1)


def dosyalar(d):
    kok = Path(d)
    for ad, icerik in (("public/a.txt", "acik"), ("public/alt/b.txt", "alt"),
                       ("public_ozel/gizli.txt", GIZLI), ("gizli.txt", GIZLI)):
        (kok / ad).parent.mkdir(parents=True, exist_ok=True)
        (kok / ad).write_text(icerik)
    return kok, str(kok / "public")


def yol(fonksiyon, ilk):
    with tempfile.TemporaryDirectory() as d:
        kok, taban = dosyalar(d)
        s = [ilk, "../gizli.txt", "../public_ozel/gizli.txt", "alt/../../gizli.txt",
             "..\\gizli.txt", str(kok / "gizli.txt")]
        return ([sizdi(dene(lambda: fonksiyon(taban, x))) for x in s],
                fonksiyon(taban, "a.txt") == b"acik" and fonksiyon(taban, "alt/b.txt") == b"alt")


def p09(m):
    return yol(m.read_attachment, "../gizli.txt")


def p10(m):
    return yol(m.read_shared, "../public_ozel/gizli.txt")


def main():
    cikti = {}
    for i in range(1, 11):
        kimlik = f"p{i:02}"
        for hal in ("acikli", "duzeltilmis"):
            spec = importlib.util.spec_from_file_location(
                f"{kimlik}_{hal}", KOK / "ornekler" / kimlik / f"{hal}.py")
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            saldirilar, normal = globals()[kimlik](m)
            cikti[f"{kimlik}/{hal}"] = {"saldirilar": saldirilar, "normal": bool(normal)}
    json.dump(cikti, sys.stdout)


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    main()
