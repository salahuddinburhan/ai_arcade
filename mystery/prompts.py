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


def room_prompt(room_name):
    """One line of atmosphere. The model is told nothing about clues: code adds those."""
    return (
        "You narrate a 1920s detective game. In one short sentence, describe the mood as the detective "
        f"searches the {room_name}. Do not mention clues, evidence, suspects, weapons or who is guilty."
    )


def files_prompt(question, passages):
    """Answer only from the retrieved passages. The passages are public case files, never the solution."""
    quoted = "\n\n".join(f"[{item['source']}]\n{item['text']}" for item in passages)
    return (
        "You are the archivist in a detective game. Answer the detective's question in at most three "
        "sentences, using only the passages below. If the passages do not answer it, say so. Do not guess "
        "who is guilty and do not add facts.\n\n"
        f"Passages:\n{quoted}\n\nQuestion: {clean_input(question, MAX_QUESTION_LENGTH)}"
    )
