# Controller facts (Nov 3 2026)

Verified facts for the controller's scripted macros (chop, pick up, craft, place, mine), from the decompiled game
(tModLoader 1.4.4; **S** = `tml-reference/src/Terraria`) and this mod (**M** = `Common/`). Research agent's reading;
the author re-checked the items marked ✓ (bot inventory, drops off in env mode, Work Bench and Furnace recipes,
`AdjTiles`). Nothing here was run in the game yet: item use by bots is untested.

## Chopping trees
- `Player.Update` -> `ItemCheckWrapped` (S/Player.cs:27061) -> `ItemCheck_Inner`, which returns when
  `whoAmI != Main.myPlayer` (43279), -> `ItemCheck_UseMiningTools` (43300, 45890). A hit when
  `toolTime == 0 && itemAnimation > 0 && controlUseItem` (45883).
- Axe damage on a tree `(int)(axe * 1.2f)` (x1.3 on getGoodWorld) (45977-45981); the tile dies at
  `hitTile.AddDamage(...) >= 100` (45994). Copper Axe: axe 7, useTime 21, tileBoost -1 (S/Item.cs:35551-35560): 8 per
  hit, **13 hits, ~273 ticks per trunk tile**. Damage on a tile expires 60 ticks after the last hit (S/HitTile.cs:197).
- Reach `IsTargetTileInItemRange` (Player.cs:46572): `tileRangeX = 5`, `tileRangeY = 4` (2859, 2862) plus tileBoost,
  from the hitbox; copper tools (-1) about 4 tiles sideways, 3 up, 1 down.
- Aim: static `Player.tileTargetX/Y` (2871, 2874) from `Main.mouseX/Y + Main.screenPosition` every Update
  (24417-24418), after `SetControls` (23959), before ItemCheck.
- A killed trunk tile frames the one above -> `CheckTree` (S/WorldGen.cs:77141) kills unsupported tree tiles (49402):
  the tree above falls.
- Drops: 1 Wood (9) per tile (59862-59872, 61069), +1 with chance `rand(100) < axe || rand(3) == 0` (~38% copper)
  (61114-61118); a treetop on grass drops an Acorn half the time (61032-61054). Corruption, crimson, jungle and hallow
  trees drop other woods (61075-61112): the Work Bench needs plain Wood (forest trees). ~1.38 wood per tile; 20 wood
  is roughly 2-3 trees (tree height unverified).

## Picking up
- `GrabItems` every player Update (Player.cs:26237): items within `defaultItemGrabRange = 42` px are pulled
  (2943, 34073) if `ItemSpace` allows (34078-34079); picked up when the hitboxes touch.
- Skipped when `playerIndexTheItemIsReservedFor != i` (34046); pickup needs `i == Main.myPlayer` (34055).
- Server: unowned items get `FindOwner` (S/Main.cs:82396-82402), the nearest active player who can pull them
  (Item.cs:51818-51838). **Single-player client: every item is reserved for `Main.myPlayer`, the human
  (Item.cs:50109-50111): bots cannot pick up there.**

## Crafting
- `Recipe.FindRecipes` works for the local player only (Recipe.cs:501-519); `PlayerMeetsTileRequirements` reads
  `player.adjTile` (596-605, private).
- `AdjTiles()` ✓ (Player.cs:34918): ±4 tiles in x around the centre column, feet-3 to feet+2 in y (34918-34949);
  refreshed only with the inventory open (24317-24319) or by the UI (Main.cs:17503): **a bot must call it**.
- `Recipe.Create()` removes the ingredients from `Main.player[Main.myPlayer]` only, without checking requirements
  (Recipe.cs:245-340). `Main.CraftItem` puts the result in `Main.mouseItem` (Main.cs:55584-55601): useless on a server.
- So: `Main.myPlayer = bot`, `AdjTiles()`, check the station and counts ourselves, `r.Create()`, give the result to the
  bot (`GetItem` / `QuickSpawnItem`), optionally `RecipeLoader.OnCraft`.
