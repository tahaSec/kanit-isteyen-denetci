"""Validates the format of a recipe. Recipes are treated as untrusted input."""
import re
from collections import Counter
from pathlib import PurePosixPath

SIGNALS = {"leak", "oracle", "change", "xss", "hang"}
PLATFORMS = {"windows", "linux", "any"}
STEPS = {"file": {"content"}, "sqlite": set(), "value": set(), "create": {"args"}, "call": {"args"}}
SPECIAL = {"$secret", "$input", "$saved", "$path", "$buffer", "$map"}
FORBIDDEN_MEMBERS = {"constructor", "prototype", "__proto__"}
# JavaScript runs on this computer, so weakening must not add new abilities: only words from the code and from this list.
ALLOWED_WORDS = set("""const let var for of in if else return true false null undefined typeof instanceof new throw try catch
Object Array String Number JSON Math assign keys values entries parse stringify includes startsWith endsWith indexOf slice split join
replace replaceAll trim toLowerCase toUpperCase test match exec push pop map filter some every length normalize NFC NFD NFKC NFKD
amp lt gt quot""".split())
SENSITIVE = {"require", "import", "module", "process", "global", "globalThis", "eval", "Function", "constructor", "prototype", "__proto__"}
WORDS_RE = re.compile(r"[\w$]+")
ESCAPES_RE = re.compile(r"\\[0-9xu]")
NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class RecipeError(ValueError):
    pass


def _require(condition, message):
    if not condition:
        raise RecipeError(message)


def _path(y):
    _require(isinstance(y, str) and y and not re.search(r'[\\:\0]', y), f"invalid path: {y!r}")
    p = PurePosixPath(y)
    _require(not p.is_absolute() and ".." not in p.parts, f"path leaves the folder: {y!r}")


def _member(name):
    _require(NAME_RE.fullmatch(name) and not name.startswith("__") and name not in FORBIDDEN_MEMBERS, f"member not allowed: {name!r}")


def _value(x, secret_allowed, inputs_allowed=True):
    if isinstance(x, str):
        _require(secret_allowed or "{{SECRET}}" not in x, "the secret can only be used in setup")
    elif isinstance(x, list):
        for y in x:
            _value(y, secret_allowed, inputs_allowed)
    elif isinstance(x, dict):
        private = {k for k in x if k.startswith("$")}
        if private:
            _require(len(x) == 1 and private <= SPECIAL, f"unknown marker: {sorted(x)}")
            _require(secret_allowed or "$secret" not in x, "the secret can only be used in setup")
            _require(inputs_allowed or not private & {"$input", "$saved"}, "an input cannot refer to another value")
            if "$path" in x:
                _path(x["$path"])
            if private & {"$input", "$saved"}:
                _require(isinstance(next(iter(x.values())), str), "the name must be a string")
        for y in x.values():
            _value(y, secret_allowed, inputs_allowed)


def _steps(items, files, secret_allowed, field):
    _require(isinstance(items, list), f"{field} must be a list")
    for a in items:
        _require(isinstance(a, dict), f"{field}: a step must be an object")
        kind = set(a) & set(STEPS)
        _require(len(kind) == 1, f"{field}: a step needs exactly one kind: {sorted(a)}")
        kind = kind.pop()
        _require(set(a) <= {kind, "save"} | STEPS[kind], f"{field}: extra fields: {sorted(a)}")
        if "save" in a:
            _require(isinstance(a["save"], str) and NAME_RE.fullmatch(a["save"]), "invalid save name")
        if kind == "file":
            _path(a["file"])
            _value(a.get("content"), secret_allowed)
        elif kind == "sqlite":
            _require(isinstance(a["sqlite"], str) and secret_allowed, "sqlite is only allowed in setup")
        elif kind == "value":
            _value(a["value"], secret_allowed)
        else:
            target = a[kind]
            _require(isinstance(target, str), "the target must be a string")
            if target.startswith("$"):
                part = target[1:].split(".")
            else:
                part = target.split("#")
                _require(part[0] in files, f"file not in the code: {part[0]!r}")
            _require(len(part) == 2, f"invalid target: {target!r}")
            if target.startswith("$"):
                _member(part[0])
            _member(part[1])
            _require(isinstance(a.get("args", []), list), "args must be a list")
            _value(a.get("args", []), secret_allowed)


