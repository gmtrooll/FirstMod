# Controller Plan (v3, final, Nov 3 2026: two review rounds)

The first multi-step tasks (L2 in docs/Terraria Agent Architecture and Plan.md): a planner over the game's recipe data,
a controller that runs its subgoals with scripted macros and the Navigate skill, checks every call against the game
state and recovers from failures. Direction review (Nov 3): Navigate is frozen after the air2 decision; this is the
next block, then the learned Mine skill (December) and Combat (January-February). Facts: docs/Controller Facts.md (FS);
✓ = re-checked in the code by the author; (unverified) = not checked.

## Tasks

- **T1 "Work Bench from a fresh character"** (November): 10 Wood (plain, forest trees: ✓ Recipe.cs:4641-4644), craft
  a Work Bench, place it. Task-mode kit: the 1.4.4 starting kit (Copper Shortsword, Pickaxe, Axe: FS) instead of the
  training bots' Iron Broadsword / Iron Pickaxe / Grappling Hook / Tsunami (✓ BotManagerSystem.cs:273-284; the hook in
  `miscEquips[0]` and `inventory[4]` cleared explicitly).
- **T2 "Furnace + 10 bars of the world's copper-tier ore"** (moved to the Mine block, December): world generation
  swaps copper for tin half the time (✓ WorldGen.cs:8162-8166), so "Copper Bars" alone is impossible on about half the
  worlds; results split by ore. 20 Stone + 4 Wood + 3 Torches at a Work Bench (✓ Recipe.cs:9356-9364), 30 ore at the
  Furnace (FS). Starts with 1 Gel, labelled "fresh character + 1 Gel" (slime killing waits for Combat). Ore is mostly
  underground and Navigate cannot dig: T2 runs with the learned Mine skill (or a scripted dig macro as its baseline).
- **Held-out targets over the same source and station set** (after T1 is frozen, no new task-specific code): a Wooden
  Sword (7 Wood at a Work Bench, ✓ Recipe.cs:6632-6635), a Wooden Table (8 Wood at a Work Bench, ✓ 4636-4639: a
  4-subgoal chain), 3 Torches (1 Gel given; any wood, no station: the recipe-group export must cover `anyWood`). They
  share T1's work-bench prefix, gather source and macros: reported as chain-length variants, not as new tasks. The list,
  success predicates and n are fixed before T1 dev work starts.

Conditions (fixed, in the pre-registration): a new-world morning start time; enemies natural (spawns on), death a
counted failure reason; the world's spawn point as the start; time budgets set from a dev pilot (3x the median) with
success-versus-time curves reported. "Survive the first night" (an L2 example in the architecture doc) waits for Combat;
the architecture doc's L2 row is updated to say so.

Success (T1): the bot placed a Work Bench during the episode (the tile appears within the bot's reach after the place
call, not one already in the world); stations already present in a world are reported. "Without recovery": the first
failed call ends the episode.

## Layers

