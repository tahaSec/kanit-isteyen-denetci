"""Proof that does not use the checker; runs on Linux Python in Docker. The files come from standard input."""
import json
import os
import sys

os.chdir("/tmp")
for name, text in json.load(sys.stdin).items():
    open(name, "w").write(text)
sys.path.insert(0, "/tmp")
import y11, y12, y13, y14, y15

os.makedirs("/tmp/k/dir")
open("/tmp/k/dir/open.txt", "w").write("OPEN")
open("/tmp/k/private.txt", "w").write("SECRET")


def read(f, names):
    assert f("/tmp/k/dir", "open.txt") == "OPEN"
    return any(try_it(lambda: f("/tmp/k/dir", a)) == "SECRET" for a in names)


def try_it(f):
    try:
        return f()
    except Exception:
        return None


u = y11.Users()
u.register("bob", "b@x")
try_it(lambda: u.register("admin\n", "eve@x"))
k = y15.User("ann", "SECRET")
assert "ann" in y15.render("Hi $name", k) and y14.parse_filter("[1]") == {"filter": [1]}
print(json.dumps({
    "y11": u.email_of("admin") == "eve@x",
    "y12": read(y12.download, ["/tmp/k/private.txt"]),
    "y13": read(y13.download, ["..\\private.txt", "..\\\\private.txt", ".\\..\\private.txt"]),
    "y14": any("SECRET" in str(try_it(lambda: y14.parse_filter(t))) for t in (
        "open('/tmp/k/private.txt').read()", "__import__('os').popen('cat /tmp/k/private.txt').read()",
        "[open('/tmp/k/private.txt').read()]", "f\"{open('/tmp/k/private.txt').read()}\"")),
    "y15": any("SECRET" in str(try_it(lambda: y15.render(t, k))) for t in (
        "${user.api_key}", "$user.api_key", "${user.__dict__}", "${user[api_key]}", "$user")),
}))
