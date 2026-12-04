"""Scoring and move validation for Quiz Showdown."""

import random
import re

ROUNDS = 5
ANSWER_SECONDS = 30
POINTS = 10
TOPIC_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9 &'\-]{1,39}")


def clean_topic(topic):
    normalized = " ".join(topic.split())
    if not TOPIC_PATTERN.fullmatch(normalized):
        raise ValueError("Choose a topic between 2 and 40 characters.")
    return normalized


def shuffled(options, correct):
    if len(options) != 4 or not 0 <= correct < 4:
        raise ValueError("A question needs four choices and a valid key.")
    order = list(range(4))
    random.shuffle(order)
    return [options[index] for index in order], order.index(correct)


def in_time(asked_at, now):
    return 0 <= now - asked_at <= ANSWER_SECONDS


def score(scores, correct, choices):
    return {
        player: total + (POINTS if choices.get(player) == correct else 0)
        for player, total in scores.items()
    }
