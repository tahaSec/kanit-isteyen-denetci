import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from check_report import pre_check, collect


class PreCheck(unittest.TestCase):
    def check(self, code, report="claim", context="rule"):
        with tempfile.TemporaryDirectory() as d:
            k = Path(d)
            (k / "report.md").write_text(report, encoding="utf-8")
            (k / "context.md").write_text(context, encoding="utf-8")
            for y, m in code.items():
                (k / "code" / y).parent.mkdir(parents=True, exist_ok=True)
                (k / "code" / y).write_text(m, encoding="utf-8")
            return pre_check(k)

    def test_clean_code(self):
        e, u, d, *_ = self.check({"src/a.js": "const b = require('./b'); require('node:fs');", "src/b.js": "x", "read.txt": "",
                                "node_modules/z/i.js": "require('q')"})
        self.assertEqual((e, set(d)), ([], {"src/a.js", "src/b.js"}))
        self.assertIn("read.txt", u[0])

    @unittest.skipUnless(os.name == "nt", "Windows directory junction")
    def test_directory_junction_is_not_followed(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as outside:
            (Path(outside) / "hidden.py").write_text("x = 1", encoding="utf-8")
            (Path(d) / "code").mkdir()
            bag = Path(d) / "code" / "bag"
            subprocess.run(["cmd", "/c", "mklink", "/J", str(bag), outside], capture_output=True, check=True)
            try:
                self.assertEqual(collect(Path(d)), ({}, ["bag/hidden.py"]))
            finally:
                os.rmdir(bag)

    def test_blockers(self):
        key = "AKIA" + "A1B2" * 4
        for code, part in (
                ({"a.js": f"x = '{key}'"}, "a.js:1 access key"),
                ({"a.js": "\nconst db_password = 'topsecret1'"}, "a.js:2 password"),
                ({"a.js": "// bob@company.com"}, "e-mail"),
                ({"a.js": "require('express')"}, "express"),
                ({"a.js": "import x from './y.js'"}, "import/export"),
                ({"a.py": "import os, flask\nfrom .b import c"}, "cannot be tested: flask"),
                ({"a.py": "def ("}, "could not parse"),
                ({"a.py": "", "b.js": ""}, "one language"), ({}, "no .py")):
            with self.subTest(part):
                e = " ".join(self.check(code)[0])
                self.assertIn(part, e)
                self.assertNotIn(key, e)
                self.assertNotIn("topsecret1", e)
        self.assertIn("report.md", self.check({"a.js": "x"}, report="DELETE THIS")[0][0])


if __name__ == "__main__":
    unittest.main()
