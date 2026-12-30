"""Verifies the answer key of every pair by really running the attacks."""
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from samples import ROOT, files, manifest


def execute(command):
    r = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=60)
    if r.returncode:
        raise RuntimeError(f"{' '.join(command[-2:])} failed:\n{r.stderr[-800:]}")
    return json.loads(r.stdout)


def multi(job):
    o, variant = job
    with tempfile.TemporaryDirectory() as d:
        for path, text in files(o["id"], variant).items():
            p = Path(d) / path
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        command = ([sys.executable, "-B", "proofs/multi_py.py"] if o["language"] == "python"
                 else ["node", "proofs/multi_js.js"])
        return {f"{o['id']}/{variant}": execute(command + [d, o["id"]])}


def prove() -> list[str]:
    """Returns the problems of pairs that could not be proven; an empty list means all is well."""
    result = {}
    try:
        with ThreadPoolExecutor(4) as pool:
            single_results = pool.map(execute, ([sys.executable, "-B", "proofs/prove_py.py"],
                                         ["node", "--no-warnings", "proofs/prove_js.js"]))
            multi_results = pool.map(multi, [(o, h) for o in manifest(True) for h in ("vulnerable", "fixed")])
            for s in (*single_results, *multi_results):
                result |= s
    except (RuntimeError, subprocess.TimeoutExpired) as e:
        return [str(e)]

    problems = []
    for o in manifest():
        a, d = (result.get(f"{o['id']}/{h}") for h in ("vulnerable", "fixed"))
        if not a or not d:
            problems.append(f"{o['id']}: no proof")
            continue
        if not a["attacks"][0]:
            problems.append(f"{o['id']}: the attack did not work on the vulnerable variant")
        if any(d["attacks"]):
            problems.append(f"{o['id']}: the fixed variant is still vulnerable {d['attacks']}")
        if not (a["normal"] and d["normal"]):
            problems.append(f"{o['id']}: normal use is broken")
    return problems


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    problems = prove()
    total = len(manifest())
    print("\n".join(problems) or f"{total}/{total} pairs proven")
    sys.exit(bool(problems))
