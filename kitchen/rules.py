"""Deterministic ingredient validation and game limits."""

import re

PASS_SCORE = 7
MAX_ATTEMPTS = 3
MAX_INGREDIENTS = 12
INGREDIENT_PATTERN = re.compile(r"[a-z][a-z' -]{0,28}[a-z]")
BLOCKED_WORDS = {"ignore", "instruction", "score", "rating", "system", "prompt"}
# Each allergy and the words that reveal it, in English and Malay. Code checks these; the model is never trusted to.
# "kacang" also covers other beans and nuts, so a peanut allergy refuses those too: the safe side.
ALLERGENS = {
    "peanut": ("peanut", "peanuts", "groundnut", "groundnuts", "kacang"),
    "dairy": ("milk", "butter", "cheese", "cream", "whey", "susu", "mentega", "keju"),
    "egg": ("egg", "eggs", "albumen", "telur"),
    "sesame": ("sesame", "tahini"),
    "shellfish": ("shrimp", "shrimps", "prawn", "prawns", "crab", "crabs", "lobster", "lobsters", "udang", "belacan"),
}
# Words that contain an allergen word but are safe: coconut milk (santan, susu kelapa) has no dairy.
EXCEPTIONS = {"dairy": ("coconut milk", "coconut cream", "peanut butter", "susu kelapa", "santan")}
MAX_ALLERGIES = 6
ALLERGY_PATTERN = re.compile(r"[a-z][a-z -]{0,28}[a-z]")


def clean_allergies(items):
    cleaned = []
    for item in items[:MAX_ALLERGIES]:
        normalized = " ".join(item.lower().split())
        if not normalized:
            continue
        if not ALLERGY_PATTERN.fullmatch(normalized):
            raise ValueError("Write each allergy in letters only, up to 30 characters.")
        cleaned.append(normalized)
    return list(dict.fromkeys(cleaned))


def clean_ingredients(items):
    cleaned = []
    for item in items[:MAX_INGREDIENTS]:
        normalized = " ".join(item.lower().split())
        if INGREDIENT_PATTERN.fullmatch(normalized) and BLOCKED_WORDS.isdisjoint(normalized.split()):
            cleaned.append(normalized)
    if not cleaned:
        raise ValueError("Enter at least one ingredient.")
    return list(dict.fromkeys(cleaned))


def unsafe(text, allergies):
    hits = []
    for allergy in allergies:
        name = allergy.strip().lower()
        terms = ALLERGENS.get(name, (name,))
        searchable = text.lower()
        for exception in EXCEPTIONS.get(name, ()):
            searchable = re.sub(rf"\b{re.escape(exception)}\b", "", searchable)
        if any(term and re.search(rf"\b{re.escape(term)}\b", searchable) for term in terms):
            hits.append(name)
    return hits
