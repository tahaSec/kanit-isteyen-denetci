import copy
import unittest

from denetci.yazar import TARIF_SEMA, ModelHatasi, iddiayi_denetle
from test_denetci import BAGLAM, KOD, TARIF


class Yazar(unittest.TestCase):
    def kos(self, cevaplar):
        self.istemler = []
        sira = iter(cevaplar)

        def sahte(istem, sema):
            self.istemler.append((istem, sema is TARIF_SEMA))
            c = next(sira)
            if isinstance(c, Exception):
                raise c
            return copy.deepcopy(c), 0.5
        return iddiayi_denetle(KOD, BAGLAM, "iddia metni", guvenilir=True, sor=sahte)

    def test_basarisiz_saldiri_yeniden_yazdirilmaz(self):
        s = self.kos([TARIF])
        self.assertEqual((s["karar"], len(self.istemler), s["maliyet"]), ("çürütüldü", 1, 0.5))

    def test_bozuk_tarif_en_cok_iki_kez_duzeltilir(self):
        bozuk = TARIF | {"masum_beklenen": "baska"}
        self.assertEqual(self.kos([bozuk, TARIF])["karar"], "çürütüldü")
        self.assertIn("Masum istek", self.istemler[1][0])
        self.assertEqual(self.kos([bozuk] * 3)["karar"], "belirsiz")
        self.assertEqual(len(self.istemler), 3)

    def test_yargi(self):
        t = TARIF | {"saldiri": {"ad": "onun"}}
        for y, karar in (("ihlal", "kanıtlandı"), ("ihlal_degil", "belirsiz")):
            self.assertEqual(self.kos([t, {"karar": y, "neden": ""}])["karar"], karar)
        self.assertEqual(self.kos([t, ModelHatasi("x")])["karar"], "belirsiz")

    def test_kararsiz_yargi_gerekcesiyle_duzelttirilir(self):
        t = TARIF | {"saldiri": {"ad": "onun"}}
        kararsiz = {"karar": "kararsiz", "neden": "web katmanı bunu çağırmıyor"}
        s = self.kos([t, kararsiz, t, {"karar": "ihlal", "neden": ""}])
        self.assertEqual((s["karar"], len(self.istemler)), ("kanıtlandı", 4))
        self.assertIn("web katmanı bunu çağırmıyor", self.istemler[2][0])
        s = self.kos([t, kararsiz] * 3)
        self.assertEqual((s["karar"], len(self.istemler)), ("belirsiz", 6))
        self.assertIn("kararsız", s["gerekce"])

    def test_model_hatasi_belirsizdir(self):
        self.assertEqual(self.kos([ModelHatasi("limit")])["karar"], "belirsiz")


if __name__ == "__main__":
    unittest.main()
