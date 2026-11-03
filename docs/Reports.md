# Reports

Progress reports while the user is away or busy, newest first. Every report has the same parts: **Status** (one line),
**Done**, **Running now**, **Next**, **Needs you**. Details live in the linked docs; this file is the quick read.

---

## Nov 3, 14:05

**Status:** good progress. The 55 L2 worlds exist and are frozen; T1 and two of the three held-out goals work on the
dev worlds after two controller fixes. **One question for you** (below): T1 as written barely uses Navigate.

**Done since 13:40**
- **Worlds:** the seed list was committed first (dev_01-05 = seeds 7001-7005, test_01-50 = 8001-8050, disjoint from
  every earlier world), then the 55 worlds were generated (~24 s each), copied to worlds/l2 (Git LFS) and their
  checksums written into Training/l2_worlds.json.
- **T1 runner** `navigate.t1`: one JSON line per attempt (world, seed, arm, success, every call with its reason
  code). Arms: `--movement rl|scripted` (the scripted arm is the E1 follower; it needed no new code) and
  `--no-recovery`. It also runs the plan's held-out goals (`--goal`) and reports benches already in the world.
- **Dev pilot** (5 dev worlds x 2 seeds x 2 arms): 8 of 10 per arm at first. dev_04 failed to place: small rock piles
  (tile 185) sat by every cell. Fix: on a retry the bot steps away and looks again. dev_04 now passes.
- **Held-out goals** (dev worlds, one seed): 3 Torches 5/5. The Wooden Table failed on 4/5: the walk to pick up the
  wood leaves the bot ~9 tiles from its bench, outside crafting range (~4 tiles). Fix: walk back to the station before
  crafting. Retested on 2 worlds: both pass. The Wooden Sword failed 4/5 for the same reason; its retest is in the
  next pilot. Still open: on dev_05 some chops fail "not in reach" (the bot stands 2 tiles from a trunk and the tree
  does not fall); goto and failed chops now log positions and tiles to find out why.

**Running now:** E2 throughput measurement (4 short fine-tunes: true field, honest N = 4, 8, 16), ~25 min, guarded.
It fixes the honest map's rebuild rate in the E2 pre-registration (draft in results/training/e2_prereg.md).

**Next:** finish the E2 pre-registration and review it; the honest zero-shot diagnostic of navigate_v8; the full dev
pilot again with both fixes (all goals, both arms, 2 seeds); the time budgets (3x the dev median). The seeds queue
starts training at 20:00.

**Needs you (one question, no rush; work continues meanwhile):**
On all 5 dev worlds the nearest tree is a few tiles from the spawn point, so each goto takes 1-6 decisions. The RL
and scripted movement arms gave **identical** runs, and so did the two seeds. With the spawn start fixed in the plan,
T1 measures the macros and the controller, not Navigate.
- **A (my recommendation):** add a pre-registered **far start** condition to T1: the bot starts at a surface point
  60-120 path tiles from spawn (from the existing scenario generator), with an empty seen map. Then it has to travel
  and explore, and RL vs scripted movement can differ. The spawn start stays as a second condition.
- **B:** keep T1 as written; the movement comparison waits for T2 (December, underground, real travel).

---

## Nov 3, 13:40

**Status:** good day. **T1 works end to end** (smoke run), navigate_v8 is promoted and frozen, the seeds queue is
launched and waits for 20:00. Nothing needs you.

**Done since 12:10**
- **air2 decision:** the rule said DO NOT PROMOTE (carpet chasm 0.676 vs 0.85; every other bar passed, many by a lot).
  Results review: the computation and the runs are sound. Diagnostic: the pre-power-cut checkpoint is even worse on
  carpet (0.585), so the drop is the recipe, not the resume. **Your override:** air2_10m is now **navigate_v8**, the
  frozen Navigate (costs stated with it: carpet chasm 0.676, hook + carpet routes 73.8 vs 89.8). Your principle is saved
  for future rules: an overall judgement with a floor for catastrophic regressions, not every bar a veto.
- **Bot item use, first test in the game:** chop (an 8-tile tree fell), pickup (13 Wood), craft (10 Wood -> Work Bench).
  Placing first failed: the spawn point was among trees and the "ground" under the tried cells was tree trunks and grass
  plants. Fixed: the place macro waits for the ground and picks a cell with solid ground under both columns.
- **T1 end to end** (train_01, smoke, not an evaluation): plan "gather 10 Wood -> craft Work Bench" from the game's
  2,945 exported recipes; the controller walked to the nearest seen tree, chopped it (94 decisions), crafted and placed
  the bench, every call checked. Fixes found on the way: the recipe export was cut at 2,000 items (now paged), the first
  bridge call waited forever (the server now answers bridge calls while it waits), a fix left uncommitted in the
  worktree before the merge (ported; the worktree is retired, all work is in main now).
