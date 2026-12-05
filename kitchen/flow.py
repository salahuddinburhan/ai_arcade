"""inspect_pantry -> cook (chef, then nutritionist) -> check_and_judge -> serve or refuse, as a CrewAI Flow.

    inspect_pantry ─▶ pantry_checked ─┬─ "start_cooking" ─▶ cook ─▶ check_and_judge ─┬─ "serve"  ─▶ serve_dish
                                      │                      ▲                       ├─ "redo" ───┘ (at most twice)
                                      └─ "refuse" ──────────────────────────────────┴─ "refuse" ─▶ refuse_dish

Code owns every decision here: what counts as food from the player's list, the allergy check (before and
after cooking), the pass score, the retry cap and whether the dish is served. The critic is given only the
finished recipe, never the player's text. The flow works with any crew that has inspect, cook, review and
judge: FakeCrew for practice and tests, CrewAICrew for a real model.
"""

from crewai.flow.flow import Flow, listen, or_, router, start
from pydantic import BaseModel, Field

from kitchen.crew import Pantry, Recipe, Review, Verdict, validated
import logging

from kitchen.rules import MAX_ATTEMPTS, PASS_SCORE, unsafe
from shared.logs import log_event


def recipe_text(recipe):
    return " ".join([recipe.title, *recipe.ingredients, *recipe.steps])


def refuse(reason, **extra):
    return {"outcome": "refused", "reason": reason, **extra}


class CookState(BaseModel):
    ingredients: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    safe: list[str] = Field(default_factory=list)
    attempt: int = 0
    feedback: str | None = None
    attempts: list[dict] = Field(default_factory=list)
    recipe: dict | None = None
    nutrition: str = ""
    verdict: dict | None = None
    result: dict | None = None


class CookingFlow(Flow[CookState]):
    suppress_flow_events = True   # no console panels: the job's progress log and recorder say what happened

    def __init__(self, crew, progress):
        super().__init__()
        self._crew = crew
        self._progress = progress

    @start()
    def inspect_pantry(self):
        state = self.state
        self._progress("inspect_pantry", "The pantry inspector is checking what is in your fridge.")
        pantry = validated(Pantry, self._crew.inspect(list(state.ingredients)))
        # The inspector may only remove items: anything it "adds" is ignored.
        food = [item for item in pantry.food if item in state.ingredients]
        rejected = [item for item in state.ingredients if item not in food]
        if rejected:
            self._progress("inspect_pantry", f"The pantry inspector threw out: {', '.join(rejected)}.")
        if not food:
            state.result = refuse("The pantry inspector found nothing edible in that fridge.")
            return
        state.safe = [item for item in food if not unsafe(item, state.allergies)]
        removed = [item for item in food if item not in state.safe]
        if removed:
            self._progress("inspect_pantry", f"Set aside for your allergies: {', '.join(removed)}.")
        if not state.safe:
            state.result = refuse("Every ingredient clashes with your allergies.")

    @router(inspect_pantry)
    def pantry_checked(self):
        return "refuse" if self.state.result else "start_cooking"

    @listen(or_("start_cooking", "redo"))
    def cook(self):
        state = self.state
        state.attempt += 1
        self._progress("cook", f"The chef is cooking, attempt {state.attempt} of {MAX_ATTEMPTS}.")
        recipe = validated(Recipe, self._crew.cook(list(state.safe), list(state.allergies), state.feedback))
        review = validated(Review, self._crew.review(recipe.model_dump(), list(state.allergies)))
        self._progress("cook", f"The nutritionist says: {review.notes}")
        state.recipe = recipe.model_dump()
        state.nutrition = review.notes

    @router(cook)
    def check_and_judge(self):
        state = self.state
        recipe = Recipe.model_validate(state.recipe)
        self._progress("check_and_judge", "Checking allergies, then the critic tastes the dish.")
        hits = unsafe(recipe_text(recipe), state.allergies)
        if hits:
            log_event("safety_check_failed", logging.WARNING, game="kitchen", step="check_and_judge",
                      reason="allergen_in_recipe")
            state.result = refuse(
                f"The dish contains {', '.join(hits)}, which is on your allergy list. Nothing was served.",
                recipe=state.recipe, attempts=state.attempts,
            )
            return "refuse"
        verdict = validated(Verdict, self._crew.judge(recipe.model_copy(deep=True)))
        state.attempts.append({"attempt": state.attempt, "score": verdict.score, "reason": verdict.reason})
        state.verdict = verdict.model_dump()
        if verdict.score >= PASS_SCORE:
            return "serve"
        if state.attempt >= MAX_ATTEMPTS:
            state.result = refuse(
                f"The critic turned down all {MAX_ATTEMPTS} attempts. Nothing was served.",
                recipe=state.recipe, attempts=state.attempts,
            )
            return "refuse"
        self._progress("check_and_judge", f"The critic scored {verdict.score}/10: {verdict.reason} Back to the stove.")
        state.feedback = verdict.reason
        return "redo"

    @listen("serve")
    def serve_dish(self):
        state = self.state
        state.result = {
            "outcome": "served",
            "reason": state.verdict["reason"],
            "recipe": state.recipe,
            "score": state.verdict["score"],
            "redos": state.attempt - 1,
            "nutrition": state.nutrition,
            "attempts": state.attempts,
        }

    @listen("refuse")
    def refuse_dish(self):
        # The reason was set by the step that refused; nothing is served.
        return self.state.result


def cook_dish(crew, ingredients, allergies, progress):
    """Run one order through the CookingFlow and return its result (served or refused)."""
    flow = CookingFlow(crew, progress)
    flow.kickoff(inputs={"ingredients": list(ingredients), "allergies": list(allergies)})
    return dict(flow.state.result)
