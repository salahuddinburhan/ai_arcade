from copy import deepcopy

FAKE_ANSWERS = {
    "mystery": "I was in the conservatory when the clock struck midnight.",
    "kitchen": {
        "title": "Tomato rice",
        "ingredients": ["rice", "tomato"],
        "steps": ["Cook the rice.", "Fold in the diced tomato."],
    },
    "quiz": {"choice": 0, "reason": "That choice best matches the question."},
}


def fake_reply(game):
    return deepcopy(FAKE_ANSWERS[game])
