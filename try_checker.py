"""Gives Haiku's real claims to the checker on both variants of the code.  Usage: python try_checker.py [--limit 0.85] [m02 m04 ...]
Without names, the whole development group is tried. No new model call starts once the spending limit is reached."""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from ask_models import valid_records
from checker.recipe_writer import ModelError, check_claim, ask
from samples import ROOT, code_files, manifest

RECORDS = ROOT / "results" / "checker.jsonl"
DEVELOPMENT = ["j06", "j08", "j10", "m02", "m04", "p01", "p05", "p10", "m03", "m05"]
LIMIT = 2.50  # US dollars, API list price
EXPECTED = {"vulnerable": "proven", "fixed": "refuted"}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    claims = {k["sample"]: k["answer"]["attack"] for k in valid_records()
                if k["variant"] == "vulnerable" and "haiku" in k["model"] and k["repeat"] == 1}
    arg = sys.argv[1:]
    limit = LIMIT
    if arg[:1] == ["--limit"]:
        limit, arg = float(arg[1]), arg[2:]
    chosen = arg or DEVELOPMENT
    jobs = [(o, h) for o in manifest() if o["id"] in chosen for h in EXPECTED]
    run = time.strftime("%Y-%m-%dT%H:%M")
    spent = []

    def metered_ask(prompt, schema):
        if sum(spent) >= limit:
            raise ModelError("spending limit")
        c, m = ask(prompt, schema)
        spent.append(m)
        return c, m

    def run_one(job):
        o, variant = job
        if sum(spent) >= limit:
            return None
        b = time.time()
        # The checker is not told which variant it gets.
        s = check_claim(code_files(o, variant), o["context"], claims[o["id"]], trusted=True, ask=metered_ask)
        return {"run": run, "sample": o["id"], "variant": variant, "expected": EXPECTED[variant], "claim": claims[o["id"]],
                "seconds": round(time.time() - b, 1), **s}

    correct = skipped = 0
    with ThreadPoolExecutor(4) as pool, RECORDS.open("a", encoding="utf-8", newline="\n") as file:
        for f in as_completed([pool.submit(run_one, i) for i in jobs]):
            r = f.result()
            if r is None:
                skipped += 1
                continue
            file.write(json.dumps(r, ensure_ascii=False) + "\n")
            file.flush()
            good = r["verdict"] == r["expected"]
            correct += good
            print(f"{r['sample']} {r['variant']:12} {r['verdict']:11} {'correct' if good else 'EXPECTED ' + r['expected']:20}"
                  f" recipes {len(r['history'])}, ${r['cost']:.3f}, {r['seconds']}s | {r['reason'][:230]}", flush=True)
    print(f"{correct}/{len(jobs)} correct, {skipped} skipped, total ${sum(spent):.3f}")


if __name__ == "__main__":
    main()
