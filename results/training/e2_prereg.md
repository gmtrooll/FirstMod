# E2 pre-registration: honest-map fine-tunes (docs/Oracle Plan.md v3, E2), v3

Nov 3 2026, after two queue-mode review rounds (plan-review skill; changelog at the end). Not final until the seed
question below is answered, and committed as final before any E2 fine-tune starts. Changes after the final commit are
recorded below as deviations, with the date and the reason.

**Already seen by the author before this was written (disclosed, L1-7):** the measurement runs' training win rates
(e2m_h*/progress.csv, last iteration 0.869 true field vs 0.763 at N = 16), and the zero-shot diagnostic of the base at
N = 16 (main 86.9 vs 96.5 on the true field, bend 80.8 vs 95.5, Hooks build, 14:31-14:37). The equivalence margin (±2),
the 2 seeds per arm and the 10M steps come word for word from the frozen Oracle Plan v3, not from these numbers.

## Measurement (throughput only)

Training/experiments/measure_honest.sh: 400k-step fine-tunes of navigate_v8's recipe from navigate_v8, true field and
honest N = 4, 8, 16, on the Hooks install, Nov 3 14:00-14:30 (queue.log); env_stats read from the servers ~4 min in
(e2m_h<N>.stats.json; the true-field run had ended by then). steps/s: mean of the last 4 iterations (progress.csv).
Builds per bot-decision: honest builds / (server decisions x 16 bots); the rate limit caps it at 1/N.

| N | steps/s | share of the true field | ms per honest build | honest builds per bot-decision (cap) |
|---|---|---|---|---|
| true field | 2,282 | 100% | - | - |
| 4 | 915 | 40% | 27-30 | 0.12-0.13 (0.25) |
| 8 | 1,181 | 52% | 26 | 0.07-0.08 (0.125) |
| 16 | 1,512 | 66% | 25 | 0.048 (0.0625) |

**N = 8** in training, every evaluation and the controller (Training/navigate/t1.py default, controller.py). v1 had a
draft rule (the smallest N at >= 80% of the true field's steps/s, else 16) giving N = 16; replaced (review L1-4): the
deployed controller runs N = 8, and at N = 16 the rate limit binds (0.048 of 0.0625), so its waypoints are staler
than the deployed agent's. Cost: 10M honest steps ~2.35 h instead of ~1.84 h (+1 h for 2 seeds; the nights have spare
hours). The build (~25 ms, a full-region route field per bot) is the cost; making it incremental is possible
engineering, not done now.

## Build (pinned, L1-6)

The install `tModLoader-E2` (a copy of tModLoader-Hooks made Nov 3 14:37, the dev and test worlds removed): its
`Mods/FirstMod_Sp.tmod` (the file the servers load) and its `BuildStage/Mods/FirstMod_Sp.tmod` have sha256 `49f1cc6ea457a7b9a8850e789e8abc4d6fa6cefb95349c8941dab10423d06f41`
(built 13:18, the build of the diagnostic). Every E2 run and evaluation uses `TML_TRAIN_SAVE_DIR=...\tModLoader-E2`;
the queue checks the hash of both files before every run and evaluation. No builds into it. Same-build check: on the true field the
Hooks build gives the base 96.5 (main) and 95.5 (bend) against 96.8 and 96.0 on the pinned Train build (eval_air_big,
eval_air_bend), within the ~0.5-point run-to-run spread.

## Model and arms

- **Base**: navigate_v8, checkpoint `model.pt` (= air2_10m, same sha256; the frozen Navigate:
  results/training/oracle_prereg.md).
- **Honest arm** `e2_honest_s<seed>`: fine-tune from the base, 10M steps, the base's recipe (navigate.recipe, its
  config.json) plus `--honest 8`.
