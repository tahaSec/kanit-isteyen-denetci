"""Final measurement: 15 unopened pairs (30 claims) + 15 platform claims. Each claim is tried only once.
Usage: python final_measurement.py --freeze | --run | --score"""
import hashlib
import json
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from ask_models import valid_records
from try_checker import EXPECTED, DEVELOPMENT
from checker.recipe_writer import check_claim, ask
from samples import ROOT, code_files, manifest
from score import wilson

RECORDS = ROOT / "results" / "final_measurement.jsonl"
FROZEN = ROOT / "results" / "frozen.json"
P = ROOT / "platform_claims"
LOST = 1.50  # estimated cost of the claims that were lost when the first run crashed
LIMIT = 4.30 - LOST  # US dollars; keeps the total under 5 with the re-run (0.38) and the claims in flight


def digest():
    paths = [*sorted((ROOT / "checker").glob("*.py")), ROOT / "checker" / "runner.js", *sorted(P.glob("*.*"))]
    return {y.relative_to(ROOT).as_posix(): hashlib.sha256(y.read_bytes()).hexdigest()[:16] for y in paths}


def jobs():
    claim = {k["sample"]: k["answer"]["attack"] for k in valid_records()
             if k["variant"] == "vulnerable" and "haiku" in k["model"] and k["repeat"] == 1}
    l = [{"name": f"{o['id']}/{h}", "group": "pair", "expected": b, "files": code_files(o, h),
          "context": o["context"], "claim": claim[o["id"]]}
         for o in manifest() if o["id"] not in DEVELOPMENT for h, b in EXPECTED.items()]
    for i in json.loads((P / "claims.json").read_text("utf-8")):
        ext = "py" if i["id"][0] == "y" else "js"
        l.append({"name": i["id"], "group": "platform", "expected": EXPECTED["vulnerable" if i["is_true"] else "fixed"],
                  "files": {f"app.{ext}": (P / f"{i['id']}.{ext}").read_text("utf-8")},
                  "context": i["context"], "claim": i["claim"]})
    random.Random(4).shuffle(l)
    return l


def records():
    return [json.loads(s) for s in RECORDS.read_text("utf-8").split("\n") if s] if RECORDS.exists() else []


def execute():
    if digest() != json.loads(FROZEN.read_text("utf-8")):
        raise SystemExit("The checker or the claims have changed since they were frozen.")
    old = records()
    spent = [k["cost"] for k in old]

    def run_one(i):
        if sum(spent) >= LIMIT:
            return None
        b = time.time()
        charges = []

        def metered_ask(prompt, schema):
            c, m = ask(prompt, schema)
            charges.append(m)
            return c, m
        try:
            s = check_claim(i["files"], i["context"], i["claim"], trusted=True, ask=metered_ask)
        except Exception as e:  # one crash must not take the other claims down; counts as "undecided"
            s = {"verdict": "undecided", "reason": f"The checker crashed: {type(e).__name__}: {e}"[:400], "cost": sum(charges), "history": [], "judgements": []}
        spent.append(s["cost"])
        return {k: i[k] for k in ("name", "group", "expected", "claim")} | {"seconds": round(time.time() - b, 1), **s}

    done = {k["name"] for k in old}
    with ThreadPoolExecutor(4) as h, RECORDS.open("a", encoding="utf-8") as d:
        for f in as_completed([h.submit(run_one, i) for i in jobs() if i["name"] not in done]):
            if r := f.result():
                d.write(json.dumps(r, ensure_ascii=False) + "\n")
                d.flush()
                print(f"{r['name']:16} {r['verdict']:11} {'correct' if r['verdict'] == r['expected'] else 'EXPECTED ' + r['expected']:20}"
                      f" recipes {len(r['history'])}, ${r['cost']:.3f}, {r['seconds']}s | {r['reason'][:200]}", flush=True)
    score()


def score():
    r = records()
    for group in ("pair", "platform"):
        for b in EXPECTED.values():
            g = [k["verdict"] for k in r if k["group"] == group and k["expected"] == b]
            if g:
                wrong = sum(k not in (b, "undecided") for k in g)
                print(f"{group:9} expected {b}: {g.count(b)}/{len(g)} correct, {g.count('undecided')} undecided, {wrong} wrong"
                      f" | correct interval {wilson(g.count(b), len(g))}, wrong interval {wilson(wrong, len(g))}")
    print(f"{len(r)}/{len(jobs())} claims, total ${sum(k['cost'] for k in r):.3f}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:] == ["--freeze"]:  # refrozen only for the 30 December crash; the first one is frozen-first.json
        FROZEN.write_text(json.dumps(digest(), indent=1), encoding="utf-8")
        print("Frozen:", len(digest()), "files,", len(jobs()), "claims")
    elif sys.argv[1:] == ["--run"]:
        execute()
    else:
        score()