- **Merged** branch `oracle` into main; 330 tests pass.
- **Seeds queue** (3 + 3 from-scratch seeds of navigate_v8's recipe, with and without waypoints, 40M each): review
  round 3 (one correction: the build pin is now checked right before every launch); launched detached at 13:17; it
  trains only from 20:00 to ~10:00, so your days stay free. To hold it: create an empty file `PAUSE` in
  results/training.

**Running now:** nothing heavy (the seeds queue is waiting for 20:00).

**Next (today, daytime):** generate the dev (5) and test (50) worlds and register their seeds; check the honest map in
the game (routes, build time) and run the honest zero-shot diagnostic; T1 on the dev worlds; the scripted-movement arm
(E1) as goto.

**Needs you:** nothing. If you'd rather freeze air_10m instead of air2_10m, say so before 20:00.

---

## Nov 3, 12:10

**Status:** on track. The `air2_10m` evaluations are at 63 of ~106 sets (healthy, last write 12:06); done around
12:50, then its decision. Nothing needs you.

**Done since 11:30**
- Bridge `landmarks` (nearest known trees, stone, ores, stations from the tiles the bot has seen: world memory v0) and
  `tile` (one tile's type, for the macros' checks).
- Controller v0 with its macros: chop (stand beside the trunk, aim, hold use, walk over the wood), explore (walk
  outward when no tree is known), gather, craft (bridge, the game's own checks), place (aim at the floor, verify the
  station tile). Every call is checked afterwards and logged with a reason code; retries for recovery.
- The first end-to-end T1 test script (Work Bench from the new-character kit) and the item-use test script, both ready
  for when the evaluations end (game servers beside evaluations caused silent failures before).
- docs/Navigate Progress.md: the Nov 3 entry (direction, oracle plan, controller plan and build, power cut).
- This file.

**Running now:** air2_10m evaluations (one game server at a time, guarded, monitored).

**Next:** at "done air2": the results review (skill, results mode) and the promote decision, which names the frozen
Navigate; then the in-game tests (item use, the task driver, honest routes); merge branch `oracle` into main; commit
the seeds pre-registration; the seeds queue starts training at 20:00.

**Needs you:** nothing.

---

## Nov 3, 11:30

**Status:** on track. The air2 evaluations are running (5 of ~106), the decision around 13:00-14:30. Nothing needs you.

**Done since 11:07** (all on branch `oracle`, compiled into the second install `tModLoader-Hooks`; the seeds' pinned
`tModLoader-Train` build is untouched)
- Bridge commands: `recipes` (the game's recipe graph), `inventory`, `select`, `craft` (the game's own station and
  ingredient checks, with the bot as the local player).
- Task mode `-envtask`: the world changes for real (drops on, nothing restored, never saved); bridge calls answered
  between decisions (no stalls); the bot keeps its life, items and seen map across calls and starts with the
  new-character kit; enemies kept; "idle" scenarios give macros time.
- Protocol v3 (task mode only): per-bot use, hotbar slot (never mid-swing), an aim tile followed while the bot moves.
  The training env refuses v3.
- Task driver `navigate.task_env`: one bot, goto with the Navigate policy, idle decisions for macros, bridge calls.
- Planner v0: backward chaining over the recipe graph. Its validity check caught a real bug (sibling ingredients shared
  one pool); all 5 task plans valid, 4 repository tests.

**Next:** macros (code only) until the evaluations end; then the in-game tests; then the decision, the merge, the seeds.

**Needs you:** nothing.

---

## Nov 3, 11:07 (after the power cut)

**Status:** recovered. A power cut at ~03:42 rebooted the PC; everything was idle until 11:05.

**What was lost:** very little. air2_10m was 2 minutes from finishing training (9.86M of 10M steps); its last
checkpoint (9.25M, 03:38) is intact, so ~0.6M steps are redone. No evaluations had started. All of last night's work was
committed (plans, review records, the honest-map and scripted-follower code). The pinned build is unchanged.

**Done:** air2 resumed from the checkpoint for the remaining 753,280 steps (as the hung air_10m was on Nov 2), recorded
as deviation 1 in Training/experiments/queue_air2.review.md; the queue restarted at 11:06.

**Running now:** a few minutes of training (15 servers: the PC is sluggish meanwhile), then ~2 h of evaluations, then
the decision.

**Needs you:** nothing.

---

## Nov 3, 03:15 (night report 2)

**Status:** on track. air2_10m at 4.1M of 10M steps, training ends ~03:45, evaluations until ~06:00. Nothing needs you.

**Done since report 1**
- Seeds queue final after two review rounds: 3 seeds with waypoints and 3 without, 40M each, from scratch with the
  frozen model's recipe. Round 1: 3 corrections (checkpoint names after a resume, failure handling vs the
  pre-registration, no build pin). Round 2: 2 more, one of which would have made every training run fail at once (a
  hidden carriage return in every argument). All fixed and re-checked.
- Pre-registration drafted (results/training/oracle_prereg.md): primary outcome, the 1-point threshold and its source,
  failure rules; committed once the decision names the frozen model.
- On branch `oracle`, not merged: the honest map with a per-episode log of how often its waypoint differs; the scripted
  follower stage 1 (passes a synthetic test); the recipe tool; checkpoint names kept across resumes.
- Controller groundwork: a verified fact sheet from the decompiled game (docs/Controller Facts.md); Controller Plan v1
  under round-1 review.

**Next:** at "done air2": the results review and decision; merge `oracle` (plus LF line endings for .sh files); commit
the pre-registration; the seeds queue. If you need the PC during the day, create an empty file `PAUSE` in
results/training: the queue waits before its next run.

**Needs you:** nothing.

---

## Nov 3, 02:55 (night report 1)

**Status:** on track. air2_10m training (1.1M of 10M steps, ~2,900 steps/s). Nothing needs you.

**Done since you left**
- Review skill `plan-review` written and in use; the air2 queue passed it (round 2: approve, frozen).
- Oracle Plan v3 final: round 2 found 4 corrections (checked, accepted) and no core changes. The test model is "the
  frozen Navigate"; 2 seeds per arm for the honest-map test; the from-scratch seeds 40M; the no-waypoint arm also turns
  off the near waypoint (it would otherwise leak the route).
- The honest-map code in a separate worktree (`oraclewt`, branch `oracle`), not compiled yet.

**Running now:** air2_10m training, then evaluations ~03:50-06:00, then the automatic decision script; guarded and
monitored.

**Next:** the scripted follower stage 1; the seeds queue, reviewed with the skill; after the decision, the results
review and the in-game tests.

**Needs you:** nothing.
