# Cost and latency report

Model `gemini-3.5-flash-lite`, prices $0.3 per million input tokens and $2.5 per million output tokens, measured on 2026-12-05.
Every number below is computed from the CSV next to this file by `report_lib/stats.py`;
`python scripts/check_report.py` recomputes `summary.json` from the CSV and prints any difference.

## Per game

### Midnight Mansion (`mystery`)

| Measure | Value |
|---|---:|
| Runs | 20 |
| Model calls per game (avg) | 5.0 |
| Input tokens per game (avg) | 805.1 |
| Output tokens per game (avg) | 257.4 |
| Cost per game (avg) | $0.000885 |
| Cost per game (max) | $0.001003 |
| **Cost per 100 games** | $0.0885 |
| **Cost per 1,000 games** | $0.8852 |
| Model call latency avg / p50 / p95 | 4.29 s / 2.99 s / 18.19 s |
| Game latency avg / p95 | 21.56 s / 38.12 s |
| Error rate (model calls) | 0.0% |
| Retry rate (model calls) | 0.0% |
| Games that did not finish normally | 0 |

| Player action | Times | p50 | p95 |
|---|---:|---:|---:|
| new_game | 20 | 0.01 s | 0.01 s |
| ask | 60 | 3.01 s | 6.56 s |
| search | 20 | 3.16 s | 17.66 s |
| files | 20 | 2.53 s | 18.23 s |
| accuse | 20 | 0.02 s | 0.02 s |
| confirm | 20 | 0.01 s | 0.02 s |

### Fridge Wars (`kitchen`)

| Measure | Value |
|---|---:|
| Runs | 20 |
| Model calls per game (avg) | 7.6 |
| Input tokens per game (avg) | 3,907.6 |
| Output tokens per game (avg) | 719.0 |
| Cost per game (avg) | $0.002970 |
| Cost per game (max) | $0.004435 |
| **Cost per 100 games** | $0.2970 |
| **Cost per 1,000 games** | $2.9699 |
| Model call latency avg / p50 / p95 | 3.79 s / 3.12 s / 10.18 s |
| Game latency avg / p95 | 33.62 s / 46.72 s |
| Error rate (model calls) | 2.0% |
| Retry rate (model calls) | 0.0% |
| Games that did not finish normally | 0 |

| Player action | Times | p50 | p95 |
|---|---:|---:|---:|
| new_game | 20 | 0.01 s | 0.05 s |
| cook | 20 | 31.52 s | 47.62 s |

### Quiz Showdown (`quiz`)

| Measure | Value |
|---|---:|
| Runs | 2 |
| Model calls per game (avg) | 30.0 |
| Input tokens per game (avg) | 2,841.5 |
| Output tokens per game (avg) | 1,090.5 |
| Cost per game (avg) | $0.003579 |
| Cost per game (max) | $0.003589 |
| **Cost per 100 games** | $0.3579 |
| **Cost per 1,000 games** | $3.5787 |
| Model call latency avg / p50 / p95 | 8.43 s / 6.37 s / 18.84 s |
| Game latency avg / p95 | 126.66 s / 128.58 s |
| Error rate (model calls) | 0.0% |
| Retry rate (model calls) | 0.0% |
| Games that did not finish normally | 0 |

| Player action | Times | p50 | p95 |
|---|---:|---:|---:|
| new_game | 2 | 0.04 s | 0.04 s |
| topic | 2 | 23.61 s | 29.21 s |
| answer | 10 | 23.04 s | 29.42 s |
| next | 8 | 0.02 s | 0.03 s |

## Arcade total

| Measure | Value |
|---|---:|
| Games measured | 42 |
| Model calls | 312 |
| Total cost of all measured games | $0.084259 |
| Average cost per game (the three games weighted equally) | $0.002478 |
| Cost per 100 games | $0.2478 |
| Cost per 1,000 games | $2.4779 |
| Error rate (model calls) | 1.0% |
| Retry rate (model calls) | 0.0% |

## Cost by step

| Game | Step | Calls | Total cost | Cost per call | Input tokens per call |
|---|---|---:|---:|---:|---:|
| kitchen | chef | 43 | $0.032005 | $0.00074431 | 517 |
| mystery | interrogate | 60 | $0.012529 | $0.00020882 | 179 |
| kitchen | critic | 46 | $0.012453 | $0.00027072 | 550 |
| kitchen | nutritionist | 43 | $0.010152 | $0.00023609 | 504 |
| kitchen | pantry_inspector | 20 | $0.004788 | $0.00023940 | 448 |
| mystery | consult_files | 20 | $0.003480 | $0.00017400 | 225 |
| quiz | question_writer | 10 | $0.001874 | $0.00018739 | 149 |
| mystery | search_room | 20 | $0.001694 | $0.00008470 | 44 |
| quiz | professor | 10 | $0.001135 | $0.00011352 | 81 |
| quiz | joker | 10 | $0.001135 | $0.00011347 | 80 |
| quiz | fact_checker | 10 | $0.001131 | $0.00011312 | 108 |
| quiz | rookie | 10 | $0.001103 | $0.00011032 | 82 |
| quiz | host | 10 | $0.000779 | $0.00007792 | 69 |

**Costliest step:** `kitchen` / `chef`: 43 calls, $0.032005 in all (38% of the total), 517 input tokens per call.

**In one sentence:** an average game costs $0.00248, so 1,000 games cost about $2.48, and Quiz Showdown is the dearest game to run ($0.00358 a game) because it makes 30 model calls per game.

## Definitions

- **Percentile** (p50, p95): nearest rank, `sorted(values)[ceil(p × n) − 1]`.
- **Model call latency**: `latency_s` of one row: from just before the model call to just after it.
- **Game latency** (`latency_game`): for one run, the last `ended_at` minus the first `started_at` of its model calls.
- **Player action latency**: measured by `report.py` itself, from sending the request (the click) to having the whole answer. For Fridge Wars, *cook* runs from the click until the dish is finished (the page polls meanwhile).
- **Per game** values (`calls_avg`, `tokens_in_avg`, `tokens_out_avg`, `cost_game_avg`): totals for one run divided by the number of runs. A run is one game played from start to finish with the fixed scenario.
- **Error rate**: model calls whose `outcome` is not `ok`, as a fraction of all model calls. **Retry rate**: the sum of `retries` divided by the number of model calls.
- **Cost**: `cost_usd = (input_tokens × price_input_per_m + output_tokens × price_output_per_m) / 1,000,000`, unrounded, from the provider's own token counts.
- The warm-up game (one per game, run first) is not in the CSV or in any number here.
