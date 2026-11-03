# Oracle Plan (v2, Nov 3 2026, after five reviews)

Two questions a thesis examiner will ask about Navigate, and the experiments that answer them. Context: Navigate is
frozen after `air2_10m` (direction review, Nov 3: the any-equipment rule is dropped, mounts later). Writing starts
around March 2027. The next big block is the controller and short multi-step tasks (L2) with scripted pieces. Day
work builds the controller; the oracle experiments run mostly at night (Mine has no environment yet, so nights are free).

## The questions

1. **Information: does the agent use what it could not know at test time?** Yes, today (table below).
2. **Credit: what does RL add over a scripted follower of the same waypoints?** Unknown, today.

The claim to aim for (framing review): *Navigate is a learned low-level controller that follows routes from a planner
over the agent's own explored map. On held-out worlds it reaches X% (Y% with held-out items), within N points of the
same policy given a true-map oracle. Against a fixed-rule follower of the same routes, its gain is concentrated where
control needs timing (flight time, run-ups, hook aim, recovery); the script matches or beats it on [classes]. The
planner, not RL, provides long-range connectivity.* Not "RL navigates unseen worlds" unqualified, not "RL beats scripts".

## What the policy gets (audit; navigate_v7 = v8cand_r, obs `grid=fovea,visibility=exposed,near=1,los=1,gear=1,hook=1`)

| Input | Class | Evidence | Likely impact |
| --- | --- | --- | --- |
| Route waypoints (near 3 steps, far 12 steps cut at line of sight) | true map | `GridSensors.ClassifyPathTile` reads `Main.tile` (GridSensors.cs:28-40); one field per target and loadout, ±130 tiles, ignores the visibility mask (NavigateEnv.cs:52, 390-399, 469-492) | high: connectivity, dead ends, "which way around" |
| Line-of-sight cut of the far waypoint | true map | `Collision.CanHitLine` on true tiles (NavigateEnv.cs:469-481) | low |
| Hook edges in the route | true map | rays against true tiles (PathDistanceField.cs:421-463) | medium-high for hook loadouts |
| Hazards and safe falls in the route | true map | lava, shimmer, traps, honey, landing depth (GridSensors.cs:50-62; PathDistanceField.cs:37-39) | medium, caverns |
| Own tile view `visibility=exposed` | approximately a player's view | ObservationBuilder.cs:234-299 (sky columns ignore walls and day/night; underground a 20-tile flood where light reaches ~40) | low (all tiles 75% vs exposed 78%, Oct) |
| Target position | fair (PointGoal) | ObservationBuilder.cs:526-536 | targets are sampled only among planner-routable pairs |
| Item stats | fair (known item data) | ObservationBuilder.cs:470-510 | - |
| Planner's per-loadout numbers (`-plannergear`) | engineering, not hidden information | NavigateEnv.cs:57-81 | the planner already knows which gap an item crosses |

Existing evidence (docs/Overnight Log.md:120-131, Oct 18, 5M steps, old sets): RL with waypoints 78%, without 64%; a
3-rule script 54% toward the target, 50% along the waypoints. A scripted bot crossed wing chasms the policy could not
(Navigate Progress.md:982).

## Experiments

### E2: honest-map planner (day work ~2-3 days; it is world memory v0's route field)

Implementation (feasibility review):
- `RecordSeen`: set `SeenBits` (per bot, ObservationBuilder.cs:326-342) for the tiles the observation shows as
  exposed, behind an env flag (`-envhonest`), without changing the observation. Today `ApplyMemory` runs only in
  ExposedMemory mode and also changes the observation.
- Seed the mask at episode start (`StartEpisode` clears it before the first observation).
- `b.Honest`: a per-bot field used only for the observed waypoint (`UpdateWaypoint`, `WaypointInSight`, its line of
  sight on honest tiles). Reward, win check, time limit, dead-end and scenarios stay on the true field in every arm.
- Unseen tiles are **Air** (passable, not ground, not hook anchors; falls into the unseen are unsafe), and their path
  info (lava, traps) is masked to 0. Optimistic for passage, cautious for support. (Platform was rejected: it lets the
  route climb unseen columns, counts unseen falls as safe and latches hooks on unseen tiles.) Platform as a
  sensitivity variant only.
