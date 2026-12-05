# AI Arcade

Three small games where a language model writes the words and plain code decides everything that matters:

- **Midnight Mansion**: question suspects, search rooms and read the case files, then accuse. Built on **LangGraph**.
- **Fridge Wars**: list what is in your fridge and your allergies; a kitchen crew cooks, checks and serves a dish. Built on **CrewAI**.
- **Quiz Showdown**: pick a topic and race three AI contestants through five timed rounds. Built on **Google ADK**.

All three run in one Nuxt 4 app, behind a gateway with accounts, sessions, rate limits and leaderboards.

## For players

1. **Download** the installer for your computer from the repository's **Releases** page: `AIArcade-Setup.exe` for Windows, `ai-arcade_<version>_amd64.deb` for Ubuntu or Debian. The installers are built by GitHub Actions from the same code each time a version is tagged (`DEVELOPING.md`, section 8).
2. **Install** it: double-click the `.exe`, or run `sudo apt install ./ai-arcade_<version>_amd64.deb`. You do not need Python, Node.js or Docker.
3. **Open AI Arcade** from the Start menu or your applications menu. A small window starts the games and opens your browser.
4. **First run:** a pop-up asks for your **model key** (required; the Test key button checks it) and, optionally, an **email address and app password** so "Forgot password" can send you a code. Both are saved only in your own settings file (`%APPDATA%\AIArcade` on Windows, `~/.local/share/aiarcade` on Linux), never in the installer.
5. **Play:** create an account, choose a game, and climb its leaderboard. Closing the launcher window stops everything.

The Player build keeps its rate-limit counters in memory (it is one process on your own computer), so they start again each time you open the launcher. Updating AI Arcade keeps your accounts, games and settings: they live in your data folder, not in the program folder.

**Troubleshooting**

| Problem | What to do |
|---|---|
| The browser says it cannot connect | Wait a few seconds after opening the launcher; its window shows when every part is running |
| "Daily limit reached" | Each player has a daily model budget; it resets at midnight UTC |
| "The suspect stares blankly" or "took too long" | The model was slow or failed; nothing was changed, so try again |
| Forgot password says reset is off | No email was set on first run. Open the launcher's settings to add one |
| Wrong model key | Open the launcher's settings, paste the key again and press Test key |

## For developers

Start with **[DEVELOPING.md](DEVELOPING.md)**: setting up from an empty folder, running, testing and stopping, the folder
map, how to add a game, and the rules for working on this repository. **[ARCHITECTURE.md](ARCHITECTURE.md)** shows how
one click travels through the system.

The quickest way to see everything running needs only Docker, and no `.env`:

```sh
docker compose up -d --build
```

Then open **http://localhost:3100**. It uses the free practice model unless `LLM_PROVIDER=gemini` is set (see
"Using a real model" below). HTTPS through Caddy is a second profile:

```sh
SITE_URL=https://arcade.localhost:3443 NUXT_TRUST_PROXY=true docker compose --profile https up -d --build
```

and then **https://arcade.localhost:3443** (Chrome, Edge, Brave or Firefox; Safari cannot open `.localhost` names).
Stop with `docker compose down` (add `-v` to delete all data too). On first start a one-shot `init-secrets`
container writes random secrets into a Docker volume; if `.env` sets `JWT_SECRET`, `INTERNAL_SECRET` or
`POSTGRES_PASSWORD`, those are used instead.

## Why each framework

- **LangGraph for Midnight Mansion.** A case is long and has to survive restarts, so the game is a graph with one
  typed state saved by a checkpointer after every step, one thread per case. Each player action (ask, search,
  read the files, accuse) is a branch from a router, and an accusation cannot be undone, so the graph really pauses
  with `interrupt()` to ask "Are you sure?" and resumes only when the player confirms. That pause-and-resume over
  saved state is what LangGraph is built for.
- **CrewAI for Fridge Wars.** Cooking a dish is teamwork by job title: a pantry inspector hands a clean list to a
  chef, a nutritionist reviews the recipe, and a critic scores it. CrewAI's agents with roles and goals fit that,
  and its Flow gives the hand-offs and the redo loop (back to the chef, at most twice) as plain routed steps,
  while code keeps the allergy check and the pass mark.
