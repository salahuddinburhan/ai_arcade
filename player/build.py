"""Build the Player build into dist/AIArcade, then check it holds no secret or developer data.

    python player/build.py            all parts
    python player/build.py --only gateway,web
    python player/build.py --check    only scan an existing dist/AIArcade

Each service is frozen with PyInstaller from its own venv (`uv run --project <service> --with pyinstaller`),
so LangGraph, CrewAI and Google ADK never share one environment. The pages are Nuxt's .output with the
Node runtime this machine uses (in CI: actions/setup-node). Run on Windows for the .exe, on Linux for the .deb.
"""

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist" / "AIArcade"
WORK = ROOT / "build" / "pyinstaller"
SEP = ";" if sys.platform == "win32" else ":"
SERVICES = ("gateway", "mystery", "kitchen", "quiz")
# Packages that load modules or data files by name at run time, so PyInstaller must take all of them.
COLLECT = {
    "gateway": ["argon2", "email_validator"],
    "mystery": ["langgraph", "langchain_core", "langchain_google_genai", "google.genai", "sse_starlette", "rank_bm25"],
    "kitchen": ["crewai", "litellm", "google.genai", "tiktoken", "tiktoken_ext", "chromadb", "opentelemetry"],
    "quiz": ["google.adk", "google.genai", "opentelemetry"],
}
DATA = {"mystery": [("mystery/data", "mystery/data")]}
# Never shipped: the player's key lives only in their own settings file.
FORBIDDEN_NAMES = re.compile(r"(^|[\\/])(\.env|settings\.json|report_accounts\.json)$|\.sqlite(-wal|-shm)?$")
FORBIDDEN_TEXT = [re.compile(rb"AIza[0-9A-Za-z_\-]{35}"), re.compile(rb"sk-[A-Za-z0-9]{32,}")]


def run(args, **kw):
    print("+", " ".join(map(str, args)), flush=True)
    subprocess.run(args, check=True, cwd=ROOT, **kw)


def freeze_service(name):
    args = ["uv", "run", "--project", name, "--with", "pyinstaller>=6.17", "pyinstaller",
            "--noconfirm", "--clean", "--onedir", "--console", "--name", name,
            "--distpath", DIST / "services", "--workpath", WORK, "--specpath", WORK,
            "--paths", ROOT, "--hidden-import", f"{name}.main"]
    for package in COLLECT[name]:
        args += ["--collect-all", package]
    for source, target in DATA.get(name, []):
        args += ["--add-data", f"{ROOT / source}{SEP}{target}"]
    run(args + [ROOT / "player" / "entries" / f"run_{name}.py"])


def freeze_launcher():
    # Any Python with tkinter will do: the launcher uses the standard library only.
    run(["uv", "run", "--no-project", "--python", "3.13", "--with", "pyinstaller>=6.17", "pyinstaller",
         "--noconfirm", "--clean", "--onedir", "--windowed", "--name", "AIArcade",
         "--distpath", DIST.parent / "launcher", "--workpath", WORK, "--specpath", WORK,
         "--paths", ROOT, ROOT / "player" / "launcher.py"])
    # Put the launcher at the top of the folder, next to services/, node/ and web/.
    for item in (DIST.parent / "launcher" / "AIArcade").iterdir():
        target = DIST / item.name
        if target.exists():
            shutil.rmtree(target) if target.is_dir() else target.unlink()
        shutil.move(str(item), target)
    shutil.rmtree(DIST.parent / "launcher")


def build_web():
    npm = "npm.cmd" if sys.platform == "win32" else "npm"
    subprocess.run([npm, "ci"], check=True, cwd=ROOT / "web")
    subprocess.run([npm, "run", "build"], check=True, cwd=ROOT / "web")
    target = DIST / "web"
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(ROOT / "web" / ".output", target)
    node = shutil.which("node")
    if not node:
        sys.exit("Node.js is needed to bundle the pages.")
    (DIST / "node").mkdir(parents=True, exist_ok=True)
    copy = DIST / "node" / Path(node).name
    shutil.copy2(node, copy)
    # The copy must run on its own (nodejs.org builds do; Homebrew's needs its libnode next to it).
    if subprocess.run([copy, "--version"], capture_output=True).returncode != 0:
        shutil.rmtree(DIST / "node")
        sys.exit(f"{node} does not run on its own once copied. Use the nodejs.org build (in CI: actions/setup-node).")


def check():
    """Fail if the bundle holds a key, an .env, a database or test accounts."""
    problems = []
    for path in DIST.rglob("*"):
        relative = path.relative_to(DIST).as_posix()
        if FORBIDDEN_NAMES.search(relative):
            problems.append(f"{relative}: must not be shipped")
        elif path.is_file() and path.stat().st_size < 50_000_000:
            data = path.read_bytes()
            for pattern in FORBIDDEN_TEXT:
                if pattern.search(data):
                    problems.append(f"{relative}: looks like an API key")
    for problem in problems:
        print("FAIL", problem)
    print("bundle check:", "FAIL" if problems else "PASS (no key, .env, database or test accounts)")
    return 1 if problems else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", default="launcher,web," + ",".join(SERVICES))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if not args.check:
        DIST.mkdir(parents=True, exist_ok=True)
        parts = args.only.split(",")
        for name in SERVICES:
            if name in parts:
                freeze_service(name)
        if "web" in parts:
            build_web()
        if "launcher" in parts:
            freeze_launcher()
    return check()


if __name__ == "__main__":
    sys.exit(main())
