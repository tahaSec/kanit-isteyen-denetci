"""Gerçek bir rapordaki tek iddiayı dener. Klasörde rapor.md, baglam.md ve kod/ bulunur; yoksa boş kalıp oluşturur.
Ön kontrol (model çağırmaz, hiçbir şey göndermez):  python denetle_rapor.py gercek
Deneme (kodu modele gönderir, harcar):             python denetle_rapor.py gercek --calistir --sinir 1.00 [--guvenilir]
--guvenilir: JavaScript bu bilgisayarda çalışır; yalnızca güvendiğin kod için. Python Docker'da çalışır."""
import argparse
import ast
import json
import re
import statistics
import sys
import time
from pathlib import Path

from denetci.denetim import docker_hazir
from denetci.yazar import ModelHatasi, iddiayi_denetle, sor
from ornekler import KOK

ATLA = {"node_modules", ".git", "__pycache__", "venv", ".venv", "dist", "build"}
GIZLI = {
    "özel anahtar": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "erişim anahtarı": r"\b(?:AKIA[0-9A-Z]{16}|gh[pousr]_\w{30,}|github_pat_\w{30,}|sk-[\w-]{20,}|xox[abpr]-[\w-]{10,}|AIza[\w-]{30,}|eyJ[\w-]{10,}\.eyJ[\w-]{10,})",
    "şifre ya da anahtar ataması": r"(?i)(?:passw(?:or)?d|parola|sifre|secret|api_?key|token)\w*[\"']?\s*[:=]\s*[\"'][^\"'\s]{6,}[\"']",
    "adres içinde şifre": r"\w+://[^/\s:@]+:[^/\s:@]+@",
    "e-posta": r"[\w.+-]+@(?![\w.-]*\bexample\b)[\w-]+\.[\w.]+",
}


KALIP = {
    "rapor.md": """BURAYI SİL VE RAPORDAKİ TEK BİR İDDİAYI YAZ.
Örnek: "Giriş yapmış herhangi bir kullanıcı, /fatura/<id> adresinde id'yi değiştirerek başkasının faturasını okuyabilir, çünkü fatura_getir() sahibini kontrol etmiyor."
""",
    "baglam.md": """BURAYI SİL VE KİMİN NEYİ YAPABİLDİĞİNİ YAZ (2-4 cümle).
Örnek: "Fatura sitesi. Web katmanı api.py içindeki fonksiyonları çağırır. user giriş yapmış hesabın adıdır, fatura_id istekten gelir. Müşteriler yalnızca kendi faturalarını görebilir."
""",
}


def kalip(kok: Path):
    (kok / "kod").mkdir(parents=True, exist_ok=True)
    for ad, metin in KALIP.items():
        if not (kok / ad).exists():
            (kok / ad).write_text(metin, encoding="utf-8")


def topla(kok: Path):
    dosyalar, atlanan, sinir = {}, [], (kok / "kod").resolve()
    for p in sorted((kok / "kod").rglob("*")):
        y = p.relative_to(kok / "kod")
        if p.is_dir() or ATLA & set(y.parts):
            continue
        if p.suffix not in (".py", ".js", ".cjs", ".json") or not p.resolve().is_relative_to(sinir):  # dışarıya bağlantı
            atlanan.append(y.as_posix())
            continue
        dosyalar[y.as_posix()] = p.read_text("utf-8")
    return dosyalar, atlanan


def gizliler(metinler: dict):
    """Bulunan yerleri döner; değerin kendisini asla göstermez."""
    return [f"{ad}:{n} {tur}" for ad, m in metinler.items() for n, satir in enumerate(m.split("\n"), 1)
            for tur, k in GIZLI.items() if re.search(k, satir)]


def paketler(dosyalar: dict):
    yerel = {parca.removesuffix(".py") for y in dosyalar for parca in y.split("/")}
    dis = set()
    for y, m in dosyalar.items():
        if y.endswith(".py"):
            for d in ast.walk(ast.parse(m, y)):
                adlar = [a.name for a in d.names] if isinstance(d, ast.Import) else [d.module] if isinstance(d, ast.ImportFrom) and not d.level else []
                dis |= {a.split(".")[0] for a in adlar} - yerel - sys.stdlib_module_names
        elif not y.endswith(".json"):
            dis |= {a for a in re.findall(r"""require\(\s*['"]([^'"]+)""", m) if not a.startswith((".", "node:"))
                    and a not in ("fs", "path", "crypto", "util", "url", "os", "events", "buffer", "querystring", "assert")}
    return sorted(dis)


