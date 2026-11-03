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
