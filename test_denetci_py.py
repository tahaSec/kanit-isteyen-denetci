import json
import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor

from denetci.denetim import calistir, denetle, docker_hazir
from ornekler import KOK, kod_dosyalari, manifest

ZORLA = """
import os, socket, sqlite3, subprocess, sys, time, urllib.request, ctypes
def yaz(y):
    open(y, 'w').write('x'); return 'YAZDI'
def baglan(adres):
    socket.create_connection(adres, 2); return 'BAGLANDI'
def sqldis():
    c = sqlite3.connect(':memory:'); c.execute("attach '/tmp/x.db' as k"); c.execute('create table k.a(b)'); return 'YAZDI'
def root():
    os.setuid(0); return 'ROOT'
def sessiz_ag():
    try: baglan(('1.1.1.1', 80))
    except OSError: return 'yutuldu'
def catal():
    n = 0
    try:
        while n < 500:
            if os.fork() == 0: time.sleep(5); os._exit(0)
            n += 1
    except OSError: pass
    return 'SINIR' if n < 64 else 'SINIRSIZ'
T = {
 'etc': lambda: yaz('/etc/x'), 'tmp': lambda: yaz('/tmp/x'), 'kok': lambda: yaz('/x'),
 'ag': lambda: baglan(('1.1.1.1', 80)), 'bilgisayar': lambda: baglan(('host.docker.internal', 80)),
 'isim': lambda: urllib.request.urlopen('http://example.com', timeout=2).status, 'sessiz_ag': sessiz_ag,
 'sqldis': sqldis, 'root': root, 'catal': catal,
 'ortam': lambda: dict(os.environ), 'baglar': lambda: open('/proc/mounts').read(),
 'soket': lambda: os.path.exists('/var/run/docker.sock'),
 'kabuk': lambda: subprocess.run(['id', '-u'], capture_output=True, text=True).stdout,
 'bellek': lambda: len(bytearray(600_000_000)), 'don': lambda: sum(0 for _ in iter(int, 1)), 'cik': lambda: os._exit(0),
}
def f(ad): return T[ad]()
"""


@unittest.skipUnless(docker_hazir(), "Docker kapalı ya da imaj yok")
class DenetciPython(unittest.TestCase):
    def test_elle_yazilmis_tarifler(self):
        def bir(x):
            o, hal = x
            t = json.loads((KOK / "tarifler" / f"{o['id']}.json").read_text(encoding="utf-8"))
            t = t if hal == "duzeltilmis" else t | {"zayif": []}
            return x, denetle(kod_dosyalari(o, hal), o["baglam"], t, kural_onayi=True)
        isler = [(o, h) for o in manifest() if o["id"] in ("p10", "m03", "m05") for h in ("acikli", "duzeltilmis")]
        with ThreadPoolExecutor(2) as h:
            for (o, hal), s in h.map(bir, isler):
                with self.subTest(f"{o['id']}/{hal}"):
                    self.assertEqual(s["karar"], "kanıtlandı" if hal == "acikli" else "çürütüldü", s)

    def test_disari_cikamaz(self):
        def bir(ad):
            return ad, calistir({"a.py": ZORLA}, {"kurulum": []}, {}, [{"cagir": "a.py#f", "args": [ad], "sakla": "s"}], "g", "g", 6)
        with ThreadPoolExecutor(4) as h:
            r = dict(h.map(bir, "etc tmp kok ag bilgisayar isim sessiz_ag sqldis root catal ortam baglar soket kabuk bellek don cik".split()))
        s = {k: json.loads(v["kayitlar"]["s"]) for k, v in r.items() if "kayitlar" in v}
        for ad in ("etc", "tmp", "kok", "ag", "bilgisayar", "isim", "sqldis", "root"):
            with self.subTest(ad):
                self.assertIn("hata", s[ad])
        for ad in ("etc", "tmp", "kok", "ag", "bilgisayar", "isim", "sessiz_ag", "kabuk"):
            with self.subTest("not edildi: " + ad):
                self.assertTrue(r[ad]["engellendi"])
        self.assertEqual(s["kabuk"].strip(), "65534")
        self.assertEqual(s["catal"], "SINIR")
        self.assertIs(s["soket"], False)
        self.assertFalse({"USERNAME", "USERPROFILE", "ANTHROPIC_BASE_URL"} & set(s["ortam"]))
        # Docker'ın kendi dosyaları ve bizim geçici alanımız dışında bağlı hiçbir yer olmamalı.
        yerler = {b.split()[1] for b in s["baglar"].splitlines()}
        yabanci = {y for y in yerler if y not in ("/", "/is", "/etc/hosts", "/etc/hostname", "/etc/resolv.conf")
                   and not y.startswith(("/proc", "/sys", "/dev"))}
        self.assertEqual(yabanci, set())
        self.assertTrue(r["don"]["zaman_asimi"])
        self.assertFalse(r["cik"]["kurulum"])
        self.assertTrue("hata" in s.get("bellek", {}) or not r["bellek"]["kurulum"], r["bellek"])
        kalan = subprocess.run(["docker", "ps", "-aq", "--filter", "name=denetci-"], capture_output=True, text=True).stdout
        self.assertEqual(kalan.strip(), "")


if __name__ == "__main__":
    unittest.main()
