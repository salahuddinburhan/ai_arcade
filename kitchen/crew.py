"""The Fridge Wars crew: four agents whose replies code validates before using them.

Each agent returns plain data, the way a model's structured output arrives. The flow in
kitchen/flow.py checks every reply against the shapes below and never trusts one it cannot
parse. FakeCrew is the practice model: deterministic, free and offline. A CrewAI crew can
replace it by offering the same four methods (CrewAI needs Python older than 3.14).
"""

import time
from typing import Annotated

from pydantic import BaseModel, Field, ValidationError

from kitchen.rules import MAX_INGREDIENTS
from shared.recorder import record

Line = Annotated[str, Field(min_length=1, max_length=200)]
Name = Annotated[str, Field(min_length=1, max_length=60)]


class ModelError(RuntimeError):
    """An agent replied with something code cannot accept."""


class Pantry(BaseModel):
    food: list[Name] = Field(max_length=MAX_INGREDIENTS)
    rejected: list[Name] = Field(default_factory=list, max_length=MAX_INGREDIENTS)


class Recipe(BaseModel):
    title: Name
    ingredients: list[Name] = Field(min_length=1, max_length=MAX_INGREDIENTS)
    steps: list[Line] = Field(min_length=1, max_length=10)


class Review(BaseModel):
    approved: bool
    notes: Line


class Verdict(BaseModel):
    score: int = Field(ge=0, le=10)
    reason: Line


def validated(shape, reply):
    try:
        return shape.model_validate(reply)
    except ValidationError as error:
        raise ModelError(f"The {shape.__name__.lower()} came back in the wrong shape.") from error


NON_FOOD = {
    "battery", "batteries", "bleach", "cardboard", "detergent", "glue", "paper",
    "plastic", "rock", "rocks", "sand", "shampoo", "soap", "sock", "socks",
}
SEASONING = "Season with salt and pepper, then garnish before serving."


def joined(items):
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


class FakeCrew:
    """Practice agents with fixed, explainable behaviour."""

    model = "fake"

    def _record(self, step, started):
        record("kitchen", step, started, 0, 0, self.model)

    def inspect(self, ingredients):
        started = time.time()
        food = [item for item in ingredients if NON_FOOD.isdisjoint(item.split())]
        self._record("pantry_inspector", started)
        return {"food": food, "rejected": [item for item in ingredients if item not in food]}

    def cook(self, food, allergies, feedback):
        started = time.time()
        main = food[:3]
        title = {1: "Simple {} plate", 2: "{} skillet"}.get(len(main), "{} bowl").format(joined(main))
        steps = [f"Wash and prepare the {joined(food)}.", f"Cook the {food[0]} over medium heat until tender."]
        if len(food) > 1:
            steps.append("Add the remaining ingredients and cook for five more minutes.")
        if feedback:
            steps.append(SEASONING)
        self._record("chef", started)
        return {"title": title[:1].upper() + title[1:], "ingredients": food, "steps": steps}

    def review(self, recipe, allergies):
        started = time.time()
        notes = "Good variety." if len(recipe["ingredients"]) >= 3 else "Serve with a side of greens for balance."
        self._record("nutritionist", started)
        return {"approved": True, "notes": notes}

    def judge(self, recipe):
        started = time.time()
        seasoned = SEASONING in recipe.steps
        score = 5 + min(len(recipe.ingredients), 3) + (1 if seasoned else 0)
        if seasoned:
            reason = "Well balanced and well seasoned."
        elif score >= 7:
            reason = "Tasty, though a little seasoning would lift it."
        else:
            reason = "Tasty, but it needs seasoning."
        self._record("critic", started)
        return {"score": score, "reason": reason}
