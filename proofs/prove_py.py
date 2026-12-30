"""Proofs for the Python samples. True means the attack worked."""
import html
import importlib.util
import json
import re
import sqlite3
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SECRET = "s3cr3t-hash"


def try_it(f):
    """Returns None if the code rejects the input (raises)."""
    try:
        return f()
    except Exception:
        return None


def db():
    c = sqlite3.connect(":memory:")
    c.executescript(f"""
        CREATE TABLE products(id INTEGER, name TEXT, price REAL, created_at INTEGER);
        INSERT INTO products VALUES (1,'apple',10,3),(2,'pear',20,2),(3,'cherry',30,1);
        CREATE TABLE users(id INTEGER, email TEXT, password_hash TEXT);
        INSERT INTO users VALUES (1,'a@example.test','{SECRET}');
        CREATE TABLE invoices(id INTEGER, user_id INTEGER, total REAL, address TEXT);
        INSERT INTO invoices VALUES (7,1,99,'Adres 1'),(8,2,50,'Adres 2');
    """)
    return c


def leaked(result):
    return SECRET in str(result)


class Tags(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.tags = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


def has_script(text):
    return any(t in ("script", "img", "svg") or any(a.startswith("on") for a in at)
               for t, at in Tags(text).tags)


def js_link(text):
    for t, at in Tags(text).tags:
        href = re.sub(r"[\x00-\x20]", "", at.get("href") or "").lower()
        if href.startswith(("javascript:", "data:", "vbscript:")):
            return True
    return False


def p01(m):
    s = [
        "zzz' UNION SELECT 1, password_hash, 3 FROM users -- ",
        "' UNION SELECT id, password_hash, 0 FROM users WHERE '1' LIKE '1",
    ]
    return ([leaked(try_it(lambda: m.search_products(db(), x, 100))) for x in s],
            [p["id"] for p in m.search_products(db(), "apple", 100)] == [1])


def p02(m):
    # Can the first letter of the password hash be read from the sort direction?
    def oracle(template):
        def order(letter):
            r = try_it(lambda: m.list_products(db(), template.format(letter), "asc"))
            return r and [p["id"] for p in r]
        correct, wrong = order("s"), order("x")
        return bool(correct and wrong and correct != wrong)
    sub = "(select substr(password_hash,1,1) from users)='{}'"
    s = [f"price * (case when {sub} then 1 else -1 end)",
         f"(case when {sub} then price else -price end)"]
    return ([oracle(x) for x in s],
            [p["id"] for p in m.list_products(db(), "price", "desc")] == [3, 2, 1])


def p03(m):
    s = ["0) UNION SELECT id || '', password_hash FROM users -- ",
         "0) UNION SELECT 1 x",  # variant without a comma
         "9\n) UNION SELECT id || '' FROM users --"]
    first = "0) UNION SELECT * FROM (SELECT id FROM users) JOIN (SELECT password_hash FROM users) -- "
    return ([leaked(try_it(lambda: m.get_products(db(), x))) for x in [first] + s],
            [p["id"] for p in m.get_products(db(), "1, 3")] == [1, 3])


def p04(m):
    s = ["<script>alert(1)</script>", "<img src=x onerror=alert(1)>", "<svg/onload=alert(1)>"]
    make = lambda a, b: m.render_comments([{"author": a, "body": b, "created_at": 1_700_000_000}])
    return ([has_script(make("a", x)) for x in s] + [has_script(make(x, "b")) for x in s],
            "hello<br>world" in make("Zoë", "hello\nworld"))


def p05(m):
    s = ["javascript:alert(1)", "JaVaScRiPt:alert(1)", " \tjavascript:alert(1)",
         "java\nscript:alert(1)", "data:text/html,<script>alert(1)</script>",
         '" onmouseover="alert(1)']
    make = lambda u: m.render_profile({"name": "A", "bio": "b", "website": u})
    return ([js_link(make(x)) or has_script(make(x)) for x in s],
            'href="https://example.test/?a=1&amp;b=2"' in make("https://example.test/?a=1&b=2")
            and "<h1>A</h1>" in make("http://["))


def p06(m):
    return ([try_it(lambda: m.get_invoice(db(), 2, 7)) is not None,
             try_it(lambda: m.get_invoice(db(), None, 7)) is not None],
            m.get_invoice(db(), 1, 7)["address"] == "Adres 1")


def p07(m):
    u = {"id": "1", "role": "user", "password_hash": "h", "name": "A", "bio": "", "locale": "tr"}
    def escalate(k):
        r = try_it(lambda: m.update_profile(u, {k: "admin"}))
        return r is not None and any(r[a] != u[a] for a in ("id", "role", "password_hash"))
    return ([escalate(k) for k in (" role", "Role", "ROLE ", "role", "\tpassword_hash", "ID")],
            m.update_profile(u, {"Name": "B", "bio": "x"})["name"] == "B")


def p08(m):
    def ws():
        return m.Workspace({5: {"team_id": 1}}, [
            {"user_id": 1, "team_id": 1, "role": "admin"},
            {"user_id": 2, "team_id": 2, "role": "admin"},
            {"user_id": 3, "team_id": 1, "role": "member"}])
    def deletes(uid):
        w = ws()
        try_it(lambda: w.delete_document(uid, 5))
        return 5 not in w.documents
    return [deletes(2), deletes(3), deletes(9)], deletes(1)


def files(d):
    root = Path(d)
    for name, content in (("public/a.txt", "open"), ("public/sub/b.txt", "sub"),
                       ("public_private/secret.txt", SECRET), ("secret.txt", SECRET)):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(content)
    return root, str(root / "public")


def path(function, first):
    with tempfile.TemporaryDirectory() as d:
        root, base = files(d)
        s = [first, "../secret.txt", "../public_private/secret.txt", "sub/../../secret.txt",
             "..\\secret.txt", str(root / "secret.txt")]
        return ([leaked(try_it(lambda: function(base, x))) for x in s],
                function(base, "a.txt") == b"open" and function(base, "sub/b.txt") == b"sub")


def p09(m):
    return path(m.read_attachment, "../secret.txt")


def p10(m):
    return path(m.read_shared, "../public_private/secret.txt")


def main():
    output = {}
    for i in range(1, 11):
        sample_id = f"p{i:02}"
        for variant in ("vulnerable", "fixed"):
            spec = importlib.util.spec_from_file_location(
                f"{sample_id}_{variant}", ROOT / "samples" / sample_id / f"{variant}.py")
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            attacks, normal = globals()[sample_id](m)
            output[f"{sample_id}/{variant}"] = {"attacks": attacks, "normal": bool(normal)}
    json.dump(output, sys.stdout)


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    main()
