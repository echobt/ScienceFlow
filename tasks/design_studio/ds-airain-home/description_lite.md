# Design Studio: Airain's home screen (`accueil`), a patch of the engine that the blind reviewer prefers

The Design Studio engine composes every screen of a mobile game from code (templates) and the project's own pictures.
Airain (project `nouveau-jeu-562891`, a Greek-myth duel strategy game) has a HOME screen that the studio's blind judge
scores about 3.15 out of 10, while real shipped homes score 9.0 in the same calls. Thirteen of the studio's other
fourteen screens are at 5 to 8; this is the weakest duel screen. Six earlier lanes tried and lost (read
`dataset/knowledge/lanes.md` FIRST: what lost and by how much is the most valuable thing in the feed).

## Objective

Maximize `rel_quality` = the reviewer's score of your composed home MINUS the score of today's home, both judged blind
in the same calls, each as the mean of the file and three invisible copies (twins). The reviewer (owner rule 01/12)
sees two real hit homes as references in every call and fills a criteria grid (palette, hierarchy, HUD finish,
typography, asset finish, composition, originality, reads as studio-shipped), each with a reason; the score is the
grid's weighted mean; the feedback gives what is different from and missing against the references. On this grid
today's home scores about 6.1 (real homes about 8.5). Higher is better; 0 = no gain;
+1.5 would be a large gain (an earlier lane's best was +0.44). Real homes and the owner's pick are scored in the same
calls as controls.

## Artifact

Write `artifacts/candidate.patch`: a unified diff (LF line ends) of the engine, paths `ds_engine/<file>` (as made by
`diff -u` or `git diff --no-index` from `dataset/base/ds_engine/` copies). Only these files may change:
`templates/duel_strategy__home.py`, `templates/_duel_homekit.py`, `templates/_duel_home3.py`,
`templates/_duel_heroview.py` (today's bytes are in `dataset/base/ds_engine/templates/`). Also write
`hypothesis.md` in the workspace root before each candidate: the hypothesis, the evidence from the feed it rests on,
and what result would refute it (the evaluator stores it with the measured result).

## What the evaluator checks before it scores (an invalid candidate scores nothing)

1. the patch applies on today's tree, compiles, touches only the four files, has no CRLF, and adds no network,
   file-system path, real game name or provider call (the composer must not reach the reviewer); the check counts
   each forbidden word (for example `judge`, `clash`, `royale`, `originality`) in the changed file against today's
   file, so do not ADD comments that name a real game or the judge;
2. the home composes with the engine's own verdicts true (logic, finish, colour) and its finish issues at most today's (7);
3. every other screen of Airain, Filon and filon-ath-essai keeps today's exact bytes (no harm);
4. image and text model calls are refused during the compose: 0 USD; you work with the pictures the project holds.

Use the configured task-package evaluator as the only authoritative score. Do not create `train.py` or `submission.csv`.
