"""Replays every recipe the model has written with today's checker, without calling a model.
Pairs are replayed on both variants. Those recipes had no "weaken" field: for pairs the real vulnerable
variant is used, for platform claims the hand-written platform_claims/weaken.json. The rule judgement is taken as "yes".
So this tests the checker's rules, not the model.  Usage: python replay.py [pair|development|platform]"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor

from checker import engine
from try_checker import EXPECTED
from samples import ROOT, code_files, manifest

M = {o["id"]: o for o in manifest()}


def read(name):
    return [json.loads(s) for s in (ROOT / "results" / name).read_text("utf-8").split("\n") if s]


def jobs(group):
    if group == "platform":
        P = ROOT / "platform_claims"
        weaken = json.loads((P / "weaken.json").read_text("utf-8"))
        info = {i["id"]: i for i in json.loads((P / "claims.json").read_text("utf-8"))}
        for r in read("final_measurement.jsonl"):
            if r["group"] == "platform":
                ext = "py" if r["name"][0] == "y" else "js"
                code = {f"app.{ext}": (P / f"{r['name']}.{ext}").read_text("utf-8")}
                yield r["name"], code, info[r["name"]]["context"], r["history"][-1]["recipe"] | {"weaken": weaken.get(r["name"], [])}, r["expected"]
        return
    if group == "pair":
        l = [(*r["name"].split("/"), r) for r in read("final_measurement.jsonl") if r["group"] == "pair"]
    else:
        l = [(r["sample"], r["variant"], r) for r in read("checker.jsonl") if r["verdict"] == r["expected"]]
    for i, written_for, r in l:
        for variant, b in EXPECTED.items():
            yield f"{i} (written for {written_for}) → {variant}", code_files(M[i], variant), M[i]["context"], r["history"][-1]["recipe"], b


def replay_one(job):
    name, code, context, recipe, expected = job
    s = engine.evaluate(code, context, recipe, trusted=True, rule_confirmed=True)
    return name, expected, s["verdict"], s["reason"]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    group = sys.argv[1]
    l = list(jobs(group))
    if group != "platform":
        # The real vulnerable variant; looked up by file content, not written into the recipe.
        vulnerable_code = {json.dumps(code_files(o, h), sort_keys=True): code_files(o, "vulnerable") for o in M.values() for h in EXPECTED}
        engine.weakened_copy = lambda d, t: vulnerable_code[json.dumps(d, sort_keys=True)]
        l = [(a, k, b, t | {"weaken": [{"file": y, "old": m, "new": ""}]}, x) for a, k, b, t, x in l for y, m in [next(iter(k.items()))]]
    with ThreadPoolExecutor(4) as h:
        s = list(h.map(replay_one, l))
    for name, b, k, g in s:
        if k != b:
            print(f"  {'WRONG' if k != 'undecided' else 'undecided'}: {name}, expected {b} | {g[:260]}")
    print(f"{group}: {sum(b == k for _, b, k, _ in s)}/{len(s)} correct, {sum(k == 'undecided' for *_, k, _ in s)} undecided, "
          f"{sum(k not in (b, 'undecided') for _, b, k, _ in s)} wrong")


if __name__ == "__main__":
    main()
