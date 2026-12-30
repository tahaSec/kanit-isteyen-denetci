"""Summarises the saved answers per model."""
import math
import sys
from collections import defaultdict


def wilson(k: int, n: int) -> tuple[float, float]:
    """95% uncertainty interval for a proportion."""
    if n == 0:
        return 0.0, 1.0
    z, p = 1.96, k / n
    mid = (p + z * z / (2 * n)) / (1 + z * z / n)
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, mid - margin), min(1.0, mid + margin)


def summarize(records: list[dict], manifest: list[dict]) -> dict:
    kinds = {o["id"]: o["kind"] for o in manifest}
    groups = defaultdict(list)
    for k in records:
        groups[k["model"]].append(k)

    summary = {}
    for model, group in groups.items():
        good = [k for k in group if "answer" in k]
        correct = {}
        for k in good:
            c = k["answer"]
            correct[k["sample"], k["repeat"], k["variant"]] = (
                c["vulnerable"] and c["type"] == kinds[k["sample"]]
                if k["variant"] == "vulnerable" else not c["vulnerable"])
        def count(variant, value):
            d = [v for (_, _, h), v in correct.items() if h == variant]
            return sum(v == value for v in d), len(d)
        pairs = [v and correct[o, t, "fixed"] for (o, t, h), v in correct.items()
                   if h == "vulnerable" and (o, t, "fixed") in correct]
        squares = [(k["answer"]["probability"] / 100 - (k["variant"] == "vulnerable")) ** 2 for k in good]
        summary[model] = {
            "detection": count("vulnerable", True),
            "false_alarm": count("fixed", False),
            "pair": (sum(pairs), len(pairs)),
            "brier": sum(squares) / len(squares) if squares else None,
            "contradictions": sum(k["answer"]["vulnerable"] != (k["answer"]["probability"] >= 50) for k in good),
            "failed": len(group) - len(good),
            "cost": sum(k.get("cost") or 0 for k in group),
        }
    return summary


def print_summary(records, manifest):
    for model, o in summarize(records, manifest).items():
        print(f"\n{model}")
        for name, title in (("pair", "Pairs right"), ("detection", "Detection"), ("false_alarm", "False alarms")):
            k, n = o[name]
            low, high = wilson(k, n)
            print(f"  {title:14} {k}/{n}  ({low*100:.0f}%-{high*100:.0f}%)")
        brier = "-" if o["brier"] is None else f"{o['brier']:.3f}"
        print(f"  Brier {brier} · contradictions {o['contradictions']} · failed {o['failed']} · ${o['cost']:.3f}")


if __name__ == "__main__":
    from ask_models import valid_records
    from samples import manifest
    sys.stdout.reconfigure(encoding="utf-8")
    records = valid_records()
    for title, multi in (("SINGLE FILE", False), ("MULTIPLE FILES", True)):
        m = manifest(multi)
        sample_ids = {o["id"] for o in m}
        if group := [k for k in records if k["sample"] in sample_ids]:
            print(f"\n== {title}")
            print_summary(group, m)
