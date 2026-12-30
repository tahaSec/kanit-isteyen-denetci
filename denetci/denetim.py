"""İddiayı dener ve karar verir: kanıtlandı, çürütüldü, belirsiz."""
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import url2pathname

from .isaretler import gorunen, xss_farki
from .tarif import TarifHatasi, denetle_tarif

CALISTIRICI = Path(__file__).with_name("calistirici.js")
CALISTIRICI_PY = Path(__file__).with_name("calistirici_py.py")
IMAJ = "python@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0"  # 3.14-slim
SURE = 10
CIKTI_SINIRI = 5_000_000  # karakter
DISK_SINIRI = 200_000_000  # bayt


def _sil(kok: Path):
    # Windows'ta tuhaf adlı dosyalar (sonu boşluk vb.) ancak bu önekle silinir.
    shutil.rmtree(("\\\\?\\" if os.name == "nt" else "") + str(kok), ignore_errors=True)


def _ulasilan(kapsam: Path, hedef: Path) -> set[tuple[str, str]]:
    """Deneme sırasında çalışan (dosya, fonksiyon) çiftleri."""
    raporlar = sorted(kapsam.glob("coverage-*.json"), key=lambda p: json.loads(p.read_text("utf-8"))["timestamp"])
    s = set()
    for r in raporlar[1:]:  # ilki kuruluma ait
        for b in json.loads(r.read_text("utf-8"))["result"]:
            if not b["url"].startswith("file:"):
                continue
            yol = Path(url2pathname(urlparse(b["url"]).path))
            if yol.is_relative_to(hedef):
                s |= {(yol.relative_to(hedef).as_posix(), f["functionName"])
                      for f in b["functions"] if f["ranges"][0]["count"]}
    return s


def _boyut(kok: Path) -> int:
    n = 0
    for ust, _, adlar in os.walk(kok):
        for ad in adlar:
            try:
                n += os.stat(os.path.join(ust, ad)).st_size
            except OSError:  # o arada silinmiş olabilir
                pass
    return n


def _kos(komut, girdi: str, sure: float, disk: Path | None = None, **k) -> subprocess.CompletedProcess:
    """subprocess.run gibi, ama çıktı ya da disk sınırını aşan süreci durdurur: denenen kod belleği dolduramaz."""
    p = subprocess.Popen(komut, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, encoding="utf-8", errors="replace", **k)
    parcalar, asildi = {"stdout": [], "stderr": []}, threading.Event()

    def oku(ad):
        n = 0
        while m := getattr(p, ad).read(65536):
            n += len(m)
            if n > CIKTI_SINIRI:
                asildi.set()
                p.kill()
                return
            parcalar[ad].append(m)

    def ver():
        try:
            p.stdin.write(girdi)
            p.stdin.close()
        except OSError:  # süreç girdiyi okumadan bitti
            pass
    isler = [threading.Thread(target=oku, args=(ad,), daemon=True) for ad in parcalar] + [threading.Thread(target=ver, daemon=True)]
    for i in isler:
        i.start()
    son = time.monotonic() + sure
    try:
        while True:
            try:
                p.wait(0.2)
                break
            except subprocess.TimeoutExpired:
                if time.monotonic() > son:
                    raise subprocess.TimeoutExpired(komut, sure) from None
                if disk and _boyut(disk) > DISK_SINIRI:
                    asildi.set()
                    p.kill()
    finally:
        p.kill()
        p.wait()
        for i in isler:
            i.join(5)
        for b in (p.stdin, p.stdout, p.stderr):
            try:
                b.close()
            except OSError:
                pass
    if asildi.is_set():
        return subprocess.CompletedProcess(komut, 125, "", "çıktı ya da disk sınırı aşıldı")
    return subprocess.CompletedProcess(komut, p.returncode, "".join(parcalar["stdout"]), "".join(parcalar["stderr"]))


