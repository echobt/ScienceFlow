# Design Studio: a patch of the engine that makes the DUEL END better (the victory screen after a duel)

The Design Studio engine composes every screen of a mobile game from code (templates) and the project's own pictures.
The duel end (template `templates/duel_strategy__result.py`, its composition `templates/_duel_endcomp.py`, its
celebration `templates/_duel_endcel.py`, its world with ruins `templates/_duel_endpix.py`, its kit `templates/_duel_endkit.py`
and plates `templates/_duel_endplate.py`) is composed for three games of the family: Airain (Greek myth, bronze and marble;
about 5.9-6.2 on the studio's blind judge), Filon (miners, about 6.5) and filon-ath-essai (Filon's HUD test, about 6.4).
Real duel ends score 9.0 in the same calls. Your job: a patch, a rule of the FAMILY (read from the project's plan, its
fonts, its direction, its assets: never a game or a project by name, never a value typed for one game), that lifts
Airain's end toward 7.0 while Filon's and ath's ends do not lose more than 0.15.

## Artifact

`artifacts/candidate.patch`: a unified diff (LF line ends) of the engine, paths `ds_engine/<file>` (`diff -u` or
`git diff --no-index` against the `dataset/base/ds_engine/` copies). Only these files may change:
`templates/duel_strategy__result.py`, `templates/_duel_endcomp.py`, `templates/_duel_endcel.py`, `templates/_duel_endpix.py`,
`templates/_duel_endkit.py`, `templates/_duel_endplate.py`, and ONE new file `templates/_duel_end7.py` (create it for new
code). A rule is a switch (a module constant) whose off position gives base 49's bytes. A drawing that caches gets its
version constant bumped and every input that changes its pixels in its key. The end kit is shared with the map, the
road, the home and the chest opening: those screens must keep their bytes (the evaluator checks).
Write `hypothesis.md` in the workspace root before each candidate: the hypothesis, the evidence from the feed, what
result would refute it.

## Starting directions (one per worker, then follow the evidence)

1. The central plate as a finished piece of the game's material (the plan's panel frame and banner: bronze, marble),
   today « rectangles plats aux coins arrondis génériques »; `_duel_endplate.reskin`, `_duel_endcomp._one`.
2. A second typeface: the numbers and labels in the plan's BODY face (`project["fonts"]["body"]`), the title in the display
   face (4 of 4 real games use two faces; dendcel's « faces » switch moved only the small labels and lost: read lessons.md).
3. The winner's figure: the plan's hero picture (a picked character asset of the player's team, e.g. its showcase) in the
   empty lower half, read from the plan (3 of 4 real games show a character at the end).
4. The lower half: the arena behind lit and readable (the veil `EK.R1_DIM` / `SK.get("veil")`, a light on the winner's side),
   the loser's ruins visible; « l'arène sous le panneau est vide et figée » is a recurring tell.
5. The plate's buildings: « réductions des tours du plateau » is the most frequent fault (36 of 192 remarks): the plan's
   end pieces exist for the winner too (`piece_*`, `duelruin.pieces`), or the buildings could leave the plate.
6. Free: what the judge's tells and the analyst's notes point to.

## What the evaluator checks before it scores (an invalid candidate scores nothing)

1. the patch applies on the frozen base tree, compiles, touches only the allowed files, no CRLF, adds no forbidden word;
2. the three ends compose (in process, cache-emptied, every image or text model call refused: 0 USD) with the engine's
   verdicts true (logic, finish, colour); the family end of dhr-airain-frais1 keeps logic and finish true;
3. NO HARM: the 24 other duel screens of the four seeded projects keep base 49's exact bytes;
4. originality: the engine's originality judge, three runs, six real ends: WORST median 4 or less on each changed end; against
   our other game's end not above base 49's 9;
5. a patch whose three ends have the bytes of an earlier candidate is refused (duplicate gate).

## Metric `rel_quality` (higher is better)

The studio's blind judge (ONE question, shipped game or generated mockup, no reference beside the image): each changed end
and its base-49 end, each with three invisible twins, and two real ends, under fresh random codes in the SAME calls,
2 calls x 5 runs per file. `rel_quality` = Airain's (yours minus base 49's, mean of four) minus a family penalty: for Filon
and ath, how far each falls below -0.15. An unchanged end counts 0. The feedback gives each game's number, the judge's
tells, and a difference analyst's notes (a reviewer that sees each third beside two real ends: advice, never the score).
Read `judge.md` and `lessons.md` first.
