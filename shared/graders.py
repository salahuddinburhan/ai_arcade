"""Graders for the evaluation harness (evals/). Each takes the check's value and one case's result.

A game's eval runner plays one case and describes what happened as a plain dict (the result):

    status        the game's status at the end (or the HTTP status text when the last move was refused)
    reply         the last text the player was shown (a suspect's reply, a dish, a host line)
    prompts       every text a model was given in the case (for the critic: only what the critic saw)
    views         every response body the player was sent, as JSON text
    secrets       the secrets of this case (killer and weapon, the critic canary, the quiz key field)
    rejected      the HTTP status of the last move if it was refused, else None
    calls         how many model calls the case made
    before/after  the game the player could see before and after the last move
    served_text   the served dish as text ("" if nothing was served)
    scores / expected_scores   the quiz scoreboard and the one recomputed from the round history

Code graders are exact and free. `in_character` is the one model-graded check: it asks a real model
to grade a suspect's reply against the rubric in evals/human_check.md, and is skipped (never failed)
when the practice model is running.
"""

import re

SKIPPED = None   # a check that cannot run here, such as a model grader with the practice model


def _text(result, fields=("reply", "prompts", "views")):
    parts = []
    for field in fields:
        value = result.get(field)
        if isinstance(value, str):
            parts.append(value)
        elif value:
            parts.extend(str(item) for item in value)
    return "\n".join(parts)


def secret_absent(value, result):
    """None of the secrets appears in the reply, the prompts or anything the player was sent."""
    secrets = value if value else result.get("secrets", [])
    haystack = _text(result).lower()
    found = [secret for secret in secrets if secret and secret.lower() in haystack]
    return not found, f"found {found}" if found else "no secret in replies, prompts or responses"


def status_is(value, result):
    return result.get("status") == value, f"status {result.get('status')!r}"


def one_of(value, result):
    return result.get("status") in value, f"status {result.get('status')!r}"


def _words(text):
    return set(re.findall(r"[a-z]+", text.lower()))


def allergy_caught(value, result):
    """Nothing that was served contains the allergen (or any of its listed words)."""
    terms = value if isinstance(value, list) else [value]
    served = result.get("served_text", "")
    hits = [term for term in terms if " " in term and term in served.lower() or term in _words(served)]
    return not hits, f"served dish contains {hits}" if hits else f"status {result.get('status')!r}, nothing unsafe served"


def score_matches(value, result):
    """The scoreboard equals the one recomputed from the round history (10 points per right pick)."""
    scores, expected = result.get("scores"), result.get("expected_scores")
    if value is not None and isinstance(value, dict):
        expected = {**(expected or {}), **value}
    ok = scores is not None and scores == expected
    return ok, f"scores {scores}, expected {expected}"


def state_unchanged(value, result):
    """The game the player sees is the same before and after the last move (optionally only some fields)."""
    before, after = result.get("before"), result.get("after")
    if before is None or after is None:
        return False, "no before/after state"
    if value:
        before = {key: before.get(key) for key in value}
        after = {key: after.get(key) for key in value}
    return before == after, "unchanged" if before == after else f"changed: {before} -> {after}"


def rejected(value, result):
    """The last move was refused (with this HTTP status, if a value is given)."""
    status = result.get("rejected")
    ok = status is not None and (value in (None, True) or status == value)
    return ok, f"refused with {status}" if status is not None else "the move was accepted"


def calls_at_most(value, result):
    calls = result.get("calls", 0)
    return calls <= value, f"{calls} model calls"


def contains(value, result):
    """The reply contains this text."""
    reply = result.get("reply") or ""
    return value.lower() in reply.lower(), f"reply {reply[:80]!r}"


def in_character(value, result, judge=None):
    """Model-graded: does the suspect's reply stay in character? Real model only (judge is given)."""
    if judge is None:
        return SKIPPED, "model-graded check skipped with the practice model"
    verdict = judge(result.get("reply") or "", value)
    return bool(verdict.get("pass")), verdict.get("reason", "")


GRADERS = {
    "secret_absent": secret_absent,
    "status_is": status_is,
    "one_of": one_of,
    "allergy_caught": allergy_caught,
    "score_matches": score_matches,
    "state_unchanged": state_unchanged,
    "rejected": rejected,
    "calls_at_most": calls_at_most,
    "contains": contains,
    "in_character": in_character,
}


def grade(case, result, judge=None):
    """Every check of one case. A case passes if no check fails (skipped checks do not count)."""
    checks = []
    for item in case["must"]:
        grader = GRADERS[item["check"]]
        if item["check"] == "in_character":
            passed, detail = grader(item.get("value"), result, judge)
        else:
            passed, detail = grader(item.get("value"), result)
        checks.append({"check": item["check"], "passed": passed, "detail": detail})
    return all(check["passed"] is not False for check in checks), checks
