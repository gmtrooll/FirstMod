# Equipment Plan

Oct 27. How Navigate gets from jump items to all movement equipment (the goal: one policy that uses any gear). Mechanics and code references are in `docs/Movement Equipment.md`; results in `docs/Navigate Progress.md`.

## What the jump items taught

Three things each new mechanic needs, from the Oct 21 and Oct 27 experiments:

1. **Abilities, measured in the game**, as gear inputs and planner limits (`navigate.gear_measure` → `Training/loadouts.json`). A new item is a new combination of known numbers. With enemies off: one knockback made a measurement random.
2. **Routes that need the ability.** Natural worlds rarely do: 7% of routes need more than Tsunami's jump, 0.5–5% more than a 5-tile gap, and pits are shallow enough to climb out of. Without such routes the bot ignores the ability (experiment 1), and with them it learns to use it (experiment 2). Sources: the height and gap sets in natural worlds, and gym courses (`navigate.gym`) for what natural worlds lack.
3. **Training loadouts that cover the ability range**, with held-out items inside it. An item outside the range collapsed, like the Bundle of Balloons in experiment 1, and was fixed by covering the range (experiment 3).

Each mechanic below lists these three, plus how the grid planner models it. The planner is a training signal and waypoint source (option C), so a coarse model that is never optimistic is enough. Being too optimistic gives impossible scenarios. Being too pessimistic hides routes the bot could learn.

The observation already shows the state these mechanics need: `wing_time`, `rocket_time`, `carpet_time`, extra jumps available, dash cooldown (`ObservationBuilder` self features), and `wing_time_max`, `rocket_boots`, `dash`, `wall_slide` among the capabilities.

## Order

| Step | Mechanic | New action? | Planner change | Gym change |
| --- | --- | --- | --- | --- |
| 1 | Wings, rocket boots, carpet | no | jump height and air gap from measured flight | towers and wide chasms |
| 2 | Dashes (Tabi, Master Ninja Gear) | no (double tap) | air gap from a dash jump | none (chasms) |
| 3 | Wall climbing (claws, shoe spikes, Tiger Climbing Gear) | no | climbable walls | shafts |
| 4 | Fall protection, featherfall, gravity potion | no | safe fall (done), slow fall | deep drops |
| 5 | Grappling hooks | **yes**: trigger + 2D aim | hook edges to latchable tiles | ceilings, overhangs |
| 6 | Mounts | **yes**: mount toggle (`QuickMount`, not `controlMount`: Movement Equipment trap 3) | mount stats replace the player's | none |

Steps 1–4 use the existing three action heads, so one training run can cover all of them. Steps 5–6 change the action space, so the models before them cannot be fine-tuned without new heads.

## 1. Wings, rocket boots, flying carpet

**Measure** (new bots in `gear_measure`):
- Climb: feet rise holding jump from a flat floor until flight time runs out. That is the existing `total_apex` with a taller shaft: Movement Equipment derives 18 tiles (Fledgling) to 200 (Celestial Starboard).
- Reach: the existing reach bots in a longer hall, holding jump and the direction. Wings fly at their run cap (6.25–9 px/tick) and then glide at 3.34 px/tick down.
- Flight time and safe fall: any wings give unlimited safe fall (done).

**Planner:** `jump_tiles` = climb and `air_gap_tiles` = half the reach, both capped by the field (radius 130). Wings refill only on the ground with jump released (trap 6). The planner ignores refills, so its routes assume one flight per take-off, which never overstates what the bot can do.

**Training data:**
- Gym towers: walled shafts with ledges 20–120 tiles up.
- Wide chasms: 40–150 tiles, needing glide.
- Height and gap sets in the natural worlds for each loadout's limits.
- Bundle-style deaths (rising too high and dying of fall damage) cannot happen with wings, since any wings negate fall damage.

**Loadouts:**
- **Train:** Fledgling Wings (25 flight), Angel Wings (100), Bee Wings (160), Rocket Boots (7 charges), Rocket Boots + Cloud in a Bottle, Angel Wings + Rocket Boots (+42 ticks), Flying Carpet.
- **Held out:** Harpy Wings (130, inside the range), Spectre Boots (rockets + Hermes), Fishron Wings (faster climb, 180: just outside the trained flight times, a stress test).
- Hardmode wings work in any world; nothing here needs Expert.

**Risk:** the rocket trigger needs jump released and pressed again after every extra jump is spent. That is the same timing the extra jumps already need, but rockets add a second stage. The Oct 21 result (the extra jump fires "at the best moment" when the bot learns it) suggests the policy can learn it. If it cannot, the gym tower is the place to see it.

