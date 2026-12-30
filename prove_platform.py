"""Verifies the true/false label of the platform claims by running them without the checker."""
import json
import subprocess
import sys

from checker.engine import IMAGE
from samples import ROOT

P = ROOT / "platform_claims"


def run_json(command, input=None):
    r = subprocess.run(command, input=input, capture_output=True, text=True, encoding="utf-8", timeout=90)
    if r.returncode:
        raise SystemExit(r.stderr)
    return json.loads(r.stdout)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    code = json.dumps({p.name: p.read_text("utf-8") for p in P.glob("y*.py")})
    actual = run_json(["node", str(P / "proof.js")]) | run_json(
        ["docker", "run", "--rm", "-i", "--pull", "never", "--network", "none", IMAGE, "python", "-c",
         (P / "proof.py").read_text("utf-8")], code)
    claims = json.loads((P / "claims.json").read_text("utf-8"))
    bad = [f"{i['id']}: label {i['is_true']}, actual {actual[i['id']]}" for i in claims if actual[i["id"]] != i["is_true"]]
    print(f"{len(claims) - len(bad)}/{len(claims)} labels verified ({sum(i['is_true'] for i in claims)} true claims)", *bad, sep="\n")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
