"""Tests one claim from a real report. The folder holds report.md, context.md and code/; an empty template is created if they are missing.
Pre-check (calls no model, sends nothing):     python check_report.py my-report
Test (sends the code to the model, costs money): python check_report.py my-report --run --limit 1.00 [--trusted]
--trusted: JavaScript runs on this computer; only for code you trust. Python runs in Docker."""
import argparse
import ast
import json
import re
import statistics
import sys
import time
from pathlib import Path

from checker.engine import docker_ready
from checker.recipe_writer import ModelError, check_claim, ask
from samples import ROOT

SKIP = {"node_modules", ".git", "__pycache__", "venv", ".venv", "dist", "build"}
SECRET_PATTERNS = {
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "access key": r"\b(?:AKIA[0-9A-Z]{16}|gh[pousr]_\w{30,}|github_pat_\w{30,}|sk-[\w-]{20,}|xox[abpr]-[\w-]{10,}|AIza[\w-]{30,}|eyJ[\w-]{10,}\.eyJ[\w-]{10,})",
    "password or key assignment": r"(?i)(?:passw(?:or)?d|parola|sifre|secret|api_?key|token)\w*[\"']?\s*[:=]\s*[\"'][^\"'\s]{6,}[\"']",
    "password in a URL": r"\w+://[^/\s:@]+:[^/\s:@]+@",
    "e-mail": r"[\w.+-]+@(?![\w.-]*\bexample\b)[\w-]+\.[\w.]+",
}


TEMPLATE = {
    "report.md": """DELETE THIS AND WRITE ONE CLAIM FROM THE REPORT.
Example: "Any signed-in user can read someone else's invoice by changing the id in /invoice/<id>, because get_invoice() does not check the owner."
""",
    "context.md": """DELETE THIS AND WRITE WHO CAN DO WHAT (2-4 sentences).
Example: "Invoice site. The web layer calls the functions in api.py. user is the signed-in account's name, invoice_id comes from the request. Customers may only see their own invoices."
""",
}


def template(root: Path):
    (root / "code").mkdir(parents=True, exist_ok=True)
    for name, text in TEMPLATE.items():
        if not (root / name).exists():
            (root / name).write_text(text, encoding="utf-8")


def collect(root: Path):
    files, skipped, boundary = {}, [], (root / "code").resolve()
    for p in sorted((root / "code").rglob("*")):
        y = p.relative_to(root / "code")
        if p.is_dir() or SKIP & set(y.parts):
            continue
        if p.suffix not in (".py", ".js", ".cjs", ".json") or not p.resolve().is_relative_to(boundary):  # links to the outside
            skipped.append(y.as_posix())
            continue
        files[y.as_posix()] = p.read_text("utf-8")
    return files, skipped


def find_secrets(texts: dict):
    """Returns where secrets were found; never shows the value itself."""
    return [f"{name}:{n} {kind}" for name, m in texts.items() for n, lines in enumerate(m.split("\n"), 1)
            for kind, k in SECRET_PATTERNS.items() if re.search(k, lines)]


def packages(files: dict):
    local = {part.removesuffix(".py") for y in files for part in y.split("/")}
    outside = set()
    for y, m in files.items():
        if y.endswith(".py"):
            for d in ast.walk(ast.parse(m, y)):
                names = [a.name for a in d.names] if isinstance(d, ast.Import) else [d.module] if isinstance(d, ast.ImportFrom) and not d.level else []
                outside |= {a.split(".")[0] for a in names} - local - sys.stdlib_module_names
        elif not y.endswith(".json"):
            outside |= {a for a in re.findall(r"""require\(\s*['"]([^'"]+)""", m) if not a.startswith((".", "node:"))
                    and a not in ("fs", "path", "crypto", "util", "url", "os", "events", "buffer", "querystring", "assert")}
    return sorted(outside)


def pre_check(root: Path):
    """(blockers, warnings, files, claim, context)"""
    files, skipped = collect(root)
    claim, context = ((root / f"{a}.md").read_text("utf-8").strip() for a in ("report", "context"))
    blockers, warnings = [], []
    for name, m in (("report.md", claim), ("context.md", context)):
        if not m or "DELETE THIS" in m:
            blockers.append(f"{name} has not been filled in yet")
    languages = {"py" if y.endswith(".py") else "js" for y in files if not y.endswith(".json")}
    if len(languages) != 1:
        blockers.append("code/ must hold files in one language (Python or JavaScript)" if languages else "there is no .py or .js file in code/")
    if languages == {"py"} and any(y.endswith(".json") for y in files):
        blockers.append(".json files are not supported with Python code yet")
    if languages == {"py"} and not docker_ready():
        blockers.append("Docker Desktop must be running for Python")
    try:
        if p := packages(files):
            blockers.append(f"needs extra packages, cannot be tested: {', '.join(p)}")
    except SyntaxError as e:
        blockers.append(f"could not parse the code: {e.filename}:{e.lineno}")
    if any(re.search(r"(?m)^\s*(?:import\s.+from\s|export\s)", m) for y, m in files.items() if y.endswith((".js", ".cjs"))):
        blockers.append("JavaScript that uses import/export is not supported yet; use require/module.exports")
    if g := find_secrets(files | {"report.md": claim, "context.md": context}):
        blockers.append("possible secret or personal data, remove it or confirm with --no-secrets: " + "; ".join(g[:15]))
    if skipped:
        warnings.append(f"{len(skipped)} files will not be sent: {', '.join(skipped[:8])}")
    return blockers, warnings, files, claim, context


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("folder", type=Path)
    a.add_argument("--run", action="store_true")
    a.add_argument("--limit", type=float)
    a.add_argument("--trusted", action="store_true")
    a.add_argument("--no-secrets", action="store_true")
    s = a.parse_args()
    template(s.folder)
    blockers, warnings, files, claim, context = pre_check(s.folder)
    if s.no_secrets:
        blockers = [e for e in blockers if not e.startswith("possible secret")]
    history = [json.loads(x)["cost"] for name in ("checker", "final_measurement")
              for x in (ROOT / "results" / f"{name}.jsonl").read_text("utf-8").split("\n") if x]
    print(f"{len(files)} files, {sum(map(len, files.values()))} characters would go to the model: {', '.join(files) or '-'}")
    print(f"Cost of the {len(history)} claims so far: median ${statistics.median(history):.2f}, highest ${max(history):.2f} (small code; more for larger code)")
    print(*(f"WARNING: {u}" for u in warnings), *(f"BLOCKER: {e}" for e in blockers), sep="\n")
    if blockers:
        return 1
    if not s.run:
        print("Ready. Nothing has been sent to the model yet.")
        return 0
    if not s.limit:
        a.error("--run needs --limit (US dollars)")
    if not s.trusted and not all(y.endswith(".py") for y in files):
        a.error("JavaScript runs on this computer; add --trusted if you trust the code")
    spent = []

    def metered_ask(prompt, schema):
        if sum(spent) >= s.limit:
            raise ModelError("spending limit")
        c, m = ask(prompt, schema)
        spent.append(m)
        return c, m
    r = check_claim(files, context, claim, trusted=s.trusted, ask=metered_ask)
    (s.folder / f"result-{time.strftime('%Y%m%d-%H%M%S')}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n{r['verdict'].upper()}\n{r['reason']}\nCost: ${sum(spent):.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
