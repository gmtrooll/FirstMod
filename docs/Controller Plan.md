# Controller Plan (v2, Nov 3 2026, after review round 1; round 2 pending)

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
- **Held-out tasks** (after T1 is frozen, no new task-specific code): e.g. a Wooden Sword, 3 Torches (1 Gel given), a
  Wooden Table; they test the planner and the macros beyond the task they were built on.

Conditions (fixed, in the pre-registration): a new-world morning start time; enemies natural (spawns on), death a
counted failure reason; the world's spawn point as the start; time budgets set from a dev pilot (3x the median) with
success-versus-time curves reported. "Survive the first night" (an L2 example in the architecture doc) waits for Combat;
the architecture doc's L2 row is updated to say so.

Success (T1): the bot placed a Work Bench during the episode (the tile appears within the bot's reach after the place
call, not one already in the world); stations already present in a world are reported. "Without recovery": the first
failed call ends the episode.

## Layers

- **Planner v0** (Python): the game's recipe table exported from `Main.recipe` (result, ingredients, station) by a
  bridge command; `obtain(item, n)` is a backward search over it (ingredients, stations, gather sources from a small
  hand-written table: wood from trees, stone and ore from mining, gel given). Its output is a subgoal list. This is the
  architecture's planner layer in its smallest form (Architecture:115, 123), not a hand-written task script.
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
- **Runs**: 50 test worlds x 2 run seeds per arm; the world is the unit (paired per world across arms; bootstrap over
  worlds); IQM / means with 95% CIs; the smallest detectable difference stated (~10-15 points) and no equivalence
  claimed below it.
- **Arms**: (a) RL Navigate, with recovery; (b) RL Navigate, no recovery (first failed call ends the episode);
  (c) scripted movement (the E1 stage-1 follower; this is also the "macros only" baseline, one arm); (d) flat PPO on T1
  (protocol v3 actions plus `craft` as a discrete action, the same observation plus inventory counts, wood-count
  shaping, 3 seeds, a fixed budget; a near-zero result is still a result). Only (d) tests the hierarchy; (a) vs (c) is
  "learned vs scripted movement" inside it, with one RL model (reported as n = 1, the from-scratch seeds as a second
  reference).
- **Reported**: per-call success p per call type and chain length k against the observed chain success (vs p^k);
  recoveries per task and recovery success per reason; the failure taxonomy including "undetected"; the share of time
  and failures in Navigate vs the macros; goto distance distribution per world (fields cover ±130 tiles; Navigate trained
  on routes up to ~100); failure injection on the dev set (a removed tree, a full inventory, a moved start) to exercise
  recovery.

## Order of work and machine schedule

Nights (20:00-10:00) run the oracle experiments (the seeds queue has a night window: deviation 1); days keep the PC for
in-game tests. Day work:

1. **Item use by hand** over MCP on a server without `-env` (`give`, `input use/aim`, `execute`): chop, pickup, a craft
   prototype through `execute`, placing a Work Bench. No new code (0.5-1 day).
2. **E2 compiled and tested** (honest routes checked with render_map, build time measured) (1 day; code exists).
3. Task mode, the single-bot driver, Pump in Decide, protocol v3 (3-4 days).
4. `recipes`, `craft`, `inventory`, `select`, `landmarks` (1-2 days).
5. Macros, planner v0, controller; T1 on the dev worlds (3-5 days).
6. Test worlds, harness, pre-registration; T1 evaluations at night; flat PPO training at night.
7. Then the Mine environment (reusing protocol v3 and the scripted mine macro), T2 with Mine.

Estimated first end-to-end T1 on dev worlds: Nov 12-15.

## Framing and related work

Positioning: unlike Voyager and GITM (scripted pathfinding under an LLM planner), movement here is a learned policy
through player inputs on the agent's own map. Cite GITM (Zhu et al. 2023), Voyager, DEPS / JARVIS-1, Plan4MC, MineRL
ObtainDiamond and MineDojo (craft actions), Inner Monologue and SayCan (success detection and replanning), Colledanchise
and Ögren (2018) for behaviour trees; the Ender Dragon item is a news report (non-archival). Suggested L2 claim (to be
filled with numbers): a controller running a subgoal tree derived from the game's recipe data, with scripted chop and
place macros, an abstract craft action under the game's own checks and the learned Navigate skill on the agent's
explored map, completes T1 in X% [CI] of held-out worlds; per-call checks with retry and re-targeting raise success
from A% (no recovery) to B%; scripted movement changes success by Δ [CI]; flat PPO with the same actions reaches Z%.
Not "learns to craft", not "RL solves L2".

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
