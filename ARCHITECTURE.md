# Architecture

How the AI Arcade fits together: the parts, the path of one click, every endpoint, and what happens
when something goes wrong. To run it, see [`README.md`](README.md) (players) and
[`DEVELOPING.md`](DEVELOPING.md) (developers).

## The parts

```
                         Browser (the only thing the player touches)
                                     │  https://arcade.localhost:3443  (https profile)
                                     │  http://localhost:3100          (default)
                                     ▼
                         ┌─────────────────────────┐
     https profile only  │ Caddy  (TLS, HSTS,      │  deploy/Caddyfile
                         │ HTTP → HTTPS redirect)  │
                         └────────────┬────────────┘
                                      ▼
                         ┌─────────────────────────┐
                         │ Nuxt app  (web/)        │  pages + server/api/[...path].ts
                         │ allow-list proxy,       │  makes the request ID for each click
                         │ HttpOnly cookies        │
                         └────────────┬────────────┘
                                      │ /api/<path> → gateway/<path>
                                      ▼
   ┌────────┐            ┌─────────────────────────┐            ┌──────────────┐
   │ Redis  │◄──────────►│ Gateway  (gateway/)     │◄──────────►│ Postgres     │
   │ rate   │ limits,    │ accounts, JWT, limits,  │ accounts,  │ (SQLite in   │
   │ limits │ daily      │ leaderboards, forwards  │ sessions,  │ the Player   │
   └────────┘ budget     │ to the games            │ boards     │ build)       │
                         └──┬──────────┬────────┬──┘            └──────────────┘
          player ID +       │          │        │       internal network only:
          internal secret   ▼          ▼        ▼       a call without the secret is 403
              ┌──────────────┐ ┌────────────┐ ┌──────────────┐
              │ mystery/     │ │ kitchen/   │ │ quiz/        │
              │ Midnight     │ │ Fridge     │ │ Quiz         │
              │ Mansion      │ │ Wars       │ │ Showdown     │
              │ LangGraph    │ │ CrewAI     │ │ Google ADK   │
              │ SQLite       │ │ SQLite     │ │ SQLite       │
              └──────┬───────┘ └─────┬──────┘ └──────┬───────┘
                     └───────────────┼───────────────┘
                                     ▼
                          The model (Gemini, or the fake model)
                     every call → data/calls/<game>.jsonl + a model_call log line
                     optional: full prompts → self-hosted Langfuse (TRACING_ENABLED=true)
```

Each Python service has its own `pyproject.toml`, `uv.lock` and virtual environment, and its own Docker
image (`docker/service.Dockerfile`). The game services trust only the gateway: every route except
`/health` needs the `X-Internal-Secret` header, and their ports are published on `127.0.0.1` only.

## One click, start to finish

Example: the player asks a suspect a question in Midnight Mansion.

1. **Browser → Nuxt.** The page calls `POST /api/games/mystery/games/<id>/action`. The browser sends the
   `arcade_session` cookie automatically. It is HttpOnly, so no page script can read it.
2. **Nuxt `server/api/[...path].ts`.** The path must match the allow-list (a fixed set of regular
   expressions); anything else is a 404 and never reaches the gateway. Nuxt makes a request ID
   (`req_` + 32 hex characters), sets `X-Forwarded-For` from the socket (or from Caddy when
   `NUXT_TRUST_PROXY=true`), passes the cookie through, and forwards the call to the gateway with a 65-second
   timeout (90 seconds for the streamed answer).
3. **Gateway: who is this?** `current_player` reads the cookie, checks the JWT's signature, expiry and
   session ID, and loads the player. A bad or expired token is a 401 (`auth_failed` in the log); the page
   then tries `/api/auth/refresh` once and otherwise goes to the sign-in page.
4. **Gateway: may they?** `RateLimiter.take("action", player)` is a sliding window in Redis
   (30 actions a minute). For a model action, `DailyBudget.check` makes sure the player is under
   `DAILY_TOKEN_BUDGET` for today.
5. **Gateway → game.** `forward()` sends the move to the game service with `X-Internal-Secret`, `X-Player-ID`
   and `X-Request-ID`, and waits up to 60 seconds.
6. **Game.** The service checks the secret (403 without it), checks the player owns the game (404
   otherwise), validates the move (422), runs its framework step and calls the model. The recorder writes
   one row per model call with tokens, latency, cost and the same request ID, and returns the tokens used
   in a response header.
7. **Back.** The gateway adds those tokens to the player's daily budget, records a finished game on the
   leaderboard, and returns the reply with `Cache-Control: no-store` and `X-Request-Id`. Nuxt passes back
   only `content-type`, `retry-after`, `cache-control`, `x-request-id` and the cookies, and the page shows
   the result.

