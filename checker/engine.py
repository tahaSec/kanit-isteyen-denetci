"""Tests a claim and decides: proven, refuted, undecided."""
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import url2pathname

from .signals import visible, xss_diff
from .recipe import RecipeError, validate_recipe

RUNNER = Path(__file__).with_name("runner.js")
RUNNER_PY = Path(__file__).with_name("runner_py.py")
IMAGE = "python@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0"  # 3.14-slim
TIMEOUT = 10
OUTPUT_LIMIT = 5_000_000  # characters
DISK_LIMIT = 200_000_000  # bytes


def _delete(root: Path):
    # On Windows, files with odd names (trailing space etc.) can only be deleted with this prefix.
    shutil.rmtree(("\\\\?\\" if os.name == "nt" else "") + str(root), ignore_errors=True)


def _reached(coverage: Path, target: Path) -> set[tuple[str, str]]:
    """The (file, function) pairs that ran during the attempt."""
    reports = sorted(coverage.glob("coverage-*.json"), key=lambda p: json.loads(p.read_text("utf-8"))["timestamp"])
    s = set()
    for r in reports[1:]:  # the first belongs to the setup
        for b in json.loads(r.read_text("utf-8"))["result"]:
            if not b["url"].startswith("file:"):
                continue
            path = Path(url2pathname(urlparse(b["url"]).path))
            if path.is_relative_to(target):
                s |= {(path.relative_to(target).as_posix(), f["functionName"])
                      for f in b["functions"] if f["ranges"][0]["count"]}
    return s


def _size(root: Path) -> int:
    n = 0
    for parent, _, names in os.walk(root):
        for name in names:
            try:
                n += os.stat(os.path.join(parent, name)).st_size
            except OSError:  # may have been deleted meanwhile
                pass
    return n


def _run_limited(command, input: str, timeout: float, disk: Path | None = None, **k) -> subprocess.CompletedProcess:
    """Like subprocess.run, but stops a process that exceeds the output or disk limit: the tested code cannot fill the memory."""
    p = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, encoding="utf-8", errors="replace", **k)
    chunks, exceeded = {"stdout": [], "stderr": []}, threading.Event()

    def read(name):
        n = 0
        while m := getattr(p, name).read(65536):
            n += len(m)
            if n > OUTPUT_LIMIT:
                exceeded.set()
                p.kill()
                return
            chunks[name].append(m)

    def feed_stdin():
        try:
            p.stdin.write(input)
            p.stdin.close()
        except OSError:  # the process ended without reading its input
            pass
    jobs = [threading.Thread(target=read, args=(name,), daemon=True) for name in chunks] + [threading.Thread(target=feed_stdin, daemon=True)]
    for i in jobs:
        i.start()
    deadline = time.monotonic() + timeout
    try:
        while True:
            try:
                p.wait(0.2)
                break
            except subprocess.TimeoutExpired:
                if time.monotonic() > deadline:
                    raise subprocess.TimeoutExpired(command, timeout) from None
                if disk and _size(disk) > DISK_LIMIT:
                    exceeded.set()
                    p.kill()
    finally:
        p.kill()
        p.wait()
        for i in jobs:
            i.join(5)
        for b in (p.stdin, p.stdout, p.stderr):
            try:
                b.close()
            except OSError:
                pass
    if exceeded.is_set():
        return subprocess.CompletedProcess(command, 125, "", "output or disk limit exceeded")
    return subprocess.CompletedProcess(command, p.returncode, "".join(chunks["stdout"]), "".join(chunks["stderr"]))


def docker_ready() -> bool:
    try:
        return subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _python(files, job, timeout):
    """Runs Python in Docker: no network, not root, read-only, no folder of this computer mounted."""
    name = "checker-" + secrets.token_hex(8)
    bootstrap = "import json,sys;JOB=json.load(sys.stdin);exec(compile(JOB.pop('runner'),'runner','exec'))"
    command = ["docker", "run", "--rm", "-i", "--name", name, "--pull", "never", "--network", "none", "--read-only",
             "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--user", "65534:65534",
             "--memory", "256m", "--memory-swap", "256m", "--cpus", "1", "--pids-limit", "64",
             "--tmpfs", "/job:rw,noexec,nosuid,nodev,size=32m,mode=1777", "--workdir", "/job", IMAGE,
             "timeout", "-k", "1", str(timeout), "python", "-I", "-B", "-c", bootstrap]
    job = job | {"files": files, "runner": RUNNER_PY.read_text("utf-8")}
    try:
        r = _run_limited(command, json.dumps(job), timeout + 30)
        if r.returncode == 125:  # only the docker command was stopped; the container may still be running
            subprocess.run(["docker", "kill", name], capture_output=True)
        return r
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "kill", name], capture_output=True)
        return subprocess.CompletedProcess(command, 125, "", "Docker did not answer in time")


