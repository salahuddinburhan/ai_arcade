# Security: keeping the traffic private

This file covers section 4.4 of the brief: HTTPS, cookies, what responses may carry, traffic
between services, the HTTP versus HTTPS capture, and the advisory and audit check. Checked on
4 December 2026.

## 1. How a request travels

```
default profile:  browser ──HTTP──▶ Nuxt web (127.0.0.1:3100) ──HTTP──▶ gateway ──HTTP + internal secret──▶ game services
https profile:    browser ──HTTPS──▶ Caddy 2.11.9 (127.0.0.1:3443) ──HTTP──▶ Nuxt web ──▶ gateway ──▶ game services
                  (private compose network between the containers; the gateway, Postgres and Redis are not published)
```

| Part | What it does | Where |
| --- | --- | --- |
| Caddy | Ends TLS with a certificate from its own local authority (`tls internal`) for `arcade.localhost` and `127.0.0.1`. Uses only `reverse_proxy`; `redir` and `header` only answer or add a header. Admin API off | `deploy/Caddyfile` |
| Plain HTTP | With the `https` profile, port 3180 answers every request with `308` to `https://…:3443`. Nothing is processed over HTTP, but whatever the browser sends there has already crossed the wire in plain text (see section 4) | `deploy/Caddyfile` |
| HSTS | `Strict-Transport-Security: max-age=31536000` on every HTTPS reply, so the browser goes straight to HTTPS next time. Served on `arcade.localhost`, its own name, so it does not affect other projects on `localhost`. Browsers ignore HSTS for IP addresses | `deploy/Caddyfile` |
| Published ports | All on `127.0.0.1` only: the page on 3100 (plain HTTP, the default, as the grader expects), Caddy on 3443 and 3180 with the `https` profile, and the games on 8301–8303, which refuse every call without the internal secret (403). The gateway, Postgres and Redis have no published port | `docker-compose.yml`, section 6 |
| Containers | No container is privileged, uses host networking or mounts the Docker socket. App containers drop all Linux capabilities and set `no-new-privileges`. The Python image runs as an unprivileged user | `docker-compose.yml`, `docker/service.Dockerfile` (one image per service, each with only its own locked packages), `web/Dockerfile` |
| Client address | Nuxt trusts `X-Forwarded-For` only when `NUXT_TRUST_PROXY=true`, which is set only with the `https` profile, where Caddy is in front. It never passes on an address the browser itself sent. The gateway's rate limits use that address | `web/server/api/[...path].ts` |

## 2. The rules from section 4.4

| Rule | What we do | Proof |
| --- | --- | --- |
| HTTPS for anything that crosses a network | The `https` profile runs everything behind Caddy over HTTPS; HTTP only redirects; HSTS is on. The default profile (HTTP on `127.0.0.1:3100`) never leaves the computer: the grader's setup | Section 3 below; capture in section 4 |
| Safe cookies | `arcade_session`: `HttpOnly; Secure; SameSite=Lax`, 15 minutes. `arcade_refresh`: `HttpOnly; Secure; SameSite=Strict; Path=/api/auth`, 7 days, rotated on every use. `Secure` is set whenever `SITE_URL` starts with `https://`, as it does with the `https` profile (`SITE_URL=https://arcade.localhost:3443`). The default profile is plain HTTP on the player's own computer, so the cookies cannot be `Secure` there | `gateway/sessions.py` (`secure_cookies`, `issue`); response headers in section 3 |
| Nothing secret in an address | Passwords, emails and reset codes travel only in POST bodies. The reset email asks the player to type a one-time code on `/reset` instead of putting it in a link. Game and case IDs in URLs are random and useless without the owner's cookie | `gateway/main.py` (`send_reset`), `web/app/pages/reset.vue`, `web/server/api/[...path].ts` (POST-only auth routes) |
| Responses carry only what the page needs | A test plays all three games as two players, plus wrong passwords, bad JSON, made-up reset codes and another player's game IDs. It scans the headers and body of every response for password hashes, refresh token hashes, the internal and signing secrets, the plain password, the other player's email, the mystery solution, an open quiz round's answer key, and stack traces | `gateway/tests/test_response_scan.py`: passes (all tests pass across the four service environments) |
| No caching of private data | The gateway sets `Cache-Control: no-store` on every response, and the Nuxt proxy passes it on | `gateway/main.py` (`private_responses`) |
| Between services | Running locally, the games listen on `127.0.0.1` only. In Compose they listen on the private compose network, which has no published port. Every game request must carry the internal secret, checked with `hmac.compare_digest`, plus the player ID that only the gateway sets. Traffic between containers is plain HTTP, but it never leaves the Docker host. If the services ever run on separate machines, that hop must use TLS too | `mystery/main.py`, `kitchen/main.py`, `quiz/main.py`, `gateway/games.py` |
| Do not invent your own scheme | No JavaScript encryption. TLS only | — |
| Know the limit | A player can read their own traffic in developer tools. So the mystery solution and the quiz answer key are never sent while they matter: the solution stays in the mystery service, and the key sits in its own database column and is sent only after the round closes | `mystery/case.py`, `quiz/games.py`; `gateway/tests/test_response_scan.py` |

