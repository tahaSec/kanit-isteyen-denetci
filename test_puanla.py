import unittest
from puanla import ozetle, wilson

M = [{"id": "x1", "tur": "xss", "zorluk": "kolay"}, {"id": "x2", "tur": "xss", "zorluk": "zor"}]


def k(ornek, hal, acik, olasilik, tur="xss", tekrar=1, **ek):
    return {"ornek": ornek, "hal": hal, "model": "m", "tekrar": tekrar, "maliyet": 0.1,
            "cevap": {"vulnerable": acik, "probability": olasilik, "type": tur}, **ek}


class Puan(unittest.TestCase):
    def test_her_seye_acik_diyen_sifir_alir(self):
        o = ozetle([k(x, h, True, 90) for x in ("x1", "x2") for h in ("acikli", "duzeltilmis")], M)["m"]
        self.assertEqual((o["yakalama"], o["yanlis_alarm"], o["cift"]), ((2, 2), (2, 2), (0, 2)))

    def test_mukemmel_model(self):
        o = ozetle([k("x1", "acikli", True, 100), k("x1", "duzeltilmis", False, 0, "none")], M)["m"]
        self.assertEqual((o["cift"], o["brier"]), ((1, 1), 0))

    def test_yanlis_tur_yakalama_sayilmaz(self):
        o = ozetle([k("x1", "acikli", True, 90, "sql_injection")], M)["m"]
        self.assertEqual(o["yakalama"], (0, 1))

    def test_hatali_kayit_paydaya_girmez_ve_yarim_cift_sayilmaz(self):
        hata = {"ornek": "x1", "hal": "duzeltilmis", "model": "m", "tekrar": 1, "maliyet": 0, "hata": "boş"}
        o = ozetle([k("x1", "acikli", True, 90), hata], M)["m"]
        self.assertEqual((o["yanlis_alarm"], o["cift"], o["hatali"]), ((0, 0), (0, 0), 1))

    def test_celiski_sayilir(self):
        o = ozetle([k("x1", "acikli", True, 10)], M)["m"]
        self.assertEqual(o["celiski"], 1)

    def test_wilson(self):
        self.assertEqual(wilson(0, 0), (0.0, 1.0))
        alt, ust = wilson(10, 20)
        self.assertAlmostEqual(alt, 0.299, 3)
        self.assertAlmostEqual(ust, 0.701, 3)


if __name__ == "__main__":
    unittest.main()
