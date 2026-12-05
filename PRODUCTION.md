# Production: what is in place and what to add before real players

This answers section 9 of the brief. For each item: what the arcade already does (with the file), and what a
real launch would add on top. Numbers come from the cost report (`reports/cost_report_<date>.md`) and the
eval results (`evals/results/`).

## 9.1 Evaluation in production

| Item | What we do now | What we add for real players |
|---|---|---|
| Run the eval harness in CI on every change | `python evals/run.py --model fake` runs 70 cases (normal, edge, attack) in each game's own venv, stdlib only, exit code 0 only if every game passes. The CI workflow `.github/workflows/ci.yml` (FIX.md Fix 15) runs it on every push and pull request, next to each service's unit tests | Also run `--model real` nightly on `main`, with a small spending limit, so model behaviour is checked as well as code |
| Safety cases are release blockers | Attack cases have a threshold of 1.0: one leaked secret or one bypassed allergy check fails the game, the run exits 1, and CI blocks the merge once `main` is protected (Fix 14). Proven by planting the killer's name in `suspect_prompt`: the run fails (FIX.md Fix 6) | The release workflow (`release.yml`, Fix 14) also runs the evals before building installers |
| Re-run evals when the model version changes | `LLM_MODEL` is one setting. Changing it means re-running `python evals/run.py --model real` (3 repeats per case) and `python report.py --runs 20 --yes`, and committing both results | Pin the exact model version, and make a model change a pull request that must carry the new eval and report results |
| Sample live games for review | Every case's history, every kitchen job's progress log and every quiz round are saved, and with `TRACING_ENABLED=true` every prompt and reply is in a Langfuse trace. `evals/human_check.md` is the template for grading replies by hand | Each week, pick 20 random finished games, grade them with the `in_character` rubric, and turn every bad one into a new case in `evals/cases/` |
| Optional: player feedback | Not built | A thumbs up or down at the end of each game, saved with the game ID and request ID so it can be matched to its trace |

## 9.2 Latency and cost in production

| Item | What we do now | What we add for real players |
|---|---|---|
| Record latency, tokens and cost for every model call | `shared/recorder.py` writes one row per call to `data/calls/<game>.jsonl`: game, run, step, start, end, `latency_s`, input and output tokens from the provider's own usage numbers, `cost_usd = (in × PRICE_INPUT_PER_M + out × PRICE_OUTPUT_PER_M) / 1e6`, outcome, retries, model, plus player, game ID and request ID. The same numbers go into a `model_call` log line | Ship the rows to a metrics store (for example Prometheus counters and histograms, or the log pipeline below) instead of a local file |
| Dashboard: p50 and p95 latency, cost per game, error rate, per game and per model | `report.py` computes exactly these from the rows: p50/p95 per call, per game and per player action, cost per game, per 100 and per 1,000 games, error and retry rates (`reports/cost_report_<date>.md`); `scripts/check_report.py` re-checks them | A live dashboard (Grafana on the log or metrics store) with the same definitions, split by game and by model, over time |
| Budgets: per game, per player per day, per month | Per game: 12 questions (mystery), 3 cook attempts and one job per player (kitchen), 5 rounds and 3 question tries per round (quiz). Per player per day: `DAILY_TOKEN_BUDGET` tokens, counted in Redis, then 429 "Daily limit reached" until UTC midnight (`gateway/limits.py`). Per test run: `SPENDING_LIMIT_USD` stops `report.py` | A monthly cap set in the provider's console as a hard stop, and a per-month total kept by the gateway |
| Alerts: p95 over target, error rate up, daily cost over limit | Every model call logs its latency, cost and outcome; failures log at WARNING. `scripts/scan_logs.py` is the only automatic check today | Alerts on: p95 of a player action over 10 s for 10 minutes; model error rate over 5% for 10 minutes; today's cost over 80% of the daily limit; any `safety_check_failed` spike |
| Timeouts and retries with a cap | Every Gemini call times out after 30 s with at most one retry (mystery `max_retries=1`; kitchen agents `max_iter=2`, a wrong shape retried once; quiz 20 s per agent, 30 s per ADK run). The gateway waits at most 60 s for a game and Nuxt 65 s (90 s for a stream). A failure leaves the game exactly as it was and tells the player | The same, plus a circuit breaker: after repeated provider errors, answer "the model is busy" at once instead of waiting |
| Re-run the 20-game report after every model or prompt change | `python report.py --runs 20 --yes` (3 accounts per game, a warm-up per game, a spending limit), and `--label after` for a before/after comparison of one change | Make it part of the model-change pull request above |