## 2. Dashes

**Measure:** reach of a run-up jump with a dash at the apex (Tabi: start speed 16.9, about 30 tiles in the air). Measure the dash alone too: 21.7 tiles on the ground.

**Planner:** `air_gap_tiles` from the dash jump. No other change.

**Training data:** the gym chasms and gap sets already need it once the gap grows.

**Loadouts:**
- **Train:** Tabi, Tabi + Tsunami.
- **Held out:** Master Ninja Gear (Tabi's dash + a wall cling, after step 3), Crystal Assassin armor (the same dash as armor).
- The Shield of Cthulhu does nothing in Classic worlds (P:12652). The training worlds are Classic, so it needs an Expert world or is left out.

**Risk:** a double tap (right, none, right within 14 ticks) fires by accident whenever a dash item is worn. At 4 ticks per decision, any "press, release, press" pattern dashes. The bot must learn to avoid it near edges. That is a real skill, so it is not a reason to change the action.

## 3. Wall climbing

**Planner rule:** with `spikedBoots ≥ 1`, a cell beside a solid column (at the feet row and the row above, as `WallslideMovement` checks) counts as ground for jumping. A wall jump gives a normal jump plus 3 px/tick away from the wall, so a shaft is climbed by jumping back and forth. Behind a flag like the others.

**Gym:** vertical shafts 3–6 wide and 20–60 deep, with the target at the top.

**Loadouts:**
- **Train:** Shoe Spikes (slide), Tiger Climbing Gear (cling).
- **Held out:** Climbing Claws (as Shoe Spikes), Frog Gear (cling + jump boost).

## 4. Falls

- Safe fall is done (`-plannergear`).
- Featherfall (potion buff) and Lucky Horseshoe loadouts need routes with drops over 25 tiles. Natural worlds have them (23.5% of training routes drop 6+ tiles in a row), but the planner blocked them for everyone until now. Gap and height sets with `safe_fall_tiles` = 999 will show how many routes the protection opens.
- Keep the gravity potion out (trap 10: every fresh up press flips gravity) unless the observation shows it.

## Experiment design for each step

- One 10M run with the new loadouts added to `gear3`'s, plus a control without them, then the gym and the held-out items.
- Evaluate on paired scenarios (the same scenarios, the same build) as before.
- A step is done when the held-out items inside the trained range score within a few points of the training items on routes that need their ability, and the main sets do not drop.

## 5. Grappling hooks: design (Oct 30, before implementing)

Steps 1–4 are in `navigate_v6cand` (Oct 30): rocket boots, wings, carpet, Tabi, climbing gear, horseshoe; slow fall and the gravity potion are not done. Hooks are next. They need a new action, so the first hook model is a new run, or a warm start with a new head.

**The game:**
- `Player.QuickGrapple` (Player.cs:6910) fires the hook toward the cursor.
- The bots' cursor is `BotData.AimDirection`, which `BotManagerSystem` turns into `Main.mouseX/Y` around each bot update, and the bridge input already takes `hook` and `aim`.
- While hooked, `GrappleMovement` (around line 20895) pulls the player (`GetGrapplingForces`) and sets `fallStart` every tick, so a hook also breaks a fall.
- To read first: range, pull speed and latch count per hook (`Projectile` AI 7, `ProjectileID.Sets.SingleGrappleHook`); what jump does while hooked; which tiles latch (`Main.tileSolid` and platforms; not every tile).

**Action:**
- A fourth head, `hook`, with 9 values: 0 none; 1–8 fire toward one of 8 directions (45° apart), aimed at the hook's range from the body centre.
- The aim holds while the hook flies. Jump releases it.
- With `--init-from`, the new head starts with a strong bias toward 0, so the old policy is unchanged at the start (`init_from` leaves new layers as initialised; set the bias there).

**Inputs:**
- `hooks_latched` is already a self feature.
- Add hook range, pull speed and latch count to the gear features, at the end of the float vector so warm starts keep working.

**Planner (hook edges):**
- From a feet cell, cast 8 rays up to the hook's range. The first latchable tile hit gives an edge to the cell where the pull ends (the body against the tile), costed as the distance at the pull speed.
- A hooked cell counts as ground to jump from, as wall cells do with climbing gear, and ends a fall.
- The rays are cheap: 8 per cell, cached in the field as now.

**Routes and gym:** hook sets like the climb sets (routes only hook edges plan), plus gym courses with ceilings and overhangs over chasms, where only a hook crosses.

**Measure first**, as for climbing: a scripted bot through the policy's interface (4-tick decisions, 8 aim directions), to learn which hook ranges and latches the planner may assume.
