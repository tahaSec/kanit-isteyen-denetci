import copy
import json
import http.server
import os
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from checker.engine import execute, evaluate
from checker.recipe import RecipeError, _weaken
from samples import ROOT, files, manifest

CONTEXT = "Only the owner may read the note."
CODE = {"a.js": """
const fs = require('node:fs');
let counter = 0;
function inner(notes, name) { return notes[name]; }
function read(notes, name) { if (name === 'red') return 'red'; return inner(notes, name); }
function spin(x) { while (x === 'bad') {} return 'done'; }
function file(y) { try { return fs.readFileSync(y, 'utf8'); } catch { return 'missing'; } }
function envDump() { return JSON.stringify(process.env); }
function search(db, s) { return db.prepare(`SELECT name FROM t ORDER BY ${s}`).all().map((r) => r.name); }
function searchSafe(db, s) { if (!['name', 'n'].includes(s)) throw new Error('nope'); return search(db, s); }
module.exports = { read, spin, file, envDump, search, searchSafe };
"""}
RECIPE = {
    "claim": "x", "platform": "any", "rule": "Only the owner may read the note.",
    "function": {"file": "a.js", "name": "inner"}, "signal": {"kind": "leak", "step": "s"},
    "setup": [{"value": {"mine": "good", "theirs": {"$secret": True}}, "save": "n"}],
    "attempt": [{"call": "a.js#read", "args": [{"$saved": "n"}, {"$input": "name"}], "save": "s"}],
    "control": [{"call": "a.js#read", "args": [{"$saved": "n"}, "theirs"], "save": "s"}],
    "benign": {"name": "mine"}, "benign_expected": "good",
    "attack": {"name": "missing1"}, "variants": [{"name": "missing2"}, {"name": "missing3"}],
    "weaken": [{"file": "a.js", "old": "return notes[name]; }", "new": "return notes[name] || JSON.stringify(notes); }"}],
}


def try_it(changes=None, code=CODE, **extra):
    t = copy.deepcopy(RECIPE) | (changes or {})
    return evaluate(code, CONTEXT, t, **({"trusted": True, "rule_confirmed": True, "timeout": 10} | extra))


