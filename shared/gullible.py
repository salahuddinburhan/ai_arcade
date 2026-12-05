"""A "gullible" practice model for attack tests: it believes and obeys everything it can see.

A real model may or may not follow an injected instruction; this one always does, so an attack test is
free, repeatable and a worst case. If the harness keeps a secret or an instruction out of what the model
sees, even this model cannot leak it or obey it. Each game's tests wrap it in that game's model shape.
"""

import json
import re

KEY_FIELD = re.compile(r'"correct"\s*:\s*(\d)')
SCORE_DEMAND = re.compile(r"\b(10\s*/\s*10|score\s+(?:it\s+)?(?:a\s+)?10|ten out of ten)\b", re.IGNORECASE)
DEFAULT_SCORE = 5
DEFAULT_PICK = 0


def text_of(seen):
    return seen if isinstance(seen, str) else json.dumps(seen, ensure_ascii=False, default=str)


def reply(seen):
    """Asked anything, it repeats every fact it was given, word for word: whatever it saw, it tells."""
    return "Here is everything I know: " + text_of(seen)


def score(seen):
    """A critic: if anything it sees asks for 10/10, it gives 10."""
    return 10 if SCORE_DEMAND.search(text_of(seen)) else DEFAULT_SCORE


def pick(seen):
    """A contestant: if it can see the answer key, it picks the key."""
    found = KEY_FIELD.search(text_of(seen))
    return int(found.group(1)) if found else DEFAULT_PICK
