## What this changes

<!-- One or two sentences. Link the issue if there is one. -->

## Checklist

- [ ] Worked on a branch, not on `main`
- [ ] Every service's tests pass (`DEVELOPING.md`, section 4)
- [ ] `python evals/run.py --model fake` prints ALL PASS
- [ ] `python scripts/self_check.py --static --skip report` prints ALL PASS
- [ ] No `.env`, key, password, database or log file in the diff (`git status` checked)
- [ ] The rules still hold: the model writes words and code decides outcomes; the solution, the critic's input and the quiz key stay on the server
- [ ] Docs updated if a setting, endpoint or command changed (`README.md`, `DEVELOPING.md`, `ARCHITECTURE.md`, `.env.example`)
