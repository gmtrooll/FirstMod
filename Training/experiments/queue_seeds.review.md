# queue_seeds.sh review record (plan-review skill, queue mode)

## Round 1 (Nov 3 ~03:00; verdict: approve with changes)

Unchanged core: the frozen Navigate's recipe from scratch, 3 seeds x {wp, nowp}, 40M, targeted evaluations at
10/20/40M and the full scorecard at 40M, as docs/Oracle Plan.md v3.

Accepted (each checked against the code before accepting):
- CORRECTION Q-1: a guarded resume restarts train.py's milestone counter at 0 (train.py:192-200; guard.sh moves only
  model.pt, progress.csv, config.json), so model_10M/20M.pt would be overwritten by the wrong models. Fixed: train.py
  `--steps-done N` (milestones named by total steps), passed by guarded_train.
- CORRECTION Q-2: one failed guarded_train skipped the arm (`continue`), unlike the pre-registration. Fixed: two
  attempts per arm from scratch; a seed failing twice (either arm) is replaced by the next spare (24, 25, ...), logged;
  the pre-registration's wording now matches the code.
- CORRECTION Q-3: no build pin in a ~35 h queue while E2 C# work goes on. Fixed: `pinned` (the 2026-11-02 09:39 tmod)
  before every training run and every arm's evaluations.
- DETAIL Q-4: the pre-registration fixed: threshold 1.0 point (twice the ~0.5-point run-to-run spread, Navigate
  Progress.md:359), episode-weighted pooling, a symmetric "waypoint hurts" outcome; FROZEN filled in at the air2
  decision, and the queue checks the pre-registration names it.
- DETAIL Q-6: evaluations and chasm runs with results are skipped on a rerun.
- DETAIL Q-7: the full scorecard's differences from air2's and the duplicate gear evaluations stated in the
  pre-registration.
- DETAIL Q-8: the queue waits for "done air2" in queue.log (same ports).
- DETAIL Q-5: recipe.py checked (77 tokens vs train.py's flags; nowp carries no route information): no change.

Status: round 1 accepted CORRECTIONs -> round 2 on the changed parts.

## Round 2 (Nov 3 ~03:20, the changed parts; verdict: approve with changes)

Accepted (checked):
- CORRECTION Q2-1: every recipe argument would have ended in `\r` (Windows Python writes CRLF to a pipe; `mapfile -t`
  keeps the CR), so every training run would have failed at once. Reproduced (`$'--algo\r'`). Fixed at both ends:
  recipe.py writes LF-only bytes, and the queue pipes through `tr -d '\r'`; checked: 77 clean arguments, the nowp
  `--obs` value `...near=0,los=0,...,waypoint=0`.
- CORRECTION Q2-2: the queue's pre-registration check could not match the prereg's line once filled in. Fixed: the
  pattern accepts a space or a comma after the name; the prereg's whole placeholder is replaced at the decision.
- DETAIL Q2-3: the spare-seed list had no bound. Fixed: at most 2 spares (24, 25), then the queue stops; in the prereg.
Checked, no change: bash semantics of the seed list, exits, arrays; the "done air2" wait regex; `rm -rf` scope;
skip-if-exists with end-of-run json writes; `--steps-done` arithmetic over resumes; `steps_done` left out of recipes.

Author's own error during the fixes: the first fix went through a shell heredoc whose `\` escapes collapsed (the
assert stopped it before anything was written); redone with the Edit tool.

Status: final (round 2 accepted no CORE; the corrections are mechanical and touch no arm, seed or outcome; at most 2
rounds). Frozen. Launch after the air2 decision, the merge into main, and the pre-registration commit.

## Deviation 1 (Nov 3 ~03:20): night window

Why: the controller plan's priorities review (L4-2) found that a ~35 h seeds queue run straight blocks every in-game
controller test and the user's day. Change: `night()` before each training run (start 20:00-05:59, so a ~4 h run ends
by ~10:00) and each evaluation or chasm run (start 20:00-08:59); `NIGHT=0` turns it off. Operational only: no arm,
seed, set, outcome or threshold changes. `bash -n`, LF, and the hour parsing (`10#` for 08/09) checked. To be reviewed
with the merge into main (one queue-mode round on the diff).

## Round 3 (Nov 3 ~13:35, queue mode: deviation 1 and the merge into main; verdict: approve with changes)

- CORRECTION Q3-1 (checked: `pinned` ran once per arm, before evaluations that the night window can now split over
  two evenings; the MCP builds into tModLoader-Train by default): `ready()` checks the pin right before every launch.
- DETAIL Q3-2: TML_TRAIN_SAVE_DIR exported to tModLoader-Train in the queue (the servers' install is the pinned one).
- DETAIL Q3-3: night window, PAUSE and RAM checked together in one loop (`ready`), so none of them can let a run start
  in the daytime after another check passed.
- JUDGMENT Q3-4: one "waiting" line in queue.log while it waits; the queue is launched detached (survives the session).
- Checked, no change: the window logic, run length (~3.7 h at 3,026 steps/s), the guard over long waits, the "done
  air2" wait, --steps-done, the navigate_v8 recipe (77 arguments, 0 CRs), the frozen model identical to air2_10m,
  protocol 3 rejected, the pin (09:39), the pre-registration grep, LF.
Status: final (no CORE; one mechanical CORRECTION). Launched.
