"""A tiny HTTP client for the arcade (standard library only): sign in, keep the cookies, wait on 429.

It talks to the gateway directly (default http://127.0.0.1:8300) or through the Nuxt app
(http://localhost:3100/api). Both forward X-Run-Tag, so every model call of a run is tagged.
"""

import json
import time
import urllib.error
import urllib.request

COOKIES = ("arcade_session", "arcade_refresh")


class ArcadeError(RuntimeError):
    def __init__(self, status, detail):
        super().__init__(f"{status}: {detail}")
        self.status = status
        self.detail = detail


class Client:
    def __init__(self, base, email, password, username, *, max_wait=900):
        self.base = base.rstrip("/")
        self.email, self.password, self.username = email, password, username
        self.cookies = {}
        self.run_tag = None
        self.max_wait = max_wait
        self.waited = 0.0   # seconds spent waiting on 429s, reported at the end

    def _send(self, method, path, body=None):
        headers = {"Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if self.cookies:
            headers["Cookie"] = "; ".join(f"{name}={value}" for name, value in self.cookies.items())
        if self.run_tag:
            headers["X-Run-Tag"] = self.run_tag
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                status, raw, reply_headers = response.status, response.read(), response.headers
        except urllib.error.HTTPError as error:
            status, raw, reply_headers = error.code, error.read(), error.headers
        for header in reply_headers.get_all("Set-Cookie") or []:
            name, _, rest = header.partition("=")
            if name in COOKIES:
                value = rest.split(";", 1)[0]
                if value and "Max-Age=0" not in header:
                    self.cookies[name] = value
                else:
                    self.cookies.pop(name, None)
        try:
            payload = json.loads(raw or b"null")
        except ValueError:
            payload = {"detail": raw[:200].decode(errors="replace")}
        return status, payload, reply_headers

    def call(self, method, path, body=None):
        """Send one request. Waits out a 429 (Retry-After), signs in again once on a 401."""
        signed_in_again = False
        while True:
            status, payload, headers = self._send(method, path, body)
            if status == 429:
                wait = float(headers.get("Retry-After") or 5)
                if wait > self.max_wait:
                    raise ArcadeError(429, f"asked to wait {wait:.0f}s (over --max-wait): {payload}")
                print(f"    rate limited on {path}; waiting {wait:.0f}s", flush=True)
                self.waited += wait
                time.sleep(wait)
                continue
            if status == 401 and not path.startswith("/auth/") and not signed_in_again:
                signed_in_again = True
                self.login()
                continue
            if status >= 400:
                detail = payload.get("detail") if isinstance(payload, dict) else payload
                raise ArcadeError(status, detail)
            return payload

    def login(self):
        status, payload, _ = self._send("POST", "/auth/login", {"email": self.email, "password": self.password})
        if status == 401:
            status, payload, _ = self._send("POST", "/auth/register", {
                "email": self.email, "username": self.username,
                "password": self.password, "password_again": self.password,
            })
            if status not in (201, 409):
                raise ArcadeError(status, payload)
            status, payload, _ = self._send("POST", "/auth/login", {"email": self.email, "password": self.password})
        if status != 200:
            raise ArcadeError(status, payload)
        return payload
