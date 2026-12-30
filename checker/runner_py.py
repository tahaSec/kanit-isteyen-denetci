"""Applies the recipe inside the container. Runs only in Docker; see engine._python."""
import asyncio
import dataclasses
import importlib
import inspect
import json
import os
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path("/job")
TARGET, DATA = ROOT / "target", ROOT / "data"
g = globals()["JOB"]
saved, state = {}, {"denied": False}
reached, tracing = set(), False
write = os.write


def audit_hook(event, a):
    """Notes actions that hit the boundary, visible even if the target code swallows the error."""
    if event in ("socket.connect", "socket.getaddrinfo", "socket.bind", "subprocess.Popen", "os.system", "os.exec",
                "os.posix_spawn", "os.fork", "ctypes.dlopen"):
        state["denied"] = True
    elif event == "open" and isinstance(a[0], (str, bytes)):
        writing = any(c in (a[1] or "") for c in "wax+") if isinstance(a[1], str) else bool((a[2] or 0) & (os.O_WRONLY | os.O_RDWR | os.O_CREAT))
        if writing and not Path(os.path.realpath(os.fsdecode(a[0]))).is_relative_to(ROOT):
            state["denied"] = True


def profile(frame, event, _):
    if tracing and event == "call":
        k = frame.f_code
        if k.co_filename.startswith("/job/target/"):
            reached.add((k.co_filename[len("/job/target/"):], k.co_name))


def ac(x):
    if isinstance(x, str):
        return x.replace("{{FIRST}}", g["first"])
    if isinstance(x, list):
        return [ac(y) for y in x]
    if not isinstance(x, dict):
        return x
    if "$secret" in x:
        return g["secret"]
    if "$input" in x:
        return ac(g["input"][x["$input"]])
    if "$saved" in x:
        return saved[x["$saved"]]
    if "$path" in x:
        return str(DATA / x["$path"])
    if "$buffer" in x:
        return ac(x["$buffer"]).encode()
    if "$map" in x:
        return {k: v for k, v in ac(x["$map"])}
    return {k: ac(v) for k, v in x.items()}


def lookup(name):
    if name.startswith("$"):
        obj, member = name[1:].split(".")
        return getattr(saved[obj], member)
    file, member = name.split("#")
    return getattr(importlib.import_module(file.removesuffix(".py").replace("/", ".")), member)


def perform(a):
    if "file" in a:
        y = DATA / a["file"]
        y.parent.mkdir(parents=True, exist_ok=True)
        content = ac(a.get("content") or "")
        return y.write_bytes(content if isinstance(content, bytes) else str(content).encode()) and None
    if "sqlite" in a:
        db = sqlite3.connect(":memory:")
        db.executescript(a["sqlite"].replace("{{SECRET}}", g["secret"]))
        return db
    if "value" in a:
        return ac(a["value"])
    r = lookup(a.get("create") or a["call"])(*ac(a.get("args", [])))
    return asyncio.run(r) if inspect.iscoroutine(r) else r


def simplify(x, depth=0):
    if depth > 20:
        return "[deep]"
    if x is None or isinstance(x, (str, bool, int, float)):
        return x
    if isinstance(x, (bytes, bytearray)):
        return bytes(x).decode("utf-8", "replace")
    if dataclasses.is_dataclass(x) and not isinstance(x, type):
        return {f.name: simplify(getattr(x, f.name), depth + 1) for f in dataclasses.fields(x)}
    if isinstance(x, dict):
        return {str(k): simplify(v, depth + 1) for k, v in x.items()}
    if isinstance(x, (set, frozenset)):
        return sorted((simplify(y, depth + 1) for y in x), key=str)
    if isinstance(x, (list, tuple)):
        return [simplify(y, depth + 1) for y in x]
    return re.sub(r" at 0x[0-9a-f]+", "", repr(x))


def text(x):
    return json.dumps(simplify(x), ensure_ascii=False)


def run_steps(steps, swallow):
    for a in steps:
        try:
            r = perform(a)
        except (Exception, SystemExit) as e:
            if not swallow:
                raise
            r = {"error": f"{type(e).__name__}: {e}"}
        if a.get("save"):
            saved[a["save"]] = r


def read_state():
    return [text(perform(a)) for a in g["observe"]]


def main():
    global tracing
    for path, content in g["files"].items():
        p = TARGET / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    DATA.mkdir()
    sys.path.insert(0, str(TARGET))
    sys.addaudithook(audit_hook)
    c = {"setup": False}
    try:
        run_steps(g["setup"], False)
        c["before"] = read_state()
        c["setup"] = not state["denied"]
    except (Exception, SystemExit) as e:
        c["error"] = f"{type(e).__name__}: {e}"[:600]
    if c["setup"]:
        sys.setprofile(profile)
        tracing = True
        run_steps(g["steps"], True)
        tracing = False
        sys.setprofile(None)
        c["records"] = {a["save"]: text(saved[a["save"]]) for a in g["steps"] if a.get("save")}
        try:
            c["after"] = read_state()
        except Exception as e:
            c["after"] = [f"error: {e}"]
    c["denied"], c["reached"] = state["denied"], sorted(reached)
    data = ("\n" + g["marker"] + json.dumps(c) + "\n").encode()
    while data:
        data = data[write(1, data):]


main()