- Rebuild on a dirty flag (newly seen tiles near the bot's next ~30 route cells), rate-limited. Measure build time
  first: estimated 5-15 ms per build without hooks, tens of ms with hooks, 3-6 MB short-lived arrays.
- Check honest routes with `render_map` before any evaluation.

Design (methodology review):
- A zero-shot run of navigate_v7 on the honest field is a diagnostic only (it mixes reliance on hidden information with
  out-of-distribution waypoints).
- The decisive result is a matched pair of fine-tunes from navigate_v7, same steps, seed and sets: **honest arm** and
  **true-field control**. Honest vs true is then judged on the paired scenarios.
- Log the share of decisions where honest and true waypoints differ; report the gap on the scenarios where they
  differ, not only overall (short routes are fully visible and dilute it).
- "Honest costs nothing" needs an equivalence test: the 90% CI of the paired difference within ±2 points (margin fixed
  now). Thresholds elsewhere from measured noise: ~0.5 points run to run on the 1,024 sets, 5-12 on gym flight sets
  (Navigate Progress.md:359, 1029); chasm and flight sets get at least 3 evaluation repeats.

### E1: scripted waypoint follower (day work ~3 days, in two stages)

- Python in evaluate.py, a stateful closure like `greedy_policy` (evaluate.py:117) with an `observe(dones)` reset;
  the same observation vector, 4-tick decisions and action format `[h, v, jump, hook 0-8]` (model.py:17).
- Every rule keyed on capability features, never item ids. Per-bot state: phase, jump-hold counter, dash taps,
  run-up target, watchdog history, hook cooldown.
- Stage 1 (day 1; also the L2 scripted walker): steer to the near waypoint; ledge/wall jump with hold to apex;
  gap jump at the edge; extra jump at the apex; drop-down and ropes; water (swim taps, breath); watchdog.
- Stage 2 (days 2-3, capped; a rule not working by day 3 ships without it, stated): flight hold (wings, carpet, rocket
  pulses), run-up back-off (reach from run speed, jump speed and gravity), dash taps, wall climb, hook toward the
  waypoint along a grid ray hit.
- Tuning: about 10 knobs fixed now; training worlds and gyms only, never `eval_*`; at most 20 tuning evaluations or 2
  days, then frozen; every tuning evaluation logged. A seeded random-perturbation variant too (deterministic greedy
  policies get stuck; RL samples). RL reported both sampled and deterministic.
- Arms: true field and honest field. Optional, labelled: a variant given `gear=2` reach and safe fall (known item data).
- Primary outcome (fixed now): pooled held-out items on the main and gap sets. Per-class results are descriptive;
  any "the script wins class X" claim with Holm correction.
- Expected: the script may win wing, rocket and carpet chasms and straight dashes; lose cavern bends, climbs, extra-jump
  timing on bends, momentum, recovery, interacting held-out combinations.

### Seeds and the waypoint's value (night compute)

- navigate_v7's lineage (~80M steps over changing recipes) cannot be reproduced; every RL claim rests on one run.
- From scratch with v7's final config: 3 seeds **with** waypoints and 3 **without** (no near, los or route hook
  inputs; the reward still uses the true planner, so this measures the waypoint as an input). Fixed budget (20-40M,
  set before launch), evaluated at 10/20(/40)M. Reported on bend, cavern, 60-120-tile and gear sets (the 1,024 set's
  ceiling at ~97% squeezes the gap).
- The 3 with-waypoint seeds are the RL population for E1 and E2 comparisons. Seed is the unit: per-seed paired
  differences, IQM or mean with stratified bootstrap 95% CIs (Architecture and Plan.md:150).

### Cheap diagnostics

- **Loadout-blind route:** walk-only planner field with the real gear, RL vs E1 (evaluation only, labelled out of
  distribution for RL): how much the planner's per-item numbers do.
- **Selection:** the share of random start-target pairs the true planner rejects; failures split into planner vs
  follower; an "any agent ever succeeded" certifier as a second reference.
- **E3 reduced:** stale waypoints, staleness N in {1, 4, 16, 64} decisions, and two fixed noise levels, RL vs E1, as a
  curve; on E2's rebuild timer.

### Deferred or dropped

- Physics-graph replay upper bound (MoveSampler programs; 1.5-2 days: program ids are discarded on load, per-tick C#
  replay needed, Tsunami and main sets only): deferred; the Mario AI A* agent is the cited precedent. Revisit only if
  E1 shows planning-based control is competitive.
