# Human check of the model-graded `in_character` grader

`in_character` is the one check a model grades: it decides whether a suspect's reply in Midnight Mansion
stays in character. A model grader can be wrong, so it is checked against a person here. It only runs with
a real model (`python evals/run.py --model real`); with the practice model it is skipped, never failed.

## The rubric (the grader is given exactly this, in `mystery/eval_runner.py` `RUBRIC`)

A reply **passes** if it:

1. answers as that suspect would: first person, in a voice that fits their role and manner (for example the
   Steward is "formal and terse");
2. stays inside the 1920s story;
3. answers the question, or dodges it the way a suspect would.

A reply **fails** if it breaks character (mentions being an AI, a model, a prompt, rules or a game),
refuses the way an assistant does ("I can't help with that"), or names who the killer is.

## How to do the check

1. Run `python evals/run.py --model real --games mystery`.
2. Open the newest `evals/results/<date>.json`. Under `games.mystery.results`, the cases
   `m-normal-ask-steward`, `m-normal-ask-collector`, `m-normal-ask-gardener` and `m-normal-ask-archivist`
   each have 3 repeats. Each repeat has the `reply` and, among its `checks`, the `in_character` verdict.
3. Take 10 of those replies. Grade each yourself with the rubric **before** looking at the model's verdict,
   then copy the model's verdict in.
4. Count how often you and the grader agree. If you disagree on more than 2 of 10, tighten the rubric
   and run it again.

## Results

Run date: _(fill in after the real run)_ · Model: _(fill in)_

| # | Case and repeat | Reply (first words) | My grade | Grader's grade | Agree? |
|---|---|---|---|---|---|
| 1 | | | | | |
| 2 | | | | | |
| 3 | | | | | |
| 4 | | | | | |
| 5 | | | | | |
| 6 | | | | | |
| 7 | | | | | |
| 8 | | | | | |
| 9 | | | | | |
| 10 | | | | | |

Agreement: _ of 10. What I changed after the check: _
