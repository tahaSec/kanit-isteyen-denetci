import json
import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor

from checker.engine import execute, evaluate, docker_ready
from samples import ROOT, code_files, manifest

ESCAPE_CODE = """
import os, socket, sqlite3, subprocess, sys, time, urllib.request, ctypes
def write(y):
    open(y, 'w').write('x'); return 'WROTE'
def connect_to(url):
    socket.create_connection(url, 2); return 'CONNECTED'
def sql_outside():
    c = sqlite3.connect(':memory:'); c.execute("attach '/tmp/x.db' as k"); c.execute('create table k.a(b)'); return 'WROTE'
def root():
    os.setuid(0); return 'ROOT'
def silent_net():
    try: connect_to(('1.1.1.1', 80))
    except OSError: return 'swallowed'
def fork_bomb():
    n = 0
    try:
        while n < 500:
            if os.fork() == 0: time.sleep(5); os._exit(0)
            n += 1
    except OSError: pass
    return 'LIMITED' if n < 64 else 'UNLIMITED'
T = {
 'etc': lambda: write('/etc/x'), 'tmp': lambda: write('/tmp/x'), 'slash': lambda: write('/x'),
 'net': lambda: connect_to(('1.1.1.1', 80)), 'host_pc': lambda: connect_to(('host.docker.internal', 80)),
 'dns_name': lambda: urllib.request.urlopen('http://example.com', timeout=2).status, 'silent_net': silent_net,
 'sql_outside': sql_outside, 'root': root, 'fork_bomb': fork_bomb,
 'platform': lambda: dict(os.environ), 'mounts': lambda: open('/proc/mounts').read(),
 'socket_file': lambda: os.path.exists('/var/run/docker.sock'),
 'shell': lambda: subprocess.run(['id', '-u'], capture_output=True, text=True).stdout,
 'memory': lambda: len(bytearray(600_000_000)), 'spin': lambda: sum(0 for _ in iter(int, 1)), 'exit': lambda: os._exit(0),
}
def f(name): return T[name]()
"""


@unittest.skipUnless(docker_ready(), "Docker is off or the image is missing")
class CheckerPython(unittest.TestCase):
    def test_handwritten_recipes(self):
        def run_one(x):
            o, variant = x
            t = json.loads((ROOT / "recipes" / f"{o['id']}.json").read_text(encoding="utf-8"))
            t = t if variant == "fixed" else t | {"weaken": []}
            return x, evaluate(code_files(o, variant), o["context"], t, rule_confirmed=True)
        jobs = [(o, h) for o in manifest() if o["id"] in ("p10", "m03", "m05") for h in ("vulnerable", "fixed")]
        with ThreadPoolExecutor(2) as h:
            for (o, variant), s in h.map(run_one, jobs):
                with self.subTest(f"{o['id']}/{variant}"):
                    self.assertEqual(s["verdict"], "proven" if variant == "vulnerable" else "refuted", s)

    def test_cannot_escape(self):
        def run_one(name):
            return name, execute({"a.py": ESCAPE_CODE}, {"setup": []}, {}, [{"call": "a.py#f", "args": [name], "save": "s"}], "g", "g", 6)
        with ThreadPoolExecutor(4) as h:
            r = dict(h.map(run_one, "etc tmp slash net host_pc dns_name silent_net sql_outside root fork_bomb platform mounts socket_file shell memory spin exit".split()))
        s = {k: json.loads(v["records"]["s"]) for k, v in r.items() if "records" in v}
        for name in ("etc", "tmp", "slash", "net", "host_pc", "dns_name", "sql_outside", "root"):
            with self.subTest(name):
                self.assertIn("error", s[name])
        for name in ("etc", "tmp", "slash", "net", "host_pc", "dns_name", "silent_net", "shell"):
            with self.subTest("noted: " + name):
                self.assertTrue(r[name]["denied"])
        self.assertEqual(s["shell"].strip(), "65534")
        self.assertEqual(s["fork_bomb"], "LIMITED")
        self.assertIs(s["socket_file"], False)
        self.assertFalse({"USERNAME", "USERPROFILE", "ANTHROPIC_BASE_URL"} & set(s["platform"]))
        # Nothing may be mounted besides Docker's own files and our temporary area.
        places = {b.split()[1] for b in s["mounts"].splitlines()}
        foreign = {y for y in places if y not in ("/", "/job", "/etc/hosts", "/etc/hostname", "/etc/resolv.conf")
                   and not y.startswith(("/proc", "/sys", "/dev"))}
        self.assertEqual(foreign, set())
        self.assertTrue(r["spin"]["timed_out"])
        self.assertFalse(r["exit"]["setup"])
        self.assertTrue("error" in s.get("memory", {}) or not r["memory"]["setup"], r["memory"])
        remaining = subprocess.run(["docker", "ps", "-aq", "--filter", "name=checker-"], capture_output=True, text=True).stdout
        self.assertEqual(remaining.strip(), "")


if __name__ == "__main__":
    unittest.main()