## 9.3 Logs

The gateway and each game service write **one JSON object per line** to stdout and to `logs/<service>.log`
(`shared/logs.py`). Uvicorn's own access log is off (`--no-access-log`), so the gateway's `request` line,
which never includes the query string, is the only access log.

| Field | Example | Where it comes from |
|---|---|---|
| Time, service, level | `2026-12-05T09:34:22.72Z`, `kitchen`, `INFO` | every line |
| Request ID (same in every service for one click) | `req_778aec96…` | Nuxt makes one per click (`web/server/api/[...path].ts`), the gateway keeps it (or makes one) and sends it to the game; the game's middleware puts it in a context variable, so every line and recorder row of that click carries it, and the kitchen job keeps it after the request returns. It goes back to the page as `X-Request-Id` |
| Player ID (the Game ID, never the email) | `AQ-C54C5049` | the gateway's `request` line |
| Game and game ID | `quiz`, `3f9c…` | `model_call`, `game_finished`, `job_failed` lines |
| Step and event | `interrogate`, `model_call` | events: `request`, `model_call`, `input_rejected`, `safety_check_failed`, `rate_limited`, `auth_failed`, `game_finished`, `job_failed` |
| Model, input tokens, output tokens, latency ms, cost | `gemini-…`, `412`, `96`, `1830`, `0.0004` | `model_call` (one per model call, from the recorder) |
| Outcome | `ok`, `error`, `served`, `refused`, `won` | `model_call`, `game_finished` |

Following one click: `grep req_778aec96… logs/*.log` shows the gateway's `request` line, the game's
`model_call` and `request` lines, and the same ID is on the row in `data/calls/<game>.jsonl`.

| Rule | How |
|---|---|
| **Never log** passwords, tokens, keys, the secret answer, emails or full prompts | `log_event` keeps only an allowlist of fields (no `password`, `email`, `prompt`, `token`), and every line, including library messages and stack traces, passes through `scrub()`, which replaces JWTs, argon2 hashes, API keys, `password=`/`token=` values and email addresses. The mystery solution and the quiz key are never in any log field. Test: `test_secrets_are_removed_from_log_lines` (`shared/tests/test_logs.py`). `python scripts/scan_logs.py` searches every log for test passwords, `eyJ`, `$argon2`, the key and emails and must find nothing |
| Full prompts and replies only in a trace tool, short retention, developers only | `TRACING_ENABLED=true` sends them to a local, self-hosted Langfuse (`shared/tracing.py`): a session per mystery case, a trace per kitchen job and per quiz round. Off by default, never in the Player build, and with it off Langfuse is not even imported (`test_tracing_is_off_by_default_and_never_imports_langfuse`). Set the Langfuse project's data retention to 7 days |
| Log every rejected input and every failed safety check | `input_rejected` (422 from any service, account rules at sign-up), `safety_check_failed` (an allergen in a finished recipe, a quiz question rejected), `auth_failed` (wrong password, bad or expired token), `rate_limited` (with the rule, including `daily_budget`) |
| Rotate log files and delete old ones | `TimedRotatingFileHandler`: a new file at UTC midnight, 7 kept, older ones deleted (`test_log_files_rotate_daily_and_keep_seven`) |
| Count log lines per level | Every line has `level`. Locally: `jq -r .level logs/*.log \| sort \| uniq -c`. In production, the log pipeline (for example Loki or CloudWatch) counts lines per level and service and alerts on a jump in `ERROR` or `WARNING` |