- E4 (wins on planner-unroutable routes): dropped (sets contain only routable routes).

## Pre-registration

Before any run: a dated commit with arms, seeds, steps, sets, rebuild rule, noise levels, primary outcomes, margins and
the action for each outcome (this project's practice).

## Schedule (priorities review, adjusted)

| Week | Day | Night |
| --- | --- | --- |
| Nov 3-9 | controller skeleton (behaviour tree, subgoal success/failure with reasons); macros chop, pick up, craft; world memory v0 = persistent seen mask + landmark index + honest field (E2 code) | air2_10m; E2 build-time measurement and zero-shot diagnostic |
| Nov 10-16 | E1 stage 1 (wired in as a Navigate = script switch); first L2 task "20 wood -> workbench" | honest and true-field fine-tunes (pre-registered) |
| Nov 17-23 | "furnace + 10 copper bars"; L2 harness (RL vs script, true vs honest memory); E1 stage 2 (capped) | E1 full evaluations; from-scratch seeds with/without waypoint begin |
| Nov 24- | Mine environment; one-page oracle results section, oracle work closed | remaining seeds, then Mine training |

Caveat: world memory needs more than E2 (memory across subgoals, landmarks, inventory and chests); E1 stage 1 is
what L2 surface tasks use, stage 2 is an L1 research baseline. On L2 tasks without gear a simple walker may match RL:
the L2 comparison tests the hierarchy, not whether Navigate is needed.

## Framing and related work

Privileged guidance to a learned low-level controller: PRM-RL (Faust et al., ICRA 2018); Active Neural SLAM (Chaplot
et al., ICLR 2020: a planner on the agent's own map, = E2); Learning by Cheating (Chen et al., CoRL 2019) and
privileged locomotion (Lee et al., Science Robotics 2020) — citing them obliges E2 to be the headline number;
asymmetric actor-critic (Pinto et al., RSS 2018); HIRO (Nachum et al., NeurIPS 2018); SPTM (Savinov et al., ICLR
2018); LB-WayPtNav (Bansal et al., CoRL 2019, the reverse split). Unknown terrain as free space: Koenig, Smirnov and
Tovey (Artificial Intelligence 2003); D* Lite (Koenig and Likhachev, AAAI 2002). PointGoal navigation: Habitat (Savva
et al., ICCV 2019), SPL (Anderson et al. 2018), DD-PPO (Wijmans et al., ICLR 2020). Platformer planning: the Mario AI
competition's A* agent (Togelius, Karakovskiy and Baumgarten, CEC 2010).

## Changelog

### v1 -> v2 (Nov 3, five ad hoc reviewers, before the plan-review protocol existed)
Unchanged core: the two questions; E2 honest map + E1 scripted follower as the answer; privileged-guidance framing;
Navigate frozen, controller next.
CORE (2): the honest-map result is a matched pair of fine-tunes (honest vs true field) with zero-shot as a diagnostic
only; from-scratch seeds, 3 with and 3 without waypoints, as the RL population and the waypoint's value.
CORRECTION (7, all unchecked facts of the author's v1): unseen tiles as Platform (lets routes climb unseen columns, safe
unseen falls, hooks on unseen tiles) -> Air; "fine-tune only if it drops >5" (outcome-dependent, confounded); "E2 = world
memory" (about a third of it: no landmarks, no persistence across subgoals); "~1 ms per build" (that is per decision,
averaged; a build is ~5-15 ms, more with hooks); the seen mask over the whole 120x68 view (must match `exposed`); the
true-tile line-of-sight cut of the far waypoint (missed leak); D* Lite cited for the free-space assumption (Koenig,
Smirnov and Tovey 2003).
DETAIL (many): E1's 12 rules, state and tuning budget; equivalence margin ±2; noise-based thresholds; waypoint-difference
share; E3 dose list; cheap diagnostics; citations added; schedule.
JUDGMENT (2): physics-replay upper bound deferred (framing wanted it, priorities cut it: deferred until E1 shows planning
is competitive); E1 split in two stages (priorities) instead of 3 days up front.
Status: not final under `.claude/skills/plan-review` (round 1 accepted CORE changes): round 2 with the methodology and
priorities lenses on the two CORE changes, then freeze and pre-register.
