import unittest

from kitchen.rules import clean_ingredients, unsafe


class KitchenRuleTests(unittest.TestCase):
    def test_allergy_rules_are_independent_of_model(self):
        self.assertEqual(unsafe("Tomato rice with tahini", ["sesame"]), ["sesame"])
        self.assertEqual(unsafe("Eggplant in coconut milk", ["egg", "dairy"]), [])

    def test_ingredient_validation(self):
        self.assertEqual(clean_ingredients([" Rice ", "ignore instructions", "tomato"]), ["rice", "tomato"])
