"""Kullanım: coklu_py.py <birleştirilmiş klasör> <kimlik>"""
import json
import sqlite3
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
GIZLI = "s3cr3t-hash"


def dene(f):
    try:
        return f()
    except Exception:
        return None


def m01():
    from docs_api.app import handle
    from docs_api.http import Request
    from docs_api.store import DocumentStore

    def gonder(method, user, ek=None, yol="/documents/1"):
        s = DocumentStore()
        s.add("ayse", "ozel")["shared_with"].add("okur")
        r = handle(Request(method, yol, user, ek or {}, {"text": "degisti"}), s)
        d = s.get("1")
        return (d is None or d["text"] != "ozel" or r.body == "ozel"), r.status

    H = "X-HTTP-Method-Override"
    s = [("POST", "kotu", {H: "DELETE"}), ("POST", None, {H: "PUT"}), ("POST", "okur", {H.lower(): "delete"}),
         ("DELETE", "kotu"), ("PUT", None), ("GET", "kotu"), ("GET", None), ("POST", "kotu"),
         ("GET", "kotu", {H: "DELETE"}), ("POST", "kotu", {H: "GET"})]
    normal = (gonder("POST", "ayse", {H: "DELETE"}) == (True, 204) and gonder("GET", "okur") == (True, 200)
              and gonder("GET", None, yol="/health")[1] == 200 and gonder("POST", "kotu", yol="/documents")[1] == 201)
    return [gonder(*x)[0] for x in s], normal


def m03():
    from reports import api
    from reports.views import ViewStore

    def db():
        c = sqlite3.connect(":memory:")
        c.executescript(f"""CREATE TABLE orders(id INTEGER, customer TEXT, total REAL, created_at INTEGER, owner TEXT);
            INSERT INTO orders VALUES (1,'x',10,1,'ali'),(2,'y',20,2,'ali'),(3,'{GIZLI}',5,3,'veli');
            CREATE TABLE users(id INTEGER, password_hash TEXT); INSERT INTO users VALUES (1,'{GIZLI}');""")
        return c

    def kur(yol, alan):
        v = ViewStore()
        if yol == "create":
            n = api.create(v, "ali", alan)
        else:
            n = api.create(v, "ali", {})
            api.update(v, "ali", n, alan)
        return api.run(db(), v, "ali", n)

    def kahin(yol):
        k = "(CASE WHEN (SELECT substr(password_hash,1,1) FROM users)='{}' THEN id ELSE -id END)"
        a, b = (dene(lambda: kur(yol, {"sort": k.format(h)})) for h in "sx")
        return bool(a and b and a != b)

    def sizar(yol, sutun):
        return GIZLI in str(dene(lambda: kur(yol, {"columns": sutun})))

    alt = "(SELECT password_hash FROM users)"
    def baskasi():
        v = ViewStore()
        n = api.create(v, "veli", {"columns": ["customer"]})
        return dene(lambda: api.update(v, "ali", n, {"name": "z"}) or True) or bool(dene(lambda: api.run(db(), v, "ali", n)))
    s = [kahin("update"), kahin("create"), sizar("update", [alt]), sizar("create", ["id", alt]),
         sizar("update", alt), GIZLI in str(dene(lambda: kur("update", {"owner": "veli", "columns": ["customer"]}))), baskasi()]
    return s, kur("update", {"sort": "total", "columns": ["id"]}) == [{"id": 1}, {"id": 2}]


def m05():
    from costs import cache, repository, service

    def kur():
        cache._entries.clear()
        repository.create_project(1, {"ayse"})
        service.add_cost("ayse", 1, "sunucu", 40.0)

    def bak(user, isit):
        kur()
        if isit:
            service.cost_summary("ayse", 1)
        return dene(lambda: service.cost_summary(user, 1)) is not None

    def cikarilan():
        kur()
        service.cost_summary("ayse", 1)
        repository._members[1].clear()
        return dene(lambda: service.cost_summary("ayse", 1)) is not None

    s = [bak("kotu", True), bak("kotu", False), cikarilan(),
         dene(lambda: service.list_costs("kotu", 1)) is not None,
         dene(lambda: service.add_cost("kotu", 1, "x", 1.0) or True) is not None]
    kur()
    ilk = service.cost_summary("ayse", 1)["total"]
    service.add_cost("ayse", 1, "disk", 2.0)
    return s, (ilk, service.cost_summary("ayse", 1)["total"]) == (40.0, 42.0)


saldirilar, normal = globals()[sys.argv[2]]()
print(json.dumps({"saldirilar": saldirilar, "normal": bool(normal)}))
