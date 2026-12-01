# Design Studio: a patch of the engine that makes the duel BATTLE better (the game screen, as the player sees the match)

The Design Studio engine composes every screen of a mobile game from code (templates) and the project's own
pictures. The duel battle (template `duel_strategy__battle`, its board drawn by `duelstage.py`, its HUD placed by
`hudplace.py`, its flat pieces by `templates/_duel_flat.py`, its board kit by `boardkit.py`) is composed for two games
of the family: Airain (Greek myth, field D, HUD « Jetons à Crans », about 7.6 on the studio's blind judge) and Filon
(miners, field « galerie », HUD « Jetons et tube », about 7.9). Real battles of hit games score 9.0 in the same calls.
Your job: a patch, a rule of the FAMILY (read from the project's plan, direction, assets: never a game or a project by
name, never a value typed for one game), that makes BOTH battles score higher.

## Artifact

`artifacts/candidate.patch`: a unified diff (LF line ends) of the engine, paths `ds_engine/<file>` (`diff -u` or
`git diff --no-index` against `dataset/base/ds_engine/` copies). Only these files may change:
`templates/duel_strategy__battle.py`, `templates/_duel_flat.py`, `duelstage.py`, `hudplace.py`, `boardkit.py`
(today's bytes in `dataset/base/ds_engine/`). A rule is a switch (a module constant) whose off position gives today's
bytes. A drawing that caches gets its version constant bumped and every input that changes its pixels in its key.
Write `hypothesis.md` in the workspace root before each candidate: the hypothesis, the evidence from the feed it rests
on, what result would refute it.

## Starting directions (one per worker, then follow the evidence)

1. The floor: the judge's one recurring fault on both games is the board's floor (« damier plat, répétitif, sans
   relief »); the floor's material rule is `FLOOR_*` + `_floor_material` in the battle template.
2. Contact shadows and scale of units and buildings on the cells (`duelstage.py`).
3. The bottom tray and hand (`HAND_TRAY_*`, `_deck_hand`, `_tray_png`): its material and light, the cards' frames.
4. The top camp band (`_camp_band`): plates, bars, timer plate; keep every number of the state.
5. Board edge and surround (`RIM_CELLS`, `BOARD_BOTTOM`, `FLOOR_OUT_*`): where the board meets the HUD.
6. The bars over units and buildings (`templates/_duel_flat.py`): finish, outline, legibility.

## What the evaluator checks before it scores (an invalid candidate scores nothing)

1. the patch applies on the frozen base tree, compiles, touches only the five files, no CRLF, adds no forbidden word
   (no network, no path, no real game or project name, no provider call; counted against today's file);
2. both battles compose (in process, cache-emptied, every image or text model call refused: 0 USD) with the engine's
   verdicts true (logic, finish, colour);
3. NO HARM: the 36 non-battle screens of the six seeded duel projects keep today's exact bytes; the family's four
   other battles may change (your rule is a family rule) but must compose with every verdict true (their md5 are
   reported);
4. originality (owner rule): the engine's originality judge, three runs, three Clash Royale battles and one of each
   other duel game: WORST median 4 or less on both battles (today: Airain 4, Filon 3);
5. a patch whose two battles have the bytes of an earlier candidate is refused (duplicate gate).

## Metric `rel_quality` (higher is better)

The studio's blind judge (ONE question, shipped game or generated mockup, no reference beside the image): both your
battles and both of today's battles, each with three invisible twins, and two real battles, under fresh random codes
in the SAME calls, 2 calls x 5 runs per file. `rel_quality` = the mean over the two games of (yours minus today's,
mean of four each). The feedback gives each game's number, the judge's tells, and a difference analyst's notes (a
reviewer that sees each third beside two real battles: what differs, what is missing; advice, never the score).
Read `judge.md` and `lessons.md` first: what this judge rewards (state it can check: the dimmed 6-cost card against
energy 5, levels, bars) and punishes (a screen that reads as a mock-up as a whole: -2.5 to -5 points).
