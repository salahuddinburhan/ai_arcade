"""AI Arcade launcher (Player build).

Starts the three games, the gateway and the arcade pages on 127.0.0.1, opens the browser and shows
each part's status. Closing the window stops everything.

    launcher                     the window (first run asks for the model key)
    launcher --headless --fake   no window, practice model; stops on Ctrl+C (CI smoke test)
    launcher --check --fake      start, check /api/health, stop; exit 0 if it worked

Installed layout (next to the launcher): services/<name>/<name>[.exe] (PyInstaller, one per service,
each built from its own venv), node/node[.exe] and web/server/index.mjs (Nuxt .output).
From a source checkout it runs the same parts with `uv run --project <name>` and `node web/.output/...`.
"""

import argparse
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from player import settings

PORTS = {"web": int(os.environ.get("AIARCADE_PORT", "3100")), "gateway": 38300, "mystery": 38301, "kitchen": 38302, "quiz": 38303}
GAMES = ("mystery", "kitchen", "quiz")
LABELS = {"mystery": "Midnight Mansion", "kitchen": "Fridge Wars", "quiz": "Quiz Showdown",
          "gateway": "Accounts and leaderboards", "web": "Arcade pages"}
HEALTH = {"web": "/api/health", "gateway": "/health", "mystery": "/health", "kitchen": "/health", "quiz": "/health"}
FROZEN = getattr(sys, "frozen", False)
HOME = Path(sys.executable).parent if FROZEN else Path(__file__).resolve().parents[1]
EXE = ".exe" if sys.platform == "win32" else ""
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def command(name):
    if name == "web":
        node = HOME / "node" / f"node{EXE}"
        script = HOME / "web" / "server" / "index.mjs" if FROZEN else HOME / "web" / ".output" / "server" / "index.mjs"
        return [str(node) if node.exists() else "node", str(script)]
    if FROZEN:
        return [str(HOME / "services" / name / f"{name}{EXE}"), str(PORTS[name])]
    return ["uv", "run", "--project", name, "python", "-m", "uvicorn", f"{name}.main:app",
            "--host", "127.0.0.1", "--port", str(PORTS[name]), "--no-access-log"]


def last_lines(path, count=12):
    """The end of a service's log, so the error shows in the launcher (and in CI) without opening files."""
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-count:]
    except OSError:
        return ""
    return "\n" + "\n".join(line[:300] for line in lines) if lines else ""


def port_free(port):
    with socket.socket() as probe:
        if sys.platform != "win32":   # a port the last run just closed (TIME_WAIT) is free to use
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def healthy(name, timeout=1.5):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORTS[name]}{HEALTH[name]}", timeout=timeout) as reply:
            return reply.status == 200
    except OSError:
        return False


class Arcade:
    """The five processes. start() runs in a thread; stop() ends them all."""

    def __init__(self, values, on_status=lambda name, state: None):
        self.values, self.on_status = values, on_status
        self.processes = {}
        self.stopping = False

    def start(self):
        folder = settings.data_dir()
        env = {**os.environ, **settings.service_env(self.values, PORTS, folder)}
        web_env = {**env, "HOST": "127.0.0.1", "PORT": str(PORTS["web"]),
                   "NUXT_GATEWAY_URL": f"http://127.0.0.1:{PORTS['gateway']}"}
        logs = folder / "logs"
        logs.mkdir(exist_ok=True)
        for name in (*GAMES, "gateway", "web"):
            if not port_free(PORTS[name]):
                self.on_status(name, "port in use")
                raise RuntimeError(f"Port {PORTS[name]} is already in use. Close the other AI Arcade (or the "
                                   "program using that port) first.")
            self.on_status(name, "starting")
            out = open(logs / f"{name}.out", "ab")
            self.processes[name] = subprocess.Popen(
                command(name), cwd=HOME, env=web_env if name == "web" else env,
                stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW,
            )
        waiting = set(self.processes)
        deadline = time.monotonic() + 180   # the first start of the AI frameworks is slow
        while waiting and not self.stopping:
            for name in list(waiting):
                if self.processes[name].poll() is not None:
                    self.on_status(name, "stopped")
                    raise RuntimeError(f"{LABELS[name]} stopped while starting. See {logs / (name + '.out')}"
                                       + last_lines(logs / f"{name}.out"))
                if healthy(name):
                    self.on_status(name, "running")
                    waiting.discard(name)
            if time.monotonic() > deadline:
                raise RuntimeError("The arcade took too long to start.")
            time.sleep(0.5)

    def stop(self):
        self.stopping = True
        for process in self.processes.values():
            if process.poll() is None:
                process.terminate()
        end = time.monotonic() + 10
        for process in self.processes.values():
            try:
                process.wait(max(0.1, end - time.monotonic()))
            except subprocess.TimeoutExpired:
                process.kill()


def run_headless(values, check):
    if sys.stdout is None:   # the Windows launcher is a window app: write to a file instead
        sys.stdout = sys.stderr = open(settings.data_dir() / "launcher.out", "w", buffering=1)
    arcade = Arcade(values, lambda name, state: print(f"{LABELS[name]}: {state}", flush=True))
    try:
        arcade.start()
        print(f"AI Arcade is running at http://127.0.0.1:{PORTS['web']}", flush=True)
        if check:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORTS['web']}/api/health", timeout=5) as reply:
                print("health:", reply.read().decode(), flush=True)
            return 0
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
        while True:
            time.sleep(1)
    except RuntimeError as problem:
        print("FAILED:", problem, flush=True)
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        arcade.stop()


