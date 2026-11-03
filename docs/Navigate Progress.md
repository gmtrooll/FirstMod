# Navigate Progress

Work after the overnight runs (`docs/Overnight Log.md`), newest last.

## Oct 18: world integrity, hazards, planner costs

Your decisions:
- keep Tsunami in a Bottle for method experiments, and train on mixed equipment once the methods are settled;
- stride 2 as the default;
- trap projectiles (rolling cactus included) stay out of Navigate (no entities);
- handle every hazard that matters if it is cheap (`docs/Movement Hazards.md`).

My call on respawning: death ends the episode, and the next one starts at its scenario's start, as before. Respawning on the spot would make dying near the goal cheap.

What changed:

| Change | Why |
| --- | --- |
| No world saving in environment mode (`WorldIntegrity`) | Every run had been writing bot changes (broken webs, open doors, used traps) into the world files; `eval_01` too, during watching |
| Tile snapshot at connect; changed tiles near where bots were are put back once no bot is within 4 tiles. No item drops; hostile projectiles cleared | One mechanism for cobwebs, thorns, thin ice, cracked bricks, doors, traps and sand. Tested: a deliberately broken tile came back, and 20 tiles the bots changed were restored in one test run |
| Planner: cheapest path with costs (water 2, honey 4, cobweb 8) | Cobwebs cap speed at about 1 tile per 30 ticks; time limits and the progress reward now follow the real crossing time |
| Planner: blocked cells (body touching spikes, thorns or hot blocks; lava, shimmer; within 2 tiles of traps and pressure plates) and no hard falls over 25 tiles unless landing in liquid or on clouds | Removes routes the game makes deadly or that set off traps |
| Planner: closed doors count as open (bots open them as the local player); starts and targets not in doorways | Doors looked like walls |
| All 8 worlds recreated from their seeds, all scenario sets regenerated | The old files had been modified |
| Episode recorder (`evaluate --record`) and `navigate.failures` (pictures of failed episodes with the planned route) | To check whether failures are the bot's or the planner's |
| Stride 2 is the default in `train.py` | Overnight result |

Cost: building the planner's distance field takes about 1 ms per decision (fields are cached per target); the server still runs at about 2,450 steps/s with 32 bots.

## The same model on the new scenario sets

`stride2` (trained on the old sets, 5M steps, 30 minutes), held-out worlds, new lists:

| | Overall | 5–15 | 15–30 | 30–60 | 60–120 | Surface | Underground | Cavern |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Old sets | 79% | 90% | 84% | 77% | 66% | – | – | 71% |
| **New sets** | **85%** | 93% | 91% | 79% | 77% | 92% | 82% | 79% |

The gain comes from the scenarios, not the model: impossible and unfair routes are gone.

## What the remaining failures are