- Recipes: Torch 1 Gel + 1 Wood (any) -> 3, no station (819-825); **Work Bench 10 Wood ✓, plain wood**, no station
  (4641-4644); **Furnace 20 Stone + 4 Wood (any) + 3 Torches at a Work Bench (tile 18) ✓** (9356-9364); Copper Bar 3
  Copper Ore at a Furnace (tile 17) (9441-9445) (10 bars = 30 ore); Tin Bar the same with ore 699 (9527). The furnace
  task needs 1 Gel (or torches given).

## Placing a station
- `PlaceThing` -> `PlaceThing_Tiles` (Player.cs:38854, 38996); the same range check plus `blockRange` (39000); target
  empty or cuttable; `ItemTimeIsZero && itemAnimation > 0 && controlUseItem` (39027); `TileObject.CanPlace` (39047).
- Work Bench 2x1, origin (0,0); Furnace 3x2, origin (1,1) (aim at the bottom-middle); both need solid ground under
  every column (S/ObjectData/TileObjectData.cs:2861-2871, 3195-3205). Item consumed at Player.cs:43087.
- Bot: `selectedItem` to the slot, aim at the cell, hold use (stations and tools are autoReuse, 54001-54005).

## Mining
- `PickTile` -> `GetPickaxeDamage` (54857, 55008): copper (7) and tin (166) ore have no minimum pick power; damage =
  pick (55016, 55093); dirt +pick (55095-55097). Copper Pickaxe pick 35, useTime 15 (Item.cs:35510-35519): 3 hits per
  stone or ore tile, 2 per dirt. Iron Pickaxe (pick 40): the same counts.

## Starting inventory (1.4.4)
- Copper Shortsword, Copper Pickaxe, Copper Axe (S/GameContent/UI/States/UICharacterCreation.cs:1350-1355).

## This mod's bots
- `SpawnBot`: Iron Broadsword (slot 0), Iron Pickaxe (1), Grappling Hook (4 and the hook slot), Tsunami in a Bottle;
  **no axe** ✓ (M/Players/Systems/BotManagerSystem.cs:273-284).
- `UpdateBots`: `Main.myPlayer = bot`, `Main.mouseX/Y` from `AimDirection`, `bot.Update`, restore (191-239). Without an
  aim the cursor is 200 px ahead and 50 px up: out of tool reach (217).
- `BotInputOverride.SetControls` applies Left/Right/Up/Down/Jump/Hook/UseItem (37-74). **Item use was never tested**:
  only the bridge `input` command sets `ControlUseItem`; only hook aiming uses the cursor (M/Env/NavigateEnv.cs:181-183).
- Bridge (M/Automation/BridgeCommands.cs:25-87): ping, commands, status, errors, execute, pause, resume, speed, step,
  wait_until, spawn_bots, despawn_bots, state, tiles, entities, teleport, give, spawn_npc, set_time, screenshot, quit;
  `input` with `use` and `aim` (tiles, to the tile centre, 254); `give` fills the first empty slot (386-398);
  observation_config, observation_spec, observe, world_integrity, bench, fidelity, sample_moves, sim_move,
  sample_points, generate_scenarios, generate_category_scenarios, env_stats. **No craft, select-slot or full-inventory
  command**; `state` shows the hotbar only (288-290).

## Server and environment blockers
- `ServerBotSupport` forces `Main.hasFocus = true` (else `SetControls` never runs), screen size, `GameViewMatrix`
  (M/Automation/ServerBotSupport.cs:57-72).
- **Env mode blocks drops** ✓: while `NavigateEnv.Port > 0`, `WorldIntegrity` makes `CanDrop` false and restores
  changed tiles (M/Env/WorldIntegrity.cs:26, 160-162). Gathering needs a task mode without both.
- Smart cursor overwrites `tileTargetX/Y` (S/GameContent/SmartCursorHelper.cs:154-155), only with an active window
  (Player.cs:24471): a client risk, not a server one. On a windowed client the human's hotbar keys and wheel reach
  `selectedItem` during the bot's update (23983-24120); `mouseInterface` sets `delayUseItem` (24413-24416).
- Tile changes are sent only when `netMode == 1` (Player.cs:45947, 54925); whether a watching client sees a bot's
  changes is unverified. `noBuilding` turns off mining and placing (45857, 38867).
