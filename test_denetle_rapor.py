import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from denetle_rapor import on_kontrol, topla


class OnKontrol(unittest.TestCase):
    def bak(self, kod, rapor="iddia", baglam="kural"):
        with tempfile.TemporaryDirectory() as d:
            k = Path(d)
            (k / "rapor.md").write_text(rapor, encoding="utf-8")
            (k / "baglam.md").write_text(baglam, encoding="utf-8")
            for y, m in kod.items():
                (k / "kod" / y).parent.mkdir(parents=True, exist_ok=True)
                (k / "kod" / y).write_text(m, encoding="utf-8")
            return on_kontrol(k)

    def test_temiz_kod(self):
        e, u, d, *_ = self.bak({"src/a.js": "const b = require('./b'); require('node:fs');", "src/b.js": "x", "oku.txt": "",
                                "node_modules/z/i.js": "require('q')"})
        self.assertEqual((e, set(d)), ([], {"src/a.js", "src/b.js"}))
        self.assertIn("oku.txt", u[0])

    @unittest.skipUnless(os.name == "nt", "Windows klasör bağlantısı")
    def test_klasor_baglantisi_izlenmez(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as dis:
            (Path(dis) / "sir.py").write_text("x = 1", encoding="utf-8")
            (Path(d) / "kod").mkdir()
            bag = Path(d) / "kod" / "bag"
            subprocess.run(["cmd", "/c", "mklink", "/J", str(bag), dis], capture_output=True, check=True)
            try:
                self.assertEqual(topla(Path(d)), ({}, ["bag/sir.py"]))
            finally:
                os.rmdir(bag)

    def test_engeller(self):
        anahtar = "AKIA" + "A1B2" * 4
        for kod, parca in (
                ({"a.js": f"x = '{anahtar}'"}, "a.js:1 erişim anahtarı"),
                ({"a.js": "\nconst db_password = 'cokgizli1'"}, "a.js:2 şifre"),
                ({"a.js": "// ali@firma.com"}, "e-posta"),
                ({"a.js": "require('express')"}, "express"),
                ({"a.js": "import x from './y.js'"}, "import/export"),
                ({"a.py": "import os, flask\nfrom .b import c"}, "denenemez: flask"),
                ({"a.py": "def ("}, "okunamadı"),
                ({"a.py": "", "b.js": ""}, "tek dilde"), ({}, "yok")):
            with self.subTest(parca):
                e = " ".join(self.bak(kod)[0])
                self.assertIn(parca, e)
                self.assertNotIn(anahtar, e)
                self.assertNotIn("cokgizli1", e)
        self.assertIn("rapor.md", self.bak({"a.js": "x"}, rapor="BURAYI SİL")[0][0])


if __name__ == "__main__":
    unittest.main()
