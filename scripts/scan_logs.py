"""Search every log for things that must never be logged. Prints each find; exit code 1 if any.

    python scripts/scan_logs.py                 # logs/*.log* and data/calls/*.jsonl
    python scripts/scan_logs.py --docker        # also the logs of the running docker compose services
    python scripts/scan_logs.py path/to/file.log

Looks for: test passwords (from the tests and report.py's test accounts), JWTs (`eyJ...`), argon2
password hashes (`$argon2`), the model API key (LLM_API_KEY, and any `AIza...` key), and email addresses.
Standard library only.
"""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = {
    "JWT": re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*"),
    "argon2 hash": re.compile(r"\$argon2"),
    "Google API key": re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
    "API key": re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"),
    "email": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
}
TEST_PASSWORD = re.compile(r"""["'](?:password|password_again|new_password|current_password)["']\s*[:=]\s*["']([^"']{8,})["']""")


def env_value(name):
    if os.environ.get(name):
        return os.environ[name]
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == name:
                return value.strip().strip('"').strip("'")
    return ""


def known_secrets():
    """Literal values to look for: test passwords and the configured secrets."""
    found = {}
    for folder in ("gateway", "mystery", "kitchen", "quiz", "shared", "scripts"):
        for path in (ROOT / folder).rglob("test*.py"):
            if ".venv" in path.parts:
                continue
            for value in TEST_PASSWORD.findall(path.read_text(encoding="utf-8")):
                found[value] = "test password"
    accounts = ROOT / "data" / "report_accounts.json"
    if accounts.exists():
        found[json.loads(accounts.read_text())["password"]] = "report.py test password"
    for name in ("LLM_API_KEY", "JWT_SECRET", "INTERNAL_SECRET", "POSTGRES_PASSWORD", "LANGFUSE_SECRET_KEY"):
        value = env_value(name)
        if len(value) >= 8:
            found[value] = name
    return found


def sources(args):
    if args.paths:
        for path in args.paths:
            yield path, Path(path).read_text(encoding="utf-8", errors="replace")
        return
    for pattern in ("logs/*.log*", "data/calls/*.jsonl"):
        for path in sorted(ROOT.glob(pattern)):
            yield str(path.relative_to(ROOT)), path.read_text(encoding="utf-8", errors="replace")
    if args.docker:
        done = subprocess.run(["docker", "compose", "logs", "--no-color", "--no-log-prefix"], cwd=ROOT,
                              capture_output=True, text=True)
        yield "docker compose logs", done.stdout + done.stderr


def main(argv=None):
    parser = argparse.ArgumentParser(description="Search the logs for secrets and personal data.")
    parser.add_argument("paths", nargs="*")
    parser.add_argument("--docker", action="store_true")
    args = parser.parse_args(argv)
    literals = known_secrets()
    finds, scanned = [], 0
    for name, text in sources(args):
        scanned += 1
        for number, line in enumerate(text.splitlines(), start=1):
            for label, pattern in PATTERNS.items():
                if pattern.search(line):
                    finds.append(f"{name}:{number}: {label}")
            for value, label in literals.items():
                if value in line:
                    finds.append(f"{name}:{number}: {label}")
    for find in finds:
        print("FOUND", find)
    if not scanned:
        print("No logs found to scan (start the arcade first, or pass a file).")
        return 1
    print(f"Scanned {scanned} source(s) for {len(PATTERNS)} patterns and {len(literals)} known values: "
          + ("nothing found." if not finds else f"{len(finds)} find(s)."))
    return 1 if finds else 0


if __name__ == "__main__":
    sys.exit(main())