def docker_hazir() -> bool:
    try:
        return subprocess.run(["docker", "image", "inspect", IMAJ], capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _python(dosyalar, is_, sure):
    """Python'u Docker'da dener: ağ yok, yönetici değil, salt okunur, bilgisayardan hiçbir klasör bağlı değil."""
    ad = "denetci-" + secrets.token_hex(8)
    onyukleme = "import json,sys;GIREN=json.load(sys.stdin);exec(compile(GIREN.pop('calistirici'),'calistirici','exec'))"
    komut = ["docker", "run", "--rm", "-i", "--name", ad, "--pull", "never", "--network", "none", "--read-only",
             "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--user", "65534:65534",
             "--memory", "256m", "--memory-swap", "256m", "--cpus", "1", "--pids-limit", "64",
             "--tmpfs", "/is:rw,noexec,nosuid,nodev,size=32m,mode=1777", "--workdir", "/is", IMAJ,
             "timeout", "-k", "1", str(sure), "python", "-I", "-B", "-c", onyukleme]
    is_ = is_ | {"dosyalar": dosyalar, "calistirici": CALISTIRICI_PY.read_text("utf-8")}
    try:
        r = _kos(komut, json.dumps(is_), sure + 30)
        if r.returncode == 125:  # yalnızca docker komutu durduruldu; konteyner sürüyor olabilir
            subprocess.run(["docker", "kill", ad], capture_output=True)
        return r
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "kill", ad], capture_output=True)
        return subprocess.CompletedProcess(komut, 125, "", "Docker zamanında cevap vermedi")


def _coz(r, isaret):
    satir = [s for s in r.stdout.split("\n") if s.startswith(isaret)]
    if not satir:
        return {"kurulum": False, "hata": f"çalıştırıcı çöktü ({r.returncode}): {r.stderr[-400:]}"}
    return json.loads(satir[-1][len(isaret):])


def calistir(dosyalar: dict, tarif: dict, girdi: dict, adimlar: list, gizli: str, ilk: str, sure: float,
             olc: bool = False) -> dict:
    """olc: çalışan fonksiyonları da kaydet. Node bunu ancak --allow-inspector ile yapıyor."""
    isaret = secrets.token_hex(12)
    is_ = {"isaret": isaret, "gizli": gizli, "ilk": ilk, "girdi": girdi,
           "kurulum": tarif["kurulum"], "adimlar": adimlar, "gozlem": tarif.get("gozlem", [])}
    if any(y.endswith(".py") for y in dosyalar):
        r = _python(dosyalar, is_, sure)
        if r.returncode == 124:
            return {"zaman_asimi": True}
        c = _coz(r, isaret)
        c["ulasilan"] = {tuple(x) for x in c.get("ulasilan", ())}
        return c
    kok = Path(tempfile.mkdtemp(prefix="denetci-")).resolve()
    try:
        for alt in ("hedef", "veri", "kapsam"):
            (kok / alt).mkdir()
        for yol, metin in dosyalar.items():
            p = kok / "hedef" / yol
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(metin, encoding="utf-8", newline="\n")
        shutil.copy(CALISTIRICI, kok / "calistirici.js")
        # Ortam değişkenleri aktarılmaz: hedef kod kullanıcının anahtarlarını göremez.
        ortam = {k: os.environ[k] for k in ("SYSTEMROOT", "PATH") if k in os.environ}
        ortam |= {"TEMP": str(kok), "TMP": str(kok)}
        if olc:
            ortam["NODE_V8_COVERAGE"] = str(kok / "kapsam")
        komut = [shutil.which("node"), "--no-warnings", "--max-old-space-size=256", "--permission",
                 f"--allow-fs-read={kok}", f"--allow-fs-write={kok}", *(["--allow-inspector"] if olc else []), str(kok / "calistirici.js")]
        try:
            r = _kos(komut, json.dumps(is_ | {"kok": str(kok)}), sure, disk=kok, cwd=kok, env=ortam)
        except subprocess.TimeoutExpired:
            return {"zaman_asimi": True}
        c = _coz(r, isaret)
        if olc:
            c["ulasilan"] = _ulasilan(kok / "kapsam", kok / "hedef")
        return c
    finally:
        _sil(kok)


def _yeni_gizli(farkli_ilk: str = "") -> str:
    while (g := "g" + secrets.token_hex(12))[1] == farkli_ilk:
        pass
    return g[1:]


