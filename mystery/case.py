"""Case data and the private accusation judge."""

import json
from pathlib import Path
import re

DATA = Path(__file__).with_name("data")
MAX_QUESTIONS = 12
MAX_QUESTION_LENGTH = 200
PUBLIC = json.loads((DATA / "case.json").read_text(encoding="utf-8"))
SUSPECTS = {item["id"]: item for item in PUBLIC["suspects"]}
ROOMS = {item["id"]: item for item in PUBLIC["rooms"]}
WEAPONS = {item["id"]: item for item in PUBLIC["weapons"]}
CLUES = {clue["id"]: clue["text"] for room in ROOMS.values() for clue in room["clues"]}


def clue_texts(clue_ids):
    return [CLUES[clue_id] for clue_id in clue_ids]


def judge(suspect_id, weapon_id):
    solution = json.loads((DATA / "solution.json").read_text(encoding="utf-8"))
    return (suspect_id, weapon_id) == (solution["killer"], solution["weapon"])


def search_case_files(question):
    tokens = set(re.findall(r"[a-z]{3,}", question.lower()))
    matches = []
    for path in sorted((DATA / "case_files").glob("*.md")):
        for section in path.read_text(encoding="utf-8").split("\n# "):
            words = set(re.findall(r"[a-z]{3,}", section.lower()))
            score = len(tokens & words)
            if score:
                matches.append((score, path.name, section.strip().lstrip("# ")))
    return [{"source": path, "text": section} for _, path, section in sorted(matches, reverse=True)[:3]]