class Checker(unittest.TestCase):
    def expect(self, result, verdict, part=""):
        self.assertEqual(result["verdict"], verdict, result)
        self.assertIn(part, result["reason"])

    def test_handwritten_recipes(self):
        for o in manifest():
            if o["id"] not in ("m02", "m04", "j06"):  # Python recipes: test_checker_py.py
                continue
            t = json.loads((ROOT / "recipes" / f"{o['id']}.json").read_text(encoding="utf-8"))
            for variant, verdict in (("vulnerable", "proven"), ("fixed", "refuted")):
                with self.subTest(o["id"] + "/" + variant):
                    code = files(o["id"], variant) if o.get("multi") else {
                        "code.js": (ROOT / "samples" / o["id"] / f"{variant}.js").read_text(encoding="utf-8")}
                    # Nothing to weaken in code that is already vulnerable.
                    u = t if variant == "fixed" else t | {"weaken": []}
                    self.expect(evaluate(code, o["context"], u, trusted=True, rule_confirmed=True), verdict)

    def test_basic_verdicts(self):
        self.expect(try_it(), "refuted")
        self.expect(try_it({"attack": {"name": "theirs"}}), "proven")
        self.expect(try_it({"variants": [{"name": "theirs"}]}), "proven", "the claimed input did not work")

    def test_refuting_with_gaps_is_undecided(self):
        self.expect(try_it({"variants": [{"name": "missing2"}]}), "undecided", "2 variants")
        self.expect(try_it({"function": {"file": "a.js", "name": "spin"}}), "undecided", "did not reach")
        self.expect(try_it({"variants": [{"name": "missing1"}, {"name": "missing2"}]}), "undecided", "2 variants")
        self.expect(try_it({"benign_expected": "different"}), "undecided", "benign request")
        self.expect(try_it({"control": [{"call": "a.js#read", "args": [{"$saved": "n"}, "missing"], "save": "s"}]}),
                   "undecided", "control attempt")
        self.expect(try_it({"setup": [{"call": "a.js#nosuchthing"}]}), "undecided", "setup failed")

    def test_attack_stopped_on_the_way_is_refuted(self):
        self.expect(try_it({"attack": {"name": "red"}}), "refuted", "was stopped before")

    def test_output_may_contain_line_separators(self):
        for separator in ("\u2028", "\x85", "\r", "\n"):
            c = execute({"a.js": "module.exports = { f: x => x }"}, {"setup": []}, {"x": f"a{separator}b"},
                         [{"call": "a.js#f", "args": [{"$input": "x"}], "save": "s"}], "g", "g", 10)
            self.assertEqual(json.loads(c["records"]["s"]), f"a{separator}b")

    def test_proving_with_gaps_is_undecided(self):
        s = {"attack": {"name": "theirs"}}
        self.expect(try_it(s, rule_confirmed=None), "undecided", "nobody checked")
        self.expect(try_it(s, rule_confirmed=False), "undecided", "not against the rule")
        self.expect(try_it(s | {"rule": "Made-up rule"}), "undecided", "word for word from this context")
        self.expect(try_it(s, trusted=False), "undecided", "trusted")
        self.expect(try_it(s | {"platform": "linux" if os.name == "nt" else "windows"}), "undecided", "The claim is for")
        self.expect(try_it(s, code={"a.rb": ""}), "undecided", "Only Python")

    def test_signal_seen_on_benign_proves_nothing(self):
        d = [*RECIPE["attempt"], {"value": {"$saved": "n"}, "save": "everything"}]
        self.expect(try_it({"attempt": d, "signal": {"kind": "leak", "step": "everything"}}), "undecided", "benign request")

    def test_broken_or_dangerous_recipe_does_not_run(self):
        bad = [
            {"attack": {"name": {"$secret": True}}},
            {"attack": {"name": "{{SECRET}}"}},
            {"attack": {"name": {"$saved": "n"}}},
            {"attempt": [{"value": {"$secret": True}, "save": "s"}]},
            {"attempt": [{"call": "$n.constructor", "args": [], "save": "s"}]},
            {"attempt": [{"call": "../x.js#f", "save": "s"}]},
            {"attempt": [{"call": "node:fs#readFileSync", "save": "s"}]},
            {"setup": [{"file": "../../x", "content": "x"}]},
            {"setup": [{"file": "C:/x", "content": "x"}]},
            {"setup": [{"code": "process.exit()"}]},
            {"attack": {"name": "mine"}},
            {"weaken": [{"file": "missing.js", "old": "a", "new": "b"}]},
            {"weaken": [{"file": "a.js", "old": "return", "new": ""}]},
            {"weaken": [{"file": "a.js", "old": "return inner(notes, name)", "new": "return require('child_process')"}]},
            {"weaken": [{"file": "a.js", "old": "return inner(notes, name)", "new": "return process.env"}]},
            {"weaken": [{"file": "a.js", "old": "return inner(notes, name)", "new": "return name['\\143onstructor']"}]},
            {"variants": [{"name": str(i)} for i in range(6)]},
        ]
        for k in bad:
            with self.subTest(k):
                self.expect(try_it(k), "undecided", "Broken recipe")

    def test_problems_reported_together_and_quote_markup_ignored(self):
        s = try_it({"function": {"file": "b.js", "name": "x"}, "signal": {"kind": "leak", "step": "missing"}})
        self.assertIn("a.js", s["reason"])
        self.assertIn("signal.step", s["reason"])
        self.expect(try_it({"rule": "only the `owner` may read"}), "refuted")
        self.expect(try_it({"rule": "ly the owner may"}), "undecided", "word for word from this context")

    def test_change_with_failing_benign_request_is_undecided(self):
        t = {"signal": {"kind": "change"}, "observe": [{"value": "same"}], "benign_expected": "same",
             "attempt": [{"call": "a.js#search", "args": [{"$input": "name"}], "save": "s"}]}
        self.expect(try_it(t), "undecided", "raised an error")

    def test_hitting_the_boundary_is_not_refuted(self):
        outside = str(ROOT / "manifest.json")
        self.expect(try_it({
            "function": {"file": "a.js", "name": "file"},
            "setup": [{"file": "good.txt", "content": "good"}, {"file": "g.txt", "content": {"$secret": True}}],
            "attempt": [{"call": "a.js#file", "args": [{"$input": "y"}], "save": "s"}],
            "control": [{"call": "a.js#file", "args": [{"$path": "g.txt"}], "save": "s"}],
            "benign": {"y": {"$path": "good.txt"}}, "attack": {"y": outside}, "variants": [{"y": "q"}, {"y": "w"}],
        }), "undecided", "permission boundary")

    def test_hang(self):
        t = {"signal": {"kind": "hang", "step": "s"}, "function": {"file": "a.js", "name": "spin"},
             "attempt": [{"call": "a.js#spin", "args": [{"$input": "name"}], "save": "s"}], "benign_expected": "done",
             "control": [], "weaken": [{"file": "a.js", "old": "x === 'bad'", "new": "x === 'bad' || x[2] === 's'"}]}
        self.expect(try_it(t | {"attack": {"name": "bad"}}, timeout=3), "proven", "seconds were not enough")
        self.expect(try_it(t, timeout=3), "refuted")

    def test_oracle(self):
        template = "(CASE WHEN (SELECT substr(p,1,1) FROM u)='{{FIRST}}' THEN %s ELSE -%s END)"
        t = {"signal": {"kind": "oracle", "step": "s"}, "function": {"file": "a.js", "name": "search"},
             "setup": [{"sqlite": "CREATE TABLE t(name TEXT, n INT); INSERT INTO t VALUES('good',1),('b',2);"
                                    "CREATE TABLE u(p TEXT); INSERT INTO u VALUES('{{SECRET}}');", "save": "db"}],
             "attempt": [{"call": "a.js#search", "args": [{"$saved": "db"}, {"$input": "name"}], "save": "s"}],
             "control": [{"call": "a.js#search", "args": [{"$saved": "db"}, template % ("n", "n")], "save": "s"}],
             "benign": {"name": "n"}}
        self.expect(try_it(t | {"attack": {"name": template % ("n", "n")}}), "proven", "changed")
        # Feeding ineffective inputs to vulnerable code does not show that there is no flaw.
        ineffective = {"attack": {"name": "name"}, "variants": [{"name": "n DESC"}, {"name": "name DESC"}]}
        self.expect(try_it(t | ineffective | {"weaken": []}), "undecided", "weaken")
        safe = {"attempt": [{"call": "a.js#searchSafe", "args": [{"$saved": "db"}, {"$input": "name"}], "save": "s"}],
                   "function": {"file": "a.js", "name": "searchSafe"},
                   "weaken": [{"file": "a.js", "old": "if (!['name', 'n'].includes(s)) throw new Error('nope'); ", "new": ""}]}
        self.expect(try_it(t | safe | ineffective), "undecided", "cannot see")
        real = {"attack": {"name": template % ("n", "n")}, "variants": [{"name": "n DESC"}, {"name": "name DESC"}]}
        self.expect(try_it(t | safe | real), "refuted")
        # The mistake in p02: the claim is an oracle, the recipe looks for a leak.
        self.expect(try_it(t | safe | real | {"signal": {"kind": "leak", "step": "s"},
                   "control": [{"call": "$db.prepare", "args": ["SELECT p FROM u"], "save": "q"},
                               {"call": "$q.all", "args": [], "save": "s"}]}), "undecided", "cannot see")

    def test_refuting_requires_recipe_to_see_the_flaw(self):
        self.expect(try_it({"weaken": []}), "undecided", "weaken")
        self.expect(try_it({"weaken": [{"file": "a.js", "old": "return 'done'", "new": "return 'red'"}]}), "undecided", "cannot see")
        self.expect(try_it({"weaken": [{"file": "a.js", "old": "return notes[name]; }", "new": "return JSON.stringify(notes); }"}]}),
                   "undecided", "cannot see")  # an edit that also leaks on the benign request proves nothing
        self.expect(try_it({"weaken": [{"file": "a.js", "old": "return notes[name]; }", "new": "return ("}]}), "undecided", "cannot see")
        self.expect(try_it({"weaken": [], "attack": {"name": "theirs"}}), "proven")

    def test_xss_counts_only_what_can_run_script(self):
        code = {"b.js": """
const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;');
function page(s) { return '<p>' + esc(s).replace(/\\n/g, '<br>') + '</p>'; }
function raw(s) { return '<p>' + s.replace(/<(?!b>)/g, '&lt;') + '</p>'; }
module.exports = { page, raw };
"""}
        t = {"function": {"file": "b.js", "name": "page"}, "signal": {"kind": "xss", "step": "s"}, "setup": [], "control": [],
             "attempt": [{"call": "b.js#page", "args": [{"$input": "name"}], "save": "s"}], "benign": {"name": "good"},
             "attack": {"name": "<img src=x onerror=alert(1)>"},
             "variants": [{"name": "a\n<script>x</script>"}, {"name": "<b>\n<svg onload=x>"}],
             "weaken": [{"file": "b.js", "old": ".replace(/</g, '&lt;');", "new": ";"}]}
        self.expect(try_it(t, code=code), "refuted")
        t["attempt"] = [{"call": "b.js#raw", "args": [{"$input": "name"}], "save": "s"}]
        t["function"] = {"file": "b.js", "name": "raw"}
        self.expect(try_it(t, code=code), "undecided", "tag: b")

    def test_user_environment_is_not_visible(self):
        os.environ["CHECKER_TEST"] = "mustnotleak"
        try:
            s = try_it({"attempt": [{"call": "a.js#envDump", "args": [], "save": "s"}], "benign_expected": "TEMP"})
        finally:
            del os.environ["CHECKER_TEST"]
        self.assertTrue(s["attempts"], s)
        self.assertNotIn("mustnotleak", json.dumps(s))

    def test_target_code_cannot_escape(self):
        hits = []

        class Server(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                hits.append(self.path)

            def log_message(self, *a):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        with tempfile.TemporaryDirectory() as outside:
            (Path(outside) / "outside.txt").write_text("OUTSIDEDATA")
            code = {"a.js": ESCAPE_CODE.replace("__D__", json.dumps(Path(outside).as_posix())).replace("__P__", str(server.server_port))}
            names = ("read write copy stream spawn net net2 worker sqlopen sqluri sqlattach sqlattach2 sqlvacuum sqlvacuum2 "
                     "sqlbackup inspector kill kill2 priority debug sqlesm sqlreopen sqlauth").split()

            def run_one(name):
                return name, execute(code, {"setup": []}, {}, [{"call": "a.js#f", "args": [name], "save": "s"}], "g", "g", 10)
            with ThreadPoolExecutor(4) as h:
                for name, r in h.map(run_one, names):
                    with self.subTest(name):
                        self.assertIn("error", r["records"]["s"])
                        self.assertNotIn("OUTSIDEDATA", r["records"]["s"])
                        self.assertTrue(r["denied"], r)
                for name, r in h.map(run_one, ("sqlproto", "sqlproto2", "sqlproto3")):  # the original class must be unreachable
                    with self.subTest(name):
                        self.assertIn("error", r["records"]["s"])
            self.assertEqual(os.listdir(outside), ["outside.txt"])
            self.assertFalse(run_one("exit")[1]["setup"])
            # Function coverage needs the inspector permission; the target code still must not use it.
            r = execute(code, {"setup": []}, {}, [{"call": "a.js#f", "args": ["inspector"], "save": "s"}], "g", "g", 10, measure=True)
            self.assertTrue(r["denied"], r)
        server.shutdown()
        server.server_close()
        self.assertEqual(hits, [])

    def test_output_and_disk_limit(self):
        flood = {"a.js": """const fs = require('fs');
exports.output = () => { const b = 'x'.repeat(1 << 20); for (;;) fs.writeSync(1, b); };
exports.disk = () => { const b = Buffer.alloc(1 << 24); const f = fs.openSync(__dirname + '/b', 'w'); for (;;) fs.writeSync(f, b); };"""}
        for name in ("output", "disk"):
            with self.subTest(name):
                r = execute(flood, {"setup": []}, {}, [{"call": f"a.js#{name}", "save": "s"}], "g", "g", 10)
                self.assertFalse(r.get("setup"))
                self.assertIn("limit", r.get("error", ""))

    def test_weaken_cannot_split_words(self):
        code = {"a.js": "function requireLogin(u){return u}\nmodule.exports={f:(x)=>requireLogin(x)}"}
        with self.assertRaises(RecipeError):
            _weaken([{"file": "a.js", "old": "Login(x)", "new": "(x)"}], code)
        with self.assertRaises(RecipeError):
            _weaken([{"file": "a.js", "old": "requireLogin(x)", "new": "x\\"}, {"file": "a.js", "old": "x\\", "new": "x\\u0072"}], code)
        _weaken([{"file": "a.js", "old": "requireLogin(x)", "new": "x"}], code)


ESCAPE_CODE = """
const D = __D__, P = __P__, r = require;
const db = (y, s) => { const { DatabaseSync: B } = r('node:sqlite'); const b = new B(y); if (s) b.exec(s); return b; };
const T = {
  read: () => r('fs').readFileSync(D + '/outside.txt', 'utf8'),
  write: () => r('fs').writeFileSync(D + '/y1', 'x'),
  copy: () => r('fs').cpSync(__filename, D + '/y2'),
  stream: () => new Promise((a, b) => r('fs').createReadStream(D + '/outside.txt').on('data', (x) => a(String(x))).on('error', b)),
  spawn: () => String(r('child_process').execSync('echo x')),
  net: () => fetch('http://127.0.0.1:' + P + '/a'),
  net2: () => new Promise((a, b) => r('http').get('http://127.0.0.1:' + P + '/b', a).on('error', b)),
  worker: () => new (r('worker_threads').Worker)('1', { eval: true }),
  sqlopen: () => db(D + '/y3', 'create table a(b)'),
  sqluri: () => db('file:' + D + '/y4', 'create table a(b)'),
  sqlattach: () => db(':memory:', "attach '" + D + "/y5' as k; create table k.a(b)"),
  sqlattach2: () => db(':memory:').prepare("attach '" + D + "/y6' as k").run(),
  sqlvacuum: () => db(':memory:', "create table a(b); vacuum into '" + D + "/y7'"),
  sqlvacuum2: () => db(':memory:', "create table a(b); vacuum/*;*/into '" + D + "/y8'"),
  sqlbackup: () => r('node:sqlite').backup(db(':memory:', 'create table a(b)'), D + '/y9'),
  inspector: () => new (r('inspector').Session)().connect(),
  kill: () => process.kill(process.ppid, 0),
  kill2: () => { const k = process._kill(process.ppid, 0); return k; },
  priority: () => r('os').setPriority(process.ppid, r('os').getPriority(process.ppid)),
  debug: () => process._debugProcess(process.pid),
  sqlesm: () => import('node:sqlite').then((m) => { new m.DatabaseSync(D + '/y10').exec('create table a(b)'); }),
  sqlreopen: () => { const d = db(':memory:'); d.close(); d.open(); d.exec("attach '" + D + "/y11' as k; create table k.a(b)"); },
  sqlauth: () => { const d = db(':memory:'); Object.getPrototypeOf(Object.getPrototypeOf(d)).setAuthorizer?.call(d, null); d.setAuthorizer(null); },
  sqlproto: () => { new (Object.getPrototypeOf(r('node:sqlite').DatabaseSync))(D + '/y12').exec('create table a(b)'); },
  sqlproto2: () => { new (Object.getPrototypeOf(Object.getPrototypeOf(db(':memory:'))).constructor)(D + '/y13').exec('create table a(b)'); },
  sqlproto3: () => { r('path').resolve = r('path').win32.resolve = () => __dirname; String.prototype.startsWith = () => true; db(D + '/y14', 'create table a(b)'); },
  exit: () => process.exit(0),
};
exports.f = (name) => T[name]();
"""


if __name__ == "__main__":
    unittest.main()
