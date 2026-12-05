"""The player's own settings file, in their data folder, never in the installer or the repository.

Windows: %APPDATA%\\AIArcade\\settings.json. Linux: ~/.local/share/aiarcade/settings.json
(macOS, for developers trying the launcher: ~/Library/Application Support/AIArcade).
"""

import json
import os
from pathlib import Path
import secrets
import sys
import urllib.error
import urllib.request

DEFAULT_MODEL = "gemini-3.5-flash-lite"
GMAIL = ("smtp.gmail.com", "587")


def data_dir():
    override = os.environ.get("AIARCADE_DATA_DIR")
    if override:
        folder = Path(override)
    elif sys.platform == "win32":
        folder = Path(os.environ.get("APPDATA", Path.home())) / "AIArcade"
    elif sys.platform == "darwin":
        folder = Path.home() / "Library" / "Application Support" / "AIArcade"
    else:
        folder = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "aiarcade"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def path():
    return data_dir() / "settings.json"


def load():
    try:
        saved = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    # Signing secrets are made once per computer and kept, so sign-ins survive a restart.
    changed = False
    for name in ("jwt_secret", "internal_secret"):
        if not saved.get(name):
            saved[name] = secrets.token_hex(32)
            changed = True
    saved.setdefault("model", DEFAULT_MODEL)
    if changed:
        save(saved)
    return saved


def save(values):
    target = path()
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(values, indent=1), encoding="utf-8")
    if sys.platform != "win32":
        os.chmod(temporary, 0o600)   # the key is the player's: readable by them only
    os.replace(temporary, target)


def needs_first_run(values):
    return not values.get("api_key")


def test_key(key, model=DEFAULT_MODEL, timeout=15):
    """(ok, message). Asks Google for the model's details: free, no tokens used."""
    if not key.strip():
        return False, "Paste your model key first."
    request = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}",
        headers={"x-goog-api-key": key.strip()},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout):
            return True, "The key works."
    except urllib.error.HTTPError as error:
        if error.code in (400, 401, 403):
            return False, "Google refused this key. Check that you copied all of it."
        if error.code == 404:
            return False, f"The key works, but it cannot use {model}. Pick another model in settings."
        return False, f"Google answered {error.code}. Try again in a minute."
    except OSError:
        return False, "Could not reach Google. Check your internet connection."


def service_env(values, ports, folder=None):
    """Environment for every service, built from the settings file. Player mode: SQLite, in-memory limits, no tracing."""
    folder = folder or data_dir()
    fake = values.get("provider") == "fake"
    env = {
        "LLM_PROVIDER": "fake" if fake else "gemini",
        "LLM_MODEL": "fake" if fake else values.get("model") or DEFAULT_MODEL,
        "LLM_API_KEY": "" if fake else values.get("api_key", ""),
        "LLM_THINKING_BUDGET": "0",
        "CREWAI_DISABLE_TELEMETRY": "true",
        "OTEL_SDK_DISABLED": "true",
        "TRACING_ENABLED": "false",
        "DATABASE_URL": f"sqlite:///{(folder / 'arcade.sqlite').as_posix()}",
        "REDIS_URL": "memory",
        "JWT_SECRET": values["jwt_secret"],
        "INTERNAL_SECRET": values["internal_secret"],
        "SITE_URL": f"http://127.0.0.1:{ports['web']}",
        "MYSTERY_URL": f"http://127.0.0.1:{ports['mystery']}",
        "KITCHEN_URL": f"http://127.0.0.1:{ports['kitchen']}",
        "QUIZ_URL": f"http://127.0.0.1:{ports['quiz']}",
        "MYSTERY_DB_PATH": str(folder / "mystery.sqlite"),
        "KITCHEN_DB_PATH": str(folder / "kitchen.sqlite"),
        "QUIZ_DB_PATH": str(folder / "quiz.sqlite"),
        "CALLS_DIR": str(folder / "calls"),
        "LOG_DIR": str(folder / "logs"),
        "LLM_PACE_FILE": str(folder / "pace.json"),
        "PASSWORD_RESET": "on" if values.get("email") and values.get("app_password") else "off",
    }
    if values.get("free_tier", True) and not fake:
        env["LLM_MAX_CALLS_PER_MINUTE"] = "14"
    if env["PASSWORD_RESET"] == "on":
        host, port = values.get("smtp_host") or GMAIL[0], values.get("smtp_port") or GMAIL[1]
        env.update(SMTP_HOST=host, SMTP_PORT=str(port), SMTP_USER=values["email"],
                   SMTP_PASSWORD=values["app_password"], SMTP_FROM=values["email"])
    return env
