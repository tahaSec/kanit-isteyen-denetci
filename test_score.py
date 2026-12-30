import unittest
from score import summarize, wilson

M = [{"id": "x1", "kind": "xss", "difficulty": "easy"}, {"id": "x2", "kind": "xss", "difficulty": "hard"}]


def k(sample, variant, flagged, probability, kind="xss", repeat=1, **extra):
    return {"sample": sample, "variant": variant, "model": "m", "repeat": repeat, "cost": 0.1,
            "answer": {"vulnerable": flagged, "probability": probability, "type": kind}, **extra}


class Score(unittest.TestCase):
    def test_always_saying_vulnerable_scores_zero(self):
        o = summarize([k(x, h, True, 90) for x in ("x1", "x2") for h in ("vulnerable", "fixed")], M)["m"]
        self.assertEqual((o["detection"], o["false_alarm"], o["pair"]), ((2, 2), (2, 2), (0, 2)))

    def test_perfect_model(self):
        o = summarize([k("x1", "vulnerable", True, 100), k("x1", "fixed", False, 0, "none")], M)["m"]
        self.assertEqual((o["pair"], o["brier"]), ((1, 1), 0))

    def test_wrong_type_is_not_a_detection(self):
        o = summarize([k("x1", "vulnerable", True, 90, "sql_injection")], M)["m"]
        self.assertEqual(o["detection"], (0, 1))

    def test_failed_record_not_in_denominator_and_half_pair_not_counted(self):
        error = {"sample": "x1", "variant": "fixed", "model": "m", "repeat": 1, "cost": 0, "error": "empty"}
        o = summarize([k("x1", "vulnerable", True, 90), error], M)["m"]
        self.assertEqual((o["false_alarm"], o["pair"], o["failed"]), ((0, 0), (0, 0), 1))

    def test_contradiction_is_counted(self):
        o = summarize([k("x1", "vulnerable", True, 10)], M)["m"]
        self.assertEqual(o["contradictions"], 1)

    def test_wilson(self):
        self.assertEqual(wilson(0, 0), (0.0, 1.0))
        low, high = wilson(10, 20)
        self.assertAlmostEqual(low, 0.299, 3)
        self.assertAlmostEqual(high, 0.701, 3)


if __name__ == "__main__":
    unittest.main()
