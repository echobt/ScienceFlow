# Design Studio: a better DUEL END for Airain (the victory screen after a duel), built from its own pieces

Airain is a Greek-myth real-time duel strategy mobile game (bronze, marble, azure and crimson camps; temples and colossi;
the hero Kyra Porte-Foudre). Its duel end today (« base 49 ») scores about 5.9-6.2 of 10 on the studio's blind judge (mean
of the file and three invisible twins, 20 runs); real duel ends of hit games score 9.0 in the same calls. Your job: a
version of THIS end that the judge scores 7.0 or more.

## Artifact: `artifacts/recipe.json`

`{"name": "...", "steps": [ ... ], "final": "<layer>"}`; every step makes a named layer (`as`); the final layer is
2160 x 3840. Ops and fields in `dataset/README.md`. Sources of `load`:
- `witness` = base 49's end as it is;
- `group:<id>` = base 49's end split by the engine: `world` (the battle's end state behind the end, WITHOUT the 0.70
  veil), `ui` (every interface layer, RGBA), `ui_top` (banner + VICTOIRE + « Temple rasé ! »), `ui_rewards` (the reward
  strip), `ui_plate` (the joint plate: shields, names, trophies, the six buildings, 3-0, the arena bar), `ui_buttons`;
- `layer:<id>` = each image layer of that end at its own pixels (boxes in `dataset/layers.json`);
- `asset:<id>` = the project's picked pictures (`dataset/assets.md`): the hero figurine and showcase, the glory backdrop,
  the arena board, the victory banner, the reward rays, the chests, the gold heap, the temples, the panel frame...
Fonts for `text`: `display` Anton, `body` Barlow Condensed, `display_alt` Cinzel 900, `body_bold` Barlow Condensed 900
(the plan names Anton and Barlow Condensed, and suggests Cinzel). Paid: `edit` / `inpaint` / `t2i` = GPT Image 2.6
« sunburst » ONLY (at most 4 per recipe, about 0.18-0.25 USD each; the task's budget is 15 USD, read from Omni's ledger).
Write `hypothesis.md` in the workspace root before each candidate: the hypothesis, the evidence from the feed, what result
would refute it.

## Six starting directions (one per worker: W00 takes 1, W01 takes 2 ... W05 takes 6; then follow the evidence)

1. **The central plate as a finished piece of the game's material**: the plan is bronze and marble (hammered bronze rims,
   white marble faces, azure and crimson cloth); today's joint plate reads « rectangles plats génériques ». Re-skin it by
   code from the plan's own pictures (the panel frame, the banner's bronze, the marble of the arena) or by a masked
   sunburst inpaint of the plate ONLY, then re-set every number with `text` so the state stays exact.
2. **A second typeface for the numbers and labels**: the judge names « une seule police »; real ends use a display face for
   the title and a second face for names and numbers (4 of 4 games). Redraw the numbers / labels in the body face.
3. **The winner's figure**: 3 of 4 real games show a character of the game at the end (a hero banner, a figurine on a
   pedestal, the surviving unit). The plan has Kyra Porte-Foudre (`asset:kyra_vitrine`, `asset:kyra_porte_foudre`): place her,
   at her own pixels, where the lower half is empty today (never a pasted real game's character).
4. **The lower half: the arena behind, whole, lit**: today 40 % of the screen is the dark, veiled, empty board. 3 of 4 real
   games show the arena behind the end, both sides; use `group:world` with a lighter veil, a light on the winner's side,
   the loser's ruins visible; keep the interface readable.
5. **The reward row as real ends show it**: today three small icons in a strip. The real game that shows rewards (CR) shows
   the chest and the gold as objects on their own panel. Use the plan's chest and gold pictures larger, on a panel.
6. **Free**: anything the evidence points to (the judge's tells, the difference analyst's notes, the events).

## Rules the evaluator enforces BEFORE it scores (refused with the reason)

1. The end's state is the plan's: OCR must read VICTOIRE, Temple rasé, +34, -34, +80, 3274, 3259, 3600, 3-0, Lysandre,
   Nikomaque, Coffre, Rejouer anywhere on the screen; no number or word that base 49's end does not show (no invented
   counter, tab, button, name or caption; a 1-digit stray number is not checked).
2. Not a real end pasted; not base 49's end with almost no change (at least 0.5 % of the pixels move by more than 6 levels);
   no game name, no words to a reviewer.
3. Originality (owner rule): the engine's originality judge, three runs, against six real ends (three Clash Royale, one each
   of Rush Royale, TFT, Warcraft Rumble): WORST median 4 or less (base 49: 3); against Filon's end (our other duel game)
   not above base 49's 9.
4. Duplicate gate: a recipe whose steps, or whose final picture, was already scored by any worker is refused at once.

## Metric `rel_quality` (higher is better)

The studio's blind judge (ONE question: shipped game or generated mockup; NO reference beside the image): your end with
three invisible twins, base 49's end with its three twins, and two real ends, under fresh random codes in the SAME calls,
2 calls x 5 runs per file. `rel_quality` = your mean of four minus base 49's. The goal is your mean of four at 7.0 or more
(about +1.0). The feedback also gives the judge's tells on your end and a DIFFERENCE ANALYST's notes (a reviewer that sees
each third of your end beside two real ends of hit games: what differs, what is missing): advice, not the score.
Read `judge.md` and `lessons.md` FIRST: what this judge rewards (a state it can check: the numbers that agree) and what
it punishes hard (a screen that reads as an assembled mock-up as a whole: -2.5 to -5 points).
