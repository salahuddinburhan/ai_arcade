import os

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
    value = os.environ.get(name, "").strip()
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


def is_fake():
    return setting("LLM_PROVIDER", "fake").lower() == "fake"
