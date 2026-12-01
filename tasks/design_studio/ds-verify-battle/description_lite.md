# Design Studio: find the best VERIFICATION harness for BATTLE screens (the reviewer that judges our duel battles)

Every improvement loop of the Design Studio trusts a blind vision reviewer. This task makes the reviewer itself the
object of research: you propose a reviewer variant, the evaluator runs it on a frozen calibration set, and the score
says how well it tells a real shipped screen from ours, orders our screens like the studio's past judge, and agrees
with the owner's picks.

Owner rule (01/12): EVERY review call shows at least two reference images of REAL hit games of the same kind of screen
(the reviewer compares ours with them: what is different, what is missing), and the reviewer fills an explicit
criteria grid, each criterion scored with a short reason; the final score is computed from the grid.

## Artifact

`artifacts/harness.json`:
```json
{"name": "short_name",
 "criteria": {"key": [weight, "what the reviewer must judge, 10-300 chars"], "...": [0.1, "..."]},
 "n_refs": 2, "crop": "whole", "primary": "bedrock/global.anthropic.claude-fable-5-2",
 "runs": 2, "aggregate": "mean", "effort": "high"}
```
- `criteria`: 3 to 12, keys are identifiers, weights > 0 (normalised); `n_refs` 2..4 real references per call;
  `crop` `whole` (one call per image) or `regions` (top / middle / bottom thirds, three calls, averaged);
  `primary` Fable 5.2 or Opus 5.5 (Opus 5.5 is the declared fallback; read who ANSWERED in the result: tonight the
  gateway answers Fable requests with Opus); `runs` 1..3 per image; `aggregate` `mean` or `median`; `effort` low |
  medium | high (the reviewer model's reasoning effort).
- At most 110 review calls per calibration block (31 items x runs x 3 if regions).
- The harness must judge pictures: naming a game, a project or a file is refused.
Write `hypothesis.md` in the workspace root before each candidate (hypothesis, evidence, what would refute it).

## Metric `harness_fitness` (higher is better)

`0.35 * sep_auc + 0.25 * max(rank_rho, 0) + 0.25 * pairs + 0.15 * stable - 0.02 * max(0, cost_usd - 1.5)`
- `sep_auc`: probability that a real hit screen (8 held-out real battles of three hit duel games) scores above one of ours (23 battles);
- `rank_rho`: Spearman correlation of our screens' scores with the studio judge's known scores (22 battles, 2.25..8.40);
- `pairs`: fraction of 9 known judge pairs ordered right (same field, gap of 2 points or more in two sets);
- `stable`: 1 - mean spread of 3 invisible twins (+2 levels, light noise) of 3 items;
- `cost_usd`: the block's gateway cost (tokens x price). One block of the default grid (2 runs, 2 refs) is about
  80 calls, 2 minutes and 3.3 USD. There is NO reviewer budget cap (the owner's rule: unlimited LLM budget); spend
  it on measures that answer a question, not on repeats.
The feedback lists every item's score and per-criterion scores (ids and kinds, never the files) and every pair.
The baseline (`dataset/baselines.md`) gives the numbers of the studio's current single-question judge and of the
default 8-criterion grid on the same set.
