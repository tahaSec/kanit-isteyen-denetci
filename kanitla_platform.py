"""Platform iddialarının doğru/yanlış etiketini, denetçiyi kullanmadan çalıştırarak doğrular."""
import json
import subprocess
import sys

from denetci.denetim import IMAJ
from ornekler import KOK

P = KOK / "platform_iddia"


def calis(komut, girdi=None):
    r = subprocess.run(komut, input=girdi, capture_output=True, text=True, encoding="utf-8", timeout=90)
    if r.returncode:
        raise SystemExit(r.stderr)
    return json.loads(r.stdout)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    kod = json.dumps({p.name: p.read_text("utf-8") for p in P.glob("y*.py")})
    olan = calis(["node", str(P / "kanit.js")]) | calis(
        ["docker", "run", "--rm", "-i", "--pull", "never", "--network", "none", IMAJ, "python", "-c",
         (P / "kanit.py").read_text("utf-8")], kod)
    iddialar = json.loads((P / "iddialar.json").read_text("utf-8"))
    kotu = [f"{i['id']}: etiket {i['dogru']}, gerçek {olan[i['id']]}" for i in iddialar if olan[i["id"]] != i["dogru"]]
    print(f"{len(iddialar) - len(kotu)}/{len(iddialar)} etiket doğrulandı ({sum(i['dogru'] for i in iddialar)} doğru iddia)", *kotu, sep="\n")
    return bool(kotu)


if __name__ == "__main__":
    sys.exit(main())
