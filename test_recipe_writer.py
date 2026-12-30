import copy
import subprocess
import unittest
from unittest import mock

from checker.recipe_writer import RECIPE_SCHEMA, ModelError, ask, check_claim
from test_checker import CONTEXT, CODE, RECIPE


class RecipeWriter(unittest.TestCase):
    def run_with(self, answers):
        self.prompts = []
        order = iter(answers)

        def fake(prompt, schema):
            self.prompts.append((prompt, schema is RECIPE_SCHEMA))
            c = next(order)
            if isinstance(c, Exception):
                raise c
            return copy.deepcopy(c), 0.5
        return check_claim(CODE, CONTEXT, "claim text", trusted=True, ask=fake)

    def test_timeout_message_hides_the_command(self):
        slow = subprocess.TimeoutExpired(["C:\\Users\\someone\\claude.CMD"], 240)
        with mock.patch("checker.recipe_writer.subprocess.run", side_effect=slow), self.assertRaises(ModelError) as c:
            ask("x", RECIPE_SCHEMA)
        self.assertEqual(str(c.exception), "no answer within 240 seconds")

    def test_failed_attack_is_not_rewritten(self):
        s = self.run_with([RECIPE])
        self.assertEqual((s["verdict"], len(self.prompts), s["cost"]), ("refuted", 1, 0.5))

    def test_broken_recipe_is_corrected_at_most_twice(self):
        broken = RECIPE | {"benign_expected": "different"}
        self.assertEqual(self.run_with([broken, RECIPE])["verdict"], "refuted")
        self.assertIn("benign request", self.prompts[1][0])
        self.assertEqual(self.run_with([broken] * 3)["verdict"], "undecided")
        self.assertEqual(len(self.prompts), 3)

    def test_judgement(self):
        t = RECIPE | {"attack": {"name": "theirs"}}
        for y, verdict in (("violation", "proven"), ("no_violation", "undecided")):
            self.assertEqual(self.run_with([t, {"verdict": y, "why": ""}])["verdict"], verdict)
        self.assertEqual(self.run_with([t, ModelError("x")])["verdict"], "undecided")

    def test_unclear_judgement_is_fed_back(self):
        t = RECIPE | {"attack": {"name": "theirs"}}
        unclear = {"verdict": "unclear", "why": "the web layer does not call this"}
        s = self.run_with([t, unclear, t, {"verdict": "violation", "why": ""}])
        self.assertEqual((s["verdict"], len(self.prompts)), ("proven", 4))
        self.assertIn("the web layer does not call this", self.prompts[2][0])
        s = self.run_with([t, unclear] * 3)
        self.assertEqual((s["verdict"], len(self.prompts)), ("undecided", 6))
        self.assertIn("unclear judgement", s["reason"])

    def test_model_error_is_undecided(self):
        self.assertEqual(self.run_with([ModelError("limit")])["verdict"], "undecided")


if __name__ == "__main__":
    unittest.main()
