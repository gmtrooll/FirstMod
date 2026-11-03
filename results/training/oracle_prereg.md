# Oracle Plan pre-registration: the from-scratch seeds (docs/Oracle Plan.md v3)

Written Nov 3 2026, before any seed run; committed before `queue_seeds.sh` starts. Changes after the commit are
recorded below as deviations, with the date and the reason. The E2 fine-tunes get their own pre-registration after the
build-time and steps/s measurement (it fixes the rebuild rate).

## Model and arms

- **Frozen Navigate**: navigate_v8, checkpoint `model.pt` (= air2_10m, promoted by a user override of the queue's
  fallback on Nov 3: Training/experiments/queue_air2.review.md). The recipe is its `config.json` (navigate.recipe) with `init_from` removed.
- **wp** arm: the recipe as is (its observation string).
- **nowp** arm: the same with `waypoint=0,near=0,los=0`; `hook`, `gear`, `water` and the GRU kept.
- Seeds 21, 22, 23; arm pairs share the seed (seed21_wp and seed21_nowp, ...). 40M steps each, from scratch.
  Checkpoints `model_10M.pt`, `model_20M.pt`, and `model.pt` at 40M.

## Evaluations (sampled actions, as in training; queue_seeds.sh)

- Targeted, at 10M, 20M and 40M: the main set (`--per-band 128` on the evaluation worlds: 1,024 routes, with bands
  and layers), the bend set, gear sets none / tsunami / wings / hook (`--per-band 32`).
- Full scorecard at 40M: the air2 scorecard (queue_air2.sh's sets; chasm 4 runs of 16), except air2's air_w_base,
  the water _r2.._r4 and horseshoe _r2.._r4 repeats and air_bignone (the c40 targeted set covers none-gear routes).
  c40_gear_none / tsunami / wings and f_gear_none / tsunami / wings use identical arguments: a free repeat.
- One evaluation per set (chasm: 4). Same build throughout: FirstMod_Sp.tmod in tModLoader-Train dated
  2026-11-02 09:39 (queue_air2.sh's pin), checked by the queue before every training run and every arm's evaluations.

## Primary outcome

The waypoint's value at 40M: for each seed s, the scenario-paired difference wp_s - nowp_s in success on the main +
bend sets pooled by episode (each episode counts once: 1,024 + 1,136). Reported: each seed's difference, their mean, a
95% bootstrap CI over the 3 seeds (crude with n = 3; the per-seed values are the evidence), and the minimum.
- "The waypoint as an input adds X points" only if all 3 per-seed differences are positive and their mean exceeds
  **1.0 point** (twice the measured run-to-run spread of ~0.5 points on the 1,024 sets, docs/Navigate Progress.md:359).
- "The waypoint hurts" only if all 3 are negative and the mean is below -1.0.
- Otherwise "not shown at 40M", with the numbers.

## Secondary outcomes (descriptive)

- The same difference on the 60-120-tile band and the cavern layer of the main set, and per gear set.
- The learning curve: the differences at 10M and 20M.
- The recipe's spread: the 3 wp seeds' main + bend success at 40M, and where the frozen model falls relative to them
  (its own `*_big` and `*_bend` results on the same build): above the range = "the long fine-tune chain mattered".
- The full scorecard per seed, for the E1 comparison (E1 against each wp seed and against the frozen model).

## Labels and caveats (fixed now)

- The reward is route progress on the true planner field in both arms: the result is "the waypoint as an input,
  given route-shaped reward", not "the planner's value".
- The hyperparameters were tuned with waypoints (a bias against the nowp arm).
- No compensating map input in the nowp arm.

## Failures

- A training run killed by the hang guard resumes from its last checkpoint (guard.sh, up to 3 times); milestone
  checkpoints keep the run's total steps (train.py --steps-done) and every resume is logged in queue.log.
- A training run that still fails is retried once from scratch with the same seed; if that fails too, the seed (both
  arms) is replaced by the next spare, 24 then 25 (queue_seeds.sh, logged); if both spares are used, the queue stops
  and the failure is investigated before anything else runs.
- A failed evaluation is retried once with the same arguments; one still missing is rerun with the same arguments
  before the analysis (the queue skips sets that already have results).

## Action per outcome

None for models (a measurement, not a promotion). The thesis reports the numbers with the labels above.

## Deviations

(none yet)