- **Control** `e2_true_s<seed>`: the same fine-tune on the true field (no `--honest`).
- Seeds 41 and 42 in both arms (the same seeds across arms); spares 43, 44. **Open (L1-3, the user's call):** a third
  seed (43) in both arms; see the primary outcome.

## Reference subset (fixed before any fine-tune, L1-1)

The primary outcome is restricted to routes where the honest field changes the waypoint. To keep that subset the same
for every arm and seed, it comes from the base, not from the arms: the base's zero-shot on the honest field at N = 8,
3 repeats on the E2 build (tags `e2ref_h8_big_r1..r3`, `e2ref_h8_bend_r1..r3`; their honest logs
`honest_e2ref_h8_*_eval_0*.jsonl`). A route key (world, start, target, loadout) is in the subset if its log shows
differ > 0 in at least 2 of the 3 repeats (within one repeat: in any of the key's log lines). Votes per key (0/1/2/3
repeats): main 583/12/9/367, bend 572/43/47/474, so the cut moves at most ~6% of keys. The base on the subset:
68.0/68.0/70.1 (main), 61.4/62.0/60.8 (bend). The key list is written to `results/training/e2_subset.json` and committed
before any fine-tune starts.

## Evaluations

- The main set (`--per-band 128` on the evaluation worlds: 1,024 routes, bands and layers; the cavern layer is part of
  it: there is no separate cavern set, so "main + bend + cavern" in the plan is read as main + bend) and the bend set.
  3 repeats each, every repeat its own tag (evaluate.py deletes an earlier honest log of the same tag).
- The honest arm on the honest field (`evaluate --honest 8`); the control on the true field. Secondary: the honest arm
  on the true field. Diagnostic: the base zero-shot on the honest field (the reference runs above).
- Sampled actions for all of the above (primary). Deterministic secondary: one repeat of main + bend for each of the
  four fine-tunes, in their primary field (honest arm honest, control true).
- **Gear sets** (the floor sets, also descriptive): `--loadout none|tsunami|wings|hook --per-band 32` on the evaluation
  worlds (the seeds pre-registration's targeted gear sets), 3 repeats each, every repeat its own tag: the honest arm
  and the base on the honest field, the control on the true field. The base's honest runs are reference runs (tags
  `e2ref_h8_gear_<l>_r1..r3`), made before any fine-tune.
- Chasm sets: not run in E2 (deviation: navigate/chasm.py has no honest mode).

## Pairing (L1-2)

evaluate.py writes episode ids `<scenario file>:<index>` (`eval_01:881`, `eval_01_bend:12`); the honest log has no
id. Both are keyed by (world, start, target, loadout) through the scenario files (Training/scenarios/<world>.jsonl,
<world>_bend.jsonl); the loadout comes from the evaluation's `--loadout` (main and bend: the default, code 1), not
from the scenario files. Main: 1,024 episodes, 971 keys (48 keys duplicated in the scenario files); bend: 1,136 and
1,136. Episodes sharing a key are merged (their wins averaged); the 3 repeats of an arm are averaged per key.
**Success comes from the evaluation's `win`**, never from the log (the log also holds the extra episodes of bots still
cycling after evaluate.py has its first finished episode per id). The log's `result` against the evaluation's `win`
(majority per key) is reported as a mismatch rate, not a pass/fail check.

## Primary outcome

For each seed s: honest_s (honest field) - control_s (true field), mean success over the keys in the reference subset,
main + bend pooled (each key counts once). The same over all keys is reported too. Reported: each seed's difference,
their mean and its 90% CI (t over the seeds; per-seed values are the evidence).
- **"Honest costs nothing"** only if the 90% CI is within ±2 points AND the control seeds differ by less than 2 points
  on the same keys.
