# How to run AI Arcade

**All three games are playable: Midnight Mansion, Fridge Wars and Quiz Showdown.** By default they run in fake-model mode, with canned answers from the practice model, so you need no model API key. Every game can also use a real model (Gemini): see [Using a real model](#using-a-real-model). You sign in, pick a game in the arcade, and play. Each game has its own leaderboard.

There are two ways to run the arcade. Pick one; they both use port 3100, so run only one at a time.

| | Option A: Docker (recommended) | Option B: Local, five terminals |
| --- | --- | --- |
| What you install | Docker Desktop only | [uv](https://docs.astral.sh/uv/) (it fetches Python 3.13), Node.js 20.19+, Docker (for Redis) |
| How you start it | One command | Five terminals, one command each |
| Address | [https://arcade.localhost:3100](https://arcade.localhost:3100/) | [http://127.0.0.1:3100](http://127.0.0.1:3100/) |
| HTTPS | Yes, through Caddy | No, plain HTTP on your own computer |
| Accounts stored in | Postgres, in a Docker volume | `arcade.sqlite` in the project folder |
| Use it for | Playing, the HTTPS test, the final demo | Changing code, the gateway's API page, running tests |

Accounts made in one option do not exist in the other, so register again when you switch.

---

## Option A: Run everything with Docker

One command builds and starts eight containers: Caddy (HTTPS), the Nuxt arcade app, the gateway, the three game services, Postgres and Redis. You do not need Python or Node.js on your computer.

### A1. What you need

- **Docker Desktop**, from [docker.com](https://www.docker.com/products/docker-desktop/). The first build downloads about 1 GB of images and needs about 2 GB of free disk space.
- **A browser other than Safari: use Chrome, Edge, Brave or Firefox.** These open `arcade.localhost` directly. Safari cannot open it, because macOS does not resolve `.localhost` names, so Safari shows "can't find the server" even when the arcade is running.
- **A terminal.** The macOS Terminal app, or the terminal in your editor.

### A2. Start Docker Desktop

Docker commands work only while Docker Desktop is running. If it is closed, every command fails with `failed to connect to the docker API at unix:///…/docker.sock`.

1. Open Docker Desktop from Applications, or run:

   ```sh
   open -a Docker
   ```

2. Wait until the whale icon in the menu bar stops animating and Docker Desktop shows **Engine running**. This takes 10 to 60 seconds.
3. Check from the terminal:

   ```sh
   docker info --format '{{.ServerVersion}}'
   ```

   It prints a version number such as `29.9.2`. If it prints the `docker.sock` error, Docker Desktop is still starting: wait and try again.

### A3. Go to the project folder

Every `docker compose` command must run in the folder that contains `docker-compose.yml`. Your terminal prompt shows only the last part of the path, and more than one folder on this Mac is called `AI_Arcade`, so use the full path:

```sh
cd ~/Documents/EEP_GenAI/AI_Arcade
```

Check you are in the right place:

```sh
ls docker-compose.yml
```

It prints `docker-compose.yml`. If it prints `No such file or directory`, you are in the wrong folder, and `docker compose` fails with `no configuration file provided: not found`.

### A4. Create the secrets file `.env` (first time only)

Docker Compose reads three secrets from `.env` in the project folder: `JWT_SECRET` signs sign-in tokens, `INTERNAL_SECRET` lets the gateway talk to the games, and `POSTGRES_PASSWORD` protects the database. The command below adds any of the three that are missing, each a fresh random value, and leaves existing values alone (an empty `NAME=` line counts as missing). It is safe to run more than once.

```sh
touch .env
for name in JWT_SECRET INTERNAL_SECRET POSTGRES_PASSWORD; do
  sed -i '' "/^$name=$/d" .env
  grep -q "^$name=." .env || echo "$name=$(openssl rand -hex 32)" >> .env
done
```

Keep `.env` private and never commit it. It is not copied into any Docker image. Other settings in `.env`, such as `DATABASE_URL` or `SITE_URL`, are for Option B; Docker sets its own.

Do not change `POSTGRES_PASSWORD` after the first start. Postgres keeps the password it was created with, so the gateway would no longer be able to sign in to it. If you must change it, delete the data first (see A8, "Start again with no data").

### A5. Build and start the arcade

```sh
docker compose up -d --build
```

- `--build` builds the arcade's own images from the code in this folder. The first build takes 3 to 5 minutes. Later starts take seconds, and rebuild only what changed.
- `-d` runs the arcade in the background, so you get your terminal back. Without `-d`, the logs of all eight containers stream in the terminal, and **Ctrl+C** stops the arcade.

The last lines show each container starting, ending with:

```
 Container ai-arcade-gateway-1 Healthy
 Container ai-arcade-web-1 Started
 Container ai-arcade-caddy-1 Started
```

Check that everything is up:

```sh
docker compose ps
```

All eight services should be listed with a `STATUS` of `Up`. `db`, `redis` and `gateway` also show `(healthy)`. If the gateway shows `(health: starting)`, wait a few seconds and check again.

### A6. Open the arcade

> **Use Chrome, Edge, Brave or Firefox, not Safari.** Safari cannot open `arcade.localhost`. If Safari is your only browser, `https://127.0.0.1:3100` works as a fallback, but the rest of this guide assumes another browser.

In Chrome, Edge, Brave or Firefox, open **[https://arcade.localhost:3100](https://arcade.localhost:3100/)**. Type the `https://` part and the port `:3100`.

**The first time, the browser blocks the page with "Your connection is not private" (in Chrome: `NET::ERR_CERT_AUTHORITY_INVALID`).** This is the most common reason the arcade seems not to run: the arcade is up, but the browser refuses to show it until you accept or trust the certificate. That is expected. Caddy made the certificate with its own local certificate authority, which your computer does not trust yet. The traffic is still encrypted. You have two choices.

**Choice 1: accept the warning for this site.** Quick, but the browser asks again after it forgets.

- Chrome, Edge or Brave: select **Advanced**, then **Proceed to arcade.localhost (unsafe)**.
- Firefox: select **Advanced…**, then **Accept the Risk and Continue**.

**Choice 2: trust Caddy's certificate once.** No more warnings in Chrome, Edge or Brave. Firefox keeps its own list, so accept the warning there instead.

1. Copy the certificate out of the Caddy container into the project folder:

   ```sh
   docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt ./caddy-root.crt
   ```

2. Add it to the macOS system keychain. This asks for your Mac password:

   ```sh
   sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain ./caddy-root.crt
   ```

3. Quit the browser completely (**Cmd+Q**, not just closing the window), then open it again and go to https://arcade.localhost:3100.

The certificate stays the same until you delete Caddy's data (see A8). `caddy-root.crt` is in `.gitignore`. To remove the trust later, open **Keychain Access**, select **System**, find **Caddy Local Authority** and delete it.

Plain [http://arcade.localhost:3180](http://arcade.localhost:3180/) only redirects to the HTTPS address. After your first HTTPS visit, the browser goes straight to HTTPS on `arcade.localhost` (HSTS). This does not affect other projects on `localhost`.

### A7. Create an account and play

1. The arcade opens on the sign-in page. Select the **Create account** tab, then enter an email, a username and a password of at least 10 characters, twice. Select **Create account and play**. The email is only used to sign in; it does not have to be real.
2. Sign in. You see the arcade: one tile per game, with your rank on each game's board.
3. Select **Play** on a tile. The sections under [Playing the games](#playing-the-games) explain each game.

### A8. Everyday commands

Run these from the project folder, with Docker Desktop running.

| To | Run |
| --- | --- |
| Start the arcade | `docker compose up -d` |
| Start it after changing code | `docker compose up -d --build` |
| See what is running | `docker compose ps` |
| Watch the logs of every container | `docker compose logs -f` (Ctrl+C stops watching, not the arcade) |
| Watch one container | `docker compose logs -f gateway` (or `web`, `caddy`, `mystery`, `kitchen`, `quiz`, `db`, `redis`) |
| Restart one container | `docker compose restart gateway` |
| Stop the arcade, keep all data | `docker compose down` |
| Start again with no data | `docker compose down -v`, then `docker compose up -d --build` |

`docker compose down -v` deletes the Docker volumes: every account, game, leaderboard place, and Caddy's certificate. A new certificate is made at the next start, so trust it again (A6, choice 2).

Quitting Docker Desktop stops the arcade too. It starts again by itself when Docker Desktop starts, because the containers are set to restart unless you stopped them with `docker compose down`.

### A9. How Option A differs from Option B

- **No gateway API page.** Only Caddy is reachable from your computer, so the gateway's `/docs` page and ports 8300 to 8303 are not available. Use Option B to drive the API by hand.
- **No password-reset email.** No mail server runs in Docker, so **Forgot password** accepts the request but no email arrives. Change your password from the **Account** page while signed in instead.
- **Data lives in Docker volumes**, not in the `.sqlite` files in the project folder.
- **Secure cookies.** The sign-in cookies are marked `Secure`, so the browser sends them only over HTTPS.

### A10. Troubleshooting Option A

| You see | Do this |
| --- | --- |
| `failed to connect to the docker API at unix:///…/docker.sock` | Docker Desktop is not running. Start it (A2), wait for **Engine running**, then run the command again. |
| `no configuration file provided: not found` | You are in the wrong folder. Run `cd ~/Documents/EEP_GenAI/AI_Arcade` (A3). |
| `required variable POSTGRES_PASSWORD is missing a value: Set POSTGRES_PASSWORD in .env` (or `JWT_SECRET`, `INTERNAL_SECRET`) | Run the command in A4. |
| `Bind for 127.0.0.1:3100 failed: port is already allocated` | Something else uses port 3100, usually the Option B arcade app. Stop it with Ctrl+C in its terminal, then run `docker compose up -d` again. To find it, run `lsof -i :3100`. |
| Safari says it "can't find the server" `arcade.localhost` | Safari cannot open `.localhost` names. Use Chrome, Edge, Brave or Firefox (A6). |
| Chrome or another browser says "This site can't be reached" | Check the address is `https://arcade.localhost:3100`, with `https` and the port. Then run `docker compose ps` and check that `caddy` is `Up`. |
| "Your connection is not private" or `NET::ERR_CERT_AUTHORITY_INVALID` | The arcade is running; the browser does not trust its certificate yet. Select **Advanced**, then **Proceed**, or trust the certificate once (A6, choice 2). |
| The arcade says "The arcade server is unavailable" | The gateway is down or still starting. Run `docker compose ps`, then `docker compose logs gateway`. |
| `dependency failed to start: container ai-arcade-gateway-1 is unhealthy` | Read `docker compose logs gateway`. If it mentions `password authentication failed`, `POSTGRES_PASSWORD` changed after the first start (A4): run `docker compose down -v`, then start again. |
| A change to the code does not show | Rebuild: `docker compose up -d --build`. Then reload the page. |
| The build fails with `no space left on device` | Free space with `docker system prune`, which deletes stopped containers and unused images, then build again. |

---

## Option B: Run locally without Docker for the app

Use this to change code with fast reloads, to use the gateway's API page, or to run the tests. Only Redis runs in Docker.

### B1. Set up the project

You need [uv](https://docs.astral.sh/uv/) (`brew install uv`), Node.js 20.19 or newer, and Docker Desktop running (for Redis). uv downloads Python 3.13 by itself. Open a terminal in the project folder:

```sh
cd ~/Documents/EEP_GenAI/AI_Arcade
```

Each service has its own virtual environment, so the game frameworks (LangGraph, CrewAI, Google ADK) never fight over versions. Every service folder has a `pyproject.toml` and a `uv.lock` pinned to Python 3.13, and `shared/` is installed into each one as an editable package. Create all four environments:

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

If `.env` already exists, make sure it has the settings above. `SITE_URL` is the arcade app's address: password-reset emails link to it. Generate a fresh value with `openssl rand -hex 32` for any missing secret. `POSTGRES_PASSWORD` is used only by Option A.

Install and build the arcade app once:

```sh
cd web && npm install && npm run build && cd ..
```

### B2. Start Redis and the services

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

If the Option A arcade is running, stop it first with `docker compose down`, because both use port 3100.

### B3. Open the arcade

Go to [127.0.0.1:3100](http://127.0.0.1:3100/). Every page except sign-in, forgot password and reset sends you to the sign-in page until you sign in. After signing in you see the arcade: one tile per game, with your rank on that game's board. Select **Play** on a tile to open the game. The header links to the games, the leaderboards and your account on every page.

The browser only talks to the arcade app. The app forwards a fixed list of `/api/...` paths to the gateway and passes the HttpOnly session cookies through, so page scripts never see them. The gateway's own API page at [127.0.0.1:8300/docs](http://127.0.0.1:8300/docs) still works for debugging, but the arcade app is the way to play.

### B4. Run the tests

The test suite includes full playthroughs of all three games, a leaderboard check across all three, session and account checks, allergy and critic-isolation checks, a scan of every response for secrets, and a service restart test. It uses temporary SQLite files, with Redis and mail mocked, so nothing needs to be running.

```sh
for service in gateway mystery kitchen quiz; do
  uv run --project $service python -m unittest discover -s $service/tests -t . -v
done
uv run --project gateway python -m unittest discover -s shared/tests -t . -v
```

Each service's tests run in that service's own environment. The cross-service tests (accounts, leaderboards, the response scan, and playing each game through the gateway) live in `gateway/tests/` and load the three game services in process on the practice model. So a game service must import its AI framework only when `LLM_PROVIDER` is not `fake`, or the gateway tests cannot load it.

### B5. Troubleshooting Option B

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
| `address already in use` on port 3100 | The Option A arcade is running. Run `docker compose down`. |

### B6. Stop Option B

Press **Ctrl+C** in each server terminal. Stop Redis with `docker stop ai-arcade-redis`. Keep the SQLite files to keep accounts, cases, dishes and shows.

---

## Playing the games

These work the same in both options. The links below use the Option A address. For Option B, replace `https://arcade.localhost:3100` with `http://127.0.0.1:3100`. The API page steps work only in Option B.

Each game screen is drawn from the designs in `design/game-states`. Every game has a **How to play** button in its top corner. It lists the rules and offers a **Practice tutorial**: a short rehearsal that runs in the page only, never calls the server and never changes your real game or score. On a phone or a narrow window, the scene shrinks to a strip at the top and the controls stack under it.

### Midnight Mansion

Open [/games/mystery](https://arcade.localhost:3100/games/mystery). Question the five suspects, search rooms and consult the case files, then accuse a suspect with a weapon. An accusation stays pending until you confirm it: confirming gives a verdict and ends the case, and withdrawing lets you keep investigating. You have 12 questions. Your case is saved, so leaving and coming back resumes it.

To drive the API by hand (Option B), open the [gateway API page](http://127.0.0.1:8300/docs). Use **Try it out**, enter the request body or path parameter, and select **Execute**.

1. **Register** using `POST /auth/register`. If you've already registered this account, skip to sign-in.

   ```json
   {
     "email": "detective@example.com",
     "username": "Detective",
     "password": "clocktower-test-82",
     "password_again": "clocktower-test-82"
   }
   ```

2. **Sign in** using `POST /auth/login`.

   ```json
   {
     "email": "detective@example.com",
     "password": "clocktower-test-82"
   }
   ```

   The gateway sets a session cookie that your browser sends on later requests. Use the same browser tab and address throughout.

3. **Start a case** using `POST /games/mystery/games`. No body is required. Copy the `id` from the response. The response also lists suspects, rooms, and weapons with their IDs.
4. **Take a turn** using `POST /games/mystery/games/{game_id}/action`. Paste your case ID into the `game_id` field and send one JSON body at a time.

   | Action | Example JSON body |
   | --- | --- |
   | Ask a suspect | `{"action":"ask","suspect":"s2","question":"Where were you at eleven?"}` |
   | Search a room | `{"action":"search","room":"r1"}` |
   | Consult the files | `{"action":"files","question":"study clock"}` |
   | Make an accusation | `{"action":"accuse","suspect":"s2","weapon":"w2"}` |
   | Confirm or withdraw | `{"action":"confirm","confirm":true}` or `{"action":"confirm","confirm":false}` |

   The arcade page asks suspects through `POST /games/mystery/games/{game_id}/ask/stream` with `{"suspect":"s2","question":"…"}` instead, so the reply appears word by word. It answers with Server-Sent Events: `token` events with pieces of the reply, then `done` with the whole case (or `error` with a message, leaving the case unchanged).

5. **Resume a case** with `GET /games/mystery/games/{game_id}`. Keep the case ID. If the services restart, sign in again if needed and use the same SQLite files.

Midnight Mansion runs on a LangGraph graph: a router sends each action to its own node, the case is saved after every step (one thread per case, in `mystery.sqlite`), and an accusation pauses the graph until you confirm or withdraw. If the model fails or times out, the suspect "stares blankly", the question is not counted and you can ask again.

### Fridge Wars

Open [/games/kitchen](https://arcade.localhost:3100/games/kitchen). List what is in your fridge, add any allergies and select **Cook my dish**. The kitchen log updates while the dish cooks.

The flow is: the pantry inspector removes anything that is not food, code sets aside anything on your allergy list, the chef cooks, the nutritionist reviews, code checks the recipe for allergens again, and the critic scores it. The critic sees only the finished recipe. A score of 7 or more is served. A lower score sends the dish back to the chef, at most twice. Each game cooks one dish, and you can have one dish cooking at a time.

Through the API page (Option B), use these routes:

| Step | Route | Body |
| --- | --- | --- |
| Start a game | `POST /games/kitchen/games` | None. Copy the `id` |
| Cook | `POST /games/kitchen/games/{game_id}/action` | `{"action":"cook","ingredients":["rice","tomato","spinach"],"allergies":["dairy"]}` |
| Watch progress | `GET /games/kitchen/games/{game_id}` | None. `status` goes from `cooking` to `served`, `refused` or `failed` |

Fridge Wars runs as a CrewAI Flow (`kitchen/flow.py`): `inspect_pantry`, then `cook` (chef, then nutritionist), then `check_and_judge`, which serves, refuses or sends the dish back for a redo. With the practice model the agents are `FakeCrew`; with a real model they are CrewAI agents on Gemini (`CrewAICrew`). Allergies can be written in English or Malay (for example `udang` or `belacan` for shellfish, `susu` for dairy); `santan` (coconut milk) is not dairy. `KITCHEN_STEP_SECONDS` (default `0.6`) slows each step so the progress is visible.

### Quiz Showdown

Open [/games/quiz](https://arcade.localhost:3100/games/quiz). Select **New show**, type a topic or pick one of the suggested ones, and select **Start show**. The practice question writer knows science, geography, history and food. Any other topic gets a mix of those questions. Each show has 5 rounds. Answer each question within 30 seconds to score 10 points. You play against three AI contestants: the rookie, the professor and the joker.

Each round goes like this. The question writer writes a question with four options and marks the right one. Code shuffles the options and keeps the key in a separate column that is never sent to a player. The fact checker, host and three contestants each get their own copy of the question with no key. The host and contestants answer at the same time. Code scores every pick against the key. The server's clock decides whether your answer was in time. A late answer scores nothing. You can answer each round once. If the writer cannot produce a usable question after two rewrites, the round is skipped and the scores stay as they are. A round's answer and everyone's picks appear only after the round closes. The next question then waits, hidden and untimed, until you select **Next round**, so reading the reveal never costs you time. The first question starts as soon as you choose the topic.

Through the API page (Option B), use these routes:

| Step | Route | Body |
| --- | --- | --- |
| Start a show | `POST /games/quiz/games` | None. Copy the `id` |
| Choose the topic | `POST /games/quiz/games/{game_id}/action` | `{"action":"topic","topic":"science"}` |
| Answer | `POST /games/quiz/games/{game_id}/action` | `{"action":"answer","round":1,"choice":2}`. `choice` is 0 to 3, or `null` to pass |
| Start the next round | `POST /games/quiz/games/{game_id}/action` | `{"action":"next","round":2}`. Rounds after the first wait with `current.waiting` set to `true` and no question; this shows the question and starts its 30 seconds. Answering a waiting round returns 409 |
| Resume | `GET /games/quiz/games/{game_id}` | None. `current.seconds_left` shows the time remaining |

With the practice model, Quiz Showdown runs `quiz/panel.py` `FakePanel`. With a real model it runs `quiz/adk_panel.py` `AdkPanel`: Google ADK agents on Gemini, with the host and the three contestants answering at the same time as one ADK Workflow (ADK 2's replacement for `ParallelAgent`).

To look at the agents in the ADK dev UI, with a real model set in `.env` (see below):

```sh
cd quiz && uv run adk web .
```

Open http://127.0.0.1:8000, pick `quiz_agents`, and type a topic. You see one round: the writer, the code step that hides the key, the fact checker, then the host and contestants side by side.

![The Quiz Showdown round in adk web: the writer, the code step that hides the key, the fact checker, then the host and contestants joined](docs/adk-web.jpg)

### Leaderboards

Each game has its own board. It appears at the bottom of the game's screen and on a page of its own: [Midnight Mansion](https://arcade.localhost:3100/games/mystery/leaderboard), [Fridge Wars](https://arcade.localhost:3100/games/kitchen/leaderboard) and [Quiz Showdown](https://arcade.localhost:3100/games/quiz/leaderboard). You must be signed in to see them.

| Board | Ranking |
| --- | --- |
| Midnight Mansion | Most cases solved, then fewest questions used on solved cases |
| Fridge Wars | Highest total critic score for served dishes, then fewest redos |
| Quiz Showdown | Most total points across finished shows, then most shows finished |

Players who tie share a rank. A board shows the top 10 by username and Game ID, never an email. If you are outside the top 10, your own rank is shown below the board.

The gateway records a result only when a game service's own reply shows a finished game. The page cannot send a score, and each finished game counts once. Deleting a player removes their results from every board. Boards are rate-limited to 30 requests a minute per player and cached for 30 seconds, but a newly finished game shows at once. The cache is per gateway process.

To read a board through the API, use `GET /leaderboard/{game}`, where `game` is `mystery`, `kitchen` or `quiz`.

### Accounts and sessions

Signing in sets two HttpOnly cookies: a 15-minute access token, and a refresh token that the browser sends only to the sign-in routes. When the access token expires, the pages swap the refresh token for a new pair, so you stay signed in for up to 7 days. Each refresh token works once. If an old one is used again more than 10 seconds later, the arcade assumes it was copied and signs you out on every device.

Open **Account** in the arcade's header to manage your account. Each change except signing out asks for your current password.

| Action | Route | What happens |
| --- | --- | --- |
| Sign out | `POST /auth/logout` | Ends this browser's session only |
| Sign out everywhere | `POST /auth/logout-all` | Ends every session on every device |
| Change username | `POST /account/username` | Body: `current_password`, `username` |
| Change password | `POST /account/password` | Body: `current_password`, `new_password`, `new_password_again`. Other devices are signed out |
| Delete account | `POST /account/delete` | Body: `password`. Deletes your games in all three services, your leaderboard places and your account. If a game service is down, the account is kept and you can try again. A game service that already deleted your games stays deleted |

## Using a real model

Midnight Mansion can use Gemini through LangChain, Fridge Wars through CrewAI, and Quiz Showdown through Google ADK. In Docker, Fridge Wars stays on the practice crew until each service gets its own image (CrewAI's Gemini client needs a different version of Google's library than the other games); run it with Option B to cook with the real model. Add these lines to `.env` (never commit it):

```sh
LLM_PROVIDER=gemini
LLM_MODEL=gemini-2.5-flash
LLM_API_KEY=your-key-here
```

Restart the game services (Option B) or run `docker compose up -d --build` (Option A). Set `LLM_PROVIDER=fake` again, or remove it, to go back to the free practice model. The tests always use the practice model.

## More

- [HARNESS.md](HARNESS.md) explains how each game keeps the model in check, with the test that proves each point.
- [SECURITY.md](SECURITY.md) explains how Option A keeps traffic private, with the HTTP versus HTTPS capture and the audit results.