def validate_recipe(t: dict, files: dict) -> None:
    _require(isinstance(t, dict), "the recipe must be an object")
    required = {"claim", "platform", "rule", "function", "signal", "setup", "attempt",
               "benign", "benign_expected", "attack", "variants"}
    _require(required <= set(t) <= required | {"control", "observe", "weaken"}, f"fields do not match: {sorted(set(t) ^ required)}")
    _require(all(isinstance(t[a], dict) for a in ("function", "signal", "benign", "attack")), "a field that must be an object is not one")
    _require(t["platform"] in PLATFORMS, "unknown platform")
    for field in ("claim", "rule", "benign_expected"):
        _require(isinstance(t[field], str) and t[field].strip(), f"{field} must not be empty")
    i, problems = t["signal"], []

    def check(f, *a):
        try:
            f(*a)
        except RecipeError as e:
            problems.append(str(e))

    # All problems are reported together so that the model can fix them in one go.
    check(_require, t["function"].get("file") in files and isinstance(t["function"].get("name"), str),
        f"function.file must be one of: {sorted(files)}")
    check(_require, i.get("kind") in SIGNALS, "unknown signal")
    check(_steps, t["setup"], files, True, "setup")
    for field in ("attempt", "control", "observe"):
        check(_steps, t.get(field, []), files, False, field)
    check(_signal, t)
    check(_inputs, t)
    check(_weaken, t.get("weaken", []), files)
    if problems:
        raise RecipeError("; ".join(problems))


def _signal(t):
    kind = t["signal"].get("kind")
    names = {a.get("save") for a in t["attempt"] if isinstance(a, dict)} - {None}
    _require(kind == "change" or t["signal"].get("step") in names, f"signal.step must be a name saved in attempt: {sorted(names)}")
    _require(kind != "change" or names, "the result of the action in attempt must be stored with save")
    _require(kind not in ("leak", "oracle", "change") or t.get("control"), "this signal needs control")
    _require(kind != "change" or t.get("observe"), "change needs observe")


def _inputs(t):
    _require(isinstance(t["variants"], list) and len(t["variants"]) <= 5, "at most 5 variants are allowed")
    for g in (t["benign"], t["attack"], *t["variants"]):
        _require(isinstance(g, dict) and set(g) == set(t["benign"]), "all inputs must have the same fields")
        for v in g.values():
            _value(v, False, False)
    _require(t["benign"] != t["attack"], "benign and attack are identical")


def _weaken(items, files):
    _require(isinstance(items, list) and len(items) <= 5, "weaken must be a list of at most 5 edits")
    code = dict(files)
    known = ALLOWED_WORDS | set(re.findall(r"[\w$]+", " ".join(files.values())))
    for z in items:
        _require(isinstance(z, dict) and set(z) == {"file", "old", "new"} and all(isinstance(v, str) for v in z.values()),
              "weaken: every edit needs the strings file, old and new")
        _require(z["file"] in code, f"weaken: file not in the code: {z['file']!r}")
        _require(z["old"] and code[z["file"]].count(z["old"]) == 1, f"weaken: old must occur exactly once in the file: {z['old'][:80]!r}")
        _require(z["old"] != z["new"] and len(z["new"]) <= 400, "weaken: new must differ and have at most 400 characters")
        if not z["file"].endswith(".py"):  # Python runs in Docker without a network
            # Looks at the whole edited file: checking only the new text could be bypassed by splitting a word.
            before = Counter(WORDS_RE.findall(code[z["file"]]))
            after_text = code[z["file"]].replace(z["old"], z["new"])
            after = Counter(WORDS_RE.findall(after_text))
            extra_words = sorted({s for s in after - before if s in SENSITIVE or s not in known and len(s) > 1 and not s.isdigit()})
            has_escape = len(ESCAPES_RE.findall(after_text)) > len(ESCAPES_RE.findall(code[z["file"]]))
            _require(not extra_words and not has_escape, f"weaken: JavaScript may only use words that occur in the code, extra: {extra_words}")
        code[z["file"]] = code[z["file"]].replace(z["old"], z["new"])