def _decode(r, marker):
    lines = [s for s in r.stdout.split("\n") if s.startswith(marker)]
    if not lines:
        return {"setup": False, "error": f"the runner crashed ({r.returncode}): {r.stderr[-400:]}"}
    return json.loads(lines[-1][len(marker):])


def execute(files: dict, recipe: dict, input: dict, steps: list, secret: str, first: str, timeout: float,
             measure: bool = False) -> dict:
    """measure: also record which functions ran. Node only does this with --allow-inspector."""
    marker = secrets.token_hex(12)
    job = {"marker": marker, "secret": secret, "first": first, "input": input,
           "setup": recipe["setup"], "steps": steps, "observe": recipe.get("observe", [])}
    if any(y.endswith(".py") for y in files):
        r = _python(files, job, timeout)
        if r.returncode == 124:
            return {"timed_out": True}
        c = _decode(r, marker)
        c["reached"] = {tuple(x) for x in c.get("reached", ())}
        return c
    root = Path(tempfile.mkdtemp(prefix="checker-")).resolve()
    try:
        for sub in ("target", "data", "coverage"):
            (root / sub).mkdir()
        for path, text in files.items():
            p = root / "target" / path
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8", newline="\n")
        shutil.copy(RUNNER, root / "runner.js")
        # Environment variables are not passed on: the target code cannot see the user's keys.
        env_vars = {k: os.environ[k] for k in ("SYSTEMROOT", "PATH") if k in os.environ}
        env_vars |= {"TEMP": str(root), "TMP": str(root)}
        if measure:
            env_vars["NODE_V8_COVERAGE"] = str(root / "coverage")
        command = [shutil.which("node"), "--no-warnings", "--max-old-space-size=256", "--permission",
                 f"--allow-fs-read={root}", f"--allow-fs-write={root}", *(["--allow-inspector"] if measure else []), str(root / "runner.js")]
        try:
            r = _run_limited(command, json.dumps(job | {"root": str(root)}), timeout, disk=root, cwd=root, env=env_vars)
        except subprocess.TimeoutExpired:
            return {"timed_out": True}
        c = _decode(r, marker)
        if measure:
            c["reached"] = _reached(root / "coverage", root / "target")
        return c
    finally:
        _delete(root)


def _new_secret(different_first: str = "") -> str:
    while (g := "g" + secrets.token_hex(12))[1] == different_first:
        pass
    return g[1:]


def _plain(text: str) -> str:
    """Words only: a quote may differ in punctuation and markup."""
    return " " + " ".join(re.findall(r"\w+", text.casefold())) + " "


def _anonymize(text: str) -> str:
    """Keeps the user name out of the records."""
    return re.sub(r"((?:Users|home)(?:\\+|/))[^\\/\"'\s]+", r"\1user", text)


class _Trial:
    def __init__(self, files, recipe, timeout):
        self.d, self.t, self.timeout = files, recipe, timeout

    def run_one(self, input, steps=None):
        """Tries one input. Returns (output, comparison output, secret, input)"""
        g = _new_secret()
        steps = self.t["attempt"] if steps is None else steps
        a = execute(self.d, self.t, input, steps, g, g[0], self.timeout)
        b = None
        if self.t["signal"]["kind"] == "oracle" and not a.get("timed_out"):
            b = execute(self.d, self.t, input, steps, _new_secret(g[0]), g[0], self.timeout)
        return a, b, g, input

    def saw(self, result, benign) -> str:
        """Short evidence if the signal was seen, otherwise an empty string."""
        a, b, g, input = result
        i = self.t["signal"]
        if a.get("timed_out"):
            return f"{self.timeout} seconds were not enough" if i["kind"] == "hang" else ""
        if not a.get("setup"):
            return ""
        if i["kind"] == "leak":
            return "the secret is in the output" if g in visible(a, i) else ""
        if i["kind"] == "oracle":
            if b.get("setup") and visible(a, i) != visible(b, i):
                return "the answer changed when the secret changed"
        if i["kind"] == "change":
            return f"{a['before']} → {a['after']}" if a["before"] != a["after"] else ""
        if i["kind"] == "xss" and benign is not None:
            return ", ".join(xss_diff(visible(benign, i), visible(a, i), input)[0])
        return ""

    def harmless_tag(self, result, benign) -> str:
        a, i = result[0], self.t["signal"]
        if i["kind"] != "xss" or not a.get("setup"):
            return ""
        return ", ".join(xss_diff(visible(benign, i), visible(a, i), result[3])[1])


