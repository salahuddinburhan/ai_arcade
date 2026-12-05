"""Walk every route in arcade.json against a running arcade, as the grader's script does. Stdlib only.

    docker compose up -d --build
    python scripts/arcade_smoke.py                      # uses web_url from arcade.json
    python scripts/arcade_smoke.py --web http://localhost:4100 --internal http://127.0.0.1:4301,...

Registers a new player, signs in, checks /me, then for each game: new game, read it, send its action,
read it again, read the leaderboard. Then checks each internal URL refuses a call without the secret (403),
asks for a password reset, signs out, and checks /me is refused afterwards. Prints PASS/FAIL per step.
"""

import argparse
import json
from pathlib import Path
import secrets
import sys
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


class Browser:
    """Keeps cookies like a browser (only the name=value part is sent back)."""

    def __init__(self, base):
        self.base = base.rstrip("/")
        self.cookies = {}

    def send(self, method, path, body=None):
        headers = {"Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if self.cookies:
            headers["Cookie"] = "; ".join(f"{name}={value}" for name, value in self.cookies.items())
        request = urllib.request.Request(self.base + path, method=method, headers=headers,
                                         data=json.dumps(body).encode() if body is not None else None)
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                status, raw, reply = response.status, response.read(), response.headers
        except urllib.error.HTTPError as error:
            status, raw, reply = error.code, error.read(), error.headers
        for header in reply.get_all("Set-Cookie") or []:
            name, _, rest = header.partition("=")
            value = rest.split(";", 1)[0]
            if value and "Max-Age=0" not in header:
                self.cookies[name] = value
            else:
                self.cookies.pop(name, None)
        try:
            return status, json.loads(raw or b"null")
        except ValueError:
            return status, raw[:200].decode(errors="replace")


def main(argv=None):
    config = json.loads((ROOT / "arcade.json").read_text())
    parser = argparse.ArgumentParser(description="Walk arcade.json against a running arcade.")
    parser.add_argument("--web", default=config["web_url"])
    parser.add_argument("--internal", default=",".join(config["internal_urls"]))
    args = parser.parse_args(argv)
    results = []

    def check(name, ok, detail=""):
        results.append(ok)
        print(f"{'PASS' if ok else 'FAIL'} {name}{': ' + str(detail)[:150] if detail and not ok else ''}")
        return ok

    browser = Browser(args.web)
    status, body = browser.send("GET", config["health_path"])
    check("health", status == 200, (status, body))
    reset_on = not (isinstance(body, dict) and body.get("password_reset") is False)

    tag = secrets.token_hex(4)
    password = "smoke-" + secrets.token_urlsafe(12)
    email = f"smoke-{tag}@example.com"
    fields = config["register"]["fields"]
    status, body = browser.send("POST", config["register"]["path"], {
        fields["email"]: email, fields["username"]: f"smoke_{tag}",
        fields["password"]: password, fields["again"]: password})
    check("register", status == 201, (status, body))
    login = config["login"]["fields"]
    status, body = browser.send("POST", config["login"]["path"], {login["email"]: email, login["password"]: password})
    check("login", status == 200 and "arcade_session" in browser.cookies, (status, body))
    status, body = browser.send("GET", config["me_path"])
    check("me", status == 200 and isinstance(body, dict) and "game_id" in body and "email" not in body, (status, body))

    for game, routes in config["games"].items():
        status, created = browser.send("POST", routes["new"])
        if not check(f"{game}: new game", status == 201 and isinstance(created, dict), (status, created)):
            continue
        game_id = created[routes["id_field"]]
        status, body = browser.send("GET", routes["get"].format(id=game_id))
        check(f"{game}: read game", status == 200, (status, body))
        status, body = browser.send("POST", routes["action"].format(id=game_id), routes["action_body"])
        check(f"{game}: action", status == 200, (status, body))
        if game == "kitchen":
            for _ in range(240):
                status, body = browser.send("GET", routes["get"].format(id=game_id))
                if body.get("status") != "cooking":
                    break
                time.sleep(0.5)
            check(f"{game}: dish finished", body.get("status") in ("served", "refused"), body.get("status"))
        status, body = browser.send("GET", routes["leaderboard"])
        check(f"{game}: leaderboard", status == 200, (status, body))

    for url in [url for url in args.internal.split(",") if url]:
        status, body = Browser(url).send("GET", "/games")
        check(f"internal {url}/games without the secret is refused", status == 403, (status, body))

    status, body = browser.send("POST", config["forgot"]["path"], {config["forgot"]["field"]: email})
    if reset_on:
        check("forgot password", status == 200, (status, body))
    else:   # Player build without an email: the gateway says so instead of pretending to send
        check("forgot password is off", status == 409, (status, body))
    status, body = browser.send("POST", config["logout_path"])
    check("logout", status == 200, (status, body))
    status, body = browser.send("GET", config["me_path"])
    check("me after logout is refused", status == 401, (status, body))

    print(f"{sum(results)}/{len(results)} passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