Every service writes one JSON log line for the click with the same request ID, so
`grep req_<id> logs/*.log` shows the whole path (see `PRODUCTION.md`, section 9.3).

## Endpoints

### What the browser can call (Nuxt `/api/...`, forwarded to the gateway)

| Method | Path | What it does | Sign-in |
|---|---|---|---|
| GET | `/api/health` | the gateway is up | no |
| POST | `/api/auth/register` | create an account (email, username, password twice) | no |
| POST | `/api/auth/login` | sign in; sets `arcade_session` (15 min) and `arcade_refresh` (7 days) | no |
| POST | `/api/auth/refresh` | new session cookie from the refresh cookie | refresh cookie |
| POST | `/api/auth/logout` | end this session | yes |
| POST | `/api/auth/logout-all` | end every session of this player | yes |
| POST | `/api/auth/forgot` | email a reset link (same answer whether or not the email exists) | no |
| POST | `/api/auth/reset` | set a new password with the emailed token | no |
| GET | `/api/me` | the player's Game ID and username (never the email) | yes |
| POST | `/api/account/password` | change password (needs the current one) | yes |
| POST | `/api/account/username` | change username | yes |
| POST | `/api/account/delete` | delete the account (needs the password) | yes |
| GET | `/api/leaderboard/{mystery\|kitchen\|quiz}` | top players and the player's own rank | yes |
| POST | `/api/games/{game}/games` | start a new game | yes |
| GET | `/api/games/{game}/games/{id}` | read the game (also the kitchen's progress poll) | yes, own game |
| POST | `/api/games/{game}/games/{id}/action` | one move (ask, search, accuse, confirm; cook; topic, next, answer) | yes, own game |
| POST | `/api/games/mystery/games/{id}/ask/stream` | a suspect's answer, streamed word by word (Server-Sent Events) | yes, own game |

The gateway's own paths are the same without `/api`. The gateway serves no pages: `/` is a 404.

### Internal: gateway → game services (never published to players)

| Method | Path | What it does |
|---|---|---|
| GET | `/health` | the service is up (no secret; used by Docker's healthcheck) |
| GET | `/games` | the calling player's game IDs |
| POST | `/games` | new game for `X-Player-ID` |
| GET | `/games/{id}` | the game's public view (no solution, no quiz key) |
| POST | `/games/{id}/action` | one move |
| POST | `/games/{id}/ask/stream` | mystery only: streamed answer |

Every internal route except `/health` answers 403 without the right `X-Internal-Secret`. The ports are
in `arcade.json` (`internal_urls`), so a grader can check that.

## When something goes wrong

Every failure leaves the game exactly as it was before the click, and the player sees a short message,
never a stack trace.

| What happens | Where it is caught | Status | What the player sees |
|---|---|---|---|
| Too many requests (login, sign-up, actions, polls, new games) | `gateway/limits.py`, Redis sliding window | 429 + `Retry-After` | "Too many requests. Please wait a moment. Try again in N seconds." (the page adds the seconds from `Retry-After`) |
| Daily token budget used up | `DailyBudget.check` | 429 + `Retry-After` (seconds to UTC midnight) | "Daily limit reached. Come back tomorrow. Try again in N seconds." |
| Model slow or failing (mystery) | `mystery/llm.py` raises `ModelError` after a 30 s timeout and one retry; the graph saved nothing | 503 | "The suspect stares blankly. Try again." The question was not counted |
| Model slow or failing (kitchen) | the background job catches `ModelError` | 200 on the poll, status `failed` | "… Nothing was served." The order is kept and a **Try again** button sends it again |
| Model slow or failing (quiz) | `write_question` tries again (up to 3 tries); a contestant that fails gives no answer | 200 | The round is marked skipped and the next one starts; a silent contestant scores nothing that round |
| Game service takes over 60 s | `gateway/games.py` `forward()` | 504 | "Midnight Mansion took too long to respond." |
| Game service not running | `forward()` cannot connect | 503 | "Fridge Wars is unavailable." |
| Gateway not running | Nuxt proxy cannot connect | 503 | "The arcade server is unavailable. Try again in a moment." |
| Wrong or expired session | gateway JWT check | 401 | the page refreshes the session once; if that fails, the sign-in page |
| Someone else's game, or a made-up ID | the game service owner check | 404 | "Game not found." ("Case not found." in Midnight Mansion) |
| A move that is not allowed now (accuse twice, answer after the round closed) | the game's rules | 409 | e.g. "That round has already closed." |
| Malformed input | Pydantic models in every service | 422 | "Check the game action and try again." (`input_rejected` in the log) |
| An allergen in a finished recipe, a quiz question that fails the fact check | the game's safety step | 200 | the dish is refused, or the question is rewritten (`safety_check_failed` in the log) |
| Anything unexpected in a game service | `refuse_failed()` | 502 | "Quiz Showdown could not complete the request." |
