"""Runs a hand-written recipe on both variants of a sample.  Usage: python check_samples.py m04"""
import json
import sys

from checker.engine import evaluate
from samples import ROOT, code_files, manifest


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sample_ids = sys.argv[1:] or sorted(p.stem for p in (ROOT / "recipes").glob("*.json"))
    for o in manifest():
        if o["id"] not in sample_ids:
            continue
        t = json.loads((ROOT / "recipes" / f"{o['id']}.json").read_text(encoding="utf-8"))
        print(f"\n{o['id']}: {t['claim']}")
        for variant in ("vulnerable", "fixed"):
            code = code_files(o, variant)
            # These recipes were written by hand; so was the rule confirmation.
            u = t if variant == "fixed" else t | {"weaken": []}  # nothing to weaken in code that is already vulnerable
            s = evaluate(code, o["context"], u, trusted=True, rule_confirmed=True)
            print(f"  {variant:12} {s['verdict'].upper():11} {s['reason']}")


if __name__ == "__main__":
    main()