- **Planner v0** (Python): symbolic backward chaining over the recipe graph exported from `Main.recipe` (result,
  ingredients incl. recipe groups, station) by a bridge command (Architecture:123), with a **hand-written gather-source
  table** (wood from trees, stone and ore from mining, gel given; Architecture:115 wants these from exported drop data:
  later). No choice between alternative recipes and no replanning in v0: the controller's recovery retries calls, it does
  not re-plan. Its output is a subgoal list. Measured on its own: an offline plan-validity check over every recipe
  reachable from the source table (the plan's steps executable in order, stations before their uses).
- **Controller** (Python): runs the subgoal list as a behaviour tree over `gather(kind, n)`, `craft(recipe)`,
  `place(item)`, `goto(x, y)`. Every call returns success or a reason code from a fixed list (no path, timed out, died,
  not in reach, missing ingredient, inventory full, no known source) and is checked against the game state afterwards
  (an item reported but missing is logged as "undetected"). Recovery: retry from the new position, the next landmark, a
  scripted walk outward when no source is known (frontier exploration deferred), then give up with the reason.
- **Macros** (Python, scripted, through player inputs only): `chop(tree)` (goto beside the trunk, aim at the lowest
  trunk tile in reach, hold use: ~13 hits / ~273 ticks per tile with the Copper Axe, FS; walk over the drops: grab range
  42 px, FS), `place(item, cell)` (solid ground under every column, FS), `mine(tile)` (for T2 and as Mine's baseline).
- **Crafting** is an abstract action executed by the game's own recipe code with its station adjacency (`AdjTiles`)
  and ingredient checks; menu interaction is not modelled (precedent: MineRL's craft actions, MineDojo's functional
  craft). Implemented as `FindRecipes` with `Main.myPlayer` set to the bot, then `Main.availableRecipe`, `Create`,
  `GetItem` (`Recipe.Create` calls `FindRecipes` itself, Recipe.cs:341).
- **Navigate** = goto, the frozen policy on the **honest field** (E2: code on branch `oracle`, compiled and tested
  first; until then the true field, labelled).
- **World memory v0** (C#, per bot, kept for the whole task): the seen mask (E2) and a landmark index from seen tiles
  only (forest trees, stone, ore, stations); nearest by straight-line distance (Navigate finds the route; ranking by path
  distance needs a field per landmark and is deferred).

## Engineering (verified needs, from the feasibility review)

- **Task mode** (`-envtask`), separate flags instead of `WorldIntegrity.Enabled`: no tile restoration, drops on, the
  60-tick item wipe off, world saving still off (WorldIntegrity.cs:26, 49, 102, 162). Mine training later keeps
  restoration on: the flags stay separate.
- **A single-bot task driver** (Python) instead of NavigateVecEnv: no scenario resets, no curriculum. On the C# side a
  task-mode episode start without heal, re-equip or seen-mask reset, an idle mode (no target, no win or timeout) for macro
  time, and goto as a target change (today every episode end starts the queued scenario, revives, heals, re-equips and
  clears the seen mask: ✓ NavigateEnv.cs:289-320, 551-556; `TargetX < 0` means "follow the local player", stale on a
  server).
- **Bridge commands during env mode**: `Pump` runs once per frame and env mode runs up to 2,000 ticks per frame (✓
  BridgeSystem.cs:21, 121, 148), so a `craft` call would stall or deadlock. Pump inside `Decide` before `ReadCommands`
  in task mode.
- **Protocol v3** (task mode only; env.py rejects unknown versions): per-bot `use`, `aim` (an absolute tile, fixed at
  ReadCommands as InputHolds does, BridgeSystem.cs:273; today PreUpdatePlayers resets the aim every tick,
  NavigateEnv.cs:183) and `slot` (changed only when `itemAnimation == 0`). The hook shares the cursor.
- **Field caches**: the cache key ignores terrain (NavigateEnv.cs:132, 391): cleared at each goto in task mode;
  `-envgraph` off.
- Bridge commands `recipes` (export), `craft`, `inventory`, `select`, `landmarks`.
- Pickup on a server works by the code (FindOwner gives unowned items to the nearest player, bots included; GrabItems
  runs with `Main.myPlayer` = the bot) but has not run in the game.

## Evaluation (to be pre-registered before the first test run)

- **Worlds**: three separate sets. Training worlds and gyms and eval_01/02 are excluded (eval_01/02 chose models). A
  **dev set** of 5 new worlds for building and tuning macros, controller and budgets (every tuning run logged); a **test
  set** of 50 worlds from a seed list registered in advance, generated once (checksums frozen), the same size,
  difficulty and evil as the training worlds. Macros, planner and controller frozen before the first test run.
- **Runs**: 50 test worlds x 2 run seeds per arm; the world is the unit (paired per world across arms; world-cluster
  bootstrap); per-world success can only be 0, 0.5 or 1, so success is reported as a mean with a world-cluster bootstrap
  95% CI (IQM only for continuous metrics such as time to success). The smallest detectable difference is computed from
  the dev pilot's success rate and paired variance (about 20 points at p = 0.5, 16 at 0.8, 12 at 0.9 for 50 x 2,
  unpaired, α = .05, power .8); if it is above 15 points, worlds are added (not seeds per world); no equivalence is
  claimed below it. One time budget for all arms (3x the dev median of arm (a)); a timeout is a reason code.
- **Arms (November)**: (a) RL Navigate, with recovery; (b) "checks, no recovery": derived from (a) by ending each
  episode at its first failed call, including an "undetected" failure found by a later check (identical up to that
  call: exact pairing, no runs of its own); (c) scripted movement (the E1 stage-1 follower, also the "macros only"
  baseline, one arm). (a) vs (c) is "learned vs scripted movement" inside the structure, with one RL model (n = 1; the
  from-scratch seeds as a second reference). Primary contrasts: success of (a), (a) - (b), (a) - (c); the rest
  exploratory.
- **Arm (d), flat PPO** (December, built on the Mine environment, which has the per-episode world and inventory resets
  it needs): protocol v3 actions plus `craft` as a discrete action, the same observation plus inventory counts,
  wood-count shaping, 3 seeds, budget B pre-registered before its training and stated beside Navigate's training steps;
  evaluated on the same test worlds; per seed (n = 3). It measures what the structure and its parts (planner, macros,
  a pretrained Navigate) buy over a flat policy with the same primitive actions at budget B, not "the hierarchy" alone.
  The November T1 report goes out without (d), labelled.
- **Failure injection**: a functional check on the dev set while building (no numbers claimed), plus a pre-registered
  injection arm on 20 test worlds x 3 types (a removed landmark tree, a full inventory, a moved start) with the frozen
  code: the held-out estimate of recovery success.
- **Reported**: per-call success p from first attempts (the (b) view) and each episode's own chain length k against the
  observed chain success; per-step conditional success as a survival curve (descriptive: calls are correlated, no
  independence test); recoveries per task and recovery success per reason; the failure taxonomy including "undetected";
  the share of time and failures in Navigate vs the macros; the goto distance distribution per world (fields cover ±130
  tiles; Navigate trained on routes up to ~100). Held-out targets: their own n, arms (a) and (c).

## Order of work and machine schedule

Nights (20:00-10:00) run the oracle experiments (the seeds queue has a night window: deviation 1); days keep the PC for
in-game tests. **Builds**: the seeds queue is pinned to the `tModLoader-Train` build of 2026-11-02 09:39 and stops if it
changes; every new build (E2, task mode, protocol v3) goes to the second install `tModLoader-Hooks`
(`TML_TRAIN_SAVE_DIR`, worlds identical), and night slots run in build order: the seeds on the pinned build, then the
E2 / E1 / E3 runs and the T1 runs on the new build. Day work:

1. **Item use by hand** over MCP on a server without `-env` (`give`, `input use/aim`, `execute`): chop, pickup, a craft
   prototype through `execute`, placing a Work Bench. No new code (0.5-1 day).
2. **E2 compiled and tested** (honest routes checked with render_map, build time measured) (1 day; code exists).
3. Task mode, the single-bot driver, Pump in Decide, protocol v3 (3-4 days).
4. `recipes`, `craft`, `inventory`, `select`, `landmarks` (1-2 days).
5. Macros, planner v0, controller; T1 on the dev worlds (3-5 days).
6. Harness (worlds in parallel on small servers, no training beside it) and pre-registration; T1 evaluations at night.
7. Then the Mine environment (reusing protocol v3 and the scripted mine macro), flat PPO (arm d) on it, T2 with Mine.

The dev and test worlds (55, small, ~30 s each to generate, no movement graphs) are generated early in a day window and
their seeds and checksums registered. E1 stage 2 stays off the critical path (stage 1 exists on branch `oracle`).
Estimated first end-to-end T1 on dev worlds: Nov 12-17 (the sum of the step ranges, a guess). The Oracle Plan's day
column (its "20 wood" and furnace in Nov 17-23) is superseded by this schedule.

## Framing and related work

Positioning, against Plan4MC first (RL-trained finding skills, crafting as one action, graph search over a skill
graph): the differences here are a recipe graph exported from the game, physics movement through player inputs with any
equipment, an honest explored map, and recovery that is measured. DEPS and JARVIS-1 also use learned low-level
controllers; Voyager and GITM use scripted pathfinding under an LLM planner. Cite GITM (Zhu et al. 2023), Voyager, DEPS
/ JARVIS-1, Plan4MC, MineRL ObtainDiamond and MineDojo (craft actions), Inner Monologue (success detection and
replanning; SayCan is affordance grounding, not success detection), Colledanchise and Ögren (2018) for behaviour trees;
the Ender Dragon item is a news report (non-archival). Suggested L2 claim (numbers to fill): a controller running
subgoals from symbolic backward chaining over the game's exported recipe graph (with a hand-written gather-source
table), with scripted chop and place macros, an abstract craft action under the game's own checks and the learned
Navigate skill on the agent's explored map (only if the runs used E2), completes the 3-subgoal T1 chain in X% [CI] of
held-out worlds; per-call checks with retry and re-targeting raise success from A% (checks, no recovery) to B%;
scripted movement changes success by Δ [CI]; (December) a flat policy with the same primitive actions at budget B
reaches Z%. Not "learns to craft", not "RL solves L2". The architecture doc's L2 row is updated: T1 is a 3-subgoal
chain at the bottom of L2's 3-10 range; its copper-pickaxe example needs an Anvil (iron bars).

## Changelog

### v1 -> v2 (Nov 3 ~03:30, plan-review round 1: four lenses)
Unchanged core: T1 first; macros through player inputs; Navigate as goto; craft as an abstract action; per-call checks
and recovery; world memory in C#.
CORE (4): three world sets with a frozen test set and a dev set (L1-2); `obtain` as planner v0, a search over the
exported recipe table, plus held-out tasks after freezing (L3-1); recovery defined and measured: no-recovery arm, per-
call p vs p^k, recovery counts, failure taxonomy with "undetected", failure injection (L3-3); T2 moved to the Mine block
(L4-3).
CORRECTION (10, checked): T2's copper is tin on half the worlds (L1-1, ✓ WorldGen.cs:8162-8166); 30 single runs too few
-> 50 worlds x 2 seeds, world as the unit (L1-3, L3-3); the macros-only baseline is the E1 arm (L1-4); success
predicates ambiguous (L1-5); enemies and time of day unstated (L1-6, L3-4); "tests the hierarchy" needs flat PPO
(L3-2); E2 missing from the order of work (L2-1, L4-1: it exists on branch `oracle`, uncompiled); no machine schedule
(L4-2); bridge commands stall in env mode (L2-2, ✓ BridgeSystem.cs:21, 121, 148); goto needs more than StartX = -1
(L2-3, ✓ NavigateEnv.cs:289-320, 551-556).
DETAIL (many): WorldIntegrity flag split, v3 aim and slot handling, field caches, pickup by the code, the hook in the
kit, craft via FindRecipes, landmarks by straight line, the craft framing and citations, checkpoint-start runs,
goto distance distribution, the Gel label, ore access for T2, estimates.
JUDGMENT (conflicts resolved): planner v0 kept although the priorities lens would cut it (L3-1 vs L4-4: it is the
planner layer the thesis claims, and about a day); flat PPO kept although the priorities lens would defer it (L3-2 vs
L4-4: without it L2 cannot speak about the hierarchy; it trains at night); landmark ranking by path distance and
frontier exploration deferred (L4-4, accepted).
Status: round 1 accepted CORE changes -> round 2 (methodology, framing and priorities lenses, on the changed parts).

### v2 -> v3 (Nov 3 ~03:45, plan-review round 2: methodology, framing, priorities; changed parts only)
Unchanged core: v2's tasks, layers, world sets, arms and recovery measurement.
CORE (0).
CORRECTION (10, checked): the "smallest detectable difference" was a CI half-width: ~20 points at p = 0.5 for 50 x 2,
computed from the dev pilot, worlds added if above 15 (L1-1, arithmetic re-done); IQM is degenerate on 0 / 0.5 / 1
per-world success -> mean with a world-cluster bootstrap (L1-2); p^k ill-defined -> p from first attempts, each
episode's own k, a descriptive survival curve (L1-3); dev-only failure injection gives no held-out recovery estimate ->
a pre-registered injection arm on 20 test worlds x 3 types (L1-4); the held-out "tasks" differ from T1 only in the
target (✓ Recipe.cs:6632-6635, 4636-4639) -> "held-out targets over the same source and station set" (L3-1); "planner"
needed its exact kind -> symbolic backward chaining with a hand-written source table, plus an offline plan-validity
check (L3-2); "only (d) tests the hierarchy" overclaimed -> what the structure and its parts buy over a flat policy
at budget B (L3-3); novelty implied and SayCan mis-cited -> positioned against Plan4MC first (L3-4); flat PPO hid 3-5
days of environment work -> arm (d) moves to December on the Mine environment, the November report labelled without
it (L4-1, which also settles L1-6's "specify now": budget B pre-registered before its training); the night schedule
ignored the build pin -> new builds go to the second install tModLoader-Hooks, night slots in build order (L4-2).
DETAIL: arm (b) derived from (a) by censoring at the first failed call (L1-5, L4-4); one time budget, primary contrasts
named (L1-7); the claim says "3-subgoal chain" and "checks, no recovery" (L3-5); night-hour budget fits (~110 of ~378 h,
L4-3); estimate Nov 12-17 (L4-5); worlds generated early (L4-6); the Oracle Plan's day column superseded (L4-7).
JUDGMENT (1): L1-6 (specify flat PPO now) vs L4-1 (move it to December): moved, with its budget pre-registered before
training.
Status: **final** (round 2 accepted no CORE change). Frozen; T1's pre-registration follows the dev pilot.