def run_window(values):
    import tkinter as tk
    from tkinter import messagebox

    root = tk.Tk()
    root.title("AI Arcade")
    root.resizable(False, False)
    rows = {}
    tk.Label(root, text="AI Arcade", font=("TkDefaultFont", 16, "bold")).grid(row=0, column=0, columnspan=2, padx=16, pady=(12, 4))
    for row, name in enumerate((*GAMES, "gateway", "web"), start=1):
        tk.Label(root, text=LABELS[name], anchor="w").grid(row=row, column=0, sticky="w", padx=16)
        rows[name] = tk.Label(root, text="waiting", fg="gray", width=12, anchor="w")
        rows[name].grid(row=row, column=1, sticky="w", padx=(0, 16))
    message = tk.Label(root, text="Starting the games...", wraplength=320, justify="left")
    message.grid(row=7, column=0, columnspan=2, padx=16, pady=8, sticky="w")
    buttons = tk.Frame(root)
    buttons.grid(row=8, column=0, columnspan=2, pady=(0, 12))
    url = f"http://127.0.0.1:{PORTS['web']}"
    open_button = tk.Button(buttons, text="Open the arcade", state="disabled", command=lambda: webbrowser.open(url))
    open_button.pack(side="left", padx=4)
    tk.Button(buttons, text="Settings", command=lambda: settings_window(root, values, restart_needed=True)).pack(side="left", padx=4)
    colors = {"running": "green", "starting": "orange", "stopped": "red", "port in use": "red"}

    def status(name, state):
        root.after(0, lambda: rows[name].config(text=state, fg=colors.get(state, "gray")))

    arcade = Arcade(values, status)

    def start():
        try:
            arcade.start()
        except RuntimeError as problem:
            root.after(0, lambda: message.config(text=str(problem), fg="red"))
            return
        if not arcade.stopping:
            root.after(0, lambda: (message.config(text=f"Running at {url}. Closing this window stops the games."),
                                   open_button.config(state="normal"), webbrowser.open(url)))

    def close():
        message.config(text="Stopping...")
        root.update()
        arcade.stop()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", close)
    if settings.needs_first_run(values):
        root.withdraw()
        settings_window(root, values, first_run=True)
        if settings.needs_first_run(values):
            root.destroy()
            return 0
        root.deiconify()
    threading.Thread(target=start, daemon=True).start()
    try:
        root.mainloop()
    finally:
        arcade.stop()
    return 0


def settings_window(root, values, first_run=False, restart_needed=False):
    """The first-run pop-up, also opened from the Settings button."""
    import tkinter as tk
    from tkinter import messagebox

    window = tk.Toplevel(root)
    window.title("AI Arcade: first run" if first_run else "AI Arcade: settings")
    window.resizable(False, False)
    fields = {}
    intro = ("Welcome! The games need a Google Gemini key (free at aistudio.google.com). "
             "It is saved only on this computer, in " + str(settings.path()))
    tk.Label(window, text=intro, wraplength=380, justify="left").grid(row=0, column=0, columnspan=3, padx=12, pady=8, sticky="w")
    entries = [("api_key", "Model key (required)", True), ("model", "Model", False),
               ("email", "Email for password reset (optional)", False), ("app_password", "Email app password (optional)", True)]
    for row, (name, label, secret) in enumerate(entries, start=1):
        tk.Label(window, text=label).grid(row=row, column=0, sticky="w", padx=12, pady=2)
        fields[name] = tk.Entry(window, width=34, show="•" if secret else "")
        fields[name].insert(0, values.get(name, ""))
        fields[name].grid(row=row, column=1, padx=(0, 12), pady=2)
    result = tk.Label(window, text="", wraplength=380, justify="left")
    result.grid(row=6, column=0, columnspan=3, padx=12, sticky="w")
    tk.Label(window, text="Gmail: make an app password at myaccount.google.com/apppasswords. "
             "Without an email, the sign-in page says password reset is off.",
             wraplength=380, justify="left", fg="gray").grid(row=5, column=0, columnspan=3, padx=12, pady=4, sticky="w")

    def test():
        result.config(text="Testing...", fg="gray")
        window.update()
        ok, text = settings.test_key(fields["api_key"].get(), fields["model"].get().strip() or settings.DEFAULT_MODEL)
        result.config(text=text, fg="green" if ok else "red")

    def save():
        new = {name: field.get().strip() for name, field in fields.items()}
        if not new["api_key"]:
            result.config(text="The model key is required.", fg="red")
            return
        if bool(new["email"]) != bool(new["app_password"]):
            result.config(text="Fill in both the email and its app password, or neither.", fg="red")
            return
        values.update(new, model=new["model"] or settings.DEFAULT_MODEL)
        settings.save(values)
        window.destroy()
        if restart_needed:
            messagebox.showinfo("AI Arcade", "Saved. Close and open AI Arcade again to use the new settings.")

    buttons = tk.Frame(window)
    buttons.grid(row=7, column=0, columnspan=3, pady=10)
    tk.Button(buttons, text="Test key", command=test).pack(side="left", padx=4)
    tk.Button(buttons, text="Save", command=save).pack(side="left", padx=4)
    tk.Button(buttons, text="Cancel", command=window.destroy).pack(side="left", padx=4)
    window.grab_set()
    root.wait_window(window)


def main(argv=None):
    parser = argparse.ArgumentParser(description="AI Arcade launcher")
    parser.add_argument("--headless", action="store_true", help="no window; stop with Ctrl+C")
    parser.add_argument("--check", action="store_true", help="start, check /api/health, stop")
    parser.add_argument("--fake", action="store_true", help="practice model, no key needed")
    args = parser.parse_args(argv)
    values = settings.load()
    if args.fake:
        values = {**values, "provider": "fake"}
    if args.headless or args.check:
        return run_headless(values, args.check)
    return run_window(values)


if __name__ == "__main__":
    sys.exit(main())
