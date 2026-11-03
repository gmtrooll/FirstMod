# L2 dev log (docs/Controller Plan.md: every tuning run on the dev worlds logged)

Dev worlds dev_01-05 only (Training/l2_worlds.json). The test worlds have not been run. Raw rows are in t1_dev.jsonl
(one per attempt), plus t1_debug.jsonl for diagnostic reruns; logs are t1_dev_*.log.

| # | time (Nov 3) | what ran | result | change after it |
|---|---|---|---|---|
| 1 | 13:27 | T1, dev_01, rl, seed 1 (runner check) | 1/1 | none |
| 2 | 13:30-13:43 | T1, dev_01-05 x seeds 1-2, rl and scripted | 8/10 per arm; dev_04 "not in reach" at place (both arms, both seeds) | place retry steps away (alternating sides) and logs skipped cells |
| 3 | 13:45 | T1, dev_04, rl, seed 1 | 1/1 (place, attempt 2); cells beside the bot blocked by small rock piles (tile 185) | none |
| 4 | 13:45-13:56 | held-out: Wooden Sword, Wooden Table, Torch x3; dev_01-05, rl, seed 1 (code from #2) | Torch 5/5; Table 1/5, Sword 1/5: craft "missing ingredient", work bench not in reach (pickup walks leave the bot ~9 tiles away); dev_05 Sword: 3 chops "not in reach" | goto and failed chops log the bot's position and tiles |
| 5 | 13:57 | Table, dev_05, rl, seed 1 (diagnostics) | 0/1, the same cause; gotos land on their target cell (distance 0) | walk to the station before a craft that needs one |
| 6 | 13:59 | Table, dev_05 and dev_01, rl, seed 1 | 2/2 | none |

Observations so far (not results):
- From the spawn point the nearest trees are 1-6 decisions of goto away. RL and scripted movement gave identical
  runs in #2, so the movement arms cannot differ on T1 as written (question to the user: Reports.md, 14:05).
- The two run seeds gave identical runs in #2. The game and the macros are deterministic given the same inputs, and the
  sampled policy acts only a few decisions per task.