40 of the 97 recorded failures were rendered (`results/training/stride2/failures/`; magenta = planned route, cyan = the bot's path, green = start, red = target), and 16 were inspected:

| Kind | Count | Example | Notes |
| --- | --- | --- | --- |
| Long gap jump (8–10 tiles), bot falls in | 4 | `eval_01_12`, `eval_02_03` | Possible by the game's numbers: with Tsunami, a double jump covers about 13 tiles from a standing start, 17 with a run-up. The bot mistimes the double jump |
| Approach angle: jumps straight up under an overhang instead of going up beside it | 3–4 | `eval_02_06`, `eval_01_05` | What you saw while watching |
| Detour: the route first turns away from the target (around a corner, into a pocket) | 3 | `eval_01_13`, `eval_01_07` | The bot stays near the start |
| Too slow: follows a long route correctly but runs out of time | 1 | `eval_02_01` | 118-tile route through a cabin |
| Route questionable (planner may be optimistic) | 2 | `eval_01_10`, `eval_01_00` | E.g. a 10-tile climb from a small outcrop above a pit |

37 of 40 failures are timeouts: the bot repeats the same failed attempt until time runs out.

**Conclusion:** after today's planner fixes, most failures are the policy's, on routes that are possible. Next:
- more training (a 50M-step run, `long_v3`, started);
- then memory: a recurrent policy that knows it just failed and tries something else;
- and a finer decision interval for jump timing.

The physics-based planner is not urgent.

## Oct 19 night: longer training and memory

All runs use the new worlds and scenario sets, custom PPO, stride 2, bf16 + overlap. Held-out = `eval_01` and `eval_02`, 512 fixed scenarios, sampled actions.

| Run | What | Held-out | 5–15 | 15–30 | 30–60 | 60–120 | Cavern | Timeouts | Training win (end) | Steps/s | Wall-clock |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `stride2` (before) | 5M steps, trained on the old sets | 85% | 93% | 91% | 79% | 77% | 79% | – | – | 2,850 | 30 min |
| `base_10m` | 10M steps | 88% | 96% | 90% | 86% | 81% | 82% | 11.1% | 91% | 4,570 | 37 min |
| `rec_10m` | 10M steps, **memory (GRU)** | **91%** | 92% | 94% | 88% | **89%** | 84% | 8.6% | 91% | 3,250 | 51 min |
| `fs2_20m` | 20M decisions **every 2 ticks** (same game time as 10M at 4 ticks), γ 0.995 | 87% | 95% | 89% | 82% | 80% | 78% | 11.7% | 92% | 4,815 | 70 min |
| `near_10m` | 10M steps, **near waypoint** (3 route tiles ahead) next to the 12-tile one | 88% | 95% | 89% | 85% | 84% | 83% | 10.0% | 94% | 4,513 | 39 min |
| `near_rec_10m` | 10M steps, **near waypoint + memory** | **93%** | 97% | 94% | 90% | 90% | **88%** | 6.8% | 93% | 3,267 | 51 min |
| `best_30m` | 30M steps, near waypoint + memory | **93%** | 100% | 94% | 91% | 88% | 89% | 6.1% | 96% | 3,285 | 2 h 34 min |
| `long_v3` | **50M steps** | **92%** | 98% | 92% | 89% | 88% | 84% | 7.8% | 97% | 4,690 | 3 h |

Curves: [memory.png](../results/training/memory.png).

Findings:
- **Longer training helps a lot, then levels off.** Training success rises from 75% at 5M to 91% at 10M and about 97% from 25M on; the last 25M steps add little. Held-out 92%: a gap of about 5 points to the training worlds is opening (more training worlds would close it).
- **Memory helps on unseen worlds at equal training:** 91% vs 88% overall, and 89% vs 81% on the longest routes, with fewer timeouts (8.6% vs 11.1%). The training curves are the same, so memory doesn't speed learning on known worlds; it generalizes better. With 10M steps it nearly matches the 50M-step run without memory. One seed each, so the overall +3 points is suggestive; the +8 on long routes is the clearer signal. Cost: 29% slower per step (the update replays sequences).
- **Deciding every 2 ticks instead of 4 does not help** (87% vs 88% at the same game time) and takes twice the wall-clock time. The mistimed jumps are not about reaction time. Decisions stay at every 4 ticks.
- The PC ran faster tonight (4,500–4,700 steps/s against 2,850 before) with the other programs closed.

### What the 50M-step model still fails

24 of its 62 recorded failures were rendered (`results/training/long_v3/failures/`). Two clear patterns:
- **Detours hidden by the waypoint distance.** Example `eval_02_01` (route of 7): the bot starts on a small ledge next to a wall; the route steps 1 tile right, drops 5, and goes 1 tile left under the ledge to the target. The bot stands at the ledge edge pushing down-left into the wall for the whole episode. The waypoint is 12 route tiles ahead, already past the turn, so it points down-left too: the first move (right) is invisible to the policy. This matches your observation that small detours work and bigger ones don't. **Next experiment: a near waypoint (3 tiles ahead) next to the far one**, so the immediate next move is always visible. Cheap: 5 more numbers in the goal input.
- **Flat jumps under a low ceiling** (`eval_02_05`): the route crosses a 5-tile gap from a ledge with a ceiling just above. The planner lets the body move sideways through the air there, but with no room to jump the bot only falls. This is planner optimism (it doesn't model head room for jumps); it matters only in a few scenarios.
- Also still seen: tight pockets (`eval_01_09`, failed by both models), overhang approach angles (`eval_01_11`).


## Oct 19 morning: near waypoint, evaluation noise, the hardest scenarios

**Near waypoint: no held-out gain** (88.5% vs 88.3% for `base_10m`), although it learns the training worlds faster (94% vs 91%) and is 3 points better on the longest routes. The detour case that motivated it (`eval_02_01`) still fails sometimes: the near point mostly says "down", while the bot needs to shuffle about one more tile to the right before its 20 px body clears the ledge. That is a sub-tile body-position detail neither waypoint conveys.

**Evaluation noise is large.** The 512-scenario held-out set gives one standard error of about ±1.4 points. Failures are partly luck: `base_10m` and `near_10m` share 41 failed scenarios, and 27 and 29 differ. Differences under about 3 points between single runs should not decide anything. Next decisions will use a doubled evaluation set and, where it matters, a second seed.

**18 scenarios fail for every model** (`base_10m`, `rec_10m`, `near_10m`, `long_v3`); rendered in `results/training/common_failures/`. Of 8 inspected:

| Kind | Count | Examples |
| --- | --- | --- |
| Underground cabins and structures: platform floors and roofs, wooden walls, doors | 4 | `eval_01_04`, `eval_02_00`, `eval_02_04`, `eval_02_06` |
| Tight passages: a narrow 8-tile vertical shaft, a pit with a tight exit | 2 | `eval_02_07`, `eval_01_06` |
| Hill lip, very long route | 2 | `eval_01_01`, `eval_01_03` |

The cabin cluster is the clearest lead. Routes there drop through platforms (only possible by holding down while standing on one) or go through doors (they open only when walked into at floor level). Both are rare in training scenarios. Two possible fixes:
- sample hard scenarios more often (Prioritized Level Replay: replay scenarios with low success);
- add scenarios that must pass a platform or a door.


**Near waypoint + memory together: 92.6% held-out at 10M steps**, the best result so far, above the 50M-step run without them (91.8%) in a fifth of the training. Caverns 88% (the hardest layer; 82–84% for every other run), fewest timeouts (6.8%). Neither addition alone did this well (memory 90.6%, near 88.5%): the two seem to work together. The memory may let the policy use the near point's short-term direction (go right first, then down) over several decisions. Still one seed: the next decisive comparison uses the 1,024-scenario evaluation. `best_30m` (near + memory, 30M steps) started automatically.


## Oct 19 midday: the best model so far

`best_30m` = near waypoint + memory, 30M steps (2.5 hours). Larger held-out evaluation (1,024 scenarios, 128 per band per world; ± is one standard error):

| Model | Held-out | 5–15 | 15–30 | 30–60 | 60–120 | Surface | Underground | Cavern |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **`best_30m`** | **94.4% ± 0.7** | 99% | 94% | 95% | 89% | 98% | 92% | 93% |
| `long_v3` (50M, neither) | 92.9% ± 0.8 | 98% | 93% | 94% | 86% | 97% | 90% | 91% |

- `best_30m` is the best model: +1.5 points with 40% less training, largest on long routes (+3) and in caverns.
- On the 512 set it scores 93.2%, barely above `near_rec_10m` (92.6% at 10M). Its training success is 96%, so more steps on the same 6 worlds now mostly improve the training worlds. **More training worlds** is the next lever for unseen terrain.
- Watch it: `python -m navigate.watch --run best_30m` (from `Training`).

## Oct 19 afternoon: prioritized replay, and the larger evaluation

1,024-scenario held-out set (± one standard error):

| Model | Held-out | 5–15 | 15–30 | 30–60 | 60–120 | Cavern | Timeouts |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `near_rec_10m` (near + memory, 10M) | 91.5% ± 0.9 | 99% | 92% | 91% | 85% | 89% | 8.0% |
| `replay_10m` (near + memory + **replay of hard scenarios**, 10M) | 91.6% ± 0.9 | 97% | 92% | 92% | 86% | 89% | 7.9% |
| `best_30m` (near + memory, **30M**) | **94.4% ± 0.7** | 99% | 94% | 95% | 89% | 93% | 5.2% |

- **Prioritized replay brings no gain** (91.6% vs 91.5%). Half the episodes went to the scenarios the bot was failing, but the held-out result is unchanged. The hard cases (cabins, tight passages) seem to need something other than repetition, e.g. scenarios that teach dropping through platforms and passing doors.
- **The larger evaluation corrects the 512-set number for `near_rec_10m`** (91.5% instead of 92.6%): the smaller set was lucky by about one standard error. Decisions from here on use the 1,024 set.
- With near + memory, 30M steps instead of 10M gives +3 points held-out.

### Robustness fixes found on the way

- **Orphan servers:** an evaluation whose Python process died left its two servers running, holding memory and the mod file (which blocked installing a new build). Training servers now exit when their learner disconnects.
- **One faulty bot stopped a whole server:** in `worlds12_10m` a bot on `train_10` ended up outside the world; its update then threw every tick, which aborted the rest of the tick (including the environment's decision step), so the learner waited forever. Bot updates now catch exceptions per bot, and a faulted or out-of-world bot's episode ends as a death and is logged (position, velocity, scenario) to find the cause.
- **Duplicate runs:** stopping a queue script did not always stop its shell, so a stale copy started a second `replay_10m` on the same port. Both were stopped, and `replay_10m` was rerun once.
- **12 worlds fit in memory** (each server uses about 0.93 GB). Launching 12 servers at once takes a while; training then runs at the usual speed (3,200 steps/s with memory).

## Oct 19 afternoon: 12 training worlds

`worlds12_10m` = near waypoint + memory, 12 training worlds × 16 bots (same 192 bots as 6 × 32), 10M steps. 1,024-scenario held-out set:

| Model | Held-out | 5–15 | 15–30 | 30–60 | 60–120 | Surface | Underground | Cavern | Training win (end) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `near_rec_10m` (6 worlds) | 91.5% ± 0.9 | 99% | 92% | 91% | 85% | 96% | 89% | 89% | 93% |
| `worlds12_10m` (12 worlds) | 91.4% ± 0.9 | 97% | 94% | 90% | 85% | 98% | 90% | 86% | 88% |

- **No difference at 10M steps.** With 12 worlds the training success is lower (more variety, less practice per world) but held-out is the same: at this length the model is not yet overfitting 6 worlds.
- The train/held-out gap only appears with longer training (`best_30m`: 96% training, 94% held-out), so 12 worlds may pay off in a long run. That needs a 30M-step run on 12 worlds to tell.

## Oct 19 evening: damage penalty, webs per episode, a collapsed run

Your decisions:
- Damage avoidance belongs to Navigate itself; the full hazard stage comes later together with random equipment and entities.
- Now only a small reward penalty for HP lost: −5 per full life (losing all life costs as much as dying; not counted on the decision a bot dies).
- Cobwebs a bot breaks stay broken until its episode ends (you saw them come back while a bot was still crossing).

`final12_50m` (near + memory, 12 worlds, damage penalty, seed 0) **collapsed** after the curriculum opened all bands. At 0.54M steps it won 13%, against 43% for the 12-world run without the penalty, and its policy entropy was rising. Stopped.

Diagnostic `diag_pen5`: the same new code (damage penalty, webs per episode) on 6 worlds is healthy through 1.5M steps (band win rates 93 / 80 / 69 / 60%, on the usual curve). So the new code does not break learning. The collapse was either bad luck (PPO occasionally takes a bad update) or specific to 12 worlds. `final12_50m` was restarted with seed 1. If it collapses too, the final run falls back to 6 worlds.

**Cause found: oversized policy updates.** Seed 1 collapsed in the same place. In both collapsed runs the KL per update (how far one update moves the policy) rose to 0.4–0.5 just before the collapse; healthy runs stay at 0.002–0.08. The policy got thrown off course by a few oversized updates, then wandered randomly (entropy up, timeouts up). Why the 12-world setup provokes them is not clear yet.

Fix: **target KL** (`--target-kl`, as in SB3). A minibatch whose KL exceeds 1.5 × the target is skipped, and the update's remaining epochs are cancelled. With 0.03, `final12_50m` (seed 1) stepped in once, at iteration 13, and then trained normally through 1M steps (band win rates 92 / 77 / 63 / 48%, KL 0.006–0.011 per update). It is now running to 50M steps (about 5 hours).

### The final run's checkpoints (1,024-scenario held-out set)

`final12_50m`: near waypoint + memory, 12 worlds, damage penalty, target KL 0.03, seed 1.

| Model | Held-out | 5–15 | 15–30 | 30–60 | 60–120 | Cavern | Timeouts |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `best_30m` (6 worlds, 30M) | 94.4% ± 0.7 | 99% | 94% | 95% | 89% | 93% | 5.2% |
| `final12_50m` at 10M | 94.1% ± 0.7 | 99% | 95% | 93% | 90% | 92% | 5.7% |
| `final12_50m` at **20M** | **95.6% ± 0.6** | 99% | 96% | 96% | 91% | 94% | 3.9% |

- **12 worlds pay off with longer training.** At 10M the run matches `best_30m` (at 30M), and from 10M to 20M it gains another 1.5 points held-out. At 10M steps alone (Oct 19 afternoon) 12 worlds showed no gain; the extra variety needs longer training to show.
- The 20M copy is the new best model. The run continues to 50M; the 30M and 40M copies are evaluated as they come, and the best copy becomes the final Navigate model.

**Held-out levels off at about 30M steps:** 10M 94.1%, 20M 95.6%, **30M 96.2% ± 0.6**, 39M 96.1%. The run stopped at 39.8M: saving the 40M copy failed partway (a write error, not a full disk; probably the file was briefly locked), and the last good model file was kept.

**Final Navigate model v1 = `navigate_v1`** (the 30M copy of `final12_50m`): near waypoint + memory, 12 training worlds, damage penalty, target KL, Tsunami in a Bottle. **96.2% on unseen worlds** (1,024 scenarios): 99.2% / 97.3% / 95.7% / 92.6% by band, caverns 95.5%, timeouts 3.6%. Watch it: `python -m navigate.watch --run navigate_v1`.

## Oct 20 night: the physics progress reward (option C)

Movement graphs (sampler v2) for 6 training and 2 held-out worlds: 174k–191k standing spots and 2.2–2.5M safe moves per world; **92–96% of each world's scenarios are physically reachable** (the rest keep the grid distance). About 12 minutes per world with 6 servers.

`phys_10m` = near waypoint + memory, 6 worlds, 10M steps, **progress reward from the physics route distance** (held in the air); waypoints and the win test still from the grid planner. 1,024-scenario held-out set:

| Model | Held-out | 5–15 | 15–30 | 30–60 | 60–120 | Cavern | Timeouts |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `near_rec_10m` (grid reward) | 91.5% ± 0.9 | 99% | 92% | 91% | 85% | 89% | 8.0% |
| **`phys_10m`** (physics reward) | **93.3% ± 0.8** | 98% | 93% | 93% | **88%** | **93%** | 6.3% |

- **+1.8 points overall, largest on long routes (+3.5) and in caverns (+3.8)**, where the grid reward misled the bot most, and fewer timeouts.
- **Not yet a clean comparison:** `phys_10m` also has the damage penalty, the target KL and webs-per-episode, which `near_rec_10m` did not. The control `grid_ctrl_10m` (identical settings, grid reward) runs next.

**The clean control says the physics reward itself makes no measurable difference.** `grid_ctrl_10m` has exactly `phys_10m`'s settings with the grid reward:

| Model (10M steps, 1,024 set) | Held-out | 5–15 | 15–30 | 30–60 | 60–120 | Cavern | Timeouts |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `near_rec_10m` (old settings, grid reward) | 91.5% ± 0.9 | 99% | 92% | 91% | 85% | 89% | 8.0% |
| `grid_ctrl_10m` (new settings, grid reward) | **93.4% ± 0.8** | 98% | 94% | 95% | 86% | 92% | 5.9% |
| `phys_10m` (new settings, physics reward) | 93.3% ± 0.8 | 98% | 93% | 93% | 88% | 93% | 6.3% |

- The +1.8 over `near_rec_10m` came from the target KL, the damage penalty and webs-per-episode, not from the physics reward.
- The physics reward is about 2 points better on the longest band and in caverns. With 256 scenarios per band that is within the noise, so it is not shown.
- Possible reasons:
  1. With the near waypoint and memory, the bot already copes with most routes where the grid reward was misleading.
  2. The physics graph still misses some moves (4–8% of scenarios fall back to the grid distance).
  3. The cases it targets (run-ups, approach angles) are a small share of all failures.

  A targeted test on those cases specifically (scenarios whose physics route differs most from the grid route) would separate these.

**Targeted check: no difference even where the planners disagree.** Both models re-evaluated on the 1,024 set with per-scenario outcomes (both 93.1% overall), grouped by how much longer the physics route is than the grid route (route time ÷ grid distance):

| Physics route vs grid route | Scenarios | Grid reward | Physics reward | Solved only by grid / only by physics |
| --- | --- | --- | --- | --- |
| Off the physics graph | 49 | 77.6% | 75.5% | 5 / 4 |
| Similar (< 1.3×) | 747 | 94.4% | 94.4% | 14 / 14 |
| Longer (1.3–2×) | 196 | 92.3% | 92.3% | 8 / 8 |
| Much longer (≥ 2×, where run-ups and detours are) | 32 | 90.6% | 93.8% | 1 / 2 |

**Conclusion: option C (physics route distance as the progress reward) brings no measurable gain** at 10M steps, not even on the routes it targets. The accuracy of the progress reward is not what limits the bot. A useful negative result for the thesis: the coarse grid reward is good enough when the bot has the route waypoints and memory.

What remains open:
- Option B (physics waypoints in the observation) as an upper bound: does *telling* the bot about run-ups help, when a better reward does not?
- Using the physics graph for what it measured well: scenario reachability (92–96% of scenarios physically reachable, the rest flagged).

## Oct 20 night: where the bot gets stuck at ledges

The user, watching `navigate_v1` (the final 30M model, 96.6% held-out), saw it shaking left and right on a ledge above a nearby target instead of walking to the ledge's end and dropping; the same under a ledge with the target on top.

### A planner squeeze (7 of navigate_v1's 37 failures)

7 of the 37 held-out failures end on one tile of `eval_02` (3869, 396). The probe (`navigate.probe`: action probabilities at a tile, fresh start vs arriving there) shows the bot pressing left with probability 1.00 at speed 0: its head is against an overhang and its feet on the ledge, and the opening below is 1 tile wide; the body is 1.25 tiles. The grid planner allowed it because a cell counts as passable with room on either side, and the ledge cell (room only on the right) connects to the cell below (room only on the left).

Fix: `-plannerbody` (off by default; `PathDistanceField` consistentBody). A drop must keep one clear side column, counting full blocks only. Steps up are exempt: walking into a 1-tile ledge lifts the player onto it in one tick (`Collision.StepUp`). Slopes and half blocks don't block. Checked against the bot's outcomes (`navigate.planner_check`):

| Rule | eval scenarios made unreachable | Of those in the 1,024 set: solved by navigate_v1 |
| --- | --- | --- |
| Same side, any solid tile, up and down | 60 | 20 of 31 (too strict) |
| Full blocks only | 24 | 3 of 11 (all 1-tile steps up) |
| **Full blocks only, drops only** | **12** | **0 of 8** |

### Hand-made tests (`navigate.handmade`)

Small structures in a separate world (`handmade`), one thing varied at a time, 8 tries each:
- **drop:** bot on a 1-tile-thick ledge (open only at its left end), target on the floor at column c (0 = ledge end, + = under the ledge), ledge height H;
- **climb:** the same structure, bot under the ledge, target on top;
- **pocket:** a C-shaped pocket 3 tiles tall opening toward the bot, target behind it.

`navigate_v1`:

| Test | Result |
| --- | --- |
| drop, target beyond the ledge end (c ≤ 0) | 8/8 at every height |
| drop, target under a 4- or 6-tile ledge (c ≥ 4) | 0–2 / 8 |
| drop, target under a 10-tile ledge | 8/8 |
| climb onto the ledge from under it | 0–6 / 8 (23% overall) |
| pocket | 8/8 |

The ledge height mattering, not the direction alone, is explained by the far waypoint. Probed at the ledge end (H = 6, target under the ledge): the 12-step waypoint is at (+4.5, +5) tiles, back under the ledge (12 route steps go off the edge, down and back right), and the policy follows it right (probability 0.93). With H = 10 the 12 steps stay in the drop shaft, the waypoint is at (+1.5, +9) and the bot steps off (left 0.68–0.96). Climbs fail the same way: near the ledge end the waypoint jumps onto the ledge top behind the bot.

### Line-of-sight waypoint (`los=1`)

New observation option: the far waypoint is the furthest route point, up to 12 ahead, with every route point up to it in line of sight from the bot (`Collision.CanHitLine`). `navigate_v1` with it, **no retraining**:

| | Without | With line of sight |
| --- | --- | --- |
| hand-made drops | 63% | **100%** |
| hand-made climbs | 23% | **100%** |
| hand-made pockets | 100% | 100% |
| held-out 1,024 set | 96.6% | 97.1% (9 fixed, 4 broken) |
| held-out, without the 8 squeeze scenarios | 97.3% | 97.8% |

The held-out worlds have few short drops under ledges, so the effect there is small; the hand-made cases are the situations the user saw. `los_10m` (trained with it) runs tonight.

## Oct 20 night: two equipment loadouts

Does mixed equipment need much more training? Three 10M runs with `grid_ctrl_10m`'s settings, each evaluated on both loadouts (1,024 sets; the "no extra jump" set holds the scenarios reachable with a 6-tile jump, `_j6`):

| Model (10M steps) | With Tsunami | Without extra jump | Mean |
| --- | --- | --- | --- |
| `grid_ctrl_10m` (trained with Tsunami only) | **93.1% ± 0.8** | 83.5% ± 1.2 | 88.3% |
| `none_10m` (trained without only) | 87.3% ± 1.0 | 83.3% ± 1.2 | 85.3% |
| `mix_10m` (trained 50/50) | 91.8% ± 0.9 | **85.2% ± 1.1** | **88.5%** |

- **Mixing costs little at the same budget:** `mix_10m` is within noise of the specialist on each loadout (−1.3 with Tsunami, +1.7 without), and has the best mean.
- **Training with Tsunami transfers to no extra jump** (83.5%, the same as training without it), but not the reverse: `none_10m` never learns to use the double jump (87.3% with it).
- **Without the extra jump everything is harder** (83–85%): no mid-air correction, more precise jumps. The 30–60 and 60–120 bands drop most (77–81% and 73–75%).
- For the planned random-equipment stage: train on the mixture from the start; the cost per loadout looks small, at least for two loadouts that differ in jump height.

## Oct 20 night: more bending routes in training

Success falls with how much the route bends away from the target (route length ÷ straight-line distance): `navigate_v1` 98.9% below 1.3×, 90.6% at 1.7–2.5×, 88% above; the 10M models 71–77% above 1.7×. Such scenarios are only 4–15% of training episodes (rarest in the short bands the curriculum starts with). `detour_10m` = `grid_ctrl_10m` with 30% of episodes drawn from scenarios with a ratio of at least 1.7 (`--detour 0.3`), evaluated on the 1,024 set and on all 316 held-out scenarios with that ratio (`--min-detour 1.7`):

| Model (10M steps) | 1,024 set | 316 detour scenarios |
| --- | --- | --- |
| `grid_ctrl_10m` | 93.1% ± 0.8 | 81.3% ± 2.2 |
| `detour_10m` | 93.8% ± 0.8 | **85.4% ± 2.0** |
| `navigate_v1` (30M, 12 worlds), for reference | 96.6% | 87.3% ± 1.9 |

Paired on the same scenarios: on the detour set 24 solved only by `detour_10m`, 11 only by `grid_ctrl_10m` (McNemar z = 2.2); on the 1,024 set 33 vs 25 (z = 1.05). **Oversampling bending routes helps on them (+4 points) at no cost elsewhere**; at 10M steps it closes most of the gap to the 30M model on that set.

## Oct 20 morning: training with the line-of-sight waypoint

`los_10m` = `grid_ctrl_10m` with `los=1` (all 10M steps, 6 worlds; hand-made: 8 tries per variant, planner route lengths as time limits):

| Model | 1,024 set | 60–120 band | 316 detour scenarios | hand-made drop | hand-made climb | hand-made pocket |
| --- | --- | --- | --- | --- | --- | --- |
| `grid_ctrl_10m` | 93.1% ± 0.8 | 85% | 81.3% ± 2.2 | 76% | 14% | 98% |
| `detour_10m` | 93.8% ± 0.8 | 87% | 85.4% ± 2.0 | 91% | 73% | 100% |
| **`los_10m`** | **94.9% ± 0.7** | **91%** | **87.0% ± 1.9** | **100%** | **93%** | 100% |
| `navigate_v1` (30M, 12 worlds) | 96.6% | 94% | 87.3% ± 1.9 | 64% | 21% | 96% |

Paired against `grid_ctrl_10m`: 1,024 set 42 solved only by `los_10m`, 23 only by `grid_ctrl_10m` (z = 2.4); detour set 28 vs 10 (z = 2.9). **The line-of-sight waypoint is the largest single gain since the near waypoint**: the long routes gain most, and at 10M steps it matches the 30M model on bending routes while solving the ledge cases that model fails. Oversampling bending routes also helps, less (and was not combined yet).

Next: `losdetour12_30m`, `navigate_v1`'s setup (12 worlds, 30M steps) with both changes, as the candidate for `navigate_v2`.

## Oct 20 morning: navigate_v2

`losdetour12_30m` = `navigate_v1`'s setup (12 worlds, 16 bots each, seed 1, 30M steps) with the line-of-sight waypoint and 30% bending routes:

| | `navigate_v1` (30M) | **`navigate_v2`** (30M) |
| --- | --- | --- |
| 1,024 set | 96.6% | 96.6% ± 0.6 (paired: 15 solved only by each) |
| … without the 8 planner-squeeze scenarios | 97.3% | 97.3% |
| 316 detour scenarios | 87.3% | **90.2%** (paired 19 vs 10, z = 1.7) |
| hand-made drop / climb / pocket | 64% / 21% / 96% | **100% / 100% / 100%** |
| at 10M steps (1,024 set) | 94.1% | 96.4% |

- The 1,024 set looks saturated around 96.5–97%: the two models tie there; the gains are where the old waypoint misled (ledges) and on bending routes.
- v2 reaches v1's final score by 10M steps.
- Evaluation noise check: two evaluations of the same 10M checkpoint gave 95.4% and 96.4% (sampled actions). Single-evaluation differences of about a point are noise; paired comparisons on the same scenarios are the reliable test.

`results/training/navigate_v2/` holds the model, config and evaluations. Watch it with `python -m navigate.watch --run navigate_v2`.

### v1 vs v2 with repeated evaluations

Why a tie on the 1,024 set but a gain on bending routes? Bending routes (≥ 1.7×) are only 134 of the 1,024 scenarios (13%), and on those 134, two evaluations of the same model differ by about 2 points (v1: 89.6% then 87.3%, 11 outcomes flipped). Both models were evaluated 5 times on both sets:

| | `navigate_v1` (5 runs) | `navigate_v2` (5 runs) | v2 − v1, paired per scenario |
| --- | --- | --- | --- |
| 1,024 set | 96.56% (runs 96.2–97.0) | 96.80% (96.4–97.1) | +0.23 ± 0.31 (z = 0.8) |
| 316 detour scenarios | 87.91% (86.7–88.6) | 89.94% (88.6–90.5) | +2.0 ± 1.2 (z = 1.75) |

- The 1,024 set is a tie. A +2 gain on 13% of it adds about 0.3 points overall.
- On bending routes v2 is ahead in all 5 runs (better on 38 scenarios on average, worse on 20), but z < 2: the remaining uncertainty comes from the few hard scenarios, not from evaluation runs (run-to-run sd 0.8). A larger bending-route set would settle it.
- Run-to-run sd on the 1,024 set is about 0.3 points; the binomial ± 0.6 overstates the noise of comparing two models on the same fixed scenarios.
- The clear difference is the ledge situations (hand-made: 100% vs 64% / 21%), which are rare in the generated scenarios.

### A larger bending-route test set

`navigate.bend_set` samples new scenarios from the two held-out worlds with fresh seeds (the worlds are not regenerated) and keeps routes at least 1.7× the straight line, leaving out the main set's scenarios: 1,136 scenarios (`eval_01_bend`, `eval_02_bend`; 150 per band, fewer in 5–15 where bending routes are rare). Evaluated 3 times per model (`evaluate --set _bend`):

| | runs | mean |
| --- | --- | --- |
| `navigate_v1` | 93.2 / 92.9 / 92.6 | 92.9% |
| `navigate_v2` | 95.2 / 95.1 / 95.3 | **95.2%** |

Paired per scenario: **+2.3 ± 0.6 points (z = 4.1)**, v2 better on 76 scenarios, worse on 36. With enough bending scenarios the gain is clear; the 316-scenario set was too small to show it.

### More pocket variants

The user's C-shape (bot inside a small pocket, has to back out to jump over) reproduced: bot starting inside a pocket with a 5-tile lip: `navigate_v1` 1/8, `navigate_v2` 8/8. With a 3-tile lip, or a back wall 2 tiles taller than the lip, both 8/8.

### What navigate_v2 still fails

One recorded evaluation of the 1,024 set (`eval_big_rec`, 43 failures counting repeats; pictures in `results/training/navigate_v2/failures/`):

| Kind | Failures | What happens |
| --- | --- | --- |
| Planner squeeze (unreachable with `-plannerbody`) | 10 | the `eval_02` overhang drop (8), one unreachable start (2) |
| Stuck off the route / wandering | 16 | dropped into a pit or side cave off the route and never got back; complex cave topology |
| Died | 7 (5 scenarios) | long jumps over lava to small platforms; long falls without using the double jump to break them |
| Ledges and gaps | 10 | climbs of 5+ tiles, drops off edges, gaps |

- With `-plannerbody` the squeeze cases leave the set (they are not solvable).
- The deaths are the planned hazard stage: damage avoidance and breaking long falls with the double jump (which the user noticed the bot rarely does).
- Getting back after leaving the route (pits, side caves) is the biggest remaining policy weakness.

## Oct 20 day: ablation and second seeds (10M steps, 6 worlds)

| Model | Line of sight | 30% bending routes | Seed | 1,024 set | 316 detour scenarios | hand-made drop / climb / pocket |
| --- | --- | --- | --- | --- | --- | --- |
| `grid_ctrl_10m` | | | 0 | 93.1% | 81.3% | 76 / 14 / 98 |
| `grid_ctrl_10m_s2` | | | 2 | 93.5% | 83.5% | 75 / 33 / 74 |
| `detour_10m` | | ✓ | 0 | 93.8% | 85.4% | 91 / 73 / 100 |
| `los_10m` | ✓ | | 0 | 94.9% | 87.0% | 100 / 92 / 100 |
| `los_10m_s2` | ✓ | | 2 | 94.7% | 86.7% | 100 / 97 / 100 |
| `losdetour_10m` | ✓ | ✓ | 0 | **96.6%** | 86.1% | 100 / 95 / 100 |

- **The line-of-sight gain replicates across training seeds.** Averaged over both seeds, paired per scenario: +1.6 ± 0.6 points on the 1,024 set (z = 2.8), +4.4 ± 1.4 on the detour set (z = 3.2). The hand-made ledge behaviours are stable with it (climbs 92–97%) and fragile without (climbs 14–33%, pockets 74–98% between seeds).
- **Both changes together** reach 96.6% at 10M steps on 6 worlds, `navigate_v1`'s 30M / 12-world score; paired against `los_10m`: 29 scenarios solved only with both, 12 only with line of sight alone (z = 2.7). On the small detour set the two line-of-sight runs are within noise (13 vs 10); the bending-route set evaluation follows.

**On the 1,136-scenario bending-route set** (2–3 evaluation runs each):

| Model | Bending-route success |
| --- | --- |
| `grid_ctrl_10m` / `_s2` | 88.7% / 89.3% |
| `detour_10m` | 90.8% |
| `los_10m` / `_s2` | 92.6% / 93.4% |
| `losdetour_10m` | 92.9% |
| `navigate_v1` (30M) | 92.9% |
| `navigate_v2` (30M) | **95.2%** |

Paired per scenario: line of sight vs control over both seeds **+4.0 ± 0.6 (z = 7.3)**; bending routes alone vs control +2.1 ± 0.7 (z = 3.0); adding bending routes on top of line of sight +0.3 ± 0.5 (no effect here, though +1.7 on the 1,024 set, z = 2.7). Once the waypoint is right, extra practice on bending routes no longer helps on them.

Also: `navigate_v2`, trained with Tsunami only, gets 86.7% without the extra jump (`mix_10m` 85.2%, `grid_ctrl_10m` 83.5%).

## Oct 20 afternoon: a "blocked" input does not help

Snags (pressing left or right while barely moving, `evaluate` now saves the longest run per episode): in one evaluation of `navigate_v2`, 12 of 29 failures pressed while blocked for 40+ decisions (the planner squeeze, slope snags such as `eval_02` (1262, 351): left 1.00 at speed 0, jump 0.00). `losblocked_10m` = `los_10m` + `blocked=1` (decisions in a row pressing without moving, ÷ 20):

| | `los_10m` | `losblocked_10m` |
| --- | --- | --- |
| 1,024 set (2 runs) | 96.0 / 95.6% | 95.2 / 96.0% |
| failures with a 40+ decision snag (1,024 set, 2 runs) | 11 / 10 | 7 / 5 |
| bending-route set | 92.3% | 92.9% |
| failures with a 40+ decision snag (bending routes) | 24 | 10 |
| hand-made drop / climb / pocket | 100 / 92 / 100 | 100 / 92 / 100 |

Paired: −0.2 ± 0.5 on the 1,024 set, +0.6 ± 0.7 on bending routes. **The input halves the long snags but not the failures**: the bot gets free and then fails otherwise, so the snags were a symptom. Left off.

## Oct 20 evening: navigate_v3 (mixed loadouts)

`losdetourmix12_30m` = `navigate_v2`'s setup with half the episodes without the extra jump (`--loadouts tsunami,none`; `navigate.scenario_set` made the missing `_j6` sets for train_07–12 from the existing worlds). 3 evaluations each on the 1,024 sets:

| | `navigate_v2` | **`navigate_v3`** | v3 − v2, paired |
| --- | --- | --- | --- |
| with Tsunami | 96.6 / 97.3 / 96.3 | 96.8 / 96.3 / 96.8 | −0.1 ± 0.3 |
| without the extra jump | 86.7 / 86.1 / 85.2 | 88.5 / 88.6 / 87.7 | **+2.3 ± 0.5 (z = 4.2)** |
| bending routes (1 run) | 95.2 (3-run mean) | 95.0 | |
| hand-made drop / climb / pocket | 100 / 100 / 100 | 100 / 93 / 100 | |

**Training on both loadouts costs nothing with Tsunami and gains 2.3 points without it**, at the same 30M budget: mixed equipment does not need much more training (the user's worry from Oct 19), at least for two loadouts. `results/training/navigate_v3/` holds the model; it is the best model for both loadouts.

**Second seed of both changes** (`losdetour_10m_s2`): 95.4% on the 1,024 set, 93.6% on bending routes, hand-made 100 / 96 / 100. Over both seeds, paired per scenario, both changes vs line of sight alone: **+1.2 ± 0.5 on the 1,024 set (z = 2.5)**, +0.2 ± 0.5 on bending routes. The extra bending-route practice helps overall, not on bending routes themselves, once the waypoint is right.

## Oct 20 evening: how diverse are the training scenarios?

The user noticed that most watched scenarios are "hold left or right and jump"; the bot failed one where it had to jump out of honey onto a ledge. `navigate.route_features` traces every scenario's planner route and counts what it passes through. Over all 14,400 training scenarios (12 worlds; the held-out worlds look the same):

| Route passes through or needs | Share |
| --- | --- |
| honey | **0.0%** |
| water | 0.9% |
| dropping through a platform | 1.8% |
| turning back 3+ times (switchbacks) | 0.4% |
| cobwebs | 6.9% |
| turning back at least once | 15.2% |
| climbing 7+ tiles in a row | 20.0% |
| dropping 6+ tiles in a row | 23.5% |

Two causes: starts and targets are placed on dry standable ground, and the planner's liquid costs (water 2, honey 4) route around liquids when it can. Plan agreed with the user: a fixed list of movement categories from the game's mechanics (liquids, webs, platforms, doors, slopes, ice and honey-block floors, ropes, conveyor belts, climbs, drops, gaps, switchbacks), quotas per category in training, targeted generation in the real worlds and randomized obstacle templates for categories the worlds rarely produce, and a held-out test set per category. Failures only point to categories; their scenarios never go into training.

## Oct 20 night: category quotas, and what honey really allows

**Category scenarios.** `generate_category_scenarios` (Common/Scenarios/CategoryScenarios.cs) picks a tile of the category (honey or water pool, cobweb, platform, door, ice or honey-block floor; any spot for switchbacks), a target near it and a start whose planned route has the category. `navigate.category_sets` made a held-out test of 100 per category per held-out world (`eval_0X_cat`, 1,550 scenarios) and training sets of about 300 per category per training world (`train_XX_cat`). `--categories 0.3` makes 30% of the training episodes draw a category uniformly, then a scenario of it.

**Training with the quota** (`cat_10m`, `cat_10m_s2` = `losdetour_10m`, `_s2` + `--categories 0.3`; 10M steps), paired per scenario over both seeds:

| Test | without | with | pooled |
| --- | --- | --- | --- |
| category tests (1,541 feasible) | 93.1 / 92.9 | 92.7 / 94.4 | +0.6, z = 1.4 |
| 1,024 set | 96.6 / 95.4 | 96.9 / 95.7 | +0.3, z = 0.8 |
| bending routes | 93.1 / 93.6 | 93.3 / 93.9 | +0.3, z = 0.6 |
| hand-made | 100 / 96 / 100 both | 100 / 96–97 / 100 | — |

Per category (seed 0 / seed 2): switchback 84.0 → 88.8 / 87.0 → 92.3 (32 vs 15 scenarios, **z = 2.5**); honey 80.8 → 81.9 / 80.8 → 83.4 (z = 1.2); honey_block 93.9 → 84.4 / 88.9 → 95.0 (z = −1.0); the rest stay within a point of 95–100%. **The quota helps switchbacks and nothing else measurably.** The models already handle most categories, so the ceiling is not a lack of exposure.

**The honey_block test is two places.** Its 180 scenarios come from 4 areas of 40 × 40 tiles in eval_01 and 3 in eval_02 (one hive each): 19 of the 20 scenarios `cat_10m` lost there are at one spot. A score on it says whether one hive is solved. Honey is clustered too (23–27 areas per world); the other categories spread over 46–85 areas.

**Honey was partly impossible.** Honey success fell with the route's climb out of the pool (84–95% for climbs of 1–8 tiles, 52% for 9, 39% for 10+; 17 of those 49 were never solved by any of 5 models). The planner gave a jump from honey the same 13 tiles as on land. `navigate.liquid_jump` measures it in the game (bots on the floor of pools 1–14 deep, every pattern of jumps, `results/training/liquid_jump*.json`). The feet rise, in tiles:

| From | one jump | with Tsunami's extra jump (best moment) |
| --- | --- | --- |
| dry floor | 6.1 | 13.1 |
| water, any depth | 4.2–8.3 | 11–17 |
| honey 1–3 deep | 3.1 | 10.1 |
| honey 4+ deep | 3.1 | 6.1–6.5 |
| honey block floor | 1.85 | 8.8 |

In honey the body moves at a quarter of its velocity (Player.HoneyCollision) and without flippers there is no swimming, so from a pool 4+ deep the feet never reach the surface without the extra jump. On a honey block, `Player.sticky` divides the jump height by 10 and the jump speed by 5 (Player.cs:18320) and the run speed by 4; the extra jump fires in the air at full strength.

The planner now uses these numbers: the jump height of a cell comes from its take-off ground (`PathDistanceField.HoneyJumpTiles`, `StickyJumpTiles`; the cell or a non-solid neighbouring column, since the 2-column body can leave shallow honey beside a deep part), and a cell on a honey block costs 4 like a honey cell (its time limit was 4 decisions per tile at a quarter of the run speed, about no slack). With it, 7 honey tests become unreachable, all 7 never solved by any model; no solved one is excluded. One switchback (never solved) also becomes unreachable. Without them `navigate_v3`'s honey score is 83%, not 80.5%. The water results are unchanged (water jumps are as high as dry ones).

**Templates** (`navigate.templates`, in progress): randomized honey pits (3–12 wide, 1–6 deep, sides 0–9 tiles high, often a ledge 4–13 above) and honey-block floors (with a step, a wall, a dry gap or a ledge), each in a sealed vault carved out of solid rock, so no existing scenario's route changes. Sites are boxes of 36 × 26 tiles whose 2-tile shell is rock and whose inside is at least 70% rock and holds no existing scenario's start or target (about 47 per world). A trial on a copy of train_01 (40 vaults, 122 reachable scenarios): `navigate_v3` solved 70 of 77 honey-pit and 45 of 45 honey-floor scenarios.

**Training with the templates** (`tmpl_10m`, `_s2` = `cat_10m`, `_s2` with the template rows as two more categories, on the planner with the measured honey jumps; Oct 21, 00:43). Both sides evaluated on the same build, paired per scenario over both seeds:

| Test | `cat_10m` (2 seeds) | `tmpl_10m` (2 seeds) | pooled |
| --- | --- | --- | --- |
| held-out templates (183: 117 honey pits, 66 honey floors) | 94.0 / 93.4 | 92.9 / 92.9 | z = −0.7 |
| category tests (1,541) | 93.5 / 94.9 | 93.6 / 93.9 | z = −1.1 |
| 1,024 set | 96.0 / 96.6 | 95.9 / 96.2 | z = −0.6 |
| bending routes | 93.8 / 93.6 | 93.9 / 93.1 | z = −0.4 |
| hand-made | 100 / 96–97 / 100 | 100 / 98–100 / 100 | |

**The templates do not help, not even on held-out templates.** Honey floors are solved 100% with or without them; honey pits stay at 89–91%. The failures are climbs out of the pit onto a side (out_left / out_right 78–91%). Per category, honey_block rises (z = 3.6, but one hive per world, and the baseline's seed 0 was low there) and ice falls (z = −2.5); with 8 categories tested, both are within what chance gives. `navigate_v3` (30M steps, 12 worlds) scores 96.2% on the templates (honey pits 94.0%), better than every 10M run: **at 10M steps, training length matters more than what the scenarios contain**, and the earlier models were not short of honey or switchback exposure. Category quotas, the templates and the corrected planner stay in the setup (they cost nothing and the planner is now faithful to the game), but they are not the next lever.

## Oct 21 night: navigate_v4 candidate, and the first equipment experiments

**v4 candidate** (`v4cand12_30m` = `navigate_v3`'s setup + the category quota with the template rows, on the planner with measured honey jumps; 30M steps, 12 worlds). Paired against v3 on the same build, one evaluation run each (repeats are queued):

| Test | v3 | v4 | paired |
| --- | --- | --- | --- |
| 1,024 set, Tsunami | 96.1 | 97.2 | 20 vs 9, z = 2.0 |
| 1,024 set, no extra jump | 88.3 | 88.4 | z = 0.2 |
| bending routes | 94.6 | 95.7 | 25 vs 13, z = 1.9 |
| category tests | 95.7 | 95.6 | z = −0.1 |
| templates | 96.2 | 95.6 | 3 vs 4 |
| hand-made | 100 / 93 / 100 | 100 / 99 / 100 | |

**Equipment.** `docs/Movement Equipment.md` catalogues every movement item, buff and mount from the game code. Its derived jump heights match the in-game measurements to 0.1–0.2 tiles. Loadouts are now a table (`Training/loadouts.json`, `-envloadouts`): items by ItemID name, the planner's jump height, and measured abilities (`navigate.gear_measure`: single-jump apex, total apex with every extra jump started at the top of the previous one, number of extra jumps, top run speed). With `-obs gear=1` the policy sees those four numbers, so gear is described by what it does, not by item id. A loadout trains and tests on the scenarios its jump can reach (`navigate.reach_sets`).

| Loadout | Jump / total apex (tiles) | Extra jumps | Split |
| --- | --- | --- | --- |
| none, Hermes Boots | 6.1 | 0 | train |
| Tsunami (± Hermes), Cloud, Fart, Sandstorm | 13.1, 11.1, 16.5, 20.9 | 1 | train |
| Shiny Red Balloon (± Hermes), Cloud in a Balloon | 10.8, 19.5 | 0, 1 | train |
| Blizzard in a Bottle | 14.2 | 1 | held out |
| Frog Leg | 9.0 | 0 | held out |
| Blizzard in a Balloon; Sandstorm in a Balloon + Hermes | 25.3; 36.7 | 1 | held out |
| Bundle of Balloons | 60.0 | 3 | held out |

**Experiment 1** (`gear_10m` with `gear=1`, `nogear_10m` without; 10 training loadouts, 10M steps, 6 worlds; 256 held-out scenarios per loadout). No difference: training loadouts 42 vs 47 (z = −0.5), held-out 22 vs 35 (z = −1.7). Every held-out item already scores 88–97%, and `navigate_v3`, which only ever wore Tsunami or nothing, does as well. **The test was too easy**: every scenario was planned for a 13-tile jump, so a bot can treat any bottle like Tsunami.

**Routes that need the height** (`navigate.height_sets`: planned with the loadout's jump, unreachable with 13 tiles; 31–252 per world and height, about 7% of planned routes). Control: `navigate_v3` wearing Tsunami solves 11.8% of the 20-tile set, so they do need the height.

| Loadout (held-out worlds) | n | `gear_10m` | `nogear_10m` | `navigate_v3` | gear vs no gear |
| --- | --- | --- | --- | --- | --- |
| Fart (train, 16) | 139 | 84.9 | 77.7 | 84.9 | 18 vs 8 |
| Cloud in a Balloon (train, 19) | 245 | 69.8 | 58.0 | 66.1 | 45 vs 16 |
| Sandstorm (train, 20) | 279 | 78.1 | 73.5 | 81.7 | 38 vs 25 |
| Blizzard (held out, 14) | 89 | 79.8 | 53.9 | 71.9 | 29 vs 6 |
| Blizzard in a Balloon (held out, 25) | 424 | 78.3 | 77.4 | 81.8 | 50 vs 46 |
| Sandstorm in a Balloon + Hermes (held out, 36) | 365 | 81.6 | 74.8 | 83.6 | 65 vs 40 |
| Bundle of Balloons (held out, 59) | 355 | **48.2** | 82.8 | 85.4 | **18 vs 141** |

- **Where the height matters, the measured abilities help**: training loadouts 101 vs 49 (z = 4.3); held-out items inside or near the trained range 144 vs 92 (z = 3.4), Blizzard alone +26 points.
- **Bundle of Balloons collapses with them** (z = −9.8): 3 extra jumps and a 60-tile apex, when training never had more than 1 extra jump or 21 tiles. The policy extrapolates its inputs and fails. Coverage of the ability range, not the features, is the problem: the next run adds training loadouts with 2–3 extra jumps (21–58 tiles), Blizzard and the Bundle still held out.
- `navigate_v3` (30M steps) is as good as the 10M runs on most of these without any gear input: longer training matters here too.

**v4 repeated** (3 evaluation runs each, same build): 1,024 set v3 96.1 / 96.1 / 97.0, v4 97.2 / 97.0 / 97.2 (v4 better on 53 scenarios, v3 on 31, z = 2.4); bending routes v3 94.6 / 94.9 / 94.8, v4 95.7 / 95.5 / 96.1 (73 vs 39, z = 3.2); no extra jump tied. **`navigate_v4` = `v4cand12_30m`** (`results/training/navigate_v4/`) is the best model with Tsunami. Since v3 → v4 changed three things (category quota, templates, planner fix) and the 10M versions of each showed nothing, the gain appears only with the 30M budget.

**Experiment 2: training on the routes that need height** (`gear2_10m`, `nogear2_10m` = experiment 1 + `--height`: each higher-jumping training loadout also trains on its `_h<J>` sets, about 12% of its pool). Held-out worlds' height sets:

| Height set | `gear_10m` | `nogear_10m` | `gear2_10m` | `nogear2_10m` | gear2 vs nogear2 |
| --- | --- | --- | --- | --- | --- |
| Fart (train) | 84.9 | 77.7 | 83.5 | 83.5 | 10 vs 10 |
| Cloud in a Balloon (train) | 69.8 | 58.0 | 71.0 | 63.7 | 37 vs 19 |
| Sandstorm (train) | 78.1 | 73.5 | 84.2 | 78.5 | 30 vs 14 |
| Blizzard (held out) | 79.8 | 53.9 | 79.8 | 66.3 | 16 vs 4 |
| Blizzard in a Balloon (held out) | 78.3 | 77.4 | 84.2 | 82.8 | 37 vs 31 |
| Sandstorm in a Balloon + Hermes (held out) | 81.6 | 74.8 | 80.8 | 80.8 | 39 vs 39 |
| Bundle of Balloons (held out) | 48.2 | 82.8 | 61.7 | 60.3 | 63 vs 58 |

- **Practising routes that need height teaches the bot to use it**: against experiment 1, without Bundle, 170 vs 130 with the gear input (z = 2.3) and 204 vs 112 without (z = 5.2). The main sets are unchanged (within 1–2 points per loadout).
- **The gear input still helps on the training loadouts** (77 vs 43, z = 3.1); on held-out items the gain shrinks (z = 1.4).
- **Bundle of Balloons stays hard for both**: with the gear input 48 → 62%, without it 83 → 60%. Learning to exploit height made the policy without gear input misjudge a 3-jump item too. Experiment 3 (training loadouts with 2–3 extra jumps) tests whether coverage fixes it.

**Experiment 3: train on the whole ability range** (`gear3_10m` = `gear2_10m` + 4 training loadouts wearing several extra jumps at once: Cloud + Fart, Sandstorm + Cloud, Tsunami + Fart + Cloud, Balloon + Tsunami + Sandstorm + Cloud; 2–3 extra jumps, apex 21–58 tiles. Blizzard and the Bundle stay held out):

| Height set | `gear2_10m` | `nogear2_10m` | `gear3_10m` | gear3 vs gear2 |
| --- | --- | --- | --- | --- |
| Fart (train) | 83.5 | 83.5 | 85.6 | 13 vs 10 |
| Cloud in a Balloon (train) | 71.0 | 63.7 | 66.9 | 19 vs 29 |
| Sandstorm (train) | 84.2 | 78.5 | 87.1 | 22 vs 14 |
| Blizzard (held out) | 79.8 | 66.3 | 60.7 | 7 vs 24 |
| Blizzard in a Balloon (held out) | 84.2 | 82.8 | 85.1 | 30 vs 26 |
| Sandstorm in a Balloon + Hermes (held out) | 80.8 | 80.8 | 83.6 | 44 vs 34 |
| **Bundle of Balloons (held out)** | 61.7 | 60.3 | **91.8** | **113 vs 6** |

- **Covering the ability range fixes the out-of-range item**: Bundle of Balloons (3 extra jumps, 60 tiles, one of them the unseen Blizzard jump) goes from 62% to 92% on routes that need its height, and to 97.7% on the main set. Against the run without gear input, `gear3_10m` is better on held-out items 214 vs 87 (z = 7.3) and on training loadouts 81 vs 46 (z = 3.1).
- Without the Bundle, the held-out items are unchanged against `gear2_10m` (81 vs 84); Blizzard alone falls (7 vs 24, 89 scenarios), possibly because each single-bottle loadout now gets fewer episodes (14 loadouts instead of 10). Needs a second seed.
- **Conclusion for the equipment goal:** describe gear by measured abilities, practise routes that need those abilities, and cover the range of abilities in training; then an unseen item inside that range works. One seed, 10M steps each; next are second seeds, longer training and the other mechanics (run speed and dashes, wings and rocket boots, hooks).

## Oct 27: second seeds of equipment experiments 2 and 3

`gear2_10m_s2`, `gear3_10m_s2` (seed 2, `Training/experiments/queue_gear3_s2.sh`). Height sets of the held-out worlds, gear3 vs gear2 paired per seed:

| Height set | gear2 s0 | gear3 s0 | gear2 s2 | gear3 s2 | seed 0 | seed 2 | pooled z |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Fart (train) | 83.5 | 85.6 | 79.9 | 85.6 | 13 vs 10 | 18 vs 10 | 1.5 |
| Cloud in a Balloon (train) | 71.0 | 66.9 | 69.4 | 73.5 | 19 vs 29 | 33 vs 23 | 0.0 |
| Sandstorm (train) | 84.2 | 87.1 | 80.3 | 86.0 | 22 vs 14 | 35 vs 19 | 2.5 |
| Blizzard (held out) | 79.8 | 60.7 | 82.0 | 89.9 | 7 vs 24 | 10 vs 3 | −1.5 |
| Blizzard in a Balloon (held out) | 84.2 | 85.1 | 81.6 | 87.0 | 30 vs 26 | 39 vs 16 | 2.6 |
| Sandstorm in a Balloon + Hermes (held out) | 80.8 | 83.6 | 85.5 | 86.0 | 44 vs 34 | 31 vs 29 | 1.0 |
| Bundle of Balloons (held out) | 61.7 | 91.8 | 89.6 | 94.1 | 113 vs 6 | 29 vs 13 | 9.7 |

- **The Bundle gain was mostly seed 0's gear2 run:** with seed 2, gear2 already scores 89.6%, and gear3 adds 4.5 points (29 vs 13). Covering the ability range helps with both seeds, by much less than one seed showed.
- **Blizzard's drop was noise** (seed 0: 7 vs 24, seed 2: 10 vs 3).
- Pooled without the Bundle: training loadouts 140 vs 105 (z = 2.2), held-out items 161 vs 132 (z = 1.7). gear3 is modestly better on routes that need height; the main sets do not change (31 vs 24, 17 vs 11).

## Oct 27: sideways reach, the chasm test and the gyms

**The planner's reach was the same for all gear.** Jump height came from the loadout, but every loadout could move at most 5 tiles sideways through air from a cell it could jump from (`MaxAirGapTiles`), and every fall over 25 tiles was unsafe. A double jump or faster running carries the player much further, and horseshoes and wings make any fall safe (`Player.cs:24328-24378`: no damage with `noFallDmg` or any wings; the Frog Leg family adds 10 tiles).

**Measured reach** (`navigate.gear_measure`, new reach bots: run right, then jump, landing on a cloud floor; every extra jump at the top of the previous one). Short run-up: 40 ticks, the normal top speed; full: 240 ticks, the Hermes sprint.

| Loadout | Reach, short run-up (tiles) | Full run-up | Planner gap |
| --- | --- | --- | --- |
| none | 9.6 | 9.6 | 5 (the old constant) |
| Tsunami / Cloud / Fart / Sandstorm | 18.5 / 15.8 / 26.2 / 33.8 | same | 9 / 8 / 13 / 17 |
| Shiny Red Balloon, Frog Leg | 12.6, 11.1 | same | 6, 6 |
| Hermes Boots | 9.8 | 18.7 | 5 |
| Tsunami + Hermes | 20.9 | 34.4 | 11 |
| Bundle of Balloons (held out) | 72.2 | 72.4 | 36 |
| Sandstorm in a Balloon + Hermes (held out) | 60.1 | 69.0 | 30 |

- The gap is half the widest chasm the short run-up crosses, `(reach + 1.25) / 2`. A sprint needs about 66 tiles of floor, which the grid planner cannot check, so the Hermes sprint's extra reach is left for the bot to find (option C). The full reach is a gear input (`-obs gear=2`: reach and safe fall, after the four from Oct 21).
- **Measurement trap:** the first run gave Hermes a take-off speed of 1.74 px/tick and no-gear reach of 7.0 or 9.6 tiles in two runs. Enemies were hitting the bots (knockback at tick 240): `gear_measure` launched without `npc_spawns=0`, unlike training. Fixed there and in `liquid_jump`.

**Planner changes** (`-plannergear`, `-plannersafeground`; both off by default, so earlier runs keep their planner):
- `-plannergear`: air gap and safe fall per loadout (`air_gap_tiles`, `safe_fall_tiles` in `Training/loadouts.json`). Fields are cached per (target, jump, gap, fall).
- `-plannersafeground`: only a cell the body may be in counts as ground to jump from. Before, the cells above a spike pit or a lava pool were "within jump height" of the hazard's floor, so the planner crossed such pits of any width through the air.
- `-plannersafeground` also changes the unsafe-fall rule: a cell more than the safe fall above its landing used to be blocked, so no route could pass over a deep gap at all (on a 60-deep chasm no width from 2 tiles up was crossable, nor a 1-tile hole over a shaft). Now only the step down out of such a cell is blocked. Checked in the game on synthetic grids: crossable chasm widths are exactly 2 × gap (gap 5: up to 10, 9: 18, 17: 34); a fall down a 40-tile cliff stays blocked with a 25-tile safe fall and is allowed with 999. The gym's first main sets had crossings only because the scenario generator plans with a smaller radius (40 tiles), whose field ends above the chasm floor.

**Natural worlds rarely need reach.** Routes planned with a loadout's gap that the 5-tile gap cannot plan (`navigate.gap_sets`, eval_01, 720 candidates each): Tsunami 2.2%, Hermes at full sprint 5.1%, Sandstorm 1.3%, the Bundle 0.6%. The higher a loadout jumps, the fewer it needs: it climbs out of the gap instead.

**The chasm test** (`navigate.chasm`, in the `handmade` world below the hand-made tests): 17 chasms 4–72 wide, 70 deep with spikes, 70 tiles of run-up. Success, 4 repeats per cell, old planner:

| | 4 | 6 | 8 | 10 | 12–20 | 24 |
| --- | --- | --- | --- | --- | --- | --- |
| `navigate_v4`, no gear (reach 9.6) | 75% | 25% | 50% | 0 | 0 | 0 |
| `navigate_v4`, Tsunami (18.6) | 50% | 50% | 25% | 50% | 0–25% | 0 |
| `navigate_v4`, Sandstorm (33.9) | 100% | 100% | 50% | 75% | 25–100% | 50% |
| `gear3_10m`, Tsunami | 100% | 75% | 75% | 0 | 0 | 0 |
| `gear3_10m`, Hermes | 25% | 0 | 0 | 0 | 0 | 0 |
| `gear3_10m`, Bundle (72) | 0 | 0 | 0 | 0 | 0 | 0 |
| `gear3_10m_s2`, Tsunami | 100% | 75% | 25% | 0 | 0–25% | 0 |
| `gear3_10m_s2`, Hermes | 50% | 25% | 0 | 0 | 0 | 0 |
| `gear3_10m_s2`, Sandstorm | 50% | 75% | 50% | 50% | 50% | 0–25% |
| `gear3_10m_s2`, Bundle | 100% | 100% | 75% | 75% | 50–75% | 25–50% |

Recorded failures (`--record`): the bots fall in (they reach the edge slowly, after 120–260 decisions for 65 tiles, and take off without speed: 2–7 tiles past the edge), or with the Bundle they hold jump on the run-up, rise 44–59 tiles in the open hall and die of fall damage before reaching the chasm. **No model has learned to time a jump over a gap it cannot climb out of**: no training scenario ever needed one. Within 15 tiles of the edge the bots hop and creep (0.25–0.75 tiles per decision, against 1.5 at Hermes' top speed and 0.75 without boots; `gear3_10m_s2`, Hermes and no gear, 4–6 wide) and reach the edge with almost no speed: in natural worlds a hole is a shallow pit, so caution costs little and a committed run-up was never paid for. The seeds differ on the Bundle: seed 0 dies of fall damage every time, seed 2 crosses most chasms up to 16 wide, so comparisons need both seeds.

**Gym worlds** (`navigate.gym`): `gym_01` (training) and `gym_02` (held out), small worlds of rock with about 150 walled courses each in three bands (surface, underground, cavern): a run-up of 6–72 tiles, a chasm 3–40 wide and 40 deep with spikes, a landing floor up to 10 tiles higher or lower, mirrored at random. No ceilings: the grid planner gives the full air gap under any ceiling, though a low one shortens the jump (a review found ceiling courses promised impossible crossings; a first version with a ceiling over the chasm only was even a bridge). Also found: natural terrain left above the rock gave the scenario generator a flat roof to stand on (the gyms are now rock from row 45 to the underworld; every course's spike floor, roof and walls checked in the game). Random start/target pairs cross a chasm in only 4.5% of the main set, so `navigate.gym --crossings` samples pairs on opposite sides of every chasm and plans them with each loadout's (jump, gap): `<world>_x`, `_x_j6` (also added to the main sets) and `<world>_j<J>g<G>` (the gap sets).

**Autosave trap.** A server saves its world every 10 minutes of wall-clock time whatever `Main.autoSave` says (`Main.cs:19594`, `netMode == 2`); only training blocked it (`WorldIntegrity`). A `gear_measure` run of about 10 minutes was saved with its temporary structures, over the chasms and the hand-made tests' floor at x 1000–1700. The chasm runs made after 15:29 (a first `gear3_10m_s2` baseline and its recorded failures) ran on that world and were dropped; the `navigate_v4` and `gear3_10m` rows above ran before it. `handmade` was restored from git and the chasms rebuilt (every chasm and the tests' floor checked). The mod now skips `WorldGen.saveAndPlay` on automation instances (an explicit save on quit still works), and `gear_measure` builds below both tests (rows 530–790) with liquids off.

**Experiment 4: train for reach** (`Training/experiments/queue_reach.sh`). `gear4_10m` = `gear3_10m` + `--planner-gear --planner-safe-ground --gap` + `gym_01` as a 7th world (one seed). `gear5_10m` = `gear4_10m` + `gear=2` (reach and safe fall as gear inputs). All four models evaluated on the new planner (both flags), paired on the same scenarios. `gear4` changes several things at once, so its gains belong to the package, not to one part.

| Set | gear3 s0 | gear3 s2 | gear4 | gear5 | gear4 vs gear3 s0 / s2 | gear5 vs gear4 |
| --- | --- | --- | --- | --- | --- | --- |
| Chasm test, widths the planner routes (332 tries) | 62.3 | 59.6 | 79.8 | 82.2 | | |
| `gym_02` crossings, no gear (212) | 15.1 | 18.4 | 56.6 | 67.9 | 97 vs 9 / 91 vs 10 | 54 vs 30 |
| `gym_02` crossings, Tsunami (240) | 90.4 | 91.2 | 96.7 | 93.3 | 19 vs 4 / 18 vs 5 | 5 vs 13 |
| Gap sets, `gym_02`, training loadouts (1584) | 39.5 | 40.8 | 54.8 | 60.3 | 311 vs 68 / 318 vs 97 | 186 vs 99 |
| Gap sets, `gym_02`, held-out loadouts (3088) | 59.2 | 58.4 | 77.5 | 78.6 | 650 vs 85 / 685 vs 95 | 225 vs 190 |
| **Gap sets, eval_01 + eval_02, training loadouts (802)** | 34.8 | 34.0 | 36.3 | 35.4 | 77 vs 65 / 75 vs 57 | 65 vs 72 |
| **Gap sets, eval_01 + eval_02, held-out loadouts (614)** | 50.7 | 47.7 | 50.0 | 52.4 | 48 vs 52 / 66 vs 52 | 59 vs 44 |
| Height sets, training loadouts (663) | 83.1 | 81.4 | 81.6 | 77.1 | 40 vs 50 / 54 vs 53 | 43 vs 73 |
| Height sets, held-out loadouts (1233) | 89.2 | 88.2 | 87.3 | 84.3 | 59 vs 82 / 71 vs 81 | 61 vs 98 |
| Main sets, 5 loadouts (1280) | 92.3 | 91.9 | 91.3 | 91.9 | 28 vs 40 / 28 vs 35 | 36 vs 29 |

Chasm test per loadout (crossings over the widths the planner routes, 4 repeats each):

| Loadout (reach) | gear3 s0 | gear3 s2 | gear4 | gear5 |
| --- | --- | --- | --- | --- |
| none (9.6) | 0/16 | 2/16 | 9/16 | 10/16 |
| Hermes (9.8 short, 18.7 sprint) | 4/16 | 5/16 | 5/16 | 7/16 |
| Frog Leg (11.1, held out) | 1/20 | 2/20 | 10/20 | 15/20 |
| Tsunami (18.6) | 19/32 | 21/32 | 24/32 | 23/32 |
| Blizzard (21.4, held out) | 23/36 | 24/36 | 29/36 | 27/36 |
| Sandstorm (33.9) | 33/48 | 30/48 | 42/48 | 44/48 |
| Tsunami + Hermes (34.4) | 29/36 | 33/36 | 36/36 | 36/36 |
| Sandstorm in a Balloon + Hermes (69.0, held out) | 48/60 | 41/60 | 55/60 | 56/60 |
| Bundle of Balloons (72.4, held out) | 50/68 | 40/68 | 55/68 | 55/68 |

- **Training on chasms teaches chasms, and it transfers to a different layout.** `gear4` crosses 80% of the routable chasm cells against 60–62% for `gear3` (both seeds), and the held-out gym's crossings without gear go from 15–18% to 57%. The chasm test is a hand-built course, not from the gym generator, so this is more than memorising the gym. Without gear and with the Frog Leg (short reach), crossings go from almost none to about half.
- **On natural worlds nothing changes.** The gap sets of eval_01 and eval_02 (routes that need more than the 5-tile gap) are within noise for both seeds and both input sets (largest z = 1.6), at 35–52% for every model. The large pooled gap-set gains are all `gym_02`. Natural worlds rarely need reach (0.5–5% of routes), and the routes that do are not learned from the gym.
- **Hermes is still not used for distance:** 4–7 of 16 for every model, worse than no gear for `gear4` (9/16) on the same widths. The planner's Hermes gap is the short run-up's 5, so nothing rewards a sprint (option C leaves it to the bot) and the boots' extra speed near the edge seems to hurt.
- **Costs:** height sets slightly lower (Cloud in a Balloon −6 points with both `gear3` seeds, z = −2.2 and −2.0; others within noise); main sets 28 vs 40 and 28 vs 35 (z = −1.5, −0.9), with Tsunami 3 vs 10 and 2 vs 10.
- **`gear5` (reach as an input) trades height for reach:** better on the gym (gap sets 186 vs 99, no-gear crossings 54 vs 30), worse on the height sets (43 vs 73 and 61 vs 98, z = −2.8 and −2.9) and on the Bundle's gap set (35 vs 77); natural gap sets and main sets unchanged. One seed of each, so not yet a result.
- **The old planner caused the Bundle's fall-damage deaths.** On the new planner `gear3_10m` crosses 50 of 68 Bundle cells (up to 40 wide in 3 of 4 tries); on the old one it died every time. The old field had no route over a deep chasm, so its waypoints most likely led the bot up into the hall (not checked with a recording). The "rises 44–59 tiles and dies" failure above is then a planner failure, not a policy one. The no-gear creeping is not: `gear3` still crosses 0–2 of 16 on the new planner.
- The new planner alone barely changes `gear3`'s main sets (seed 0 within 1.2 points per loadout; seed 2 no gear 87.9 → 84.0, Sandstorm 97.7 → 94.9).
- Run note: the queue's `gear3_10m_s2` Sandstorm height evaluation left no output and no error; rerun by hand afterwards.

## Oct 29: navigate_v5 candidate, one combined run

After experiment 4, the plan changed: no more one-factor experiments. Each candidate combines everything that helped, and is scored against the current best on one fixed scorecard, paired per scenario on the same build and planner. An independent review of the plan found that `gear4_10m` was not "everything that helped": it lacked `navigate_v4`'s 12 worlds, 16 bots and category quota. It also found that a 12-world run would have stopped at startup: `train_07`–`12` had no reach data for jumps 21, 28 and 58.

`navigate_v5cand` (`Training/experiments/queue_v5.sh`) = `navigate_v4`'s setup (12 natural worlds, 16 bots, seed 1, 30M steps, detours 0.3, categories 0.3) + experiment 4's additions (14 training loadouts with 0–3 extra jumps, `gear=1`, `--height --gap --planner-gear --planner-safe-ground`, `gym_01` as a 13th world). New `--category-gear`: a category episode wears a random training loadout jumping at least 13 tiles (9 of the 14), not always the Tsunami; otherwise the Tsunami alone would get about a third of all episodes. Training took 2.5 hours (3,180 steps/s), with a 92.7% win rate at the end.

Scorecard, all on the new planner (both flags). A and B are paired with `navigate_v4`; A is also paired with `gear4_10m`.

| Set | v5cand | v4 | v5 vs v4 | gear4 | v5 vs gear4 |
| --- | --- | --- | --- | --- | --- |
| 1,024 set, Tsunami (3 runs, 3,072) | 96.3 | 97.0 | 28 vs 50 (z −2.5) | 94.0 | 101 vs 30 |
| 1,024 set, no gear (2 runs, 2,048) | 87.0 | 86.9 | 57 vs 54 | 85.3 | 76 vs 40 |
| Bending routes (3 runs, 3,408) | 94.2 | 95.6 | 34 vs 80 (z −4.3) | 91.4 | 149 vs 52 |
| Categories (1,550) | 93.4 | 94.7 | 32 vs 52 (z −2.2) | 91.0 | 72 vs 34 |
| Templates (183) | 94.5 | 97.3 | 1 vs 6 | 90.2 | 11 vs 3 |
| Hand-made tests (53 × 8) | 100 | 98.6 | | 99.3 | |
| Main sets, 5 loadouts (1,280) | 93.1 | 93.6 | 19 vs 25 | | |
| Height sets, training loadouts (663) | 85.7 | 88.1 | 23 vs 39 (z −2.0) | | |
| **Height sets, held out (1,233)** | **90.7** | 84.7 | **128 vs 54 (z 5.5)** | | |
| — of which the Bundle (355) | 93.2 | 72.7 | 79 vs 6 | | |
| `gym_02` crossings, no gear (212) | 79.7 | 53.8 | 70 vs 15 | | |
| `gym_02` crossings, Tsunami (240) | 96.2 | 94.6 | 8 vs 4 | | |
| Gap sets, natural, training loadouts (802) | 41.0 | 40.6 | 78 vs 75 | | |
| **Gap sets, natural, held out (614)** | 57.8 | 53.9 | 72 vs 48 (z 2.2) | | |
| Gap sets, `gym_02`, held out (3,088) | 81.0 | 72.7 | 413 vs 156 | | |
| Chasm test, routable cells (332) | 88.9 | 82.5 | | 79.8 | |

- **The best model for any gear, at a small cost with the Tsunami.** v5 beats v4 on held-out items: the Bundle's height routes go from 73% to 93%, natural reach routes are up 4 points, chasms without gear go from 3 to 14 of 16, and the held-out gym's no-gear crossings from 54% to 80%. Without gear the two are tied. With the Tsunami, v5 loses 0.7 points on the 1,024 set and 1.4 on bending routes: it practises with the Tsunami in about 1 episode in 14 rather than 1 in 2.
- **v4's setup matters more than experiment 4's additions:** v5 beats `gear4_10m` (same additions, 7 worlds, 10M steps) everywhere on set A by 1.7–2.8 points.
- **The new planner costs v4 nothing on everyday routes.** Paired against its Oct 22 runs on the old planner: 1,024 set 97.1 → 97.0, bending routes 95.8 → 95.6, categories 95.0 → 94.7 (all |z| ≤ 0.6). With it, v4 crosses 82.5% of the chasm cells, more than `gear4` (79.8%), so a large part of experiment 4's chasm gain came from the planner fix, not from the training.
- **Hermes:** v4 crosses 12 of 16 Hermes chasms on the new planner, v5 10, `gear4` 5. The "Hermes worse than no gear" result of experiment 4 was `gear4`-specific.
- One seed; the review's bar for promotion was "no worse on everyday routes (within about 1 point) and better with gear". v5 meets it without gear and on the 1,024 set with the Tsunami, and misses by 0.4 points on bending routes with the Tsunami.

**Promoted: `navigate_v5cand` is `navigate_v5`** (the run folder was renamed; the queue and the log keep the old name). `navigate_v4` stays in the repository as the Tsunami reference. A second independent review agreed, with these corrections:
- The z-scores of the table count the 3 runs of a set as independent. Per scenario (more wins over the 3 runs), the 1,024 set with the Tsunami is 20 vs 31 scenarios (z = −1.5) and bending routes 18 vs 52 (z = −4.1). The bending-route loss is real and misses the "within about 1 point" bar; v5 is promoted because its gains with gear are much larger.
- **The height and gap curriculum ran on 6 worlds and the gym only.** `train_07`–`12` have height sets only for jumps 16, 19 and 20 and no gap sets, and `gym_01` has no height sets; `env.py` skipped missing sets silently. To fix before the next run (and fail loudly on a missing set).
- `watch` passed no planner flags and `handmade` only took them from the command line, so watching `navigate_v5` would have used the old planner. Both now use the run's own flags, as `evaluate` did.

## Oct 29: what climbing gear does (before the planner's wall rule)

The game (`Player.cs`):
- **Wall slide** (`WallslideMovement`, line 20164): with a climbing item, falling and pressing toward a wall that is solid beside the feet.
  - One item (Climbing Claws or Shoe Spikes): slides at 0.5 px/tick.
  - Two (or Tiger Climbing Gear): clings at zero speed.
  - Holding down slides at 4 px/tick.
  - The slide resets `fallStart` every tick.
- **Wall jump** (line 19572): jumping while sliding is a full ground jump, with 3 px/tick away from the wall, and it refreshes the extra jumps.

`navigate.climb_measure` drives bots through the policy's interface: one input per 4-tick decision, jump released before it is pressed again, jump held for H decisions, pressing toward the wall. Built in `handmade` at x 1795–1950 (walls 80 tall). Feet rise in 150 decisions; in brackets, the decision at which 40 tiles were reached:

| | H = 1 | H = 2 | H = 3 | H = 4 |
| --- | --- | --- | --- | --- |
| Single wall, claws or Tiger gear | 5 | 16–17 | 57–58 (100) | 86, the top (64) |
| Shaft 2–4 wide | 73–80 (74–83) | 84 (62–65) | 81–85 (57–58) | 83–86 (51–52) |
| Shaft 5 wide | 49–51 | 83–84 (65–68) | 81–85 (57–58) | 83–86 (51–52) |
| Shaft 6 wide | 9–12 | 50–54 (114–122) | 85 (67–69) | 83–86 (51–52) |
| No gear, any | 3 | 4 | 5 | 6 |

- **A single wall can be climbed**, but only with long jump holds (3–4 decisions); each wall jump's push away is recovered by pressing back. Shafts are easier.
- **One climbing item climbs as fast as two:** the difference is only clinging.
- **Sliding down 60 tiles holding down is safe** with any climbing gear (215 ticks, no damage). The same drop kills a bot without gear.
- Not tested: the extra-jump refresh on a wall jump. The scripted bot never jumps in mid-air; Tiger + Tsunami behaved like Tiger alone.
- **Measurement trap:** a bot that dies is respawned where it died within about 3 ticks (`BotManagerSystem`), with full life. A test that reads life or `dead` only at the end sees no death. The first slide check reported 60-tile falls without gear as harmless. Bots also keep spawn immunity for a while after spawning. The environment resets it at each episode; measurement tools must clear it themselves.

For the planner: a cell beside a wall that is solid at the feet counts as ground to jump from, for any climbing gear, on a single wall too. Falls along a wall do not count toward the safe fall.

## Oct 29: why navigate_v5 fails without gear

`navigate_v5`, no gear, 1,024 set with `--record`: 86.8%, 131 failed scenarios. Each failure is measured against its planned route (scratch `fail_stats.py`): progress along it, where the bot ended, what the route does next, and the box of its last 40 decisions. 40 were rendered (`results/training/navigate_v5/failures/`).

| Kind | Failures | Lowest point of the bot's path is a dead end |
| --- | --- | --- |
| Fell below the route (ends 3+ tiles below and off it) | 81 | 68 |
| Wandering | 16 | 2 |
| Stuck on a level route | 13 | 4 |
| No route from the start | 8 | – |
| Died | 6 | 3 |
| Stuck above a drop / below a climb / almost there | 7 | 0 |

A dead end means the planner (as trained: jump 6, gap 5, fall 25, safe ground) has no route to the target from that cell.

**77 of the 123 failures with a route (63%) are one irreversible mistake: the bot drops into a place it cannot leave without an extra jump.** In the pictures the route often runs high, along ledges or from bump to bump over a dip, and the bot falls into the dip. The observation does not show this. It has the tiles, the target and two waypoints, but nothing about which places are dead ends; the bot has to judge from the terrain whether a drop can be climbed back.

**Rejected: a stricter air gap.** First guess: the routes over dips are impossible, because the air gap counts from every cell within jump height of the ground, so a route can carry the bot sideways at that height from bump to bump. Tested with `-plannerstrictgap`: the gap counts only from cells the player can stay in (standing, liquid, cobweb). It makes 90 of the no-gear routes unreachable, but `navigate_v5` solves those 57.8% of the time (90.8% for the rest). With the Tsunami it is 41 routes at 93.5%. Many are possible: the bot can land on each bump and jump again, and a mid-air extra jump is not modelled. The flag stays in the code, off by default, and is not used.

Candidate fixes (not "train longer"):
- **A dead-end channel in the grid:** mark the cells of the view from which the target is unreachable. The planner field is already built for every target, so it is a lookup per cell.
- **End the episode once the bot has been in a dead end for a while.** The rest of a timed-out episode teaches nothing, and the time limit is 4 decisions per route tile.

The same breakdown on the other sets (failures and pictures in `results/training/navigate_v5/failures_<set>/`; dead ends checked with each loadout's planner):

| Set (`navigate_v5`) | Success | Failed scenarios | Lowest point a dead end | Other |
| --- | --- | --- | --- | --- |
| 1,024 set, no gear | 86.8% | 131 | 77 of 123 with a route (63%) | |
| 1,024 set, Tsunami | 96.3% | 38 | 13 (34%) | **7 frozen on `eval_02` (3869, 396)**, the planner squeeze of Oct 20 |
| Natural gap sets, Tsunami (`_j13g9`) | 45.2% | 119 | 65 of 116 (56%) | 30 died |
| Natural gap sets, Sandstorm (`_j20g17`) | 67.5% | 54 | 37 of 53 (70%) | 32 died; 31 of 67 recorded deaths follow a fall of more than 25 tiles |

- **Falling somewhere the target cannot be reached from is the main failure everywhere.** On the gap sets, most of these are crossings that fall short: the route needs the loadout's full reach, which requires a run-up and a take-off at the edge (the creeping of the chasm test). A dead-end channel tells the bot that the gap is deadly; it does not teach the jump.
- **The squeeze fix was never used:** `-plannerbody` (Oct 20) makes the `eval_02` overhang drop unreachable, and the routes it removes were never solved by any model, but it stayed off in training and evaluation. 7 of the 38 Tsunami failures (0.7 points of the 1,024 set) are that one impossible route. To turn on in the next run.

## Oct 29: the next equipment, measured

`navigate.gear_measure --extra` (candidates, written to `results/training/gear_measure_extra.json`; the loadout table is unchanged):

| Candidate | Apex (tiles) | Reach, short run-up / full | Safe fall | Planner jump / gap |
| --- | --- | --- | --- | --- |
| Rocket Boots | 30.0 | 33.6 / 33.6 | 25 | 30 / 17 |
| Spectre Boots (rockets + speed 6) | 30.0 | 34.5 / 65.5 | 25 | 30 / 17 |
| Fledgling Wings | 18.4 | 29.1 / 30.0 | none | 18 / 15 |
| Flying Carpet (hovers 300 ticks) | 6.1 | 102 / 92 | 25 | 6 / 51 |
| Lucky Horseshoe | 6.1 | 9.6 | none | 6 / 5 |
| Aglet + Anklet of the Wind (speed 3.45) | 6.1 | 11.0 | 25 | 6 / 6 |
| Tsunami + Rocket Boots | 37.0 | 42.5 | 25 | 36 / 21 |
| Carpet + Cloud | 11.1 | 101.5 | 25 | 11 / 51 |
| Tabi, Climbing Claws, Tiger Climbing Gear | as no gear | 9.6 | 25 | dash and climbing measured apart |

- Rocket boots fire only after jump is released and pressed again (the chain bots' apex is 30; the hold bots' is 6).
- **The Tabi dash works through the policy's interface:** press right, release, and press again within about 3 decisions (12 ticks) and the bot dashes at 16.9 px/tick; slower patterns do not (scratch `probe_dash.py`). No new action is needed.
- **Measurement trap:** the first run gave every item a full-run-up reach shorter than its short one (7.1 against 9.6 tiles), with take-off speed 0. A 2-tile pile had appeared in the reach hall, about 24 tiles from the start: the hall was open at the top, and the sand above fell in once it was cleared. Every long run-up ran into it. `gear_measure` now roofs its areas and stops when the hall is not empty. The Oct 27 table was not affected (its full reach without gear is 9.56).

## Oct 29: plan for the next combined run (to be reviewed before it starts)

Ready:
- Missing route sets fixed: `train_07`–`12` have height sets (250 candidates, as `train_01`–`06`) and gap sets; `gym_01` has height sets. `env.py` stops on a missing set.
- `train --init-from RUN[/checkpoint]`: starts from another run's weights. Parameters that grew with new inputs keep the old weights in their leading part and zeros elsewhere, so the start acts as the old policy (checked offline: outputs equal to 1e-8). **New inputs must be appended after the old ones:** grid channels at the end of the class table, numbers at the end of the float vector. The gear features sit in the middle of the floats, so new gear numbers go at the end.
- Measured: climbing (`climb_measure`), rocket boots, Spectre Boots, Fledgling Wings, Flying Carpet, Lucky Horseshoe, Aglet + Anklet, Tabi dash (`gear_measure --extra`, `probe_dash`).

To build and review:
1. **`-plannerbody` on** (the validated squeeze fix of Oct 20).
2. **Dead-end channel** in the fine grid: cells of the view from which the target is unreachable on the bot's own field. And **end an episode** after N decisions in a dead end.
3. **Wall rule** in the planner for climbing gear: a cell beside a wall that is solid at the feet counts as ground to jump from; falls along a wall do not count toward the safe fall.
4. **Inputs**, fixed once: climbing level (0/1/2), flight (rocket time, wing time, carpet time), dash, and a death-penalty input (constant −5 for now).
5. **Loadouts:** the jump-item set + rocket boots, wings, carpet, horseshoe, Aglet/Anklet, Tabi, climbing gear and combinations; some held out per family. The Tsunami and no gear weighted up.
6. **Scorecard** with wins, deaths and timeouts per set, the climbing and flight sets, and the dead-end share of failures.
7. One run from scratch, 30–50M steps, then the reviewer on the raw results.

## Oct 30: the dead-end test (two seeds): no gain, left out

`Training/experiments/queue_deadend.sh`. Both arms continue `navigate_v5` for 10M steps, same setup, two seeds each (4 and 5):
- `v5de_10m`, `v5de_10m_s5`: the dead-end bit (`-obs deadend=1`), episodes ended after 25 decisions in a dead end (`--dead-end 25`), and `--planner-body`;
- `v5pb_10m`, `v5pb_10m_s5`: `--planner-body` only.

Evaluated with `-plannerbody` (tags `pb_*`; `navigate_v5` too), paired per seed. The counts are scenarios where the dead-end arm did better vs worse, pooled over both seeds:

| Set | Seed 4 (de / pb %) | Seed 5 | Pooled | `navigate_v5` |
| --- | --- | --- | --- | --- |
| 1,024 set, Tsunami | 96.7 / 96.7 | 96.5 / 97.0 | 40 vs 49 | 96.7 |
| 1,024 set, no gear | 87.6 / 87.6 | 87.2 / 86.9 | 79 vs 65 | 87.0 |
| Bending routes | 95.4 / 95.6 | 95.6 / 95.3 | 60 vs 53 | 94.7 |
| Main sets, 5 loadouts | 93.8 / 94.8 | 93.2 / 94.5 | **28 vs 56 (z −3.1)** | 93.4 |
| Height, held-out loadouts | 92.1 / 91.4 | 93.1 / 91.4 | 121 vs 92 (z 2.0) | 90.7 |
| Gap sets, natural worlds | 48.8 / 49.6 | 50.8 / 50.1 | 235 vs 237 | 49.4 |
| Gap sets, `gym_02` | 74.7 / 73.4 | 70.8 / 74.3 | **444 vs 550 (z −3.4)** | 74.5 |
| `gym_02` crossings, no gear | 80.2 / 69.8 | 79.2 / 82.1 | 59 vs 43 | 76.9 |
| Chasm test, routable cells | 88.3 / 84.6 | 80.7 / 84.6 | | 86.7 |

- **No gain where dead ends cause the failures** (no gear, natural gap sets). The first seed's gym and chasm gains reversed with the second seed; the seed-4 control was weak on the gym (69.8%, against 82.1% for seed 5's control). A second review computed the same: overall −0.4 ± 0.2 points, and the seeds disagree in sign on most sets.
- **The kind of failure did not change.** The two arms fail on mostly the same no-gear scenarios (100 and 103 of about 121 shared), and most failures still end below the route. The bot used the channel a little (its first-layer weights grew from zero to about a third of the other channels'), and about 4% of training episodes ended early. Knowing a cell is a dead end does not teach the crossing or the drop.
- **Continuing 10M steps adds little:** `v5pb` vs `navigate_v5` is +0.2 points overall. Better on the height and gear sets in both seeds; worse on two gap sets. The combined run trains from scratch.
- `-plannerbody` alone moves `navigate_v5`'s 1,024 set with the Tsunami from 96.3 to 96.7 (the impossible squeeze routes). It stays in.

## Oct 30: navigate_v6 candidate (running)

`Training/experiments/queue_v6.sh`: `navigate_v6cand` trains from scratch, 40M steps, seed 1, on `navigate_v5`'s setup plus:
- `-plannerbody`;
- 9 new training loadouts (23 in all): rocket boots, Fledgling Wings, Flying Carpet, Tsunami + rocket boots, Lucky Horseshoe, Aglet + Anklet, Tabi, Climbing Claws, Claws + Tsunami;
- held out: Spectre Boots, Carpet + Cloud, Tiger Climbing Gear and Tiger + Cloud, plus the earlier five.

Climbing loadouts plan with the wall rule and train on climb sets (`navigate.climb_sets`, `<world>_c<J>g<G>`). About 7% of planned routes need climbing (no gear: 119–180 per training world; eval worlds 256–278).

Loadout weights: Tsunami 5, no gear 6, the two climbing loadouts 2, the others 1. Category episodes (30% on the natural worlds) draw their own loadout, so the shares are lower than the weights suggest. The observation's `wall_slide` capability is now the climbing level (0.5 one item, 1 two).

Scorecard A and B as for the dead-end test (`navigate_v5` has them with `-plannerbody`). C, the new equipment, for both models:
- main sets per new loadout;
- height sets `_h18`, `_h30`, `_h36`;
- gap sets for the new pairs;
- climb sets `pb_c_*`;
- the chasm test with the new items.

Review before the start (go, no blocking issues). Points to read the results by:
- **Clean comparisons within v6:** claws, Tabi, horseshoe, carpet, Aglet + Anklet and Tiger use the same main-set list as no gear; Claws + Tsunami the same as the Tsunami. Claws below no gear on the same list would mean the wall rule's waypoints mislead.
- **Tiger is not a fair held-out item:** its climbing input is 1.0, and training only shows 0.5. Report it apart.
- `navigate_v5` never trained on any new item. The informative numbers are v6's held-out items against its trained ones.
- v6 trains 40M steps against v5's 30M.

Known approximations of the wall rule, left for after the run (fixing them changes the climb sets):
- **Sloped and half blocks count as walls** (the game's `WorldGen.SolidTile` rejects them).
- **The game checks the feet row and the row above in mid-air,** the planner the feet row and the row below.
- **A drop down a cliff face counts as safe,** though the bot must press back toward the face to slide. About a quarter of the no-gear climb rows are descents, and 31–45 are deeper than 25 tiles. Watch deaths with claws against no gear.

### Results: promoted, `navigate_v6cand` is `navigate_v6`

Training took 3.3 hours (40M steps, about 3,200 steps/s), with a win rate of 90–93% at the end. Paired against `navigate_v5`, both with `-plannerbody`, repeats pooled per scenario. The counts are scenarios where v6 did better vs worse:

| Set | `navigate_v6` | `navigate_v5` | v6 vs v5 |
| --- | --- | --- | --- |
| 1,024 set, Tsunami / no gear | 96.7 / 87.4 | 96.7 / 87.0 | 21 vs 22 / 45 vs 39 |
| Bending routes / categories / templates | 95.3 / 94.5 / 95.1 | 94.7 / 93.5 / 95.6 | 44 vs 38 / 49 vs 33 / 4 vs 5 |
| Hand-made tests | 99.8 | 99.8 | |
| Earlier gear (B, all) | 78.3 | 76.8 | 614 vs 469 (z 4.4) |
| — height, held-out loadouts | 92.7 | 90.7 | 66 vs 41 |
| — gap sets, `gym_02` / natural | 76.6 / 49.4 | 74.5 / 49.4 | 344 vs 245 / 112 vs 112 |
| New gear (C, all) | 72.0 | 51.1 | 3,808 vs 484; deaths 10.6% vs 20.0% |
| — height: rocket boots / Tsunami + rockets / wings | 91.1 / 93.4 / 95.9 | 32.2 / 41.6 / 63.3 | |
| — gap: carpet natural / `gym_02` | 68.3 / 76.7 | 29.5 / 36.8 | |
| — climb sets: claws / Claws + Tsunami | 58.3 / 82.7 | 48.6 / 78.6 | |
| Held-out Spectre Boots and Carpet + Cloud (all their sets) | 80.7 | 49.5 | |
| — Spectre height / Carpet + Cloud gap, natural | 94.4 / 73.2 | 38.9 / 32.7 | |
| Chasm test, earlier items / new items | 87.3% / 89.3% | 86.7% / 70.8% | |

- **It learned the new gear without losing the old.** Everyday sets are within 0.5 points everywhere: overall 94.0 against 93.6, and the Tsunami loss v5 had against v4 is gone.
- **The fair held-out items do as well as their trained relatives.** Spectre Boots (rockets + speed 6) beat rocket boots on the gym gaps (81.8 against 67.3). Carpet + Cloud crosses 55 of 68 chasm cells (v5: 33).
- **The wall rule does not mislead:** on the same main-set list, v6 with claws scores 88.3 against 86.7 with no gear. The Tiger (climbing input 1.0, never seen in training) scores 86.7, the same as no gear.
- One seed. The new-gear gains (+20 to +50 points per set) are far larger than the seed spread of the dead-end test. Single-set regressions of 5–15 points, especially on the gym, are within it.

**Weak spots** (second review):
1. **Climbing in natural terrain is barely learned.** On claws climb sets, eval_01 and eval_02 are at 41% and 39% (v5: 39% and 37%), against 95% on `gym_02` (v5: 70%); the 58% overall is a gym gain. Failures are mostly timeouts.
   - The wall rule has since been corrected to match the game: only full blocks count as walls, checked at the feet row and the row above (`WorldGen.SolidTile`, `Player.WallslideMovement`). Checked on synthetic grids: cliffs and shafts as before, a sloped cliff face no longer climbable. It is built and installed; the climb sets still need regenerating with it.
2. **Wings on the `gym_02` gap set:** 19.5% won, 46.8% died (v5: 9.6%, 59.9%). Deaths on held-out natural gap sets rose a little: the Bundle from 7.6% to 16.7%, Sandstorm + Balloon + Hermes from 21.3% to 30.3%.
3. **Hermes Boots without an extra jump got worse:** the chasm test 4 of 16 against 10 of 16 (widths 6–10 all zero), and Balloon + Hermes gym gaps 21.3 against 37.5. With Tsunami + Hermes the gym gaps went up (+11.8). The run-up and take-off again.

## Oct 30: why climbing in natural terrain fails

**A third of the natural climb routes came from the old wall rule's slopes and half blocks.** Rechecked with the corrected rule (scratch `recheck_climb.py`, planner as in evaluation):

| Climb set | Still planned (v6 / v5) | No longer planned (v6 / v5) |
| --- | --- | --- |
| eval_01, claws | 161 (47.2% / 44.1%) | 95 (31.6% / 30.5%) |
| eval_02, claws | 191 (46.1% / 47.1%) | 87 (24.1% / 16.1%) |
| eval_01, Claws + Tsunami | 56 (75.0% / 80.4%) | 30 |
| eval_02, Claws + Tsunami | 93 (72.0% / 67.7%) | 31 |
| `gym_02`, claws | 264 (94.7% / 69.7%) | 0 |
| `gym_02`, Claws + Tsunami | 224 (99.6% / 93.3%) | 0 |

- **On the routes that remain, v6 is no better than v5 in natural terrain, which never trained with climbing gear.** In the gym it is (95% against 70%).
- **v5 solves 44–47% of routes "that need climbing"** without the skill. The base planner misses moves the bot can make, so these sets are diluted. It is the same gap as the start routes the planner calls unreachable (47.5% solved, Oct 29).

**What goes wrong** (`navigate_v6`, claws, eval_01 + eval_02, recorded on the corrected build: 36.1%; `results/training/navigate_v6/failures_climb_claws/`):
- 136 of 319 failures have no route under the corrected rule. These are the artefacts.
- Of the rest: 88 fell below the route, 33 stuck below a climb, 30 wandering.
- **In the pictures the route climbs a single wall** (10–40 tiles), and the bot reaches its foot and makes a tangle of short attempts without getting up. A single wall is the hard case of the climbing test: it needs 3–4 decisions of jump hold, and pressing back toward the wall after every wall jump. The gym's climbs are shafts and course walls, which v6 solves.

**Proposed fix:** practice for single walls, the skill no training scenario asked for often enough. Climb routes were about 1% of v6's episodes, most of them shafts. A climbing gym (`navigate.gym` courses with a single wall of 8–60 tiles between a floor and a ledge, open on one side, plus shafts 2–6 wide, mirrored), its climb sets, and a higher weight for the climbing loadouts. The climb sets were regenerated with the corrected rule (Oct 30).

## Oct 30: a climbing gym teaches single walls, not natural climbing

`navigate.climb_gym`:
- `gym_03` (training) and `gym_04` (held out) are rock worlds like the chasm gyms, with 354 courses each in three bands.
- 60% of the courses are a single wall 8–60 tiles high between a lower floor and an upper ledge, mirrored at random. 40% are a shaft 2–6 wide and 10–60 deep.
- About half of their planned routes need climbing: 1,774 of 3,600 for claws.

`v6cg_10m` (`Training/experiments/queue_climbgym.sh`) is `navigate_v6` continued 10M steps with `gym_03` as a 14th world and the climbing loadouts' weight raised from 2 to 6. Evaluated against `navigate_v6` on the climb sets regenerated with the corrected wall rule. One seed, no control: only a large natural gain was to count (8–10 points).

| Climb set | v6cg_10m | `navigate_v6` | Paired (better vs worse) |
| --- | --- | --- | --- |
| `gym_04` (held out), claws | **98.3** | 55.5 | 782 vs 4 (z 27.8) |
| `gym_04`, Claws + Tsunami | 98.0 | 94.4 | 75 vs 13 |
| `gym_02`, claws | 100.0 | 90.9 | 24 vs 0 |
| **eval_01 + eval_02, claws** | **44.1** | 40.2 | 39 vs 22 (z 2.2) |
| eval_01 + eval_02, Claws + Tsunami | 73.2 | 68.3 | 14 vs 6 |
| eval_01 + eval_02, Tiger / Tiger + Cloud (held out) | 47.1 / 47.1 | 45.7 / 50.6 | 28 vs 22 / 8 vs 14 |
| Main set, claws | 89.1 | 87.9 | 8 vs 5 |
| 1,024 set, Tsunami / no gear (1 run) | 96.1 / 88.1 | 96.9 / 87.6 | 14 vs 22 / 22 vs 17 |

- **Single walls are learned and transfer to new gym courses** (55% → 98%), so the skill itself is not the obstacle.
- **Natural climbing moves by about 4 points,** below the bar.
- **Steps alone do nothing for it:** `navigate_v6` at 40M against its 30M checkpoint is 40.2 against 40.6 on the natural claws set (and 90.9 against 99.2 on `gym_02`).

**The remaining natural failures** (v6cg_10m, claws; `results/training/v6cg_10m/failures_climb_claws/`, 243 scenarios):
- 121 fell below the route, 42 wandering, 34 stuck below a climb.
- In the pictures the bot no longer fails at the wall. It loses the route before it: off a ledge or an air crossing, into a lower cave or floor, and then flounders there.
- Natural climb routes mix a climb with ledges and air crossings. With the wall rule, a cell beside a wall also anchors sideways air moves (it counts as ground for the air gap). A wall jump does push the player 3 px/tick sideways, so this is roughly right, but it makes the planner more generous in the air near walls.
- Next to check: how often climb routes contain long air segments, and the bot's success on routes that are pure climbs against climbs with crossings.
- `v6cg_10m` is not promoted: its everyday sets are within noise of `navigate_v6`, and the gain is in gyms.

## Oct 30: wings fail on wide chasms, and the planner is right

`navigate_v6`, Fledgling Wings, `gym_02` gap set (`_j18g15`): 18.8% won, 49% died; 859 failed scenarios.
- **The deaths are falls onto the spikes:** the bot dies a median 40 tiles below its start, the chasm depth.
- By the chasm width of each route's course (`gym_02_courses.json`):

| Chasm width | v6 won / died | v5 won / died |
| --- | --- | --- |
| 10–14 | 71% / 14% | 38% / 39% |
| 15–19 | 19% / 45% | 7% / 57% |
| 20–24 | 0% / 59% | 0% / 62% |
| 25–29 | 0% / 62% | 0% / 74% |
| 30–34 | 0% / 57% | 0% / 93% |

**A scripted bot crosses what the bot cannot** (scratch `probe_wings.py`, the chasm test's chasms, 4-tick decisions):
- The bot runs right and presses jump 2 tiles from the edge, then holds jump and right. Releasing once at the apex gives the same result.
- It crosses 12, 16, 20, 24 and 28 wide (landing 0.2 tiles past the far edge at 28) and falls short at 32.
- So the planner's gap of 15 for wings (crossing up to 30) is right, and the failures are the policy's: it does not hold the flight.

One suspect: the evaluation samples every decision, and a 25-tile flight needs jump and right held for about 15–20 decisions in a row. A single sampled release ends the glide. `evaluate --temperature` (below 1: more decisive sampling; training unchanged) tests that without training.

**Not the sampling.** `evaluate --temperature` 0.5 and 0.25 on `navigate_v6` (tags `t05_*`, `t025_*`), paired with temperature 1:

| Set | T = 1 | T = 0.5 | T = 0.25 |
| --- | --- | --- | --- |
| Wings, `gym_02` gaps | 19.5 | 18.3 | 18.3 |
| Balloon + Hermes, `gym_02` gaps | 21.3 | 23.5 | 22.1 |
| 1,024 set, Tsunami / no gear | 96.9 / 87.6 | 96.1 / 88.4 | 95.9 / 87.7 |
| Climb claws, natural / `gym_02` | 40.2 / 90.9 | 41.1 / 90.5 | 41.3 / 84.8 |

**The bots fly low.** The recorded deaths (median per width group) take off at the edge, rise only 2–6 tiles above the floor (the scripted bot: 17), and get as far as the far wall: 14, 17, 22 and 28 tiles out for chasms 10–14, 15–19, 20–24 and 25–29 wide. So they glide into the far wall below its rim; landing floors are up to 10 tiles higher.

A likely cause, not yet tested: the planner's route over a chasm is a flat line at take-off height (air moves along a row, within the gap of an anchor), so the waypoints point straight across. For a bottle hop that is right. With wings the way is up first, then a glide, and the bot follows the waypoints and never climbs. To test: a planner rule that makes flight loadouts cross from a higher row (or costs low air moves more), on the wings gap sets.

## Oct 31: the lift rule (wide crossings climb first)

**The planner's route was flat.** On a synthetic chasm (scratch `route_chasm.py`) the planner crossed 12-28 wide chasms with wings (jump 18, gap 15) at take-off height, and 30 wide with rocket boots: any cell within the gap of an anchor in the same row allows a sideways move, and the take-off row has anchors on both edges.

**The rule** (`-plannerlift`, `train --planner-lift`; with `-plannergear`): a loadout with `lift_tiles` (wings 9, rocket boots 15, Tsunami + rocket 18, Spectre 15: half the jump height) gets an air gap per anchor that ramps from 5 at its ground to the full gap at `lift_tiles` above it. Where a ceiling stops the climb lower (height + headroom < `lift_tiles`), the full gap applies: the flight presses on along the ceiling. Bottle jumps and the Flying Carpet (which hovers level) are unchanged.
- Synthetic chasms: the route now climbs at the edge (20 wide: 5 tiles, 25: 8, 28: 9), then glides down across.
- Gap-set routes, with the rule vs without: `gym_02` loses none and its flight routes get 15-29% longer; natural worlds lose 0-4 per set (wings: 4 of 56 on `train_01`, 3 of 62 on `train_05`, 0 of 97 on `eval_01`). Without the ceiling exception, 12 of 56 were lost on `train_01`, all under low jagged cave roofs.
- No other set can change: the ramp's minimum is 5, the gap they were generated with.
- Limits (review): only the anchor's own column is checked for a ceiling, so a take-off under an overhang beside an open chasm still crosses flat; not meant to be combined with `-plannerstrictgap`.

**The test** (`queue_lift.sh`): `v7l_10m` = `v6cg_10m`'s recipe (navigate_v6 + 10M steps, `gym_03`, seed 2) plus `--planner-lift`, so `v6cg_10m` is the control. Decision rule fixed before the results: keep the rule if wings or rocket boots win at least 10% on `gym_02` chasms 20+ wide and in the chasm test (from about 0); drop it if the 1,024 sets, the Tsunami gap set or claws climbing drop more than 1 point. Also: `v6cg_10m` evaluated with the lift planner (`evaluate --planner-lift`), to tell the waypoints alone from training on them.

**Result: dropped** (`v7l_10m` vs `v6cg_10m`, and vs `navigate_v6`; scratch `compare_lift.py`). Wins on the gap sets, paired per scenario:

| Set | v7l_10m (lift) | v6cg_10m (control) | navigate_v6 |
| --- | --- | --- | --- |
| Wings, `gym_02` | 21.4 | 13.0 | 19.5 |
| Rocket boots, `gym_02` | 51.6 | 62.2 | 67.3 |
| Spectre (held out), `gym_02` | 51.7 | 77.0 | 81.8 |
| Carpet (rule unchanged), `gym_02` | 98.8 | 87.4 | 76.7 |
| 1,024 set, Tsunami / no gear | 96.3 / 89.0 | 96.1 / 88.1 | |
| Climb claws (corrected sets) | 63.6 | 65.3 | |

- Chasm test: wings 1 of 4 at width 20 and none wider (v6: 2 of 4 at 16, 1 of 4 at 18); rocket boots and Spectre fall from 4 of 4 to 1-3 of 4 at 20-28.
- The pre-registered rule says drop: claws climbing fell 1.7 points, and wings did not reach 10% at 20+ in the chasm test.
- Wings, the target, are no better than `navigate_v6`: the lift run mostly made up for its control's own drop. Lift routes without lift training changed nothing for the control (13.9 vs 13.0).
- The rule hurts rising flight that does not glide: rocket boots and the held-out Spectre Boots lose 16-30 points against `navigate_v6` on `gym_02`, beyond the run-to-run spread. Climbing 15 tiles first is the wrong route shape for them (that the cause is rocket time spent on the climb is a guess).
- **Run-to-run noise on `gym_02`'s flight sets is 5-12 points** (carpet, whose rule did not change: 76.7, 87.4, 98.8 in three runs). Single-seed differences there below about 12 points are unresolved; the sign test's z counts scenarios, not runs.
- `v6cg_10m` (the climbing-gym fine-tune) is not clearly better than `navigate_v6` either: carpet up, wings, rocket and Spectre down 4-7 points on `gym_02`.
- The code stays behind `-plannerlift` (off). Next: grappling hooks, starting from `navigate_v6` (review).

## Oct 31: grappling hooks

**The game** (decompiled source; review): `QuickGrapple` fires on the press of `controlHook` toward the cursor (`Main.mouseX/Y`), only while `Main.myPlayer` is the owner (the mod already swaps it for bots, also around projectile AI). The Grappling Hook flies 300 px from the body centre (18.75 tiles), latches on the first solid tile or platform, and pulls at 11 px/tick until the body meets the tile; it is a single hook (refiring replaces it). While hooked the player has no control; a fresh jump press lets go. Every hooked tick resets `fallStart` and refreshes wing time and extra jumps.

**Action:** a 4th head with 9 values (0 none, 1-8 the 8 directions, 45 degrees apart), sent in the jump byte's upper bits (jump | direction << 1), so the protocol and older models are unchanged. The hook is pressed on the decision's first tick, aimed at its range in that direction, and only passed on for loadouts with a hook (`hook` in `loadouts.json`, worn in `miscEquips[4]`). A new head starts at "none" about 95% of decisions (`model.HOOK_PRIOR`). `train --hook`; observation `hook=1` appends the hook's range, pull speed and whether a hook is flying, at the end of the vector (warm starts keep working).

**Planner hook edges** (`PathDistanceField hookRangeTiles`, with `-plannergear` for hook loadouts): from every cell the body may be in, the hook flies from the body centre in each of the 8 directions to the first non-air tile within range; the pull ends at the last cell along the ray the body fits in; cost = its length + 1. Waypoints follow hook steps.

**Measured** (`navigate.hook_measure`, a bot standing in the sky, a 3x3 block D tiles away in 5 directions): the hook latches up to the planner's range in every direction (a little beyond it straight up and left: the planner is slightly conservative), and every pull stops with the body against the block, as planned.

**Data:** hook gyms `gym_05` (training) and `gym_06` (held out), `navigate.hook_gym`: roofed chasms (a deadly 40-deep chasm 10-30 wide under a rock roof 6-14 tiles up), cliffs 8-20 high, shafts 3-6 wide and 15-40 deep. Hook sets (`navigate.hook_sets`, routes only hook edges plan, `<world>_k<J>g<G>r<R>`): 320-450 per natural world for the Grappling Hook alone, 100-180 with the Tsunami, 650-840 per hook gym. Loadouts: `hook` and `hook_tsunami` (training); held out `topaz_hook` (20.6 tiles) and `sapphire_tsunami` (22.5 tiles), single hooks like the Grappling Hook (the Ivy Whip is not: several latch at once, which the planner does not model). A band without routes for a loadout in a world now falls back to the nearest band with routes (`gym_05` has no 60-120 routes for loadouts that cannot cross its walls).

**Pilot** (`hook_pilot`: navigate_v6 + 5M steps with the hook head, the 13 worlds without `gym_05`, hook weights 5): held-out hook-only routes, the Grappling Hook alone:

| World | hook_pilot won / died | navigate_v6 (no hook) |
| --- | --- | --- |
| `eval_01` (428) | 62.9 / 5.6 | 10.7 / 4.4 |
| `eval_02` (378) | 63.0 / 5.8 | 17.2 / 4.8 |
| `gym_06` (813, held-out hook gym) | 38.9 / 6.8 | 11.7 / 10.9 |

The 1,024 sets do not move (Tsunami 96.5 vs 96.9, no gear 87.3 vs 87.6). The full run, `hook_20m` (20M steps, `gym_05` added), is `queue_hook.sh`.

### Results: `hook_20m` against `navigate_v6`

Hook-only routes, won % (paired scenarios where the two differ, sign-test z):

| Loadout | Natural (`eval_01`, `eval_02`) | Hook gyms (`gym_02`, held-out `gym_06`) | Main set (256) |
| --- | --- | --- | --- |
| Grappling Hook | 66.6 vs 13.8 (438 vs 12) | 57.9 vs 10.0 (465 vs 3) | 94.1 vs 86.7 (z +3.2) |
| Hook + Tsunami | 77.2 vs 22.0 | 81.2 vs 14.6 | 98.4 vs 94.1 |
| Topaz Hook (held out) | 65.4 vs 16.9 | 54.0 vs 11.4 | 98.0 vs 85.9 (31 vs 0) |
| Sapphire Hook + Tsunami (held out) | 84.4 vs 29.8 | 69.9 vs 18.7 | 99.6 vs 93.4 |

No regression: 1,024 Tsunami set 96.5 vs 96.9 (z -0.8), no gear 87.7 vs 87.6, bend set 95.3 vs 95.1, gear sets within a point. Deaths on the no-gear set were 11 vs 1. navigate_v6's five runs of it gave 1-7, and 9 of the 11 come early in the episode. The scorecard repeats the set. Gap sets went up: rocket boots gym_02 +5.3 (z +4.1) and carpet gym_02 76.7 vs 99.8. The navigate_v6 gap files are the Oct 30 candidate's, made before the wall-rule fix, the lift rule and hook edges. Two runs that extended navigate_v6 without hooks also score 98.8 and 87.4 on carpet, so the jump is probably the extra training. `queue_v6_recheck.sh` reruns navigate_v6's carpet, rocket and Spectre sets on this build.

Review: promote if the rest holds. Bounds fixed before those results:
- height sets: no more than 3 points below navigate_v6;
- held-out jump-item gap sets: no gym_02 drop beyond 5 points, and no natural paired z below -2;
- 1,024 sets: no drop beyond 1.5 points;
- 256 gear sets: no drop beyond 3 points.

One seed per model; z of 11 and more on the hook routes.

## Oct 31: why wings fail on wide chasms: the bot lets go of jump in the glide

**Baseline** (`navigate_v6`, chasm test, 16 repeats): wings 94% at 12-14, 44% at 16-18, 0% at 20 and wider; rocket boots 100% to 28, 56% at 32; Spectre 100% to 32; carpet 100% to 72.

**What the policy does** (scratch `probe_wings_policy.py`, per-decision logs over the 16-28 chasms): it holds jump while the wing time lasts and rises about 17 tiles, then mostly releases jump in the descent (pattern `J...J.J.J`). The flights that win hold right throughout; the losers also drift left and right once they are falling.

**What holding on is worth** (`navigate.glide_probe`, a scripted bot through the policy's 4-tick interface, wing time spent in every case):

| Chasm width | Jump held after the wing time | Released | Pressed every other decision |
| --- | --- | --- | --- |
| 16 | crossed (12 tiles to spare) | crossed (2) | crossed (9) |
| 20 | crossed (8) | died | crossed (5) |
| 24 | crossed (4) | died | crossed (1) |
| 28 | crossed (0.2) | died | died |

Letting go caps the crossing at about 19 tiles: the policy's 20-wide wall. (So the lift rule addressed the wrong thing: the route was never the problem.)

**Why it never learned to hold on:** in 10M steps the wings loadout saw about 90 episodes on its wide-chasm gap set. A loadout's gap, climb and hook sets are a few percent of its routes, and wings are 1/44 of the loadout weight. `--special P` (env.ScenarioSource): that share of the episodes left after categories and detours draws from the loadout's gap, climb and hook routes in the chosen band (height sets left out: solved at 91-100%). Test: `queue_special.sh` (`hook_special_20m` vs `hook_20m`, with wings weight 4, rocket boots and carpet 2; decision rule in its header).

## Oct 31: natural climb routes are mostly one wall kick

Claws climb sets of `eval_01` and `eval_02` (418 routes; scratch `climb_routes.py`), the planner route split into ground, wall and air cells, against `navigate_v6`'s wins: 264 routes use 1-5 wall cells (one kick inside a jump sequence) and win 44%; 86 use 6-14 and win 35%; the 27 with 15 or more win 47-60%. Nearly every route (414) also has an air run of 8 cells or more, so air segments do not separate wins from losses. The losses are spread over all kinds of route; no single rule fix stands out. The planner's wall rule lets any cell beside a two-tile face count as ground, which a brief touch mid-jump rarely achieves in the game; that is the next thing to check if climbing comes back.

## Oct 31: special-route practice (`hook_special_20m`)

`queue_special.sh`: `hook_20m`'s recipe + `--special 0.3` + wings 4, rocket boots 2, carpet 2 (seed 4, from navigate_v6, 20M steps). Against `hook_20m`, paired:

| Set | hook_special_20m | hook_20m |
| --- | --- | --- |
| Wings chasm (16 repeats), widths 20 / 24 / 28 | 0.75 / 1.00 / 0.31 | 0 / 0 / 0 (navigate_v6: 0 / 0 / 0) |
| Wings gap set, gym_02 (1,172) | 60.6 | 21.8 (z +20.5) |
| Carpet gap set, natural (621) | 86.2 | 75.5 (z +6.0) |
| Tsunami gap set, gym_02 (248) | 78.2 | 63.3 (z +4.3) |
| 1,024 Tsunami / no gear / bend | 96.1 / 88.3 / 95.5 | 96.5 / 87.7 / 95.3 |
| Hook routes on the gyms (hook, hook + Tsunami, Sapphire) | 52.3 / 73.7 / 65.9 | 57.9 / 81.2 / 69.9 (z -3.1, -4.8, -2.5) |
| Carpet chasm, widths 28 / 32 / 40 / 48 | 0.56 / 0.12 / 0.19 / 0 | 1.0 / 1.0 / 1.0 / 1.0 |

The pre-registered rule (wings >= 50% at 20 and >= 25% at 24; 1,024 and bend sets within 2 points) is met. Two regressions it did not cover:
- **Hook gyms:** down 4-7.5 points. The special evaluations shared the machine with three other queues, so `queue_v7.sh` reruns them quietly.
- **Carpet chasm** (scratch `probe_chasm_policy.py`): `hook_special_20m` takes off near the start of the test's 65-tile run-up, almost from a standstill, and flies the carpet over the floor. The flight time runs out over the chasm. `hook_20m` runs to the edge and keeps about 60% of its carpet time. The carpet reaches about 92 tiles, so an early take-off fails from width 27; the first failing width is 28. Holding jump early costs wings nothing but wastes a carpet. In gym_01 (run-ups 6-72, chasms 3-40) a carpet never has to save flight time.

`hook_20m`'s low wings height set (85.7) was noise: its quiet rerun gave 98.0. On the current build navigate_v6 scores 75.9 on the carpet gym_02 gap set, so `hook_20m`'s 99.7 comes from training.

Review: `hook_special_20m` is the candidate once its missing sets are run. Fix the carpet in the next run: `gym_07` (`navigate.gym --runup 30 90 --width 30 80`, 95 courses, 580 carpet crossings) and carpet weight 5 (`queue_runway_data.sh`, `queue_v7.sh`, decision rule in its header).

## Oct 31: equipment never worn in training

`gear_measure --new` (loadouts 50-57, split test). Paired against navigate_v6 on the same routes:
- **Main routes** (256 each): every new loadout scores 94.9-98.0 for `hook_20m`. Angel Wings are 3 points below navigate_v6; the hook with claws is 8.6 points above.
- **Angel Wings** (100 ticks of flight at 6.25 px/tick; the jump feature is 2.7 times the trained maximum). On the Fledgling Wings' own gap set (1,373 routes), `hook_20m` wins 79.7 against 25.1 with Fledgling Wings. The out-of-range numbers do not break the policy: it uses the extra flight. On their own gap sets: 75.0 (navigate_v6 62.6).
- **Wings + Hermes Boots:** Fledgling gap set 51.3 against 25.1 with the wings alone.
- **Claws + wings:** 99.0 on the gym_02 Fledgling gap set. The chasm walls give the claws a hold, so this is not flight.
- **Hook combinations, on routes only the hook makes possible:** with wings, 76.5 natural / 75.3 gyms; with rocket boots, 88.6 / 94.7; with carpet, 80.0 / 87.6. For comparison, the hook alone scores 66.6 / 57.9. The hook with claws (97.0 on the gyms) uses hook routes chosen without climbing, so the claws account for part of that.
- **Height sets** (49 routes): 91.8-95.9, within noise of 98.0.

Equipment described by measured numbers carries over to new items and new combinations.

Chasm test with the new equipment (`chasm --tag ng`, 8 repeats per width, so one run is 0.125):

| Loadout | Model | 14 | 16 | 20 | 24 | 28 | 32 | 40 | 48 | 56 | 64 | 72 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Angel Wings | hook_20m | 0.88 | 0.88 | 0.88 | 0.62 | 0.38 | 0.25 | 0.12 | 0 | 0.12 | 0 | 0 |
| Angel Wings | navigate_v6 | 0.75 | 0.25 | 0.12 | 0.12 | 0.12 | 0.50 | 0 | 0.38 | 0 | 0 | 0 |
| Angel + Hermes | hook_20m | 1 | 1 | 1 | 0.75 | 0.88 | 0.75 | 0.38 | 0.12 | 0 | 0 | 0 |
| Angel + Hermes | navigate_v6 | 0.88 | 0.75 | 0.38 | 0.25 | 0.75 | 0 | 0.50 | 0.38 | 0.25 | 0.12 | 0.38 |
| Fledgling + Hermes | hook_20m | 1 | 1 | 1 | 0.12 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Fledgling + Hermes | navigate_v6 | 1 | 1 | 1 | 0.75 | 0.62 | 0.25 | 0 | 0 | 0 | 0 | 0 |
| Claws + wings | hook_20m | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 0.88 | 0.75 |
| Hook + wings | hook_20m | 0.25 | 0.12 | 0.12 | 0.12 | 0.25 | 0 | 0 | 0 | 0 | 0 | 0 |
| Hook + rocket boots | hook_20m | 1 | 1 | 0.88 | 0.62 | 0.25 | 0.38 | 0 | 0 | 0.25 | 0.25 | 0 |
| Hook + carpet | hook_20m | 0.88 | 1 | 1 | 0.88 | 1 | 0.62 | 1 | 0.62 | 0.88 | 1 | 0.38 |

Every loadout crosses widths 4-10 every time. Wide chasms with flight stay weak, as with the trained wings: hook_20m with Fledgling Wings alone scores 0.62 / 0.19 / 0.06 / 0 at 14 / 16 / 18 / 20 (16 repeats), so the hook + wings row is no worse. With rocket boots and with the carpet, adding a hook costs something: rocket boots alone score 0.94 at 24 and 0.75 at 28, and the carpet alone at least 0.81 at every width. The chasm test has no ceiling, so the hook has nothing to hold. Angel Wings (never trained) beat navigate_v6 from 16 to 28, while Fledgling + Hermes loses to navigate_v6 at 24-32.

## Oct 31: the runway gym (`v7cand`) fails, and why

`queue_v7.sh`: `hook_special_20m` + 15M steps (seed 5) with `gym_07` added (`navigate.gym --runup 30 90 --width 30 80`: long run-ups into wide chasms), carpet weight 5, hook weights back to 6 + 6. Chasm test, 16 repeats:

| Loadout, widths | v7cand | hook_special_20m | hook_20m |
| --- | --- | --- | --- |
| Carpet 28 / 32 / 40 / 48 | 0.88 / 0.25 / 0 / 0.06 | 0.56 / 0.12 / 0.19 / 0 | 1.0 / 1.0 / 1.0 / 1.0 |
| Wings 20 / 24 / 28 | 0.88 / 0 / 0 | 0.75 / 1.00 / 0.31 | 0 / 0 / 0 |

Not promoted. The probe shows the same habit as `hook_special_20m`: take-off from a standstill (vx 0.1) at the start of the 65-tile run-up, then 90 decisions of carpet flight that end in the chasm. Why the gym did not help: gym crossings start anywhere on either side of the chasm, so only 85 of gym_07's 580 carpet rows punish an early take-off. Training tried them 117 times in 15M steps (35% won), under 0.1% of episodes. Elsewhere, carpet gap routes (about 4,000 episodes) never punish it.

Quiet hook reruns (`_q`, one evaluation at a time), mean over natural and gym hook routes:

| Model | hook | hook + Tsunami |
| --- | --- | --- |
| hook_20m | 61.0 | 80.3 |
| hook_special_20m | 56.2 (z -3.8) | 72.6 (z -5.4) |
| v7cand | 62.9 (z +1.7) | 81.6 (z +1.0) |

Each model's quiet rerun matches its first run (within 2.4 points), so sharing the machine was not the cause. `hook_special_20m` really loses hook routes, and the restored hook weights win them back.

Next, `v8cand` (`queue_v8.sh`): from `hook_20m`, 20M steps, `--special 0.3`.
- `gym_07` crossings are regenerated from the far end of the run-up (`gym --crossings --far-start --per-side 8`). About 65% of carpet crossings then punish an early take-off, against 15% before.
- `gym_07` has its own special share of 0.9 (`--special-world`) and two servers, in place of `train_12`.
- Carpet weight 4.
- Review: the per-width and per-set bars of the first rule would reject a model equal to the references most of the time. The rule now uses pooled chasm widths and set means (see the queue header). If v8cand fails, navigate_v7 is `hook_20m`, because `hook_special_20m` misses the hook bar.

Why v7cand lost the 24-wide wings chasm (probe, 4 runs each): `hook_special_20m` holds jump for about 12 decisions from take-off, spends all its wing time, then keeps pressing jump in the glide (4 of 4 cross). `v7cand` lets go after 7 decisions with about 40% of its wing time unused and falls with jump released (0 of 4): the old failure. Probable cause, not tested: the carpet episodes taught it to save flight time, and that carries over to wings. v8cand therefore trains with wings weight 6 (6/63, about `hook_special_20m`'s share).

`hook_special_20m`'s full scorecard against `hook_20m` (same build):
- **Within noise:** mean of the 18 gear sets 93.4 vs 93.9; height sets 91.6 vs navigate_v6's 91.9; 1,024 and bend sets within 1.1 on every repeat.
- **Better:** mean of the 16 gap sets 72.4 vs 66.1 (wings +32.6, Tsunami +6.0, carpet +3.7).
- **Worse:** carpet + cloud gap -6.2 (z -4.7); Tiger Climbing Gear -2 to -4.
- **Hook routes:** mean -5.6. This alone fails the fallback rule, so if v8cand fails, navigate_v7 is `hook_20m`.

## Nov 1: `v8cand` passes, promoted to `navigate_v7`

`queue_v8.sh` as planned above. One change: a PC restart stopped training at 10M steps. The remaining 10M steps ran from `v8cand/model_10M.pt` into `v8cand_r` (seed 7, fresh optimizer, constant learning rate; `RESUME_FROM`). The second part trained at about 3,000 steps/s and ended with a training win rate of 0.88-0.92. Evaluations ran one at a time on this build.

Every bar of the rule in the queue header passes. An independent review recomputed each bar from the raw files, under both readings where the rule is ambiguous (first run or scorecard rerun, repeats pooled or not), and found the same:

| Bar | `v8cand_r` | Reference | Needed |
| --- | --- | --- | --- |
| Carpet chasm, widths 28-72 pooled (lowest width) | 0.96 (0.88) | hook_20m 0.95 (0.81) | 0.85 (0.5) |
| Wings chasm, widths 20 + 24 | 1.00 | hook_special_20m 0.88, hook_20m 0 | 0.6 |
| Wings gap set, `gym_02` | 86.9 | hook_20m 21.8 | 55 |
| Carpet gap set, natural | 91.3 (rerun 87.3) | hook_20m 75.5 | 75.5 |
| Hook routes, mean of the four `_q` sets | 73.0 | hook_20m 68.8 | 66.8 |
| 1,024 Tsunami / no gear / bend | 96.4 / 87.9 / 95.9 | 96.5 / 87.7 / 95.3 | within 1.5 |
| Mean of the 18 gear sets | 93.8 | hook_20m 93.9 | within 2 |
| Mean of the 11 height sets | 91.8 | navigate_v6 91.9 | within 3 |

Chasm test, 16 repeats (all three models on this build except navigate_v6):

| Loadout | Model | 20 | 24 | 28 | 32 | 40 | 48 | 56 | 64 | 72 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Wings | v8cand_r | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| Wings | hook_20m | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Carpet | v8cand_r | 1 | 1 | 1 | 0.94 | 0.88 | 0.94 | 1 | 1 | 0.94 |
| Carpet | hook_20m | 1 | 1 | 1 | 1 | 1 | 1 | 0.81 | 1 | 0.81 |
| Rocket boots | v8cand_r | 1 | 1 | 1 | 0.81 | 0 | 0 | 0 | 0 | 0 |
| Rocket boots | hook_20m | 0.94 | 0.94 | 0.75 | 0.31 | 0 | 0 | 0 | 0 | 0 |

`v8cand_r` is the first model that crosses wide chasms with both the carpet and the wings (earlier models lost one to fix the other; the take-off and glide behaviour behind this is not probed yet). Fledgling Wings now reach 28 tiles every time (all models fail at 32). Rocket boots gain too (0.81 against 0.31 at 32).

Other sets, paired against `hook_20m` and `navigate_v6`:
- **Gap sets** (16 loadouts): mean 76.9 against 66.1 and 61.7, deaths 8.9% against 14.7% and 16.5%. On `gym_02` 83.0 against 69.9, natural 63.8 against 59.6. Largest gains: wings +56, Blizzard +19, Tsunami + rocket boots +16, Blizzard + Balloon +15, rocket boots +13, Tsunami + Hermes +12, carpet + cloud +10 (held out). None loses more than 2.
- **Hook routes:** gyms 70.8 against 65.5, natural 77.0 against 74.2; on main routes with hooks 97.9 against 97.6.
- **Everyday sets:** categories 93.5 (94.3), templates 94.5 (96.2, 183 routes), hand-made tests 96.9 (94.3; navigate_v6 99.8 on its older build). The hook models miss the same tall climb cases.
- **Climbing gear is the one consistent loss:** Tiger climb set -2.7 (z -2.3), Tiger main routes -3.9 (z -2.0), claws main routes -2.3 (z -1.5). Each is level with navigate_v6, and the size is within run-to-run noise. With 69 paired sets, two or three at |z| near 2 are expected by chance.

Promoted: `navigate_v7` is `v8cand_r`. The hook work moves to main with it, since the model needs `-obs hook=1` and the hook action head.

**Equipment never worn in training** (`queue_v8b.sh`: the sets of the Oct 31 held-out test), `v8cand_r` against `hook_20m`, paired:

| Set | v8cand_r | hook_20m | navigate_v6 |
| --- | --- | --- | --- |
| Angel Wings, own gap sets / Fledgling gap set | 97.3 / 94.8 | 75.0 / 79.7 | 62.6 / 68.1 |
| Fledgling Wings + Hermes, own gap sets / Fledgling gap set | 80.8 / 86.1 | 37.0 / 51.3 | 31.8 / 46.2 |
| Claws + wings, climb set | 85.0 | 79.2 | 79.2 |
| Hook + carpet / + claws / + rocket boots / + wings, hook routes | 94.2 / 86.0 / 93.0 / 76.1 | 83.9 / 83.0 / 93.9 / 75.7 | |
| Main routes, 8 loadouts (mean) | 97.0 | 96.4 | |

Chasm test with them (8 repeats): Angel Wings cross every width up to 72 (hook_20m: 0.38 at 28, 0-0.12 from 40), Fledgling + Hermes up to 48 (hook_20m: 0.12 at 24, then 0), and the hook + wings 1.0 to 28 (hook_20m 0.12-0.25 at every width). What it learned with the trained wings carries over to wings it never wore. Losses: Angel Wings' main routes are 3.1 below navigate_v6 (z -2.8), as hook_20m's were; the hook + claws main routes -2.0. One set (`ng_gear_hook_claws`) failed to start in the queue and was rerun by hand (95.7).

`navigate_v7` passes the setup check on the default install (`tModLoader-Train`, built from main, worlds `gym_05`-`gym_07` copied): 32 of 32, also with the hook.

## Nov 1: why speed-item gap routes stay weak in natural terrain

`navigate_v7`'s weakest sets are natural-world gap routes of loadouts without an extra jump: Balloon + Hermes 21-32%, Aglet + Anklet 24-35%, Frog Leg 32-47% (on `gym_02`, 55-62%). Across the three hooks-build models, 61% of the natural Balloon + Hermes routes were never won.

**First guess, not supported: the take-off from a standstill.** The planner's gap is measured after a 40-tick (4-tile) run-up. Measured again from a standstill (scratch `standing_reach.py`, gear_measure with 0, 8 and 40 ticks of run-up), every loadout reaches 3.4-3.7 tiles less, as the kinematics predict (v²/2a = 3.5 tiles). Most widest crossings on these routes take off near the start with little floor behind (scratch `gap_runup.py`). But the review found the same run-up statistics in the Tsunami set, which does not suffer. Routes with no run-up win at about their set's mean, and 8 ticks (0.16 tiles of floor) already recover 1.3 tiles of reach. At most 10-25% of the never-won routes fit this explanation.

**What does separate them: mid-air anchors.** Without `-plannerstrictgap` (off in training and evaluation), any cell within jump height of the ground anchors a sideways air move, so a route can chain through the air from bump to bump. Re-planned with the strict gap (scratch `strict_check.py`; wins pooled over v8cand_r, hook_20m, hook_special_20m):

| Natural gap set | Routable with the strict gap | Win, routable / only without it |
| --- | --- | --- |
| Frog Leg (no extra jump) | 59% | 69.5 / **8.0** |
| Balloon + Hermes (no extra jump) | 36% | 36.4 / **19.3** |
| Aglet + Anklet (no extra jump) | 31% | 41.1 / **29.0** |
| Tsunami + Hermes (extra jump) | 59% | 52.3 / 46.6 |
| Tsunami (extra jump) | 52% | 53.9 / 54.5 |

For single-jump loadouts, the routes that only the loose gap allows are much harder (Frog Leg's nearly impossible). With an extra jump they are not, because the mid-air jump really does relaunch. Landing higher than the take-off also hurts single-jump loadouts: 12-20% won against 30-60% on flat crossings.
- In the Oct 29 test the strict gap was too strict for no-gear main routes (its removed routes were solved 58%). So a rule would be per loadout: the strict gap without an extra jump, perhaps only for gap-set crossings. It changes the planner's sets, so scores before and after are not comparable. Not done; for the user to decide.
- Even on strict-routable routes, Balloon + Hermes and Aglet + Anklet win only about 40%, so something else is left: rising landings, ceilings the planner ignores, or rounding (their extra gap tile comes from rounding 7.09 and 6.12 down, leaving 0.1 tiles of slack).

## Nov 1: second seed of `navigate_v7`'s recipe (`v8cand_s2`)

`queue_v8_s2.sh`: the same training arguments as `queue_v8.sh`, but seed 8 and 20M steps in one piece from `hook_20m` (`v8cand_r` was 10M from `v8cand` (seed 6) then 10M resumed with a fresh optimizer). It used the same code and scenario sets. Then the decision-rule sets, and afterwards the 18 gear and 11 height sets with `queue_hook_scorecard.sh`'s commands (`pb_gear_bundle` failed to start and was rerun). An independent review recomputed everything from the raw files and found no integrity problems: same ids and counts in every run, and the evaluated model is the final checkpoint.

Every bar of the rule passes for `v8cand_s2` too. Paired, win %; p from a sign test on discordant routes:

| Set | v8cand_s2 | v8cand_r (navigate_v7) | hook_20m | s2 - r |
| --- | --- | --- | --- | --- |
| 1,024 Tsunami / no gear / bend | 96.0 / 88.3 / 95.6 | 96.4 / 87.9 / 95.9 | 96.5 / 87.7 / 95.3 | within 0.4 |
| Wings gap set (`gym_02`) | 83.4 | 86.9 | 21.8 | -3.4 (p .001) |
| Carpet gap set | 96.4 | 96.9 | 92.0 | -0.6 |
| Hook `_q` sets: hook / hook + Tsunami / topaz / sapphire + Tsunami | 65.8 / 86.8 / 63.2 / 81.0 | 67.0 / 81.5 / 63.3 / 80.3 | 61.0 / 80.3 / 58.7 / 75.0 | hook + Tsunami +5.2 (p < .001), others within 1.2 |
| Mean of the 18 gear sets | 94.4 | 93.8 | 93.9 | +0.6 (pooled z +2.1) |
| Mean of the 11 height sets | 92.9 | 91.8 | navigate_v6 91.9 | +1.1 (z +0.6) |
| Wings chasm 20 + 24 / 28 (of 16) | 31/32 / 2 | 32/32 / 16 | 0/32 / 0 | |
| Carpet chasm 28-72 pooled | 0.93 | 0.96 | 0.95 | |

What reproduces: the gain over `hook_20m` in both seeds at almost the same size. Wings gap set about +55, carpet gap set +4.5, wings chasm at 20-24 from 0 to about 1.0, three of the four hook sets +4.5 to +6. Both seeds stay level on the everyday sets. Seed 2 is also level on the Tiger sets (gear 89.1 against 90.2), so `v8cand_r`'s -3.9 there was that seed.

What does not:
- **Wings chasm at 28 tiles:** 2/16 for seed 2, so `v8cand_r`'s 16/16 is its seed, not the recipe (hook_special_20m: 5/16). 28 is the edge for Fledgling Wings. The recipe's claim is 24.
- **Hook + Tsunami:** +6.5 over `hook_20m` in seed 2 only (`v8cand_r` +1.2, not significant).
- **Carpet chasm:** no gain; `hook_20m` was already at 0.95.

The seeds differ by more than evaluation noise (same model run twice: within ±1.5) in two places, in opposite directions: wings `gym_02` (r ahead by 3.4) and hook + Tsunami (s2 ahead by 5.2). Neither model is better everywhere. `navigate_v7` stays `v8cand_r`; seed 2's gear sets are slightly higher, but it loses the 28-tile wings crossing. Two seeds show the gains repeat; they cannot measure the seed spread (`hook_20m` is one seed as well). `v8cand_r` was picked after its results, so seed 2 is the less biased estimate of the recipe.

## Nov 1-2: route tags (`tags_10m`): not promoted

**Why tags:**
- Until now each loadout trained on the main routes its jump reaches plus its own gap, climb or hook sets. So a route in another loadout's set was never used by a loadout that could also do it.
- No route needed a fall over 25 tiles: every set was planned with 25, so the Lucky Horseshoe and wings' fall protection had nothing to learn.
- Tabi's planner gap was no gear's 5, because it was measured without dashing.

**What was built:**
- `navigate.route_tags` plans every route of a world's sets with every planner ability (57 columns: each loadout's jump, gap, fall, climbing and hook, plus base columns of each jump with the 5-tile gap and 25-tile fall). It writes `<world>_tags.json`.
- With `--tags`, a loadout trains on every route its ability can do. Its special routes are those its base cannot route.
- New sets:
  - Fall sets (`navigate.fall_sets`, `<world>_j6f999`, `_j13f999`): 3-36 per world, mostly 60-120 tiles long.
  - Tabi dash gap sets (`_j6g16`): `navigate.dash_measure` gives 31.9 tiles of reach with a double tap at the jump, against 9.6 without, so planner gap 16.
- The tags took about 5 h for 17 worlds on 5 servers.

**`tags_10m`:** navigate_v7 + 10M steps with `--tags`, seed 10, Tabi weight 4 and horseshoe 2, otherwise navigate_v7's recipe. The decision rule is in `queue_tags.sh`'s header. Paired results on the same build:

| Set | tags_10m | navigate_v7 |
| --- | --- | --- |
| Tabi tagged special (dash routes) | **44.8** | 22.7 |
| Horseshoe tagged special | 68.5 | 70.0 (**fails** "≥ ref") |
| The other 13 tagged special sets, pooled | 77.1 | 76.6 (hook 59.5 vs 49.8, Tsunami 67.7 vs 64.2, hook + carpet 87.0 vs 91.2) |
| 16 gap sets, mean | 78.1 | 77.2 |
| 1,024 Tsunami / no gear / bend | 96.9 / 87.8 / 96.1 | 96.9 / 88.3 / 96.0 |
| 18 gear sets / 11 height sets / hook `_q`, means | 93.6 / 93.7 / 75.0 | 93.8 / 92.5 / 73.3 |
| Carpet chasm 28-72 / wings 20 + 24 | 0.97 / 1.00 | 0.93 / 1.00 |

**The horseshoe bar:**
- The first run differed by 26 against 30 discordant routes (p 0.69).
- A re-test was written down before it ran (`results/training/horseshoe_rerun_rule.txt`): 3 more runs per model, pooled, same bar. It only re-tested the failing bar.
- Result: 67.2 against 70.9 over 1,092 episodes each, and the four runs never overlap. So it is a small real loss, and **navigate_v7 stays**.
- Independent review: the loss is not on falls. On the 60 real fall-route episodes tags_10m wins 70.0 against 61.7, with no deaths in either. It loses on the set's hard gap and climb routes for jump-6 movement (gap routes 62.9 vs 67.6, gym_02 main routes 67.5 vs 82.5).

`tags_10m` is the starting point for the water training: it learned the tags recipe that queue uses.

## Nov 2: water gear (swimming, water walking, potions)

Until now the planner had no swimming or water walking, and no loadout wore water gear. Branch `water`, merged into main.

**Game mechanics** (decompiled source; bots update with `Main.myPlayer` set to themselves, so the local-player paths run for them, buff timers included):
- In water, gravity is 0.2, max fall 5 and the jump 30 ticks at 6.01. The body moves at half its velocity (`WaterCollision`), and leaving the liquid cuts the jump to a fifth (Player.cs:26688). Without gear there is no swimming up: a new jump needs ground or an extra jump.
- The Flipper's jump is an extra jump that fires whenever the player is wet (ModLoader/FlipperJump.cs), one stroke per fresh press. Neptune's Shell makes the player a merman in water: holding jump rises, and wings are off.
- Water walking: a liquid tile under one without liquid is ground (`Collision.WaterCollision`); holding down drops through. `waterWalk2` (Water Walking Boots, Obsidian Water Walking Boots) walks on water and honey, `waterWalk` (the potion, Lava Waders) on lava too.
- Featherfall (slow fall: no fall damage, a tenth of the fall speed holding up) and gravity control are steps 3 and 4.

**Measured** (`navigate.water_measure`, `results/training/water_measure.json`, inputs held for 4-tick decisions). The rise above the surface out of a 12-deep pool, best pattern:

| Gear | Rise (tiles) | Planner jump out (`swim_jump_tiles`) |
| --- | --- | --- |
| none, Tsunami | cannot leave (sinks back) | - |
| Flipper, Diving Gear, Flipper potion | 3.1 | 3 |
| Frog Flipper | 5.0 | 5 |
| Neptune's Shell | 2.2 | 2 |
| Flipper + Tsunami | 9.8 (7.75 from a 4-deep pool) | 7 |
| Neptune's Shell + Tsunami | 8.2 (7.3 from a 4-deep pool) | 7 |

Water walking:
- Every walking item crosses a 40-wide water or honey lane without getting wet.
- Only Lava Waders and the potion cross lava.
- A jump from the surface is the normal 6.13 tiles.

**Planner** (`PathDistanceField`):
- `swimJumpTiles`: a cell where the body is in water or honey counts as ground with that jump height, but only where that reaches higher than the jump from the floor below (review: otherwise gear lost routes).
- `waterWalk` 1 or 2: a liquid surface is ground, and a fall onto it does no damage.
- The old columns are unchanged with both off: `route_tags --update` recomputed 30 targets × 57 columns per world, all identical.

**Other changes:**
- Loadouts: `buffs` (potions, given for an hour at each episode start; the others cleared).
- Observation option `water=1`: swim, merman and lava walk, after the hook features. The water walk flag was already a capability.
- `--world-weights`: loadout weights per world.

**Routes:**
- Natural worlds have few: 1-4 of 720 planned routes in train_01 need water gear (`navigate.water_sets`).
- `navigate.water_gym` builds gyms of basin courses, 3-40 wide and 3-30 deep: water 70%, honey 15%, lava 15%, rims 0-6 below the floor, landings ±6.
  - gym_08 (training): 200 basins, 2,328 crossings, 1,278 of them need water gear.
  - gym_09 (held out): 198 basins, 2,298 crossings, 1,206 of them need water gear.
- A water loadout's special routes are those its dry ability cannot route (review: against the 5-gap base, 1,369 of Flipper + Tsunami's 1,391 in train_07 were ordinary Tsunami gap routes).

**Untrained baseline:** navigate_v7 on 160 gym_08 crossings that need water gear: no gear 1%, Flipper 67.5%, Water Walking Boots 32%. The routes can be done, and the gear matters.

**Loadouts:**
- 5 train: flipper, neptune, flipper_tsunami, water_walking_boots, lava_waders.
- 6 held out: diving_gear, frog_flipper, neptune_tsunami, flipper_potion, water_walking_potion, obsidian_ww_boots.
- Four of the held-out six share a trained one's planner column and water features. Only Frog Flipper and Neptune + Tsunami are new combinations.

**Known gaps:**
- A water walker who has sunk into the top water row can, by the planner, step back up onto the surface. The game probably doesn't allow that, but it is rare on routes.
- Honey swimming is not measured (it should exit like water).
- Breath is not planned: 23 s without gills, and gym basins take under 10 s to cross.
- Lava damage did not show on bots in the measurement hall (life stayed full). Not looked into, since the planner never routes through lava.

**`water_10m`** (`queue_water.sh`, started 05:59):
- tags_10m + 10M steps with `water=1` and the 5 trained water loadouts.
- gym_08 replaces train_11.
- Water gear has weight 12 per loadout in gym_08, about half its episodes, and 0.2 elsewhere. gym_08's special share is 0.6.
- Judged against navigate_v7 on the water build: the rule in its header, plus the horseshoe (4 runs) and Tabi bars in `queue_water_extra.sh`, which were added before any water result.
- A pass credits tags + water + 10M steps together.

### Results: `water_10m` not promoted

Paired against navigate_v7 on the water build (scratch `decide_water.py`; an independent review recomputed the bars and found the data clean). Two evaluations failed during the queue with no error output, both while extra servers ran beside them (`water_10m` `ww_g_carpet`, `navigate_v7` `ww_t_hook`). They were rerun afterwards with the same commands and are complete.

| Bar | water_10m | navigate_v7 | |
| --- | --- | --- | --- |
| 5 trained water loadouts, pooled (bar: ≥ ref + 10) | 82.3 | 72.6 | **fail** (+9.7) |
| 6 held-out water loadouts, pooled (≥ ref + 5) | 83.3 | 75.1 | pass |
| Carpet chasm 28-72 (≥ 0.85, no width below 0.5) | 0.69, min 0.38 | 0.91 | **fail** |
| 15 tagged special sets, pooled | 76.5 | 72.3 | pass |
| Horseshoe, 4 runs pooled / Tabi | 71.8 / 47.0 | 71.7 / 21.2 | pass |
| 16 gap sets / gear / height / hook `_q`, means | 79.7 / 93.9 / 92.7 / 77.7 | 77.2 / 93.3 / 92.1 / 72.9 | pass |
| 1,024 Tsunami / no gear / bend | 97.0 / 88.4 / 96.0 | 96.7 / 86.8 / 96.0 | pass |

**Water details:**
- Water Walking Boots +22 and the walking potion and Obsidian boots +16. Swimming gains are small: navigate_v7 already wins 92.5% of the Flipper's water routes untrained.
- The trained-water gain is mostly in gym_09, the held-out water gym (+16.1). The natural worlds give eval_01 +0.5 and eval_02 +5.7.
- The near miss is sampling noise: paired bootstrap 95% CI +7.3 to +12.3. But the rule is the rule.

**The carpet loss is real:**
- 77/112 against 102/112 (z ≈ 4.4), with 6 of 7 widths lower. tags_10m had 0.98.
- The recipe barely changed carpet's share (about -5%), so the review reads it as forgetting during continued training.
- Hook + carpet, held out, also drifts down: -6.1.

**navigate_v7 stays.**

## Nov 2: Featherfall and gravity control (steps 3 and 4)

**Featherfall:**
- **Glide** (`navigate.glide_measure`): stepping off a ledge at run speed, the sideways travel per tile of descent is 0.3 for a plain fall, 0.97 with Featherfall, 2.08 holding up (2.47 with Hermes). Holding down cancels it. No fall damage (Player.cs:24391 resets the fall every tick).
- **Planner:** `glideTiles` 2. Below an anchor's air gap the reach widens by 2 tiles per row of descent, through open cells only.
- **Jump:** holding up also makes gravity a tenth while rising. `gear_measure --fall` with up held gives a 24.1-tile jump and 78-tile reach (held jump alone: 10.3), so planner j24 g39. With Tsunami j49 g78, with Cloud j46 g75.
- **History:** the first measurement did not hold up, and the review caught it.
- **Base:** a Featherfall loadout's special routes are those its jump without the potion cannot route.

**Gravity control** (Gravitation potion, Gravity Globe):
- A fresh up press flips gravity, with no cooldown, and each flip resets the fall.
- `navigate.gravity_measure`: flipping toward a target height held any height up to a 67-tile roof (±10 tiles) at full run speed. A fall up onto the roof without flipping back killed the bot.
- **Planner:** free flight (j130, no gap or fall limit). That is an upper bound, used as a training signal, not a promise. Long open climbs and drops need braking flips, and the policy sees `grav_dir` and `fall_margin`.
- **Bug fixed:** the episode reset did not restore gravity direction, so a bot could start an episode falling up. It now sets `gravDir = 1`.

**Bots and damage:** bots take fall damage. Lethal falls kill them and they respawn in place, which made a measurement look unhurt; the 26- and 30-tile drops cost the game's exact 10 and 50.

**Loadouts:**
- Train: featherfall, featherfall_tsunami, gravitation.
- Held out: featherfall_hermes, featherfall_cloud, gravity_globe.
- The Gravity Globe runs the potion's code and observation, and Featherfall + Hermes has Featherfall's planner column. So only Featherfall + Cloud is really new.

**Tags:** 68 columns. Featherfall has 2,700-4,750 special routes per natural world and gravity 2,800-4,900, so no gym is needed.

**`air_10m`** (`queue_air.sh`, started 09:42):
- water_10m + 10M steps with the 3 trained loadouts, carpet weight 8 on gym_07.
- The carpet chasm runs first as a gate.
- The full rule against navigate_v7 is in the header: air, water, tagged, horseshoe, Tabi, regression and chasm bars.
- navigate_v7 has never worn these buffs, so the air bars should pass easily, and the regression bars decide.

**`air_10m` results: not promoted.** navigate_v7 stays the best model.
- **The hang:** training hung at iteration 186 (10:14) inside a PPO update. The learner spun one core in `decode_coarse`, its 15 servers sat idle, and no driver or power event was logged. Nobody noticed for 6 hours.
- **The resume:** training resumed from the iteration-151 checkpoint (4.64M steps; `air_10m_part1/`). Adam and the curriculum were reset and seed 12 replayed, for 10.01M effective steps.
- **New guard:** `navigate.guard` and `experiments/guard.sh` kill a hung run with its servers and resume training from its checkpoint. Training counts as hung after 20 min with no log line; other runs after 30 min with idle servers, or 150 min.
- **Gate:** the carpet chasm gate failed: 28-72 at 0.83 against 0.85; widths 64 and 72 at 0.62 and 0.56.
- **Diagnostic evaluations** (`queue_air_evals.sh`, `decide_air.py`): every other bar passed except "none of the 5 trained water loadouts below REF", where flipper scored 92.5 vs 93.2 (one episode in 161).

| Group | air_10m vs navigate_v7 |
| --- | --- |
| Air, trained / held out | +24.2 / +23.6 |
| Water, trained / held out | +15.6 / +10.4 |
| Tagged special (15 sets) | +4.2 (Tabi +19.4) |
| Horseshoe, 4 runs | +1.2 |
| Gap / gear / height / hook _q means | +2.5 / +0.2 / +1.9 / +4.3 |
| 1,024 Tsunami / 1,024 no gear / bend | -0.1 / +1.0 / +0.9 |

**Retest** (`air_retest_rule.txt`): a deviation from the plan, reviewed and committed before it ran, motivated by a probe whose result was seen first and is excluded.
- **Design:** the 2 failing bars, 3 more runs each, pooled with the first run, bars unchanged. One round, final.
- **Carpet passed:** 395/448 = 0.882, min 0.70. Per run 0.83, 0.91, 0.87, 0.92. Widths 64 and 72 pooled 0.77 and 0.70, against navigate_v7's about 0.95. The navigate_v7 control was 0.952, inside its range.
- **The water bar failed again:** flipper 92.7 vs 93.2 over 644 episodes (3 episodes). The pooled 5 were +14.0.

Lessons:
- A zero-tolerance "none below REF" bar turns a loadout both models play equally into a coin flip. It has now decided a promotion against a model that is better on nearly every other bar.
- **Carpet failures** (recorded, widths 56-72, both models): the same 2 modes as before. Either a take-off at the start of the 65-tile run-up, or a flight that ends just short of the far rim (the furthest point is the far wall, w-1). air_10m does this more often than navigate_v7, not differently.

## Nov 3: direction, the oracle question, the controller

**Direction review** (four reviewers: stay on Navigate, move to Mine + controller, an end-to-end slice, an examiner). All four, including the stay-on-Navigate advocate, agreed that equipment coverage is no longer the bottleneck (three candidates rejected on noise-sized bars) and that the thesis's claim (planner + controller + skills) is untested. User decisions: the "any equipment before the next skill" rule is dropped, mounts later, writing starts around March 2027. Navigate freezes after air2_10m.

**The oracle question** (docs/Oracle Plan.md, v3 final after two review rounds): the policy's waypoints come from a route field built on the true map (unseen caves included), and RL has never been compared with a strong scripted follower of the same waypoints. Plan: E2 an honest-map planner (the route from the tiles each bot has seen, unseen tiles as air) with matched fine-tunes (honest vs true field, 2 seeds per arm); E1 a scripted waypoint follower keyed on capability features (stage 1 written); 3 + 3 from-scratch seeds with and without waypoints (40M, pre-registered in results/training/oracle_prereg.md). The review skill `.claude/skills/plan-review` (fixed lenses, findings classed core / correction / detail / judgment with evidence, a changelog, a stopping rule) came out of the user's concern that every reviewer changed the plan.

**The controller** (docs/Controller Plan.md, v3 final after two review rounds; facts: docs/Controller Facts.md): T1 = a Work Bench from the new-character kit; T2 (furnace + 10 bars of the world's copper-tier ore: tin on half the worlds) moves to the Mine block. Planner v0 (backward chaining over the exported recipe graph), controller with per-call checks, reason codes and recovery, macros through player inputs, crafting as an abstract action under the game's checks; three world sets (dev, frozen test), 50 test worlds x 2 seeds, a no-recovery view, scripted movement, flat PPO in December.

**Built on branch `oracle`** (compiled into the second install tModLoader-Hooks; the seeds' pinned tModLoader-Train build is untouched): `-envhonest` per-bot honest route field with a per-episode waypoint-difference log; E1 stage 1 (`--policy scripted`); `navigate.recipe` (a run's config as training arguments); task mode `-envtask` (drops on, no restoring, the new-character kit, enemies kept, idle scenarios, goto from where the bot stands, bridge calls answered between decisions); protocol v3 (use, slot, aim tile; task mode only, the training env rejects it); bridge `recipes`, `inventory`, `select`, `craft`, `landmarks`, `tile`; `navigate.task_env` (single-bot task driver), `navigate.planner` (validity check: caught a shared-ingredient bug), `navigate.controller` (macros chop, explore, gather, craft, place). Nothing of the item use has run in the game yet.

**Power cut** at 03:42: air2_10m at 9.86M of 10M steps; resumed from its 9.25M checkpoint at 11:06 (queue_air2.review.md, deviation 1).
