# queue_air2.sh review record (plan-review skill, queue mode)

## Round 1 (Nov 3 ~00:30, one ad hoc reviewer, before the skill existed; verdict: approve with changes)

Unchanged core: air2_10m = air_10m + 10M steps (seed 13, gym_07 carpet 16), judged against navigate_v7 by queue_air.sh's
rule with a 3-point tolerance on the "none below REF" bars (user decision) and 4-run water and chasm pools; REF results
reused from Nov 2 (same build, checked by timestamp).

Accepted:
- CORRECTION: guard.py could attach to a reused Windows pid after its run ended (lower its priority, or kill it as
  idle after 30 min: possibly the user's game). Fixed: Process objects taken once, `is_running()` (checks creation
  time) instead of `pid_exists`.
- CORE (decision tree): air_10m also passes this rule; written down that air_10m is not promoted if air2 fails (no
  retroactive tolerance), plus a diagnostic air2_10m vs air_10m with the same script (`air2_vs_air10m.txt`, not a bar).
- DETAIL: a failed evaluation or chasm run is retried once with the same arguments (Nov 2 silent failures).
- DETAIL: guard.sh: a training run that fails after its final save no longer relaunches a near-zero run (`left <= 0`
  -> the checkpoint is the finished run).

Not adopted:
- JUDGMENT: a hang before the first checkpoint could restart from INIT instead of failing the queue (kept failing:
  rare, and a failure is visible in queue.log).
- JUDGMENT: "horseshoe 4 runs pooled >= REF" still has zero tolerance (the user's tolerance decision covered only the
  "none below" bars; not changed without the user).

Author's own errors found after round 1: the retry edit went through a shell heredoc that collapsed `\` line
continuations (the chasm retry became one long line, the evaluation retry did not apply); redone with the Edit tool,
checked with `bash -n` and for CR bytes.

Status: round 1 accepted a CORRECTION and a CORE change -> round 2 on the changed parts.

## Round 2 (Nov 3 ~02:45, queue mode, the changed parts only; verdict: approve)

Checked: `bash -n` on queue_air2.sh and guard.sh; no CR bytes; no collapsed continuations; dry runs of both
decide_air2.py calls load every tag and chasm file.
CORE (0). CORRECTION (0).
DETAIL (7, none required): ev returns 0 after two failures, harmless (a missing json stops decide_air2.py visibly);
retries cannot corrupt results (jsons written once at the end, overwritten); the chasm retry overwrites try 1's log and
skips wait_ram (optional); guard.py's Process-once / is_running is correct and cannot touch reused pids; below-normal
priority cannot change results (lock-step sockets, no wall-clock limits); the `left <= 0` branch is correct but logs
nothing (optional); the diagnostic file prints "PROMOTE ..." though it is not a decision (optional header).
JUDGMENT (1, user): the 6 GB wait_ram threshold. 15 servers + learner need ~15-18 GB of 16.6 GB, so even 6 GB free
relies on paging; a 4.5 GB threshold has failed before (queue_newgear_eval.sh:55); a failure would be loud (queue
exits "air2_10m failed"), not corrupting; wait_ram has no deadline.
Not applied: the optional details (the queue is running; editing it needs a restart for no gain).

Status: final (no accepted CORE or CORRECTION in round 2). Frozen.

## Deviation 1 (Nov 3 11:10): power cut

A power cut at 03:42 rebooted the PC with air2_10m at 9.86M of 10M steps (it 320; last checkpoint it 301, 9,246,720
steps, 03:38). Resumed as the air_10m hang was on Nov 2: the checkpoint and logs kept as air2_10m_part1, training
resumed from it for 753,280 steps (Adam and curriculum reset; the learning rate is constant), then the queue's
evaluations and decision unchanged. Change to the queue: `INIT` and `STEPS` overridable (defaults unchanged). The build
pin still holds (2026-11-02 09:39).

## Decision (Nov 3 12:49) and user override (13:20)

The rule's result: DO NOT PROMOTE (results/training/air2_decision.txt): 18 of 19 bars pass; the carpet chasm 28-72 over
4 runs fails, 303/448 = 0.676 (bar 0.85; navigate_v7 0.955, air_10m 0.882). Results review (skill, results mode):
the decision follows from the raw files; no unsound runs; the fallback names navigate_v7. Diagnostic (asked by the
user before deciding): the pre-power-cut checkpoint air2_10m_part1 (9.25M) has carpet 28-72 0.585 over 2 runs, so the
drop comes from the recipe (carpet weight 16 on gym_07), not the resume.

**User override:** "if a model is better in 4 ways by a lot but worse in one its pretty obvious that it should be
promoted". air2_10m is promoted to navigate_v8 (results/training/navigate_v8, a copy of air2_10m) against the
pre-registered fallback. Its known costs, stated with it: carpet chasm 0.676 (vs 0.955), hook + carpet tagged routes
73.8 (vs 89.8), frogleg gap set -9.3. Its gains over navigate_v7: trained air +26.6, held-out air +28.3, trained water
+15.1, held-out water +13.2, tagged +4.1 (Tabi +25.2), horseshoe +5.8, hook _q +8.4, the regression sets level.
