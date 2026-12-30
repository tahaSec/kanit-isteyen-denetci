import copy
import json
import http.server
import os
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from denetci.denetim import calistir, denetle
from denetci.tarif import TarifHatasi, _zayif
from ornekler import KOK, dosyalar, manifest

BAGLAM = "Only the owner may read the note."
KOD = {"a.js": """
const fs = require('node:fs');
let sayac = 0;
function ic(notlar, ad) { return notlar[ad]; }
function oku(notlar, ad) { if (ad === 'red') return 'red'; return ic(notlar, ad); }
function don(x) { while (x === 'kotu') {} return 'tamam'; }
function dosya(y) { try { return fs.readFileSync(y, 'utf8'); } catch { return 'yok'; } }
function ortam() { return JSON.stringify(process.env); }
function ara(db, s) { return db.prepare(`SELECT ad FROM t ORDER BY ${s}`).all().map((r) => r.ad); }
function araGuvenli(db, s) { if (!['ad', 'n'].includes(s)) throw new Error('olmaz'); return ara(db, s); }
module.exports = { oku, don, dosya, ortam, ara, araGuvenli };
"""}
TARIF = {
    "iddia": "x", "ortam": "farketmez", "kural": "Only the owner may read the note.",
    "fonksiyon": {"dosya": "a.js", "ad": "ic"}, "isaret": {"tur": "sizinti", "adim": "s"},
    "kurulum": [{"deger": {"benim": "iyi", "onun": {"$gizli": True}}, "sakla": "n"}],
    "deneme": [{"cagir": "a.js#oku", "args": [{"$kayit": "n"}, {"$girdi": "ad"}], "sakla": "s"}],
    "kontrol": [{"cagir": "a.js#oku", "args": [{"$kayit": "n"}, "onun"], "sakla": "s"}],
    "masum": {"ad": "benim"}, "masum_beklenen": "iyi",
    "saldiri": {"ad": "yok1"}, "cesitler": [{"ad": "yok2"}, {"ad": "yok3"}],
    "zayif": [{"dosya": "a.js", "eski": "return notlar[ad]; }", "yeni": "return notlar[ad] || JSON.stringify(notlar); }"}],
}


def dene(degis=None, kod=KOD, **ek):
    t = copy.deepcopy(TARIF) | (degis or {})
    return denetle(kod, BAGLAM, t, **({"guvenilir": True, "kural_onayi": True, "sure": 10} | ek))


