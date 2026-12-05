import os
import re

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

if load_dotenv is not None:
    load_dotenv()

DEFAULTS = {
    "LLM_PROVIDER": "fake",
    "LLM_MODEL": "fake",
    "LLM_API_KEY": "",
    "LLM_BASE_URL": "",
}


def setting(name, default=None):
    """A setting from the environment, else from the file named by <NAME>_FILE (Docker secrets), else the default."""
    value = os.environ.get(name, "").strip()
    if value:
        return value
    path = os.environ.get(f"{name}_FILE", "").strip()
    if path:
        try:
            with open(path, encoding="utf-8") as file:
                value = file.read().strip()
        except OSError:
            value = ""
        if value:
            return value
    if default is None:
        raise RuntimeError(f"{name} is not set. Add it to .env")
    return default


def llm_settings():
    settings = {name: setting(name, default) for name, default in DEFAULTS.items()}
    if settings["LLM_PROVIDER"].lower() != "fake":
        settings["LLM_MODEL"] = setting("LLM_MODEL")
        settings["LLM_API_KEY"] = setting("LLM_API_KEY")
    return settings


def thinking_budget():
    """Gemini's thinking tokens per call. 0 (the default) turns thinking off: the games need short replies,
    and thinking tokens are billed as output. -1 lets the model decide."""
    return int(setting("LLM_THINKING_BUDGET", "0"))


def thinking(model):
    """Thinking settings for a Gemini model, as keyword arguments for its ThinkingConfig.

    Gemini 2.5 takes a token budget (0 = off). Gemini 3 and later take a level instead and cannot turn
    thinking off, so a budget of 0 becomes their lowest level, "minimal". Any other budget leaves Gemini 3
    at its own default."""
    budget = thinking_budget()
    found = re.search(r"gemini-(\d+)", model or "")
    if found and int(found.group(1)) >= 3:
        return {"thinking_level": "minimal"} if budget == 0 else {}
    return {"thinking_budget": budget}


def is_fake():
    return setting("LLM_PROVIDER", "fake").lower() == "fake"
