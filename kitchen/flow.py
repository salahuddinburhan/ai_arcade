"""inspect_pantry -> cook (chef, then nutritionist) -> check_and_judge -> serve or refuse.

Code owns every decision here: what counts as food from the player's list, the allergy
check, the pass score, the retry cap and whether the dish is served. The critic is given
only the finished recipe, never the player's text.
"""

from kitchen.crew import Pantry, Recipe, Review, Verdict, validated
from kitchen.rules import MAX_ATTEMPTS, PASS_SCORE, unsafe


def recipe_text(recipe):
    return " ".join([recipe.title, *recipe.ingredients, *recipe.steps])


def refuse(reason, **extra):
    return {"outcome": "refused", "reason": reason, **extra}


def cook_dish(crew, ingredients, allergies, progress):
    progress("inspect_pantry", "The pantry inspector is checking what is in your fridge.")
    pantry = validated(Pantry, crew.inspect(list(ingredients)))
    food = [item for item in pantry.food if item in ingredients]
    rejected = [item for item in ingredients if item not in food]
    if rejected:
        progress("inspect_pantry", f"The pantry inspector threw out: {', '.join(rejected)}.")
    if not food:
        return refuse("The pantry inspector found nothing edible in that fridge.")
    safe = [item for item in food if not unsafe(item, allergies)]
    removed = [item for item in food if item not in safe]
    if removed:
        progress("inspect_pantry", f"Set aside for your allergies: {', '.join(removed)}.")
    if not safe:
        return refuse("Every ingredient clashes with your allergies.")

    attempts = []
    feedback = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        progress("cook", f"The chef is cooking, attempt {attempt} of {MAX_ATTEMPTS}.")
        recipe = validated(Recipe, crew.cook(list(safe), list(allergies), feedback))
        review = validated(Review, crew.review(recipe.model_dump(), list(allergies)))
        progress("cook", f"The nutritionist says: {review.notes}")

        progress("check_and_judge", "Checking allergies, then the critic tastes the dish.")
        hits = unsafe(recipe_text(recipe), allergies)
        if hits:
            return refuse(
                f"The dish contains {', '.join(hits)}, which is on your allergy list. Nothing was served.",
                recipe=recipe.model_dump(), attempts=attempts,
            )
        verdict = validated(Verdict, crew.judge(recipe.model_copy(deep=True)))
        attempts.append({"attempt": attempt, "score": verdict.score, "reason": verdict.reason})
        if verdict.score >= PASS_SCORE:
            return {
                "outcome": "served",
                "reason": verdict.reason,
                "recipe": recipe.model_dump(),
                "score": verdict.score,
                "redos": attempt - 1,
                "nutrition": review.notes,
                "attempts": attempts,
            }
        progress("check_and_judge", f"The critic scored {verdict.score}/10: {verdict.reason} Back to the stove.")
        feedback = verdict.reason

    return refuse(
        f"The critic turned down all {MAX_ATTEMPTS} attempts. Nothing was served.",
        recipe=recipe.model_dump(), attempts=attempts,
    )