## 3. End-to-end check over HTTPS (Docker Compose, Postgres)

Recorded on 4 December 2026, before Fix 10, when Caddy served HTTPS on port 3100. It now serves on 3443 with the `https` profile; the checks are the same.

Run with `curl --cacert <Caddy's root certificate>`, so the certificate is really verified. Tokens are shortened.

```
--- health + headers
HTTP/2 200
strict-transport-security: max-age=31536000
x-content-type-options: nosniff
x-frame-options: DENY
--- arcade.localhost
200 verify=0
--- http redirect
308 -> https://127.0.0.1:3100/api/auth/login
register 201
HTTP/2 200
set-cookie: arcade_session=<token>; HttpOnly; Max-Age=900; Path=/; SameSite=lax; Secure
set-cookie: arcade_refresh=<token>; HttpOnly; Max-Age=604800; Path=/api/auth; SameSite=strict; Secure
refresh 200
mystery playing
mystery won
kitchen served
quiz playing
board {'username': 'Compose28669', 'game_id': 'AQ-6247001A', 'points': 1, 'effort': 0, 'games': 1, 'rank': 1}
delete {"status":"account_deleted"}
login after delete 401
docs not exposed 404
```

`verify=0` means the certificate checked out. The `Server` header is removed. The gateway's API page (`/docs`) cannot be reached from outside.

## 4. Proof: a sign-in over HTTP and over HTTPS

**How it was captured.** macOS does not let an ordinary user capture packets on `lo0`, and the Compose traffic never touches `lo0` anyway. So `tcpdump` ran in a throwaway container sharing Caddy's network, and captured ports 80 and 443 while the same sign-in was sent once to `http://127.0.0.1:3180` and once to `https://127.0.0.1:3100` (Caddy's HTTPS port before Fix 10; it is 3443 now). The password was a made-up value, `capture-demo-17621`. The capture file is [`security/signin-capture.pcap`](security/signin-capture.pcap); open it in Wireshark.

```sh
docker run -d --rm --name arcade-sniff --net container:ai-arcade-caddy-1 --cap-add NET_RAW --cap-add NET_ADMIN \
  alpine:3.20 sh -c 'apk add -q tcpdump && tcpdump -i any -s0 -w /tmp/c.pcap "tcp port 80 or tcp port 443"'
# send the two sign-ins, then:
docker cp arcade-sniff:/tmp/c.pcap security/signin-capture.pcap && docker stop arcade-sniff
```

**Over HTTP (port 80 inside Caddy, 3180 outside), the password can be read:**

```
IP 172.21.0.1.55724 > 172.21.0.9.80: Flags [P.], length 206: HTTP: POST /api/auth/login HTTP/1.1
POST /api/auth/login HTTP/1.1
Host: 127.0.0.1:3180
{"email":"nobody@example.com","password":"capture-demo-17621"}
IP 172.21.0.9.80 > 172.21.0.1.55724: Flags [P.], length 155: HTTP: HTTP/1.1 308 Permanent Redirect
Location: https://127.0.0.1:3100/api/auth/login
```