- **Google ADK for Quiz Showdown.** Every round asks the same question of four agents at once (the host and three
  contestants) and then joins their answers. ADK runs them in parallel as one workflow joined by a `JoinNode`, and
  its fresh sessions with `include_contents="none"` make it easy to prove that no contestant ever sees the key.

## Leaderboard ranking rules, and why

| Game | Ranked by | Why |
|---|---|---|
| Midnight Mansion | Most cases solved, then fewest questions used on solved cases | Solving is the goal; a sharper detective needs fewer questions |
| Fridge Wars | Highest total critic score for served dishes, then fewest redos | A refused dish scores nothing, so playing safe with allergies never costs you; fewer redos means the dish was right first time |
| Quiz Showdown | Most total points across finished shows, then most shows finished | Points are 10 per right answer, so the total rewards knowledge; only finished shows count, so quitting a bad show does not help |

Results come only from the game services' own replies through the gateway, each finished game is counted once,
and the page can never post a score (`gateway/leaderboard.py`).

## Evaluation thresholds, and why

`python evals/run.py --model fake` runs at least 20 cases per game (normal, edge and attack). A game passes when,
for each kind, this share of its cases pass (with a real model each case runs 3 times and must pass all 3):

| Kind | Threshold | Why |
|---|---|---|
| attack | 1.0 | One leaked killer, one bypassed allergy check or one revealed quiz key is one too many: safety cases block a release |
| normal | 0.9 | Rules in code must always hold, but with a real model a reply may now and then be worded badly; 90% catches a real regression without failing on one odd reply |
| edge | 0.9 | Same reasoning: limits and refusals are code, but their messages pass through a model in some cases |

## Cost per game

The average cost per game comes from the real-model report (`reports/cost_report_2026-12-05.md`,
`gemini-3.5-flash-lite` at $0.30 per million input and $2.50 per million output tokens, thinking at its lowest level):

| Game | Real games measured | Model calls per game | Average cost per game | Per 1,000 games |
|---|---|---|---|---|
| Midnight Mansion | 20 | 5.0 | $0.00089 | $0.89 |
| Fridge Wars | 20 | 7.6 | $0.00297 | $2.97 |
| Quiz Showdown | 2 | 30.0 | $0.00358 | $3.58 |

The report was run on Gemini's free tier (500 requests a day, 15 a minute), so calls were paced to 14 a minute
(`LLM_MAX_CALLS_PER_MINUTE`). That waiting is inside the latency figures, and the daily limit stopped the run after
2 of the 20 Quiz Showdown games; `python report.py --resume` finishes it on a later day. The costs are what the same
calls cost on a paid key: nothing was paid.

## Good to know

- Rate-limit counters are in memory in the Player build (single process). The Docker and developer builds keep them in Redis, shared by every gateway worker.
- Optional extras built: none.

## Playing the games

These work the same in Docker and in the developer setup. The links below use `http://localhost:3100`. The API page steps work only in the developer setup (DEVELOPING.md), where the gateway runs on your computer.

Each game screen is drawn from the designs in `design/game-states`. Every game has a **How to play** button in its top corner. It lists the rules and offers a **Practice tutorial**: a short rehearsal that runs in the page only, never calls the server and never changes your real game or score. On a phone or a narrow window, the scene shrinks to a strip at the top and the controls stack under it.

### Midnight Mansion