- **"Honest costs X points"** if the CI lies below -2.
- Otherwise **"unresolved"**, with the gap reported.
- **Reachability (stated now, L1-3):** with 2 seeds, t(0.95, 1) = 6.31 and the CI half-width is 3.16 |d1 - d2|, so
  "costs nothing" needs the two seeds' differences within ~0.6 points of each other even when their mean is 0. The
  evaluation spread alone is 0.3 points sd on main and 0.8 on bend (docs/Navigate Progress.md:358-359), so with 2 seeds the test returns in practice
  "costs X" or "unresolved". With 3 seeds, t(0.95, 2) = 2.92 (half-width 1.69 s, s the seeds' standard deviation).

## Which model the controller uses (L1-5)

The controller always uses the honest field (the deployed agent cannot use the true map). Its Navigate is the honest
fine-tune of the seed with the higher subset success on the honest field (a tie: seed 41) if that seed beats the
base's zero-shot on the honest field (the reference runs) by more than 1 point on main + bend over all keys, and none
of the 4 gear sets falls more than 15 points below the base on the honest field, both as 3-repeat means (the
catastrophe floor, as in the promotion principle; single flight-set runs vary by 5-12 points, Oracle Plan:103, so 15 on
3-repeat means is above the noise). Otherwise the base stays.

## Also reported (L1-8)

- The waypoint-difference share: decisions with a differing waypoint / all decisions (weighted toward long episodes),
  and the mean over episodes of each episode's share.
- `differ` compares the near waypoint (NearWaypointSteps), not the line-of-sight waypoint.
- Deviations from the plan's implementation notes: the dirty flag fires on newly seen tiles anywhere in view, not only
  near the next ~30 route cells (NavigateEnv.cs:632); the plan's render_map check of honest routes is replaced by the
  per-episode difference logs and the zero-shot runs (render_map draws tiles, not routes).

## Failures

- Training killed by the hang guard resumes from its last checkpoint (guard.sh, up to 3 times).
- A run that still fails is retried once with the same seed, again as a fine-tune from navigate_v8. If that fails too,
  the seed is replaced by the next spare in both arms.
- If both spares are used, the queue stops and the failure is investigated before anything else runs.
- A failed evaluation is retried once with the same arguments.

## Changelog

### v1 -> v2 (Nov 3, queue review round 1)
Unchanged core: the matched honest/true fine-tunes from the frozen Navigate, 10M steps, ±2 equivalence, main + bend.
CORE (0).
CORRECTION (6, all checked in the code and files):
- L1-1: the subset came from each arm's own log (after treatment); it now comes from the base's reference runs.
- L1-2: the log has no episode id (NavigateEnv.cs:654-657; 1,485 lines for 1,024 episodes); pairing is now by key.
- L1-3: the 2-seed reachability bound is stated; a third seed is the user's call.
- L1-4: N = 16 did not match the controller's N = 8; N = 8 everywhere. My unchecked fact: I had not compared with
  the controller's default.
- L1-5: the model rule for outcomes outside ±2.
- L1-6: the build was not pinned; it now is (tModLoader-E2, sha256 above).
DETAIL (3): L1-7 (what the author had seen), L1-8 (shares, near waypoint, deviations, deterministic runs and
repeats), L1-9 (both spares used; a retry is a fine-tune from navigate_v8).
JUDGMENT (1): N = 8 vs 16 (L1-4): the author chose 8 (matches deployment; +1 h); the third seed goes to the user.
Rejected (0).

### v2 -> v3 (Nov 3, queue review round 2)
Unchanged core: as v2.
CORE (0).
CORRECTION (2, checked): L1-1 the catastrophe floor had no named sets and no base runs to compare against: now the 4
gear sets, 3 repeats, base reference runs, a 15-point floor on 3-repeat means, the seed tie-break; chasm dropped from E2
(chasm.py has no honest mode: checked, no `honest` in it). L1-2 the pin now hashes Mods/FirstMod_Sp.tmod (the loaded
file) and the BuildStage copy (same sha256 today).
DETAIL (4): L1-3 pairing specifics (bend ids, loadout source, success from `win`, mismatch rate); L1-4 the OR within a
repeat and the vote counts; L1-5 the noise citation (0.3 / 0.8, :358-359) and the subset noise; L1-6 the repeat count
(3 repeats for the gear sets now; chasm not run).
Rejected (0). Round 2 had no CORE: by the stopping rule this is final once the seed question is answered.