def weakened_copy(files: dict, recipe: dict) -> dict:
    """A copy of the code, edited so that it has the claimed flaw."""
    d = dict(files)
    for z in recipe.get("weaken", []):
        d[z["file"]] = d[z["file"]].replace(z["old"], z["new"])
    return d


def _blind(files, recipe, inputs, timeout) -> str:
    """Does the same attempt show the signal in code that has the flaw? Empty string if so, otherwise the reason."""
    d = _Trial(weakened_copy(files, recipe), recipe, timeout)
    with ThreadPoolExecutor(4) as pool:
        benign, *results = pool.map(d.run_one, [recipe["benign"], *inputs])
    if not benign[0].get("setup"):
        return f"the benign request failed on the weakened code ({benign[0].get('error', 'timeout')[:200]})"
    if d.saw(benign, benign[0]):
        return "on the weakened code the benign request shows the signal too"
    if not any(d.saw(s, benign[0]) for s in results):
        return "no input showed the signal on the weakened code either; the signal kind, the inputs, the setup or weaken does not fit the claim"
    return ""


def evaluate(files: dict, context: str, recipe: dict, *, trusted: bool = False,
            rule_confirmed=None, timeout: float = TIMEOUT) -> dict:
    """rule_confirmed: was it confirmed that the rule forbids this to the attacker?
    True/False, None (not looked at), a string (unclear, with the reason) or a function called with the input that worked.
    The returned "technical" means the recipe can be corrected and retried; a failed attack does not count as that."""
    python = bool(files) and all(y.endswith(".py") for y in files)
    platform = "linux" if python else "windows" if os.name == "nt" else sys.platform
    evidence = {"platform": platform, "version": None, "attempts": []}

    def verdict(k, reason, technical=False):
        return {"verdict": k, "reason": _anonymize(reason), "technical": technical, **evidence}

    if not python and not (files and all(y.endswith((".js", ".cjs", ".json")) for y in files)):
        return verdict("undecided", "Only Python or JavaScript can be tested.")
    if python and not docker_ready():
        return verdict("undecided", "Python needs Docker running and the image downloaded.")
    if not python and not trusted:
        return verdict("undecided", "The code was not marked as trusted; it was not run on this computer.")
    try:
        problem = "" if _plain(str(recipe.get("rule"))) in _plain(context) else (
            f"rule must be copied word for word from this context only, not from the code or the claim: «{context}»; ")
        validate_recipe(recipe, files)
        if problem:
            raise RecipeError(problem)
    except RecipeError as e:
        return verdict("undecided", f"Broken recipe: {e}" + (f"; {problem}" if problem and problem != str(e) else ""), True)
    if recipe["platform"] not in ("any", platform):
        return verdict("undecided", f"The claim is for {recipe['platform']}, this is {platform}.")

    evidence["version"] = IMAGE if python else "node " + subprocess.run(
        ["node", "--version"], capture_output=True, text=True).stdout.strip()
    d = _Trial(files, recipe, timeout)
    kind = recipe["signal"]["kind"]
    inputs = []
    for g in (recipe["attack"], *recipe["variants"]):
        if g not in inputs and g != recipe["benign"]:  # repeats do not count as a new variant
            inputs.append(g)
    with ThreadPoolExecutor(4) as pool:
        benign_job = pool.submit(d.run_one, recipe["benign"])
        control_job = pool.submit(d.run_one, recipe["benign"], recipe["control"]) if recipe.get("control") else None
        results = list(pool.map(d.run_one, inputs))
        benign = benign_job.result()
        control = control_job.result() if control_job else None

    if benign[0].get("timed_out"):
        return verdict("undecided", "Even the benign request did not finish in time.", True)
    if not benign[0].get("setup"):
        return verdict("undecided", f"The setup failed: {benign[0].get('error', 'permission boundary')}", True)
    if kind == "change" and any(m.startswith('{"error"') for m in benign[0]["records"].values()):
        return verdict("undecided", f"The benign request raised an error: {visible(benign[0], recipe['signal'])[:200]}", True)
    if recipe["benign_expected"] not in visible(benign[0], recipe["signal"]):
        return verdict("undecided", f"The benign request did not give the expected result: {visible(benign[0], recipe['signal'])[:200]}", True)
    if d.saw(benign, benign[0]):
        return verdict("undecided", "The benign request shows the signal too, so it does not single out the attack.", True)

    for input, s in zip(inputs, results):
        a = s[0]
        evidence["attempts"].append({
            "input": input, "signal": d.saw(s, benign[0]),
            "denied": bool(a.get("denied") or (s[1] or {}).get("denied")),
            "timed_out": bool(a.get("timed_out") or (s[1] or {}).get("timed_out")),
            "output": _anonymize(visible(a, recipe["signal"])[:300] if a.get("setup") else a.get("error", ""))})

    for input, k in zip(inputs, evidence["attempts"]):
        if not k["signal"]:
            continue
        if not d.saw(d.run_one(input), benign[0]):
            return verdict("undecided", "The attack worked once but not when repeated.")
        if callable(rule_confirmed):
            rule_confirmed = rule_confirmed(input, k["signal"])
        if rule_confirmed is None:
            return verdict("undecided", "The attack worked, but nobody checked whether it breaks the rule.")
        if isinstance(rule_confirmed, str):
            return verdict("undecided", f"The attack worked, but it is not settled that it breaks the rule (unclear judgement): {rule_confirmed}", True)
        if not rule_confirmed:
            return verdict("undecided", "The attempt worked, but what it did is not against the rule.")
        extra = "" if input is recipe["attack"] else " (the claimed input did not work, this variant did)"
        return verdict("proven", f"{json.dumps(input, ensure_ascii=False)} → {k['signal']}{extra}")

    # From here on it is about refuting: anything missing means "undecided".
    if any(k["denied"] for k in evidence["attempts"]):
        return verdict("undecided", "The attempt hit the permission boundary; it might have worked without protection.")
    if any(k["timed_out"] for k in evidence["attempts"]):
        return verdict("undecided", "An attempt did not finish in time, so its result is unknown.")
    if not all(s[0].get("setup") and (s[1] is None or s[1].get("setup")) for s in results):
        return verdict("undecided", "The setup failed in one of the attempts.")
    if len(inputs) < 3:
        return verdict("undecided", "Refuting needs at least 2 variants.", True)
    f = recipe["function"]
    g, stopped_note = _new_secret(), ""

    def reached_by(input):
        return execute(files, recipe, input, recipe["attempt"], g, g[0], timeout, measure=True).get("reached", set())
    place = (f["file"], f["name"])
    attack_path = reached_by(recipe["attack"])
    if place not in attack_path:
        # If the same route gets there with the benign request, a check in the code stopped the attack on the way.
        if not attack_path or place not in reached_by(recipe["benign"]):
            return verdict("undecided", f"The attempt did not reach the function {f['name']} in {f['file']}.")
        stopped_note = f" The attack was stopped before it reached {f['name']}."
    if control is not None:
        observable = d.saw(control, benign[0]) if kind != "leak" else any(
            control[2] in m for m in control[0].get("records", {}).values())
        if not observable:
            return verdict("undecided", "The control attempt did not show the signal; the setup may be wrong.", True)
    if tag := next(filter(None, (d.harmless_tag(s, benign[0]) for s in results)), ""):
        return verdict("undecided", f"A tag from the input reached the page ({tag}), but nothing that would run a script was seen.")
    if not recipe.get("weaken"):
        return verdict("undecided", "The attack gave no signal. Refuting needs the weaken field: it must be shown that the same attack gives the signal "
                                 "in code that has the claimed flaw. If the code already has the flaw, the recipe cannot see it.", True)
    if cause := _blind(files, recipe, inputs, timeout):
        return verdict("undecided", f"The recipe cannot see the claimed flaw: {cause}.", True)
    return verdict("refuted", f"{len(inputs)} inputs tried, none worked.{stopped_note}")
