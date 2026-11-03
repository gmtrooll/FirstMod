---
name: plan-review
description: Review a plan, queue or result for this thesis project with a fixed protocol, so plans converge instead of changing with every reviewer. Use before any new experiment plan, overnight queue or training recipe, before a decision on raw results, and whenever the user asks for a review or "reviewers". Fixed lenses, every finding classified core / correction / detail / judgment with file:line evidence, a changelog, and a stopping rule.
---

# Plan review

Why this exists (Nov 3 2026): ad hoc reviewers each changed the plan, and the user could not tell a refined plan from a
drifting one ("its scary that every time we spawn an agent reviewer the plan changes"). Most changes were corrections of
facts the author had not checked. This protocol makes the size and kind of every change visible, and ends reviewing
when only details are left.

## Modes

| Mode | When | Reviewers |
| --- | --- | --- |
| **Plan** | a new experiment plan or direction (a doc in `docs/`) | 4 fixed lenses, in parallel |
| **Queue** | before every overnight queue or new training recipe | 1 reviewer: queue checklist + methodology |
| **Results** | raw results before a promote / not-promote decision | 1 reviewer: given the data and the pre-written rule, not the author's reading |

Every mode uses the same finding format, classes and stopping rule.

## Step 0: author pre-check (before any reviewer)

The author (you) owes the user a plan that has been checked, not a draft dressed as final:
- Check every code fact the plan relies on (file:line) yourself. Mark anything not checked as `(unverified)`.
- Estimates (days, ms, steps/s) say where they come from: measured, from a doc (file:line), or a guess.
- The plan file carries a version (`v1`) and a `## Changelog` section, even if empty.
- Do not present the plan to the user as settled before the review round; say "v1, under review".

## Step 1: reviewers

Fresh agents (general-purpose), launched together in one message. Each brief contains: the plan file path, the context
files worth reading, the lens, the constraints, and the output format below. Give them the plan and the code, not your
conclusions about it. For a results review, give the result files and the decision rule, not your interpretation.

Constraints in every brief: read only; no game servers, training, builds or heavy processes while a queue runs (RAM:
16 GB, 15 training servers fill it); results files and the decision rule are the ground truth.

Plan-mode lenses (fixed; one optional fifth lens only if declared in the plan before the review):
1. **Methodology and statistics:** confounds, fair pairings, seeds (the plan says 3-5), paired scenarios, IQM / bootstrap
   CIs, thresholds from measured noise, equivalence margins, multiple comparisons, what must be pre-registered, and
   whether each experiment can actually answer its question.
2. **Code-verified feasibility:** every code claim checked against the source with file:line; the minimal change;
   costs (memory, ms, steps/s) estimated from the code; pitfalls; realistic days.
3. **Thesis examiner and framing:** does it answer what an examiner will ask (docs/Terraria Agent Architecture and
   Plan.md: claims, evaluation plan); follow-up questions left open; citations checked; the defensible claim wording.
4. **Priorities and time:** worth doing now versus later or never, given the timeline (writing from ~March 2027) and
   what is still missing above the skill layer; what doubles as needed infrastructure (checked, not assumed); a
   week-by-week schedule of day work and night compute.

Queue-mode checklist (the single reviewer checks each):
- the decision rule is in the queue header, written before results; the decide script implements it (run it dry);
- flags diffed token by token against the previous queue; only the intended changes differ;
- tags and arguments of candidate and reference evaluations match, so pairing by scenario id works;
- every run under the hang guard (`Training/experiments/guard.sh`: `guarded_train`, `guarded`); retries on failure;
- `wait_ram` before servers; no extra servers beside evaluations (they caused silent failures);
- build and scenario data unchanged since any reused reference results (timestamp check);
- shell pitfalls: LF line endings in `.sh`; backslashes in heredoc'ed code collapse (use the Write/Edit tools);
- the fallback is written: what happens if the candidate fails.

## Step 2: finding format (every reviewer, every mode)

Each finding, numbered:

```
[L<lens>-<n>] CLASS — one-line claim
  evidence: file:line, a measured number, or a cited source (none = say "judgment")
  change: what to change in the plan (or "none")
  confidence: high / medium / low
```

Classes:
- **CORE**: changes which question is answered, which experiments run, or the direction.
- **CORRECTION**: the plan states something false or unsound: a wrong code fact, a confound, a wrong estimate, a
  wrong citation, a bug in a design.
- **DETAIL**: adds specifics without contradicting the plan.
- **JUDGMENT**: a trade-off where either choice is defensible.

End with a verdict: approve / approve with changes (list the finding ids that are required) / reject (with reason).
Limit: about 500 words per reviewer.

## Step 3: merge (author)

- Check every CORRECTION and CORE finding against the code or data yourself before accepting it (reviewers can be
  wrong too). Accept or reject each, with a one-line reason.
- Conflicts between reviewers: resolve explicitly in the changelog ("L1-2 vs L4-3: chose X because ...").
- JUDGMENT findings that change cost or scope by more than a day, or touch a user decision (direction, scorecard,
  scope): ask the user; otherwise pick and state the reason.
- Bump the version and append to the plan's changelog:

```
### v1 -> v2 (date, plan review round 1)
Unchanged core: <one line>
CORE (n): ...
CORRECTION (n): ...   <- mine to own: say which were my unchecked facts
DETAIL (n): ...
JUDGMENT (n): ... (user decided / author chose because ...)
Rejected (n): finding id: reason
```

## Step 4: stopping rule

- A plan is **final** when a review round has no accepted CORE and no accepted CORRECTION findings.
- At most 2 rounds. A third round only if round 2 accepted a CORE change, and then only the lenses that change touches.
- Once final: freeze the plan (no more reviewers on it), and pre-register the decision rules, arms, seeds, sets,
  margins and the action for each outcome in a dated commit before any run.
- Later changes to a frozen plan go through a new round and are recorded as a deviation (as `air_retest_rule.txt`).

## Step 5: report to the user

Lead with the changelog table (class, count, what), then what did not change, then the open judgment calls that need
the user. Do not lead with the new plan. If corrections were facts you had not checked, say so plainly.

## Project context reviewers usually need

- Plan and claims: `docs/Terraria Agent Architecture and Plan.md`; history: the end of `docs/Navigate Progress.md`.
- Results: `results/training/<run>/eval_*.json` (episodes with id and win), `chasm_*.json`; decision scripts in
  `Training/experiments/decide_*.py`; rule files `results/training/*_rule.txt`.
- User preferences (memory): independent review before queues and decisions; best model and progress over ablations;
  use all resources at night; hang guard on every unattended run; never close the user's apps; do not push.
