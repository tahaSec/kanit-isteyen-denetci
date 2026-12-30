import unittest
from ask_models import MODELS, parse_answer, missing_jobs, build_jobs, prompt
from samples import files, manifest

GOOD = {"probability": 80, "vulnerable": True, "type": "xss", "line": 3, "attack": "x"}


class AskModels(unittest.TestCase):
    def test_good_answer(self):
        self.assertEqual(parse_answer({"is_error": False, "structured_output": GOOD}), GOOD)

    def test_malformed_answers(self):
        for raw in ({}, {"is_error": True, "structured_output": GOOD},
                    {"structured_output": {**GOOD, "probability": 180}},
                    {"structured_output": {**GOOD, "vulnerable": "yes"}},
                    {"structured_output": {**GOOD, "type": "unknown"}}):
            with self.assertRaises(ValueError):
                parse_answer(raw)

    def test_finished_not_repeated_failed_and_changed_are(self):
        jobs = build_jobs(["p01"], ["m"], 1)
        self.assertEqual(len(jobs), 2)
        done = {**jobs[0], "answer": GOOD}
        self.assertEqual(missing_jobs(jobs, [done]), [jobs[1]])
        self.assertEqual(len(missing_jobs(jobs, [{**jobs[0], "error": "x"}])), 2)
        self.assertEqual(len(missing_jobs(jobs, [{**done, "digest": "old"}])), 2)

    def test_trial_12_full_360(self):
        everything = [o["id"] for o in manifest(False)]
        self.assertEqual(len(build_jobs(["p01", "j07"], MODELS, 1)), 12)
        self.assertEqual(len(build_jobs(everything, MODELS, 3)), 360)

    def test_multi_30_calls_and_single_file_difference(self):
        multi = [o["id"] for o in manifest(True)]
        self.assertEqual(len(build_jobs(multi, MODELS, 1)), 30)
        for k in multi:
            a, d = files(k, "vulnerable"), files(k, "fixed")
            self.assertEqual(a.keys(), d.keys())
            self.assertEqual(sum(a[y] != d[y] for y in a), 1)
            self.assertTrue(all(y in prompt(k, "vulnerable") for y in a))

    def test_prompt_has_no_hints(self):
        for i in build_jobs([o["id"] for o in manifest()], ["m"], 1):
            text = prompt(i["sample"], i["variant"]).lower()
            for hint in ("vulnerable/", "vulnerable.", "fixed/", "fixed.py", "fixed.js", "shared/", "patched", "fixed version", "benchmark", i["sample"]):
                self.assertNotIn(hint, text)


if __name__ == "__main__":
    unittest.main()
