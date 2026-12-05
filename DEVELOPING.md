# Developing AI Arcade

Everything a developer needs, from an empty folder. Follow it top to bottom, word for word.

## 1. What to install

| Tool | Version | How |
|---|---|---|
| Git | any recent | `xcode-select --install` (macOS) or `sudo apt install git` |
| uv | 0.13 or newer | `curl -LsSf https://astral.sh/uv/install.sh \| sh` (or `brew install uv`); uv downloads **Python 3.13** by itself |
| Node.js | 22 LTS (20.19 or newer works) | from nodejs.org, or `brew install node@22` |
| Docker Desktop | any recent | from docker.com; used for Redis (and for the whole stack) |

Then get the code into an empty folder:

```sh
git clone https://github.com/salahuddinburhan/ai_arcade.git ai_arcade
cd ai_arcade
```

Every command below runs in this `ai_arcade` folder. This setup is for changing code with fast reloads, using the gateway's API page and running the tests; only Redis runs in Docker. (To just run the whole arcade in Docker, see the quick start in `README.md`.)

## 2. Set up

**Quick way (macOS and Linux):** three scripts do sections 2, 3 and 7 for you. `scripts/setup.sh` checks uv, Python 3.13, Node and Docker, makes the four venvs, builds the pages, writes `.env` with fresh secrets (if you have none) and starts PostgreSQL, Redis and Mailpit in Docker (mail shows at [127.0.0.1:8025](http://127.0.0.1:8025)). `scripts/start.sh` starts the five servers in the background (logs in `logs/<service>.out`) and waits until the arcade answers; `scripts/stop.sh` stops them (`--all` also stops the Docker containers). CI runs exactly these three from a clean checkout on every push.

```sh
scripts/setup.sh
scripts/start.sh      # then open http://127.0.0.1:3100
scripts/stop.sh
```

The rest of this section and section 3 do the same by hand, with SQLite instead of PostgreSQL and every server in its own terminal (best when you want fast reloads).

Start Docker Desktop first. Each service has its own virtual environment, so the game frameworks (LangGraph, CrewAI, Google ADK) never fight over versions. Every service folder has a `pyproject.toml` and a `uv.lock` pinned to Python 3.13, and `shared/` is installed into each one as an editable package. Create all four environments:

```sh
for service in gateway mystery kitchen quiz; do (cd $service && uv sync); done
```

This makes `gateway/.venv`, `mystery/.venv`, `kitchen/.venv` and `quiz/.venv`. Run it again after pulling changes to any `pyproject.toml`. Always run the services and tests from the project folder (not from inside a service folder), with `uv run --project <service>`, because the code imports `gateway`, `mystery`, `kitchen`, `quiz` and `shared` as top-level packages.

Create a local `.env` if you do not already have one. The command generates fresh secrets.

```sh
if [ ! -f .env ]; then
  cat > .env <<ENV
LLM_PROVIDER=fake
DATABASE_URL=sqlite:///./arcade.sqlite
REDIS_URL=redis://127.0.0.1:6379/0
JWT_SECRET=$(openssl rand -hex 32)
INTERNAL_SECRET=$(openssl rand -hex 32)
POSTGRES_PASSWORD=$(openssl rand -hex 32)
SITE_URL=http://127.0.0.1:3100
MYSTERY_URL=http://127.0.0.1:8301
MYSTERY_DB_PATH=mystery.sqlite
KITCHEN_URL=http://127.0.0.1:8302
KITCHEN_DB_PATH=kitchen.sqlite
QUIZ_URL=http://127.0.0.1:8303
QUIZ_DB_PATH=quiz.sqlite
ENV
fi
```

If `.env` already exists, make sure it has the settings above. `SITE_URL` is the arcade app's address: password-reset emails link to it. Generate a fresh value with `openssl rand -hex 32` for any missing secret. `POSTGRES_PASSWORD` is used only by Docker.

Install and build the arcade app once:

```sh
cd web && npm install && npm run build && cd ..
```

## 3. Start

Redis handles request limits. The gateway stores accounts in `arcade.sqlite`, Midnight Mansion stores cases in `mystery.sqlite`, Fridge Wars stores dishes in `kitchen.sqlite`, and Quiz Showdown stores shows in `quiz.sqlite`.

```sh
docker run --rm -d --name ai-arcade-redis -p 127.0.0.1:6379:6379 redis:7
```

If Redis is already running at the address in `REDIS_URL`, use that instance.

Open **five terminals** in the project folder. Start each game service in its own terminal, then the gateway, then the arcade app. Leave them all running while you play.

| Terminal | Command |
| --- | --- |
| Midnight Mansion | `uv run --project mystery python -m uvicorn mystery.main:app --host 127.0.0.1 --port 8301 --no-access-log` |
| Fridge Wars | `uv run --project kitchen python -m uvicorn kitchen.main:app --host 127.0.0.1 --port 8302 --no-access-log` |
| Quiz Showdown | `uv run --project quiz python -m uvicorn quiz.main:app --host 127.0.0.1 --port 8303 --no-access-log` |
| Gateway | `uv run --project gateway python -m uvicorn gateway.main:app --host 127.0.0.1 --port 8300 --no-access-log` |
| Arcade app | `cd web && npm start` |

For development, run `cd web && npm run dev` instead of `npm start`: pages reload as you edit them. Set `NUXT_GATEWAY_URL` if the gateway is not at `http://127.0.0.1:8300`.

If the Docker arcade is running, stop it first with `docker compose down`, because both use port 3100.

### Open the arcade

Go to [127.0.0.1:3100](http://127.0.0.1:3100/). Every page except sign-in, forgot password and reset sends you to the sign-in page until you sign in. After signing in you see the arcade: one tile per game, with your rank on that game's board. Select **Play** on a tile to open the game. The header links to the games, the leaderboards and your account on every page.

The browser only talks to the arcade app. The app forwards a fixed list of `/api/...` paths to the gateway and passes the HttpOnly session cookies through, so page scripts never see them. The gateway's own API page at [127.0.0.1:8300/docs](http://127.0.0.1:8300/docs) still works for debugging, but the arcade app is the way to play.

## 4. Test

The test suite includes full playthroughs of all three games, a leaderboard check across all three, session and account checks, allergy and critic-isolation checks, a scan of every response for secrets, and a service restart test. It uses temporary SQLite files, with Redis and mail mocked, so nothing needs to be running.

```sh
for service in gateway mystery kitchen quiz; do
  uv run --project $service python -m unittest discover -s $service/tests -t . -v
done
uv run --project gateway python -m unittest discover -s shared/tests -t . -v
```

Each service's tests run in that service's own environment. The cross-service tests (accounts, leaderboards, the response scan, and playing each game through the gateway) live in `gateway/tests/` and load the three game services in process on the practice model. So a game service must import its AI framework only when `LLM_PROVIDER` is not `fake`, or the gateway tests cannot load it.

## 5. Evaluations and the cost report

```sh
python evals/run.py --model fake           # every game's eval cases; prints PASS/FAIL per game, exit 0 if all pass
python report.py --model fake --runs 3 --yes   # practice cost report into reports/dev/ (needs the services running)
python scripts/check_report.py --dir reports/dev
python scripts/scan_logs.py                # must find nothing
python scripts/self_check.py               # what the grader checks; add --live to attack a running arcade
```

The real report (`python report.py --runs 20 --yes`) and real evals (`--model real`) cost money: run them only
with a real model set in `.env` and a `SPENDING_LIMIT_USD` you are happy with.

**Traces (optional).** To see every prompt and reply, run a local Langfuse, put `TRACING_ENABLED=true` and its
`LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL` in `.env`, and install the extra packages with
`uv sync --project <game> --group tracing` for each game.

## 6. Troubleshooting

| Symptom | What to check |
| --- | --- |
| Docker cannot connect to the engine | Start Docker Desktop and wait until the engine is ready (A2). |
| The arcade says "The arcade server is unavailable" | Check that the gateway is running on port 8300. |
| `401` from a game request | Sign in again and send requests from the same browser at `127.0.0.1:3100` or, on the API page, `127.0.0.1:8300`. On the API page, call `POST /auth/refresh` first if your 15-minute access token has expired. |
| `404` opening a case | Check the case ID and sign in as the account that created it. |
| `429` | Wait the number of seconds in the response's `Retry-After` header. |
| `503` from a game request | Check that the game service is running at the address in `MYSTERY_URL`, `KITCHEN_URL` or `QUIZ_URL`. |
| `409` when cooking | Wait for your other dish to finish, or start a new game: each game cooks one dish. |
| `409` when answering | That round already closed. Reload the show to get the current round. |
| A request fails with a Redis connection error | Check that Redis is running and that `REDIS_URL` points to it. |
| `address already in use` on port 3100 | The Docker arcade is running. Run `docker compose down`. |

## 7. Stop

Press **Ctrl+C** in each server terminal. Stop Redis with `docker stop ai-arcade-redis`. Keep the SQLite files to keep accounts, cases, dishes and shows.

---


## 8. The Player build

The Player build is the same code, frozen for people who only want to play (README, "For players"). Pushing a version tag builds it on GitHub and puts both installers on the Releases page:

```sh
git tag v1.0.0 && git push origin v1.0.0
```

`.github/workflows/release.yml` then, on `windows-latest` and `ubuntu-latest`: freezes each service with **PyInstaller from its own venv** (`player/build.py`), adds the built Nuxt pages and a Node runtime, freezes the launcher, starts the result headless on the practice model and checks `/api/health` (`AIArcade --check --fake`), checks the bundle holds no key, `.env`, database or test accounts (`player/build.py --check`), and builds `AIArcade-Setup.exe` (Inno Setup, `player/windows/AIArcade.iss`) and `ai-arcade_<version>_amd64.deb` (`player/linux/make_deb.sh`).

In player mode the launcher sets: SQLite files in the player's data folder, `REDIS_URL=memory` (rate limits and the daily budget counted in the gateway's memory: one process, so nothing to share; counters restart with the launcher), no tracing, and `PASSWORD_RESET=off` unless the player gave an email and app password (then mail goes through that account, Gmail by default). Internal ports are 38300–38303, the page is on 3100.

To try it from a checkout, without freezing: `python player/launcher.py` (window) or `python player/launcher.py --check --fake`. `AIARCADE_PORT` and `AIARCADE_DATA_DIR` change the page port and data folder, for example to run beside the Docker arcade. To freeze on your own machine: `python player/build.py` (output in `dist/AIArcade`, ignored by git; the Node copied must be a nodejs.org build).

## 9. Folder map

| Folder | What is in it |
|---|---|
| `gateway/` | Accounts, sessions (JWT cookies), rate limits, the daily model budget, leaderboards, and the routes that forward to the games (`games.py`) |
| `mystery/` | Midnight Mansion: the LangGraph graph (`graph.py`), rules and saved cases (`games.py`), prompts, model (`llm.py`), case data |
| `kitchen/` | Fridge Wars: the CrewAI Flow (`flow.py`), the crew (`crew.py`), rules and allergens (`rules.py`), jobs (`games.py`) |
| `quiz/` | Quiz Showdown: the ADK agents (`adk_panel.py`), one round (`flow.py`), rules and scoring, shows (`games.py`) |
| `shared/` | Settings, recorder (model-call rows), structured logs, tracing, input cleaning, eval graders, the gullible test model |
| `web/` | The Nuxt 4 app: pages, composables per game, and the `/api` proxy to the gateway (`server/api/[...path].ts`) |
| `evals/` | `run.py` and the cases per game; results in `evals/results/` |
| `report.py`, `report_lib/`, `reports/` | The cost and latency report |
| `scripts/` | `setup.sh`, `start.sh`, `stop.sh` (Developer build); `self_check.py` (the grader's checks), `check_report.py`, `scan_logs.py`, `arcade_smoke.py` |
| `player/` | The Player build: `launcher.py` (Tkinter window, first-run pop-up), `settings.py` (the player's settings file), `entries/` (one PyInstaller entry per service), `build.py`, the Inno Setup script and the `.deb` packager |
| `.github/` | CI (`workflows/ci.yml`), the release build (`workflows/release.yml`) and the pull request template |
| `docker/`, `docker-compose.yml`, `deploy/` | One image per service, the compose file, the Caddyfile for the `https` profile |
| `*/tests/` | Each service's tests, run in that service's venv |

## 10. How to add a game

1. **Game service:** a new folder (for example `riddle/`) with its own `pyproject.toml` (Python 3.13, `arcade-shared` as an editable path), `main.py` with `install(app, "riddle")`, `/health`, `GET/POST /games`, `GET /games/{id}`, `POST /games/{id}/action` and `DELETE /players/me`, every route but `/health` checking the internal secret. Rules live in code; the model only writes words. Record every model call with `shared.recorder.record`.
2. **Gateway route:** add it to `SERVICES` in `gateway/games.py` and the routes in `gateway/main.py`, with its URL setting (`RIDDLE_URL`).
3. **Nuxt allow-list:** add the game's name to the patterns in `web/server/api/[...path].ts`.
4. **Page:** `web/app/pages/games/riddle.vue`, a composable in `web/app/composables/`, and an entry in `web/app/utils/games.ts`.
5. **Leaderboard:** add its board and ranking rule to `BOARDS` in `gateway/leaderboard.py`.
6. **Eval cases:** `evals/cases/riddle.json` (at least 20: normal, edge and 6 attacks), `riddle/eval_runner.py`, and add it to `GAMES` in `evals/run.py`.
7. **Docker and docs:** a service in `docker-compose.yml` (`SERVICE: riddle`), a scenario in `report_lib/scenarios.py`, a column in `HARNESS.md`, and an entry in `arcade.json`.

## 11. Rules for collaborators

- Get access first: fork the repository, or ask to be added as a collaborator.
- Work on a branch (`git switch -c fix/short-name`); **never push to `main`**. Every change goes in through a pull request. On GitHub, the owner protects `main` (Settings → Rules → Rulesets: require a pull request and the CI `tests` check to pass before merging), and CI (`.github/workflows/ci.yml`) runs the tests, the evals and `scripts/self_check.py --static` on every push and pull request.
- Before opening a pull request, run every service's tests (section 4) and `python evals/run.py --model fake`; both must pass. The pull request template (`.github/pull_request_template.md`) has the checklist.
- **Never commit `.env`** or any key, password, database or log. `git status` before every commit; `.gitignore` covers them, so do not force-add.
- Keep the rules: the model writes words and code decides outcomes; `mystery/data/solution.json` is read only by `judge()` in `mystery/case.py`; the critic never sees the player's text; the quiz key never leaves the server before a round closes.
