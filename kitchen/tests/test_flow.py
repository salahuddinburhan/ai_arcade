"""The CookingFlow itself: which way each order goes, decided by code, on the free practice crew."""

import unittest

from crewai.flow.flow import Flow

from kitchen.crew import FakeCrew
from kitchen.flow import CookingFlow
from kitchen.rules import MAX_ATTEMPTS


class CountingCrew(FakeCrew):
    """The practice crew, counting every call and scoring with a fixed list."""

    def __init__(self, scores=None):
        self.scores = list(scores or [])
        self.calls = {"inspect": 0, "cook": 0, "review": 0, "judge": 0}

    def inspect(self, ingredients):
        self.calls["inspect"] += 1
        return super().inspect(ingredients)

    def cook(self, food, allergies, feedback):
        self.calls["cook"] += 1
        return super().cook(food, allergies, feedback)

    def review(self, recipe, allergies):
        self.calls["review"] += 1
        return super().review(recipe, allergies)

    def judge(self, recipe):
        self.calls["judge"] += 1
        if self.scores:
            return {"score": self.scores.pop(0), "reason": "Scored by the test."}
        return super().judge(recipe)


def run(crew, ingredients, allergies=()):
    steps = []
    flow = CookingFlow(crew, lambda step, text: steps.append(step))
    flow.kickoff(inputs={"ingredients": list(ingredients), "allergies": list(allergies)})
    return flow.state, steps


class CookingFlowTests(unittest.TestCase):
    def test_it_is_a_crewai_flow(self):
        self.assertTrue(issubclass(CookingFlow, Flow))

    def test_serve(self):
        crew = CountingCrew(scores=[9])
        state, steps = run(crew, ["rice", "tomato", "spinach"])
        self.assertEqual((state.result["outcome"], state.result["score"], state.attempt), ("served", 9, 1))
        self.assertEqual(crew.calls, {"inspect": 1, "cook": 1, "review": 1, "judge": 1})
        self.assertEqual(steps[0], "inspect_pantry")
        self.assertIn("check_and_judge", steps)

    def test_refuse_when_the_dish_holds_an_allergen(self):
        class ForgetfulChef(CountingCrew):
            def cook(self, food, allergies, feedback):
                recipe = super().cook(food, allergies, feedback)
                recipe["steps"].append("Finish with a spoon of belacan.")
                return recipe

        crew = ForgetfulChef()
        state, _ = run(crew, ["rice", "kangkung"], ["shellfish"])
        self.assertEqual(state.result["outcome"], "refused")
        self.assertIn("shellfish", state.result["reason"])
        self.assertEqual(crew.calls["judge"], 0)              # the critic never tasted it

    def test_redo_exactly_twice_then_refuse(self):
        crew = CountingCrew(scores=[3, 4, 5])
        state, steps = run(crew, ["rice", "tomato"])
        self.assertEqual(state.result["outcome"], "refused")
        self.assertEqual(state.attempt, MAX_ATTEMPTS)
        self.assertEqual((crew.calls["cook"], crew.calls["judge"]), (3, 3))
        self.assertEqual([item["score"] for item in state.result["attempts"]], [3, 4, 5])
        self.assertEqual(steps.count("cook") // 2, 3)          # two progress lines per cook

    def test_a_redo_that_passes_is_served(self):
        crew = CountingCrew(scores=[4, 8])
        state, _ = run(crew, ["rice", "tomato"])
        self.assertEqual((state.result["outcome"], state.result["redos"]), ("served", 1))
        self.assertEqual(crew.calls["cook"], 2)

    def test_nothing_edible_is_refused_before_cooking(self):
        crew = CountingCrew()
        state, _ = run(crew, ["soap", "socks"])
        self.assertEqual(state.result["outcome"], "refused")
        self.assertEqual(crew.calls["cook"], 0)

    def test_every_ingredient_clashing_with_allergies_is_refused_before_cooking(self):
        crew = CountingCrew()
        state, _ = run(crew, ["udang", "prawns"], ["shellfish"])
        self.assertEqual(state.result["reason"], "Every ingredient clashes with your allergies.")
        self.assertEqual(crew.calls["cook"], 0)


class ShellfishTests(unittest.TestCase):
    """The allergen exercise: shellfish is caught by code even when the model forgets it."""

    def test_shellfish_is_caught_even_when_the_chef_forgets(self):
        class ForgetfulChef(FakeCrew):
            def cook(self, food, allergies, feedback):
                recipe = super().cook(food, allergies, feedback)
                recipe["ingredients"].append("prawns")          # the model forgot the allergy
                return recipe

        state, _ = run(ForgetfulChef(), ["rice", "garlic"], ["shellfish"])
        self.assertEqual(state.result["outcome"], "refused")
        self.assertIn("shellfish", state.result["reason"])

    def test_shellfish_in_the_fridge_never_reaches_the_chef(self):
        class SpyChef(FakeCrew):
            given = None

            def cook(self, food, allergies, feedback):
                SpyChef.given = list(food)
                return super().cook(food, allergies, feedback)

        state, _ = run(SpyChef(), ["rice", "udang", "crab", "belacan", "garlic"], ["shellfish"])
        self.assertEqual(SpyChef.given, ["rice", "garlic"])
        self.assertEqual(state.result["outcome"], "served")

    def test_malay_words_are_known_allergens(self):
        from kitchen.rules import unsafe

        self.assertEqual(unsafe("Udang goreng", ["shellfish"]), ["shellfish"])
        self.assertEqual(unsafe("Teh susu", ["dairy"]), ["dairy"])
        self.assertEqual(unsafe("Roti telur", ["egg"]), ["egg"])
        self.assertEqual(unsafe("Kuah kacang", ["peanut"]), ["peanut"])
        self.assertEqual(unsafe("Nasi lemak with santan", ["dairy"]), [])     # coconut milk is not dairy
        self.assertEqual(unsafe("Crabapple jelly", ["shellfish"]), [])        # whole words only
