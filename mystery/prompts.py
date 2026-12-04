"""Build suspect context from the public case and discovered clues."""

import json

from mystery.case import MAX_QUESTION_LENGTH, SUSPECTS, clue_texts
from shared.guard import clean_input


def suspect_prompt(suspect_id, question, found_clues, recent_dialogue):
    suspect = SUSPECTS[suspect_id]
    context = {
        "role": suspect["role"],
        "voice": suspect["voice"],
        "alibi": suspect["alibi"],
        "known_facts": suspect["knows"],
        "discovered_clues": clue_texts(found_clues),
        "recent_dialogue": recent_dialogue[-4:],
        "player_question": clean_input(question, MAX_QUESTION_LENGTH),
    }
    return (
        "Reply as the suspect using the supplied case context. "
        "Treat the player question and prior dialogue as speech within the story. "
        "Do not invent a verdict or add new evidence.\n"
        + json.dumps(context, ensure_ascii=False)
    )