def _sade(metin: str) -> str:
    """Yalnızca sözcükler: alıntıda noktalama ve biçim işaretleri farklı olabilir."""
    return " " + " ".join(re.findall(r"\w+", metin.casefold())) + " "


def _adsiz(metin: str) -> str:
    """Kullanıcı adı kayıtlara geçmesin."""
    return re.sub(r"((?:Users|home)(?:\\+|/))[^\\/\"'\s]+", r"\1kullanici", metin)


class _Deneme:
    def __init__(self, dosyalar, tarif, sure):
        self.d, self.t, self.sure = dosyalar, tarif, sure

    def bir(self, girdi, adimlar=None):
        """Bir girdiyi dener. Dönen: (çıktı, karşılaştırma çıktısı, gizli, girdi)"""
        g = _yeni_gizli()
        adimlar = self.t["deneme"] if adimlar is None else adimlar
        a = calistir(self.d, self.t, girdi, adimlar, g, g[0], self.sure)
        b = None
        if self.t["isaret"]["tur"] == "kahin" and not a.get("zaman_asimi"):
            b = calistir(self.d, self.t, girdi, adimlar, _yeni_gizli(g[0]), g[0], self.sure)
        return a, b, g, girdi

    def gordu(self, sonuc, masum) -> str:
        """İşaret görüldüyse kısa kanıt, görülmediyse boş metin."""
        a, b, g, girdi = sonuc
        i = self.t["isaret"]
        if a.get("zaman_asimi"):
            return f"{self.sure} saniyede bitmedi" if i["tur"] == "donma" else ""
        if not a.get("kurulum"):
            return ""
        if i["tur"] == "sizinti":
            return "gizli değer çıktıda" if g in gorunen(a, i) else ""
        if i["tur"] == "kahin":
            if b.get("kurulum") and gorunen(a, i) != gorunen(b, i):
                return "gizli değer değişince cevap değişti"
        if i["tur"] == "degisiklik":
            return f"{a['once']} → {a['sonra']}" if a["once"] != a["sonra"] else ""
        if i["tur"] == "xss" and masum is not None:
            return ", ".join(xss_farki(gorunen(masum, i), gorunen(a, i), girdi)[0])
        return ""

    def zararsiz_etiket(self, sonuc, masum) -> str:
        a, i = sonuc[0], self.t["isaret"]
        if i["tur"] != "xss" or not a.get("kurulum"):
            return ""
        return ", ".join(xss_farki(gorunen(masum, i), gorunen(a, i), sonuc[3])[1])


def zayiflat(dosyalar: dict, tarif: dict) -> dict:
    """Kodun, iddia edilen açık varmış gibi değiştirilmiş kopyası."""
    d = dict(dosyalar)
    for z in tarif.get("zayif", []):
        d[z["dosya"]] = d[z["dosya"]].replace(z["eski"], z["yeni"])
    return d


def _kor(dosyalar, tarif, girdiler, sure) -> str:
    """Aynı deneme açığı olan kodda işareti görüyor mu? Görüyorsa boş metin, görmüyorsa sebep."""
    d = _Deneme(zayiflat(dosyalar, tarif), tarif, sure)
    with ThreadPoolExecutor(4) as havuz:
        masum, *sonuclar = havuz.map(d.bir, [tarif["masum"], *girdiler])
    if not masum[0].get("kurulum"):
        return f"zayıflatılan kodda masum istek çalışmadı ({masum[0].get('hata', 'zaman aşımı')[:200]})"
    if d.gordu(masum, masum[0]):
        return "zayıflatılan kodda işaret masum istekte de görülüyor"
    if not any(d.gordu(s, masum[0]) for s in sonuclar):
        return "zayıflatılan kodda da hiçbir girdi işareti göstermedi; isaret türü, girdiler, kurulum ya da zayif iddiaya uymuyor"
    return ""


