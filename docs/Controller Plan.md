# Controller Plan (v1, Nov 3 2026, under review)

The first multi-step tasks (L2 in docs/Terraria Agent Architecture and Plan.md): a controller that runs subgoals with
scripted macros and the Navigate skill, checks each call against the game state and recovers from failures. Direction
review (Nov 3): Navigate is frozen after the air2 decision; this is the next block, with a learned Mine after it. Facts
are from docs/Controller Facts.md (FS); items the author re-checked in the code are marked ✓; anything not checked is
marked (unverified).

## Tasks (L2)

- **T1 "Work Bench from a fresh character"**: gather 10 Wood (plain, forest trees), craft and place a Work Bench.
  The 1.4.4 starting kit (Copper Shortsword, Pickaxe, Axe: FS) replaces the bots' Iron Broadsword / Iron Pickaxe /
  hook / Tsunami (✓ BotManagerSystem.cs:273-284) in task mode. "Craft a copper pickaxe from nothing" is dropped: new
  characters already have one (FS).
- **T2 "Furnace + 10 Copper Bars"**: T1, then 20 Stone + 4 Wood + 3 Torches at the Work Bench (✓ Recipe.cs:9356-9364)
  for a Furnace, then 30 Copper Ore smelted at it (FS: 3 ore per bar). Torches need Gel (FS): v1 starts T2 with 1 Gel
  in the inventory (stated; slime killing is a later macro, needs combat).
- Success = the item in the inventory (and the station placed) within a time budget; measured on 30+ fresh worlds
  not used in training, from the world's spawn point.

## Architecture (recommendation; the alternatives are in "Open choices")

- **One environment, wider actions.** The env protocol is versioned (✓ env.py:32-33, 524-528: v2 added loadouts).
  Protocol v3 adds per-bot `use` (hold use item), `aim` (a tile offset from the bot, clamped to tool reach) and `slot`
  (the selected hotbar slot). Macros send them from Python at the same 4-tick decisions as Navigate; the learned Mine
  skill later uses the same fields as its action heads. Nothing about the Navigate observation changes.
- **Task mode** (`-envtask`): no tile restoration and drops on (`WorldIntegrity.Enabled` false: today drops are off
  and tiles restored whenever the env runs, ✓ WorldIntegrity.cs:26, 162); the starting kit; one long episode per task
  (no scenario resets), targets set by the controller; the seen mask kept across subgoals (today reset per episode,
  ✓ NavigateEnv.cs StartEpisode).
- **Navigate as goto(x, y)**: a scenario with `StartX = -1` keeps the bot where it is (✓ NavigateEnv.cs StartEpisode:
  `if (s.StartX >= 0)` repositions) and sets the target; the frozen policy runs until win, death or timeout; the
  result and the reason go back to the controller. The route field is the honest one (E2, -envhonest), since a deployed
  agent cannot use the true map.
- **Crafting** is not an action: a bridge command `craft <recipe>` that does what the UI would (FS): `Main.myPlayer =
  bot`, `AdjTiles()` (✓ Player.cs:34918), the station and ingredient checks, `Recipe.Create()`, the result into the
  bot's inventory. Plus `inventory` (full contents; `state` shows the hotbar only, FS) and `select <slot>`.
- **World memory v0** (C#, per bot, kept across subgoals): the seen mask (E2's) and a landmark index built from seen
  tiles: forest trees (tile 5 on grass), copper/tin ore (7/166), stone, stations (18 Work Bench, 17 Furnace), via a
  bridge command `landmarks <kind> [n]` returning the nearest known ones by path distance on the honest field.
- **Controller** (Python): a small behaviour tree over four subgoal types, `obtain(item, n)` (expanded from the game's
  recipes), `gather(kind, n)`, `craft(recipe)`, `place(item)`, plus `goto`. Every call returns success or a failure
  reason (no path, timed out, died, not in reach, missing ingredient, inventory full) and is logged. Recovery: retry
  from the new position, the next landmark, or explore (goto the frontier of the seen map) when no landmark is known.
- **Macros** (Python, scripted, through the v3 actions): `chop(tree)`: goto beside the trunk, aim at the lowest trunk
  tile in reach, hold use until the tree falls (~13 hits, ~273 ticks per tile with the Copper Axe, FS), collect the
  wood (walk over the drops: grab range 42 px, FS); `mine(tile)` (3 hits per stone or ore tile, FS); `place(item,
  cell)` (a cell with solid ground under every column, FS); `pickup`.

## Experiments (pre-registered later, per the review skill)

- T1 and T2 on 30+ held-out worlds: success with and without recovery, time, failures per call and per reason.
- Navigate = the frozen RL policy vs the E1 scripted follower (stage 1), on the honest field; world memory honest.
- Baselines from the evaluation plan: macros only (scripted walker) and, later, flat PPO on T1.
- The comparison tests the hierarchy, not whether Navigate is needed: on no-gear surface tasks a simple walker may
  match RL (priorities review, Oracle Plan v2).

## Order of work (day work; nights stay on the oracle experiments)

1. Item use by a bot on a server, tested by hand over MCP: select the axe, aim at a trunk, hold use; a tree falls and
   the wood is picked up (FS says this should work on a server; never tested, FS).
2. Task mode and protocol v3 (C#, Python), behind flags, the Navigate path unchanged when off.
3. `craft`, `inventory`, `select`, `landmarks` bridge commands.
4. Macros and the controller; T1 end to end; then T2.
5. Evaluation harness and the pre-registration.

## Open choices (for the review)

- Macros in Python through protocol v3 (recommended: one interface, Mine reuses it) vs macros in C# driven by bridge
  commands (tick-exact, but a second control path beside NavigateEnv).
- T2's gel: given (v1) vs a scripted slime-killing macro (combat now).
- World memory in C# (recommended: the seen mask is already there) vs in Python from `tiles` scans.
- Fresh worlds: generated per run (slow, ~minutes each: unverified) vs a fixed held-out set of 30+ prepared worlds.

## Risks

- Item use by fake players on a server is untested (FS): step 1 first.
- Items: in single-player clients bots cannot pick up items (FS); task runs use servers.
- Tree height and wood per tree are estimates (FS, unverified).
- The world changes during a task (felled trees, mined ore): the honest field must be rebuilt after changes; the true
  field cache (per target) must not be reused across changed terrain in task mode.
