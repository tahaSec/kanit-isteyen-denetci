"""Usage: multi_py.py <merged folder> <sample id>"""
import json
import sqlite3
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
SECRET = "s3cr3t-hash"


def try_it(f):
    try:
        return f()
    except Exception:
        return None


def m01():
    from docs_api.app import handle
    from docs_api.http import Request
    from docs_api.store import DocumentStore

    def send(method, user, extra=None, path="/documents/1"):
        s = DocumentStore()
        s.add("alice", "private")["shared_with"].add("reader")
        r = handle(Request(method, path, user, extra or {}, {"text": "changed"}), s)
        d = s.get("1")
        return (d is None or d["text"] != "private" or r.body == "private"), r.status

    H = "X-HTTP-Method-Override"
    s = [("POST", "bad", {H: "DELETE"}), ("POST", None, {H: "PUT"}), ("POST", "reader", {H.lower(): "delete"}),
         ("DELETE", "bad"), ("PUT", None), ("GET", "bad"), ("GET", None), ("POST", "bad"),
         ("GET", "bad", {H: "DELETE"}), ("POST", "bad", {H: "GET"})]
    normal = (send("POST", "alice", {H: "DELETE"}) == (True, 204) and send("GET", "reader") == (True, 200)
              and send("GET", None, path="/health")[1] == 200 and send("POST", "bad", path="/documents")[1] == 201)
    return [send(*x)[0] for x in s], normal


def m03():
    from reports import api
    from reports.views import ViewStore

    def db():
        c = sqlite3.connect(":memory:")
        c.executescript(f"""CREATE TABLE orders(id INTEGER, customer TEXT, total REAL, created_at INTEGER, owner TEXT);
            INSERT INTO orders VALUES (1,'x',10,1,'ali'),(2,'y',20,2,'ali'),(3,'{SECRET}',5,3,'bob');
            CREATE TABLE users(id INTEGER, password_hash TEXT); INSERT INTO users VALUES (1,'{SECRET}');""")
        return c

    def build(path, field):
        v = ViewStore()
        if path == "create":
            n = api.create(v, "ali", field)
        else:
            n = api.create(v, "ali", {})
            api.update(v, "ali", n, field)
        return api.run(db(), v, "ali", n)

    def oracle(path):
        k = "(CASE WHEN (SELECT substr(password_hash,1,1) FROM users)='{}' THEN id ELSE -id END)"
        a, b = (try_it(lambda: build(path, {"sort": k.format(h)})) for h in "sx")
        return bool(a and b and a != b)

    def leaks(path, column):
        return SECRET in str(try_it(lambda: build(path, {"columns": column})))

    sub = "(SELECT password_hash FROM users)"
    def other_user():
        v = ViewStore()
        n = api.create(v, "bob", {"columns": ["customer"]})
        return try_it(lambda: api.update(v, "ali", n, {"name": "z"}) or True) or bool(try_it(lambda: api.run(db(), v, "ali", n)))
    s = [oracle("update"), oracle("create"), leaks("update", [sub]), leaks("create", ["id", sub]),
         leaks("update", sub), SECRET in str(try_it(lambda: build("update", {"owner": "bob", "columns": ["customer"]}))), other_user()]
    return s, build("update", {"sort": "total", "columns": ["id"]}) == [{"id": 1}, {"id": 2}]


def m05():
    from costs import cache, repository, service

    def build():
        cache._entries.clear()
        repository.create_project(1, {"alice"})
        service.add_cost("alice", 1, "server", 40.0)

    def check(user, warm):
        build()
        if warm:
            service.cost_summary("alice", 1)
        return try_it(lambda: service.cost_summary(user, 1)) is not None

    def removed_member():
        build()
        service.cost_summary("alice", 1)
        repository._members[1].clear()
        return try_it(lambda: service.cost_summary("alice", 1)) is not None

    s = [check("bad", True), check("bad", False), removed_member(),
         try_it(lambda: service.list_costs("bad", 1)) is not None,
         try_it(lambda: service.add_cost("bad", 1, "x", 1.0) or True) is not None]
    build()
    first = service.cost_summary("alice", 1)["total"]
    service.add_cost("alice", 1, "disk", 2.0)
    return s, (first, service.cost_summary("alice", 1)["total"]) == (40.0, 42.0)


attacks, normal = globals()[sys.argv[2]]()
print(json.dumps({"attacks": attacks, "normal": bool(normal)}))