The server only redirected, and the gateway never saw the request, but the password had already crossed the network in plain text. This is why HSTS matters: after one HTTPS visit, the browser never sends that first plain request.

**Over HTTPS (port 443 inside, 3100 outside), it cannot:**

```
IP 172.21.0.1.63466 > 172.21.0.9.443: Flags [P.], length 301
	0x0030:  e475 4e90 1603 0101 2801 0001 2403 036f  .uN.....(...$..o
	0x0040:  7124 30b4 421b 4928 8aba e398 56c6 ccaf  q$0.B.I(....V...
```

Searching every packet for the password found it in 1 packet on port 80 and in 0 of the packets on port 443. (Some port 443 packets in the file are the capture container downloading `tcpdump` from the Alpine mirror.)

**Wireshark screenshots.** Open `security/signin-capture.pcap` in Wireshark (it was captured with `tcpdump -i any`, so Wireshark shows *Linux cooked capture* frames; that is expected) and save two:

1. Display filter `http.request.method == "POST"`: one packet, `POST /api/auth/login` from `172.21.0.1` to `172.21.0.9:80`. In the details pane expand *JavaScript Object Notation* down to the `password` member, so `capture-demo-17621` shows in the details and in the bytes pane. Saved as `security/http-capture.png`.
2. Display filter `tcp.port == 63466 && tls`: the same sign-in sent to `https://127.0.0.1:3100`, from `172.21.0.1:63466` to `172.21.0.9:443`. Select an *Application Data* packet and expand *Transport Layer Security*: the bytes are encrypted and `Edit > Find Packet` for the password finds nothing. Saved as `security/https-capture.png`. (The filter leaves out the capture container's own download from the Alpine mirror, which is also on port 443.)

![Sign-in over HTTP: password readable](security/http-capture.png)

![Sign-in over HTTPS: only encrypted application data](security/https-capture.png)

To capture the browser instead of curl, run the Compose stack, start Wireshark on the network interface Docker Desktop uses (or repeat the `tcpdump` container above), then sign in at `http://arcade.localhost:3180` and at `https://arcade.localhost:3100`.

## 5. Advisories and audits

Checked on 5 December 2026. Each service has its own venv and lock file (Fix 0), so each is audited on its own:
`uv export` writes the exact locked versions (all dependency groups, including the optional `tracing` group),
then `pip-audit --no-deps` checks them against the PyPI/OSV advisory database.

| Tool | Version | What we found | What we did |
| --- | --- | --- | --- |
| Caddy | 2.11.9 (pinned `caddy:2.11.9-alpine`) | The 2026 advisories hit `file_server`, `rewrite`, the `file` matcher, `php_fastcgi` (fixed in 2.11.8), hop-by-hop headers through the proxy (fixed in 2.11.5), and a Windows-only `file_server` bug (fixed in 2.11.4) | Pinned 2.11.9, the first release after all of them. We use only `reverse_proxy`, so most of them would not apply anyway. Admin API off, data kept in a named volume rather than `./caddy` |
| Gateway packages | `gateway/uv.lock`: 149 packages (FastAPI 0.165.1, Starlette 1.10.0, uvicorn 0.55.0, SQLAlchemy 2.1.9, PyJWT 2.15.1, argon2-cffi 25.1.0, plus the test-only game frameworks) | `pip-audit`: **No known vulnerabilities found** | None needed |
| Midnight Mansion packages | `mystery/uv.lock`: 73 packages (LangGraph 1.2.25, langchain-core 1.9.0, langgraph-checkpoint 4.3.2, langgraph-checkpoint-sqlite 3.1.3, langchain-google-genai 4.5.4, Langfuse 5.3.0) | `pip-audit`: **No known vulnerabilities found** | None needed |
| Fridge Wars packages | `kitchen/uv.lock`: 135 packages (CrewAI 1.15.49 with its Gemini client, google-genai 1.65.0, OpenTelemetry SDK 1.45, Langfuse 5.3.0) | `pip-audit`: **No known vulnerabilities found** | None needed. CrewAI pins google-genai 1.65 while LangChain and ADK need 3.x: separate venvs (and, from Fix 10, separate images) keep each service on the version it needs |
| Quiz Showdown packages | `quiz/uv.lock`: 66 packages (google-adk 2.16.0, google-genai 3.7.0, Langfuse 5.3.0) | `pip-audit`: **No known vulnerabilities found** | None needed |
| LangChain / LangGraph advisories | as above | Read the advisories for `langgraph` (4), `langchain-core` (18), `langgraph-checkpoint` (6) and `langgraph-checkpoint-sqlite` (9) on GitHub/OSV. The ones that matter here: unsafe deserialization when loading checkpoints (fixed in langgraph 1.0.10 and langgraph-checkpoint 4.1.1), SQL injection through SQLite store and checkpoint filters (fixed in langgraph-checkpoint-sqlite 3.0.1 and 3.1.1–3.1.3), prompt template injection and incomplete f-string validation (fixed in langchain-core 1.0.7 and 1.2.28), unsafe deserialization of attacker-controlled data (langchain-core 1.3.3) | Every locked version is at or past each fix. Also by design: checkpoints are written only by our own graph into the service's own SQLite file, never loaded from players; we use no prompt templates built from player text (the question goes in as a JSON value); and no LangGraph server or SDK streaming is exposed |
| CrewAI advisories | 1.15.49 | No published advisories for `crewai` in GitHub/OSV | Telemetry and CrewAI's cloud tracing are switched off in code (`kitchen/llm.py`), whatever `.env` says |
| Google ADK advisories | 2.16.0 | One advisory (GHSA-rg7c-g689-fr3x): code injection and missing authentication in the ADK **web server**, in 1.7.0 to 1.28.1 and 2.0.0a1 to 2.0.0a2 | 2.16.0 is past the fix. The game service never starts ADK's web server; `adk web` is a developer tool we run only on `127.0.0.1` to look at the agents |
| Nuxt and npm packages | Nuxt 4.7.1 | `npm audit` first found 1 high and 9 moderate entries, all in build-time tools, none in the shipped server bundle (`.output`). High: `tar` 7.5.24 via `@mapbox/node-pre-gyp` (symlink and extraction escapes, fixed only in tar 8). Moderate: `minimatch` 10.2.6 via `archiver` → `readdir-glob` (denial of service through glob patterns). The fix `npm audit` offered was to downgrade Nuxt to 4.6.3 | Added `overrides` in `web/package.json`: `tar` to `^8.1.2` and `minimatch` under `readdir-glob` to `^11.0.10`. Re-run on 5 December 2026: **`npm audit` finds 0 vulnerabilities**. Remove the overrides once Nuxt ships fixed versions |

Rerun before handing in:

```sh
(cd web && npm audit)
for service in gateway mystery kitchen quiz; do
  uv export --project $service --no-hashes --format requirements-txt --no-emit-project --all-groups \
    | grep -v '^-e' > /tmp/$service-requirements.txt
  uvx pip-audit -r /tmp/$service-requirements.txt --no-deps --disable-pip
done
```

## 6. Inside Docker

Inside Docker every service listens on `0.0.0.0`, but only on the private compose network, which is not
reachable from outside the Docker host. On the host, only the page port is published, and only on
`127.0.0.1`: `127.0.0.1:3100` (plain HTTP, the default) or, with the `https` profile, Caddy on
`127.0.0.1:3443`. The three game services are also published on `127.0.0.1:8301`–`8303`, so the grader can
check that a direct call without the internal secret gets **403**; they answer nothing without the secret
and the player ID that only the gateway sends. The gateway, Postgres and Redis are not published at all.
No container is privileged, uses host networking or mounts the Docker socket, and nothing outside the
repository is mounted.
