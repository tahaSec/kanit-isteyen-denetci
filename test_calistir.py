import unittest
from calistir import MODELLER, cevabi_coz, eksikler, isleri_kur, istem
from ornekler import dosyalar, manifest

IYI = {"probability": 80, "vulnerable": True, "type": "xss", "line": 3, "attack": "x"}


class Calistir(unittest.TestCase):
    def test_iyi_cevap(self):
        self.assertEqual(cevabi_coz({"is_error": False, "structured_output": IYI}), IYI)

    def test_bozuk_cevaplar(self):
        for ham in ({}, {"is_error": True, "structured_output": IYI},
                    {"structured_output": {**IYI, "probability": 180}},
                    {"structured_output": {**IYI, "vulnerable": "yes"}},
                    {"structured_output": {**IYI, "type": "bilinmeyen"}}):
            with self.assertRaises(ValueError):
                cevabi_coz(ham)

    def test_tamamlanan_tekrar_edilmez_hatali_ve_degisen_edilir(self):
        isler = isleri_kur(["p01"], ["m"], 1)
        self.assertEqual(len(isler), 2)
        tamam = {**isler[0], "cevap": IYI}
        self.assertEqual(eksikler(isler, [tamam]), [isler[1]])
        self.assertEqual(len(eksikler(isler, [{**isler[0], "hata": "x"}])), 2)
        self.assertEqual(len(eksikler(isler, [{**tamam, "ozet": "eski"}])), 2)

    def test_deneme_12_tam_360(self):
        hepsi = [o["id"] for o in manifest(False)]
        self.assertEqual(len(isleri_kur(["p01", "j07"], MODELLER, 1)), 12)
        self.assertEqual(len(isleri_kur(hepsi, MODELLER, 3)), 360)

    def test_coklu_30_cagri_ve_tek_dosya_farki(self):
        coklu = [o["id"] for o in manifest(True)]
        self.assertEqual(len(isleri_kur(coklu, MODELLER, 1)), 30)
        for k in coklu:
            a, d = dosyalar(k, "acikli"), dosyalar(k, "duzeltilmis")
            self.assertEqual(a.keys(), d.keys())
            self.assertEqual(sum(a[y] != d[y] for y in a), 1)
            self.assertTrue(all(y in istem(k, "acikli") for y in a))

    def test_istemde_ipucu_yok(self):
        for i in isleri_kur([o["id"] for o in manifest()], ["m"], 1):
            metin = istem(i["ornek"], i["hal"]).lower()
            for ipucu in ("acikli", "duzeltilmis", "ortak/", "patched", "fixed version", "benchmark", i["ornek"]):
                self.assertNotIn(ipucu, metin)


if __name__ == "__main__":
    unittest.main()