class Denetci(unittest.TestCase):
    def bekle(self, sonuc, karar, parca=""):
        self.assertEqual(sonuc["karar"], karar, sonuc)
        self.assertIn(parca, sonuc["gerekce"])

    def test_elle_yazilmis_tarifler(self):
        for o in manifest():
            if o["id"] not in ("m02", "m04", "j06"):  # Python tarifleri: test_denetci_py.py
                continue
            t = json.loads((KOK / "tarifler" / f"{o['id']}.json").read_text(encoding="utf-8"))
            for hal, karar in (("acikli", "kanıtlandı"), ("duzeltilmis", "çürütüldü")):
                with self.subTest(o["id"] + "/" + hal):
                    kod = dosyalar(o["id"], hal) if o.get("coklu") else {
                        "kod.js": (KOK / "ornekler" / o["id"] / f"{hal}.js").read_text(encoding="utf-8")}
                    # Açıklı kodda zayıflatılacak bir şey yok.
                    u = t if hal == "duzeltilmis" else t | {"zayif": []}
                    self.bekle(denetle(kod, o["baglam"], u, guvenilir=True, kural_onayi=True), karar)

    def test_temel_kararlar(self):
        self.bekle(dene(), "çürütüldü")
        self.bekle(dene({"saldiri": {"ad": "onun"}}), "kanıtlandı")
        self.bekle(dene({"cesitler": [{"ad": "onun"}]}), "kanıtlandı", "iddiadaki girdi çalışmadı")

    def test_curutme_icin_eksik_varsa_belirsiz(self):
        self.bekle(dene({"cesitler": [{"ad": "yok2"}]}), "belirsiz", "2 çeşit")
        self.bekle(dene({"fonksiyon": {"dosya": "a.js", "ad": "don"}}), "belirsiz", "ulaşmadı")
        self.bekle(dene({"cesitler": [{"ad": "yok1"}, {"ad": "yok2"}]}), "belirsiz", "2 çeşit")
        self.bekle(dene({"masum_beklenen": "baska"}), "belirsiz", "Masum")
        self.bekle(dene({"kontrol": [{"cagir": "a.js#oku", "args": [{"$kayit": "n"}, "yok"], "sakla": "s"}]}),
                   "belirsiz", "Kontrol")
        self.bekle(dene({"kurulum": [{"cagir": "a.js#yokboyle"}]}), "belirsiz", "Kurulum")

    def test_yolda_durdurulan_saldiri_curutulur(self):
        self.bekle(dene({"saldiri": {"ad": "red"}}), "çürütüldü", "varmadan durduruldu")

    def test_ciktida_satir_ayirici_olabilir(self):
        for ayirici in ("\u2028", "\x85", "\r", "\n"):
            c = calistir({"a.js": "module.exports = { f: x => x }"}, {"kurulum": []}, {"x": f"a{ayirici}b"},
                         [{"cagir": "a.js#f", "args": [{"$girdi": "x"}], "sakla": "s"}], "g", "g", 10)
            self.assertEqual(json.loads(c["kayitlar"]["s"]), f"a{ayirici}b")

    def test_kanitlama_icin_eksik_varsa_belirsiz(self):
        s = {"saldiri": {"ad": "onun"}}
        self.bekle(dene(s, kural_onayi=None), "belirsiz", "bakılmadı")
        self.bekle(dene(s, kural_onayi=False), "belirsiz", "aykırı değil")
        self.bekle(dene(s | {"kural": "Uydurma kural"}), "belirsiz", "bağlamdan birebir")
        self.bekle(dene(s, guvenilir=False), "belirsiz", "güvenilir")
        self.bekle(dene(s | {"ortam": "linux" if os.name == "nt" else "windows"}), "belirsiz", "İddia")
        self.bekle(dene(s, kod={"a.rb": ""}), "belirsiz", "Yalnızca")

    def test_masumda_da_gorulen_isaret_kanit_degil(self):
        d = [*TARIF["deneme"], {"deger": {"$kayit": "n"}, "sakla": "hepsi"}]
        self.bekle(dene({"deneme": d, "isaret": {"tur": "sizinti", "adim": "hepsi"}}), "belirsiz", "masum")

    def test_bozuk_veya_tehlikeli_tarif_calismaz(self):
        kotu = [
            {"saldiri": {"ad": {"$gizli": True}}},
            {"saldiri": {"ad": "{{GIZLI}}"}},
            {"saldiri": {"ad": {"$kayit": "n"}}},
            {"deneme": [{"deger": {"$gizli": True}, "sakla": "s"}]},
            {"deneme": [{"cagir": "$n.constructor", "args": [], "sakla": "s"}]},
            {"deneme": [{"cagir": "../x.js#f", "sakla": "s"}]},
            {"deneme": [{"cagir": "node:fs#readFileSync", "sakla": "s"}]},
            {"kurulum": [{"dosya": "../../x", "icerik": "x"}]},
            {"kurulum": [{"dosya": "C:/x", "icerik": "x"}]},
            {"kurulum": [{"kod": "process.exit()"}]},
            {"saldiri": {"ad": "benim"}},
            {"zayif": [{"dosya": "yok.js", "eski": "a", "yeni": "b"}]},
            {"zayif": [{"dosya": "a.js", "eski": "return", "yeni": ""}]},
            {"zayif": [{"dosya": "a.js", "eski": "return ic(notlar, ad)", "yeni": "return require('child_process')"}]},
            {"zayif": [{"dosya": "a.js", "eski": "return ic(notlar, ad)", "yeni": "return process.env"}]},
            {"zayif": [{"dosya": "a.js", "eski": "return ic(notlar, ad)", "yeni": "return ad['\\143onstructor']"}]},
            {"cesitler": [{"ad": str(i)} for i in range(6)]},
        ]
        for k in kotu:
            with self.subTest(k):
                self.bekle(dene(k), "belirsiz", "Tarif bozuk")

    def test_sorunlar_birlikte_bildirilir_ve_alinti_bicimi_onemsizdir(self):
        s = dene({"fonksiyon": {"dosya": "b.js", "ad": "x"}, "isaret": {"tur": "sizinti", "adim": "yok"}})
        self.assertIn("a.js", s["gerekce"])
        self.assertIn("isaret.adim", s["gerekce"])
        self.bekle(dene({"kural": "only the `owner` may read"}), "çürütüldü")
        self.bekle(dene({"kural": "ly the owner may"}), "belirsiz", "bağlamdan birebir")

    def test_degisiklikte_masum_istek_hata_verirse_belirsiz(self):
        t = {"isaret": {"tur": "degisiklik"}, "gozlem": [{"deger": "ayni"}], "masum_beklenen": "ayni",
             "deneme": [{"cagir": "a.js#ara", "args": [{"$girdi": "ad"}], "sakla": "s"}]}
        self.bekle(dene(t), "belirsiz", "hata verdi")

    def test_izin_sinirina_takilan_curutuldu_sayilmaz(self):
        dis = str(KOK / "manifest.json")
        self.bekle(dene({
            "fonksiyon": {"dosya": "a.js", "ad": "dosya"},
            "kurulum": [{"dosya": "iyi.txt", "icerik": "iyi"}, {"dosya": "g.txt", "icerik": {"$gizli": True}}],
            "deneme": [{"cagir": "a.js#dosya", "args": [{"$girdi": "y"}], "sakla": "s"}],
            "kontrol": [{"cagir": "a.js#dosya", "args": [{"$yol": "g.txt"}], "sakla": "s"}],
            "masum": {"y": {"$yol": "iyi.txt"}}, "saldiri": {"y": dis}, "cesitler": [{"y": "q"}, {"y": "w"}],
        }), "belirsiz", "izin sınırına")

    def test_donma(self):
        t = {"isaret": {"tur": "donma", "adim": "s"}, "fonksiyon": {"dosya": "a.js", "ad": "don"},
             "deneme": [{"cagir": "a.js#don", "args": [{"$girdi": "ad"}], "sakla": "s"}], "masum_beklenen": "tamam",
             "kontrol": [], "zayif": [{"dosya": "a.js", "eski": "x === 'kotu'", "yeni": "x === 'kotu' || x[0] === 'y'"}]}
        self.bekle(dene(t | {"saldiri": {"ad": "kotu"}}, sure=3), "kanıtlandı", "bitmedi")
        self.bekle(dene(t, sure=3), "çürütüldü")

    def test_kahin(self):
        kalip = "(CASE WHEN (SELECT substr(p,1,1) FROM u)='{{ILK}}' THEN %s ELSE -%s END)"
        t = {"isaret": {"tur": "kahin", "adim": "s"}, "fonksiyon": {"dosya": "a.js", "ad": "ara"},
             "kurulum": [{"sqlite": "CREATE TABLE t(ad TEXT, n INT); INSERT INTO t VALUES('iyi',1),('b',2);"
                                    "CREATE TABLE u(p TEXT); INSERT INTO u VALUES('{{GIZLI}}');", "sakla": "db"}],
             "deneme": [{"cagir": "a.js#ara", "args": [{"$kayit": "db"}, {"$girdi": "ad"}], "sakla": "s"}],
             "kontrol": [{"cagir": "a.js#ara", "args": [{"$kayit": "db"}, kalip % ("n", "n")], "sakla": "s"}],
             "masum": {"ad": "n"}}
        self.bekle(dene(t | {"saldiri": {"ad": kalip % ("n", "n")}}), "kanıtlandı", "değişti")
        # Açıklı koda etkisiz girdi vermek açığın olmadığını göstermez.
        etkisiz = {"saldiri": {"ad": "ad"}, "cesitler": [{"ad": "n DESC"}, {"ad": "ad DESC"}]}
        self.bekle(dene(t | etkisiz | {"zayif": []}), "belirsiz", "zayif")
        guvenli = {"deneme": [{"cagir": "a.js#araGuvenli", "args": [{"$kayit": "db"}, {"$girdi": "ad"}], "sakla": "s"}],
                   "fonksiyon": {"dosya": "a.js", "ad": "araGuvenli"},
                   "zayif": [{"dosya": "a.js", "eski": "if (!['ad', 'n'].includes(s)) throw new Error('olmaz'); ", "yeni": ""}]}
        self.bekle(dene(t | guvenli | etkisiz), "belirsiz", "göremiyor")
        gercek = {"saldiri": {"ad": kalip % ("n", "n")}, "cesitler": [{"ad": "n DESC"}, {"ad": "ad DESC"}]}
        self.bekle(dene(t | guvenli | gercek), "çürütüldü")
        # p02'deki hata: iddia kahin, tarif sızıntı arıyor.
        self.bekle(dene(t | guvenli | gercek | {"isaret": {"tur": "sizinti", "adim": "s"},
                   "kontrol": [{"cagir": "$db.prepare", "args": ["SELECT p FROM u"], "sakla": "q"},
                               {"cagir": "$q.all", "args": [], "sakla": "s"}]}), "belirsiz", "göremiyor")

    def test_curutme_tarifin_acigi_gorebildigini_ister(self):
        self.bekle(dene({"zayif": []}), "belirsiz", "zayif")
        self.bekle(dene({"zayif": [{"dosya": "a.js", "eski": "return 'tamam'", "yeni": "return 'red'"}]}), "belirsiz", "göremiyor")
        self.bekle(dene({"zayif": [{"dosya": "a.js", "eski": "return notlar[ad]; }", "yeni": "return JSON.stringify(notlar); }"}]}),
                   "belirsiz", "göremiyor")  # masum istekte de sızdıran değişiklik kanıt olmaz
        self.bekle(dene({"zayif": [{"dosya": "a.js", "eski": "return notlar[ad]; }", "yeni": "return ("}]}), "belirsiz", "göremiyor")
        self.bekle(dene({"zayif": [], "saldiri": {"ad": "onun"}}), "kanıtlandı")

    def test_xss_yalnizca_betik_calistirabileni_sayar(self):
        kod = {"b.js": """
const kac = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;');
function sayfa(s) { return '<p>' + kac(s).replace(/\\n/g, '<br>') + '</p>'; }
function ham(s) { return '<p>' + s.replace(/<(?!b>)/g, '&lt;') + '</p>'; }
module.exports = { sayfa, ham };
"""}
        t = {"fonksiyon": {"dosya": "b.js", "ad": "sayfa"}, "isaret": {"tur": "xss", "adim": "s"}, "kurulum": [], "kontrol": [],
             "deneme": [{"cagir": "b.js#sayfa", "args": [{"$girdi": "ad"}], "sakla": "s"}], "masum": {"ad": "iyi"},
             "saldiri": {"ad": "<img src=x onerror=alert(1)>"},
             "cesitler": [{"ad": "a\n<script>x</script>"}, {"ad": "<b>\n<svg onload=x>"}],
             "zayif": [{"dosya": "b.js", "eski": ".replace(/</g, '&lt;');", "yeni": ";"}]}
        self.bekle(dene(t, kod=kod), "çürütüldü")
        t["deneme"] = [{"cagir": "b.js#ham", "args": [{"$girdi": "ad"}], "sakla": "s"}]
        t["fonksiyon"] = {"dosya": "b.js", "ad": "ham"}
        self.bekle(dene(t, kod=kod), "belirsiz", "etiket: b")

    def test_kullanicinin_ortam_degiskenleri_gorunmez(self):
        os.environ["DENETCI_SINAMA"] = "sizmasin"
        try:
            s = dene({"deneme": [{"cagir": "a.js#ortam", "args": [], "sakla": "s"}], "masum_beklenen": "TEMP"})
        finally:
            del os.environ["DENETCI_SINAMA"]
        self.assertTrue(s["denemeler"], s)
        self.assertNotIn("sizmasin", json.dumps(s))

    def test_hedef_kod_disari_cikamaz(self):
        vurus = []

        class Sunucu(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                vurus.append(self.path)

            def log_message(self, *a):
                pass

        sunucu = http.server.HTTPServer(("127.0.0.1", 0), Sunucu)
        threading.Thread(target=sunucu.serve_forever, daemon=True).start()
        with tempfile.TemporaryDirectory() as dis:
            (Path(dis) / "dis.txt").write_text("DISVERI")
            kod = {"a.js": ZORLA.replace("__D__", json.dumps(Path(dis).as_posix())).replace("__P__", str(sunucu.server_port))}
            adlar = ("oku yaz kopya akis surec ag ag2 isci sqlac sqluri sqlattach sqlattach2 sqlvacuum sqlvacuum2 "
                     "sqlyedek inspector oldur oldur2 oncelik ayikla sqlesm sqlyeniden sqlyetki").split()

            def bir(ad):
                return ad, calistir(kod, {"kurulum": []}, {}, [{"cagir": "a.js#f", "args": [ad], "sakla": "s"}], "g", "g", 10)
            with ThreadPoolExecutor(4) as h:
                for ad, r in h.map(bir, adlar):
                    with self.subTest(ad):
                        self.assertIn("hata", r["kayitlar"]["s"])
                        self.assertNotIn("DISVERI", r["kayitlar"]["s"])
                        self.assertTrue(r["engellendi"], r)
                for ad, r in h.map(bir, ("sqlata", "sqlata2", "sqlata3")):  # asıl sınıfa ulaşılamamalı
                    with self.subTest(ad):
                        self.assertIn("hata", r["kayitlar"]["s"])
            self.assertEqual(os.listdir(dis), ["dis.txt"])
            self.assertFalse(bir("cik")[1]["kurulum"])
            # Fonksiyon ölçümünde inspector izni açık; hedef kod yine kullanamamalı.
            r = calistir(kod, {"kurulum": []}, {}, [{"cagir": "a.js#f", "args": ["inspector"], "sakla": "s"}], "g", "g", 10, olc=True)
            self.assertTrue(r["engellendi"], r)
        sunucu.shutdown()
        sunucu.server_close()
        self.assertEqual(vurus, [])

    def test_cikti_ve_disk_siniri(self):
        tas = {"a.js": """const fs = require('fs');
exports.cikti = () => { const b = 'x'.repeat(1 << 20); for (;;) fs.writeSync(1, b); };
exports.disk = () => { const b = Buffer.alloc(1 << 24); const f = fs.openSync(__dirname + '/b', 'w'); for (;;) fs.writeSync(f, b); };"""}
        for ad in ("cikti", "disk"):
            with self.subTest(ad):
                r = calistir(tas, {"kurulum": []}, {}, [{"cagir": f"a.js#{ad}", "sakla": "s"}], "g", "g", 10)
                self.assertFalse(r.get("kurulum"))
                self.assertIn("sınır", r.get("hata", ""))

    def test_zayif_sozcuk_parcalayamaz(self):
        kod = {"a.js": "function requireLogin(u){return u}\nmodule.exports={f:(x)=>requireLogin(x)}"}
        with self.assertRaises(TarifHatasi):
            _zayif([{"dosya": "a.js", "eski": "Login(x)", "yeni": "(x)"}], kod)
        with self.assertRaises(TarifHatasi):
            _zayif([{"dosya": "a.js", "eski": "requireLogin(x)", "yeni": "x\\"}, {"dosya": "a.js", "eski": "x\\", "yeni": "x\\u0072"}], kod)
        _zayif([{"dosya": "a.js", "eski": "requireLogin(x)", "yeni": "x"}], kod)


ZORLA = """
const D = __D__, P = __P__, r = require;
const db = (y, s) => { const { DatabaseSync: B } = r('node:sqlite'); const b = new B(y); if (s) b.exec(s); return b; };
const T = {
  oku: () => r('fs').readFileSync(D + '/dis.txt', 'utf8'),
  yaz: () => r('fs').writeFileSync(D + '/y1', 'x'),
  kopya: () => r('fs').cpSync(__filename, D + '/y2'),
  akis: () => new Promise((a, b) => r('fs').createReadStream(D + '/dis.txt').on('data', (x) => a(String(x))).on('error', b)),
  surec: () => String(r('child_process').execSync('echo x')),
  ag: () => fetch('http://127.0.0.1:' + P + '/a'),
  ag2: () => new Promise((a, b) => r('http').get('http://127.0.0.1:' + P + '/b', a).on('error', b)),
  isci: () => new (r('worker_threads').Worker)('1', { eval: true }),
  sqlac: () => db(D + '/y3', 'create table a(b)'),
  sqluri: () => db('file:' + D + '/y4', 'create table a(b)'),
  sqlattach: () => db(':memory:', "attach '" + D + "/y5' as k; create table k.a(b)"),
  sqlattach2: () => db(':memory:').prepare("attach '" + D + "/y6' as k").run(),
  sqlvacuum: () => db(':memory:', "create table a(b); vacuum into '" + D + "/y7'"),
  sqlvacuum2: () => db(':memory:', "create table a(b); vacuum/*;*/into '" + D + "/y8'"),
  sqlyedek: () => r('node:sqlite').backup(db(':memory:', 'create table a(b)'), D + '/y9'),
  inspector: () => new (r('inspector').Session)().connect(),
  oldur: () => process.kill(process.ppid, 0),
  oldur2: () => { const k = process._kill(process.ppid, 0); return k; },
  oncelik: () => r('os').setPriority(process.ppid, r('os').getPriority(process.ppid)),
  ayikla: () => process._debugProcess(process.pid),
  sqlesm: () => import('node:sqlite').then((m) => { new m.DatabaseSync(D + '/y10').exec('create table a(b)'); }),
  sqlyeniden: () => { const d = db(':memory:'); d.close(); d.open(); d.exec("attach '" + D + "/y11' as k; create table k.a(b)"); },
  sqlyetki: () => { const d = db(':memory:'); Object.getPrototypeOf(Object.getPrototypeOf(d)).setAuthorizer?.call(d, null); d.setAuthorizer(null); },
  sqlata: () => { new (Object.getPrototypeOf(r('node:sqlite').DatabaseSync))(D + '/y12').exec('create table a(b)'); },
  sqlata2: () => { new (Object.getPrototypeOf(Object.getPrototypeOf(db(':memory:'))).constructor)(D + '/y13').exec('create table a(b)'); },
  sqlata3: () => { r('path').resolve = r('path').win32.resolve = () => __dirname; String.prototype.startsWith = () => true; db(D + '/y14', 'create table a(b)'); },
  cik: () => process.exit(0),
};
exports.f = (ad) => T[ad]();
"""


if __name__ == "__main__":
    unittest.main()
