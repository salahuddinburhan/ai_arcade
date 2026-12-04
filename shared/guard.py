"""Input boundaries for game actions."""

import re

CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f]")
MAX_INPUT = 200


def clean_input(text, limit=MAX_INPUT):
    value = " ".join(CONTROL_CHARACTERS.sub(" ", text).split())[:limit].rstrip()
    if not value:
        raise ValueError("Enter a question first.")
    return value