def on_kontrol(kok: Path):
    """(engeller, uyarılar, dosyalar, iddia, bağlam)"""
    dosyalar, atlanan = topla(kok)
    iddia, baglam = ((kok / f"{a}.md").read_text("utf-8").strip() for a in ("rapor", "baglam"))
    engel, uyari = [], []
    for ad, m in (("rapor.md", iddia), ("baglam.md", baglam)):
        if not m or "BURAYI SİL" in m:
            engel.append(f"{ad} henüz doldurulmamış")
    diller = {"py" if y.endswith(".py") else "js" for y in dosyalar if not y.endswith(".json")}
    if len(diller) != 1:
        engel.append("kod/ içinde tek dilde (Python ya da JavaScript) dosya olmalı" if diller else "kod/ içinde .py ya da .js dosyası yok")
    if diller == {"py"} and any(y.endswith(".json") for y in dosyalar):
        engel.append("Python kodunda .json dosyası henüz desteklenmiyor")
    if diller == {"py"} and not docker_hazir():
        engel.append("Python için Docker Desktop açık olmalı")
    try:
        if p := paketler(dosyalar):
            engel.append(f"ek paket gerekiyor, denenemez: {', '.join(p)}")
    except SyntaxError as e:
        engel.append(f"kod okunamadı: {e.filename}:{e.lineno}")
    if any(re.search(r"(?m)^\s*(?:import\s.+from\s|export\s)", m) for y, m in dosyalar.items() if y.endswith((".js", ".cjs"))):
        engel.append("import/export kullanan JavaScript henüz desteklenmiyor; require/module.exports gerekir")
    if g := gizliler(dosyalar | {"rapor.md": iddia, "baglam.md": baglam}):
        engel.append("gizli ya da kişisel bilgi olabilir, temizle ya da --bilgi-gizli-degil ile onayla: " + "; ".join(g[:15]))
    if atlanan:
        uyari.append(f"{len(atlanan)} dosya gönderilmeyecek: {', '.join(atlanan[:8])}")
    return engel, uyari, dosyalar, iddia, baglam


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("klasor", type=Path)
    a.add_argument("--calistir", action="store_true")
    a.add_argument("--sinir", type=float)
    a.add_argument("--guvenilir", action="store_true")
    a.add_argument("--bilgi-gizli-degil", action="store_true")
    s = a.parse_args()
    kalip(s.klasor)
    engel, uyari, dosyalar, iddia, baglam = on_kontrol(s.klasor)
    if s.bilgi_gizli_degil:
        engel = [e for e in engel if not e.startswith("gizli ya da")]
    gecmis = [json.loads(x)["maliyet"] for ad in ("denetci", "son_olcum")
              for x in (KOK / "sonuclar" / f"{ad}.jsonl").read_text("utf-8").split("\n") if x]
    print(f"{len(dosyalar)} dosya, {sum(map(len, dosyalar.values()))} karakter modele gidecek: {', '.join(dosyalar) or '-'}")
    print(f"Önceki {len(gecmis)} iddiada harcama: ortanca ${statistics.median(gecmis):.2f}, en çok ${max(gecmis):.2f} (küçük kodlarda; büyük kodda artar)")
    print(*(f"UYARI: {u}" for u in uyari), *(f"ENGEL: {e}" for e in engel), sep="\n")
    if engel:
        return 1
    if not s.calistir:
        print("Hazır. Modele henüz hiçbir şey gönderilmedi.")
        return 0
    if not s.sinir:
        a.error("--calistir için --sinir (dolar) gerekli")
    if not s.guvenilir and not all(y.endswith(".py") for y in dosyalar):
        a.error("JavaScript bu bilgisayarda çalışır; koda güveniyorsan --guvenilir ekle")
    harcanan = []

    def say(istem, sema):
        if sum(harcanan) >= s.sinir:
            raise ModelHatasi("harcama sınırı")
        c, m = sor(istem, sema)
        harcanan.append(m)
        return c, m
    r = iddiayi_denetle(dosyalar, baglam, iddia, guvenilir=s.guvenilir, sor=say)
    (s.klasor / f"sonuc-{time.strftime('%Y%m%d-%H%M%S')}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n{r['karar'].upper()}\n{r['gerekce']}\nHarcama: ${sum(harcanan):.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