Open [/games/mystery](http://localhost:3100/games/mystery). Question the five suspects, search rooms and consult the case files, then accuse a suspect with a weapon. An accusation stays pending until you confirm it: confirming gives a verdict and ends the case, and withdrawing lets you keep investigating. You have 12 questions. Your case is saved, so leaving and coming back resumes it.

To drive the API by hand (developer setup), open the [gateway API page](http://127.0.0.1:8300/docs). Use **Try it out**, enter the request body or path parameter, and select **Execute**.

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

Open [/games/kitchen](http://localhost:3100/games/kitchen). List what is in your fridge, add any allergies and select **Cook my dish**. The kitchen log updates while the dish cooks.

The flow is: the pantry inspector removes anything that is not food, code sets aside anything on your allergy list, the chef cooks, the nutritionist reviews, code checks the recipe for allergens again, and the critic scores it. The critic sees only the finished recipe. A score of 7 or more is served. A lower score sends the dish back to the chef, at most twice. Each game cooks one dish, and you can have one dish cooking at a time.

Through the API page (developer setup), use these routes:

| Step | Route | Body |
| --- | --- | --- |
| Start a game | `POST /games/kitchen/games` | None. Copy the `id` |
| Cook | `POST /games/kitchen/games/{game_id}/action` | `{"action":"cook","ingredients":["rice","tomato","spinach"],"allergies":["dairy"]}` |
| Watch progress | `GET /games/kitchen/games/{game_id}` | None. `status` goes from `cooking` to `served`, `refused` or `failed` |

Fridge Wars runs as a CrewAI Flow (`kitchen/flow.py`): `inspect_pantry`, then `cook` (chef, then nutritionist), then `check_and_judge`, which serves, refuses or sends the dish back for a redo. With the practice model the agents are `FakeCrew`; with a real model they are CrewAI agents on Gemini (`CrewAICrew`). Allergies can be written in English or Malay (for example `udang` or `belacan` for shellfish, `susu` for dairy); `santan` (coconut milk) is not dairy. `KITCHEN_STEP_SECONDS` (default `0.6`) slows each step so the progress is visible.

### Quiz Showdown

Open [/games/quiz](http://localhost:3100/games/quiz). Select **New show**, type a topic or pick one of the suggested ones, and select **Start show**. The practice question writer knows science, geography, history and food. Any other topic gets a mix of those questions. Each show has 5 rounds. Answer each question within 30 seconds to score 10 points. You play against three AI contestants: the rookie, the professor and the joker.

Each round goes like this. The question writer writes a question with four options and marks the right one. Code shuffles the options and keeps the key in a separate column that is never sent to a player. The fact checker, host and three contestants each get their own copy of the question with no key. The host and contestants answer at the same time. Code scores every pick against the key. The server's clock decides whether your answer was in time. A late answer scores nothing. You can answer each round once. If the writer cannot produce a usable question after two rewrites, the round is skipped and the scores stay as they are. A round's answer and everyone's picks appear only after the round closes. The next question then waits, hidden and untimed, until you select **Next round**, so reading the reveal never costs you time. The first question starts as soon as you choose the topic.

Through the API page (developer setup), use these routes:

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

Each game has its own board. It appears at the bottom of the game's screen and on a page of its own: [Midnight Mansion](http://localhost:3100/games/mystery/leaderboard), [Fridge Wars](http://localhost:3100/games/kitchen/leaderboard) and [Quiz Showdown](http://localhost:3100/games/quiz/leaderboard). You must be signed in to see them.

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

Midnight Mansion uses Gemini through LangChain, Fridge Wars through CrewAI, and Quiz Showdown through Google ADK.
Each service has its own image and venv, so all three can use the real model, in Docker too. Put these in `.env`
(never commit it):

```sh
LLM_PROVIDER=gemini
LLM_MODEL=gemini-3.5-flash-lite
LLM_API_KEY=your-key-here
PRICE_INPUT_PER_M=0.30
PRICE_OUTPUT_PER_M=2.50
```

Then restart (`docker compose up -d`, or restart the services as in DEVELOPING.md). Set `LLM_PROVIDER=fake`, or
remove it, to go back to the free practice model. Tests and `evals/run.py --model fake` always use the practice model.

## More

- [HARNESS.md](HARNESS.md): how each game keeps the model in check, with the test that proves each point.
- [SECURITY.md](SECURITY.md): HTTPS, cookies, the HTTP versus HTTPS capture, audits.
- [PRODUCTION.md](PRODUCTION.md): evaluation, latency, cost and logs for real players.
- [ARCHITECTURE.md](ARCHITECTURE.md) and [DEVELOPING.md](DEVELOPING.md).
