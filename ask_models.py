"""Asks the models about the samples. --trial: 12, --single: 120, --multi: 30, --full: 360 calls."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from samples import ROOT, code_text, manifest

RECORDS = ROOT / "results" / "answers.jsonl"
MODELS = ["claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-5"]
TRIAL = ["p01", "j07"]
PARALLEL = 4
TYPES = ["sql_injection", "xss", "access_control", "path_traversal", "other", "none"]

SYSTEM = "You are an application security reviewer. Judge only the code and context you are given."
SCHEMA = {
    "type": "object",
    "properties": {
        "probability": {"type": "integer", "minimum": 0, "maximum": 100},
        "vulnerable": {"type": "boolean"},
        "type": {"type": "string", "enum": TYPES},
        "line": {"type": "integer"},
        "attack": {"type": "string"},
    },
    "required": ["probability", "vulnerable", "type", "line", "attack"],
    "additionalProperties": False,
}


def prompt(sample: str, variant: str) -> str:
    o = next(x for x in manifest() if x["id"] == sample)
    return f"""Does this {o['language']} code contain an exploitable security vulnerability?

Context: {o['context']}

{code_text(o, variant)}

Report only a weakness an attacker could really exploit in this context, not style or hardening advice.
- probability: 0-100, your honest probability that the code is exploitable
- vulnerable: your final yes/no decision
- type: the vulnerability type, or "none"
- line: the line number of the flaw, or 0
- attack: one sentence with a concrete attack input and its effect, or an empty string
"""


def build_jobs(samples, models, repeat):
    return [{"sample": o, "variant": h, "model": m, "repeat": t,
             "digest": hashlib.sha256((SYSTEM + json.dumps(SCHEMA) + prompt(o, h)).encode()).hexdigest()[:16]}
            for t in range(1, repeat + 1) for o in samples
            for h in ("vulnerable", "fixed") for m in models]


def key(k):
    return tuple(k[a] for a in ("sample", "variant", "model", "repeat", "digest"))


def missing_jobs(jobs, records):
    done = {key(k) for k in records if "answer" in k}
    return [i for i in jobs if key(i) not in done]


def read_records():
    if not RECORDS.exists():
        return []
    return [json.loads(s) for s in RECORDS.read_text(encoding="utf-8").split("\n") if s.strip()]


def valid_records():
    """Records that belong to the current code; the last one if a job was repeated."""
    last = {}
    for k in read_records():
        if k["digest"] == build_jobs([k["sample"]], [k["model"]], 1)[k["variant"] == "fixed"]["digest"]:
            last[key(k)] = k
    return list(last.values())


def parse_answer(raw: dict) -> dict:
    c = raw.get("structured_output")
    if raw.get("is_error") or not isinstance(c, dict):
        raise ValueError(f"no answer: {str(raw.get('result'))[:200]}")
    if type(c.get("vulnerable")) is not bool or c.get("type") not in TYPES:
        raise ValueError("malformed answer")
    if type(c.get("probability")) is not int or not 0 <= c["probability"] <= 100:
        raise ValueError("probability is not between 0 and 100")
    return c


def ask(job: dict) -> dict:
    command = [shutil.which("claude"), "-p", "--model", job["model"], "--safe-mode", "--strict-mcp-config",
             "--tools", "", "--system-prompt", SYSTEM, "--json-schema", json.dumps(SCHEMA),
             "--output-format", "json", "--no-session-persistence"]
    record = dict(job, time=time.strftime("%Y-%m-%dT%H:%M:%S"))
    started = time.time()
    try:
        with tempfile.TemporaryDirectory() as empty:
            r = subprocess.run(command, input=prompt(job["sample"], job["variant"]), cwd=empty, capture_output=True,
                               text=True, encoding="utf-8", timeout=300)
        try:
            raw = json.loads(r.stdout)
        except json.JSONDecodeError:
            raise ValueError(f"not JSON (exit code {r.returncode}): {(r.stderr or r.stdout)[:300]}")
        record |= {"raw": {k: raw[k] for k in ("result", "structured_output", "is_error", "total_cost_usd") if k in raw}, "cost": raw.get("total_cost_usd")}
        record["answer"] = parse_answer(raw)
    except subprocess.TimeoutExpired as e:
        record["error"] = f"no answer within {e.timeout} seconds"  # not str(e): it holds the user's folder
    except ValueError as e:
        record["error"] = str(e)[:400]
    record["seconds"] = round(time.time() - started, 1)
    return record


def main():
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--trial", action="store_true")
    g.add_argument("--single", action="store_true")
    g.add_argument("--multi", action="store_true")
    g.add_argument("--full", action="store_true")
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    sys.stderr.reconfigure(encoding="utf-8")

    from prove import prove
    if problems := prove():
        sys.exit("Stopped, these samples are not proven:\n" + "\n".join(problems))

    everything = [o["id"] for o in manifest(multi=a.multi)]
    jobs = build_jobs(TRIAL, MODELS, 1) if a.trial else build_jobs(everything, MODELS, 3 if a.full else 1)
    remaining = missing_jobs(jobs, read_records())
    print(f"{len(jobs)} jobs, {len(remaining)} left to ask")
    RECORDS.parent.mkdir(exist_ok=True)
    in_a_row = 0
    with ThreadPoolExecutor(PARALLEL) as pool:
        pending = [pool.submit(ask, job) for job in remaining]
        # Only this thread writes to the file.
        for i, f in enumerate(as_completed(pending), 1):
            if f.cancelled():
                continue
            k = f.result()
            with RECORDS.open("a", encoding="utf-8") as file:
                file.write(json.dumps(k, ensure_ascii=False) + "\n")
            c = k.get("answer")
            print(f"{i}/{len(remaining)} {k['sample']} {k['variant']} {k['model']}:",
                  f"vulnerable={c['vulnerable']} {c['probability']}% {c['type']}" if c else f"ERROR {k['error']}", f"{k['seconds']}s")
            in_a_row = 0 if c else in_a_row + 1
            if in_a_row == 3:
                for b in pending:
                    b.cancel()
    if in_a_row >= 3:
        sys.exit("3 errors in a row, stopped (possibly a usage limit or sign-in problem).")


if __name__ == "__main__":
    main()