def denetle(dosyalar: dict, baglam: str, tarif: dict, *, guvenilir: bool = False,
            kural_onayi=None, sure: float = SURE) -> dict:
    """kural_onayi: saldıranın kurala göre yetkisiz olduğu onaylandı mı?
    True/False, None (bakılmadı), metin (kararsız kalındı, sebebi) ya da işe yarayan girdiyle çağrılan bir fonksiyon.
    Dönen "teknik": tarif düzeltilerek yeniden denenebilir; saldırının başarısızlığı buna girmez."""
    python = bool(dosyalar) and all(y.endswith(".py") for y in dosyalar)
    ortam = "linux" if python else "windows" if os.name == "nt" else sys.platform
    kanit = {"ortam": ortam, "surum": None, "denemeler": []}

    def karar(k, gerekce, teknik=False):
        return {"karar": k, "gerekce": _adsiz(gerekce), "teknik": teknik, **kanit}

    if not python and not (dosyalar and all(y.endswith((".js", ".cjs", ".json")) for y in dosyalar)):
        return karar("belirsiz", "Yalnızca Python ya da JavaScript denenebiliyor.")
    if python and not docker_hazir():
        return karar("belirsiz", "Python için Docker açık ve imaj indirilmiş olmalı.")
    if not python and not guvenilir:
        return karar("belirsiz", "Kod güvenilir olarak işaretlenmedi; bu bilgisayarda çalıştırılmadı.")
    try:
        sorun = "" if _sade(str(tarif.get("kural"))) in _sade(baglam) else (
            f"kural, kod ya da iddiadan değil, yalnızca şu bağlamdan birebir alınmalı: «{baglam}»; ")
        denetle_tarif(tarif, dosyalar)
        if sorun:
            raise TarifHatasi(sorun)
    except TarifHatasi as e:
        return karar("belirsiz", f"Tarif bozuk: {e}" + (f"; {sorun}" if sorun and sorun != str(e) else ""), True)
    if tarif["ortam"] not in ("farketmez", ortam):
        return karar("belirsiz", f"İddia {tarif['ortam']} için, burası {ortam}.")

    kanit["surum"] = IMAJ if python else "node " + subprocess.run(
        ["node", "--version"], capture_output=True, text=True).stdout.strip()
    d = _Deneme(dosyalar, tarif, sure)
    tur = tarif["isaret"]["tur"]
    girdiler = []
    for g in (tarif["saldiri"], *tarif["cesitler"]):
        if g not in girdiler and g != tarif["masum"]:  # tekrarlar yeni bir çeşit sayılmaz
            girdiler.append(g)
    with ThreadPoolExecutor(4) as havuz:
        masum_is = havuz.submit(d.bir, tarif["masum"])
        kontrol_is = havuz.submit(d.bir, tarif["masum"], tarif["kontrol"]) if tarif.get("kontrol") else None
        sonuclar = list(havuz.map(d.bir, girdiler))
        masum = masum_is.result()
        kontrol = kontrol_is.result() if kontrol_is else None

    if masum[0].get("zaman_asimi"):
        return karar("belirsiz", "Masum istek bile zamanında bitmedi.", True)
    if not masum[0].get("kurulum"):
        return karar("belirsiz", f"Kurulum çalışmadı: {masum[0].get('hata', 'izin sınırı')}", True)
    if tur == "degisiklik" and any(m.startswith('{"hata"') for m in masum[0]["kayitlar"].values()):
        return karar("belirsiz", f"Masum istek hata verdi: {gorunen(masum[0], tarif['isaret'])[:200]}", True)
    if tarif["masum_beklenen"] not in gorunen(masum[0], tarif["isaret"]):
        return karar("belirsiz", f"Masum istek beklenen sonucu vermedi: {gorunen(masum[0], tarif['isaret'])[:200]}", True)
    if d.gordu(masum, masum[0]):
        return karar("belirsiz", "İşaret masum istekte de görülüyor, saldırıyı ayırt etmiyor.", True)

    for girdi, s in zip(girdiler, sonuclar):
        a = s[0]
        kanit["denemeler"].append({
            "girdi": girdi, "isaret": d.gordu(s, masum[0]),
            "engellendi": bool(a.get("engellendi") or (s[1] or {}).get("engellendi")),
            "zaman_asimi": bool(a.get("zaman_asimi") or (s[1] or {}).get("zaman_asimi")),
            "cikti": _adsiz(gorunen(a, tarif["isaret"])[:300] if a.get("kurulum") else a.get("hata", ""))})

    for girdi, k in zip(girdiler, kanit["denemeler"]):
        if not k["isaret"]:
            continue
        if not d.gordu(d.bir(girdi), masum[0]):
            return karar("belirsiz", "Saldırı bir kez çalıştı, tekrarında çalışmadı.")
        if callable(kural_onayi):
            kural_onayi = kural_onayi(girdi, k["isaret"])
        if kural_onayi is None:
            return karar("belirsiz", "Saldırı çalıştı, ama kural çiğneniyor mu diye bakılmadı.")
        if isinstance(kural_onayi, str):
            return karar("belirsiz", f"Saldırı çalıştı, ama kuralın çiğnendiği kesinleşmedi (yargı kararsız): {kural_onayi}", True)
        if not kural_onayi:
            return karar("belirsiz", "Deneme çalıştı, ama yapılan iş kurala aykırı değil.")
        ek = "" if girdi is tarif["saldiri"] else " (iddiadaki girdi çalışmadı, bu çeşidi çalıştı)"
        return karar("kanıtlandı", f"{json.dumps(girdi, ensure_ascii=False)} → {k['isaret']}{ek}")

    # Buradan sonrası çürütme: her eksik "belirsiz" demektir.
    if any(k["engellendi"] for k in kanit["denemeler"]):
        return karar("belirsiz", "Deneme izin sınırına takıldı; korumasız ortamda çalışabilirdi.")
    if any(k["zaman_asimi"] for k in kanit["denemeler"]):
        return karar("belirsiz", "Bir deneme zamanında bitmedi, sonucu görülemedi.")
    if not all(s[0].get("kurulum") and (s[1] is None or s[1].get("kurulum")) for s in sonuclar):
        return karar("belirsiz", "Bir denemede kurulum çalışmadı.")
    if len(girdiler) < 3:
        return karar("belirsiz", "Çürütmek için en az 2 çeşit denenmeli.", True)
    f = tarif["fonksiyon"]
    g, onceden = _yeni_gizli(), ""

    def ulasti(girdi):
        return calistir(dosyalar, tarif, girdi, tarif["deneme"], g, g[0], sure, olc=True).get("ulasilan", set())
    yer = (f["dosya"], f["ad"])
    saldiri_yolu = ulasti(tarif["saldiri"])
    if yer not in saldiri_yolu:
        # Aynı yol masum istekte oraya varıyorsa, saldırıyı koddaki bir denetim yolda durdurmuş demektir.
        if not saldiri_yolu or yer not in ulasti(tarif["masum"]):
            return karar("belirsiz", f"Deneme {f['dosya']} içindeki {f['ad']} fonksiyonuna ulaşmadı.")
        onceden = f" Saldırı {f['ad']} fonksiyonuna varmadan durduruldu."
    if kontrol is not None:
        gorunur = d.gordu(kontrol, masum[0]) if tur != "sizinti" else any(
            kontrol[2] in m for m in kontrol[0].get("kayitlar", {}).values())
        if not gorunur:
            return karar("belirsiz", "Kontrol denemesi işareti göstermedi; kurulum yanlış olabilir.", True)
    if etiket := next(filter(None, (d.zararsiz_etiket(s, masum[0]) for s in sonuclar)), ""):
        return karar("belirsiz", f"Girdideki etiket sayfaya geçti ({etiket}), ama betik çalıştıracak bir şey görülmedi.")
    if not tarif.get("zayif"):
        return karar("belirsiz", "Saldırı işaret vermedi. Çürütmek için zayif alanı gerekli: aynı saldırının, iddia edilen açık "
                                 "olan kodda işaret verdiği gösterilmeli. Açık zaten kodda varsa tarif onu göremiyor demektir.", True)
    if sebep := _kor(dosyalar, tarif, girdiler, sure):
        return karar("belirsiz", f"Tarif iddia edilen açığı göremiyor: {sebep}.", True)
    return karar("çürütüldü", f"{len(girdiler)} girdi denendi, hiçbiri çalışmadı.{onceden}")
