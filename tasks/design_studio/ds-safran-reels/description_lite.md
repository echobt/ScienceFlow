# Design Studio: a patch of the engine that makes the slot REELS with a word-only logo read as shipped

The Design Studio engine composes every screen of a slot from code (templates) and the project's own pictures. The
base-game reels (template `templates/slot_casino__reels.py`: backdrop, reel panel and frame, logo and max-win claim
at the top, control row, readout strip) are composed for three slots of the family, each with the NEW logo its owner
chose (designer lockups set by code in a real typeface): Caravane Safran (word-only lockup, no object), Aurora Horn
(the horn is the O), Rosee de Minuit (the dew drop is the o). On the studio's blind judge Aurora's reels read 8.05,
Rosee's 6.8, and **Safran's 5.47 against production's 6.60 with its old logo**: the judge names « Fond violet quasi
vide avec murs orange flous derrière le cadre : décor pauvre ». The word-only logo leaves the title zone (the upper
quarter, between the screen's top and the frame) an empty gradient. Your job: a patch, a rule of the FAMILY (read from
the project's plan, direction, assets and pictures: never a game or a project by name, never a value typed for one
game), that gives the title zone what real slots give it, so Safran's new-logo reels reach production's level while
Aurora's and Rosee's do not drop.

## Artifact

`artifacts/candidate.patch`: a unified diff (LF line ends) of the engine, paths `ds_engine/<file>` (`diff -u` against
`dataset/base/ds_engine/` copies). Only these files may change: `templates/slot_casino__reels.py`,
`templates/slot_casino__loading.py`, `templates/slot_casino__win.py`, `templates/slot_title.py` (NEW file allowed:
put new code there) (today's bytes in `dataset/base/ds_engine/`). A rule is a switch (a module constant) whose off
position gives today's bytes. A drawing that caches gets a version constant and every input that changes its pixels
in its cache key; a cached file is written under a private name then renamed (`save_cached`). Write `hypothesis.md`
in the workspace root before each candidate: the hypothesis, the evidence from the feed, what result would refute it.

## Starting directions (one per worker, then follow the evidence)

1. **A plaque under the title**: the project's own `kit_plate` (an empty wide plaque of the slot's carved kit) or the
   reel frame nine-sliced into a cartouche, set behind the logo and the claim, sized from the logo picture's opaque
   box (`np` on its alpha), only when the logo leaves the zone empty (a measure of the logo's own pixels: its opaque
   share, its height, the presence of an object), so a logo that already fills the zone keeps today's bytes.
2. **The backdrop's scene under the title**: the band above the frame drawn with depth from the project's own
   backdrop picture (a crop / a mirrored or scaled part of `bg_base` that shows its architecture, a horizon line,
   a calm darker zone right behind the letters, a vignette): today the template draws the backdrop with `fit: cover`
   and BACKDROP_LIFT lights the band; the band's content is where the judge sees « vide ».
3. **The frame's crown joining the title**: a crest / cornice on the frame's top bar cut from the frame picture
   itself (nine-slice of `reel_frame`), the title lowered onto it, as real slots set their titles on the frame.
4. **The light**: a key light on the title, a soft dark halo under the letters, a vignette on the screen, a glow of
   the world's accent at the horizon (code only).

## What the evaluator checks before it scores (an invalid candidate scores nothing)

1. the patch applies on the frozen base tree (base 49), compiles, touches only the allowed files, no CRLF, adds no
   forbidden word (no network, no path, no real game or project name, no provider call; counted against today's file);
2. the three reels compose (in process, cache-emptied, every image or text model call refused: 0 USD) with the
   engine's verdicts true (logic, finish, colour);
3. NO HARM: the 24 other screens of the six seeded slot projects (free spins, big win, paytable, buy) keep today's
   exact bytes; the reels of the three production projects and the six loading screens may change (a family rule)
   but must compose with every verdict true (their md5 are reported);
4. the reels' state (OCR): the plan's numbers in their places, no new word (no new HUD element);
5. originality (owner rule): the engine's originality judge, three runs, one reels screen of each of 8 real slots:
   WORST median 4 or less on each of the three (today 3);
6. a patch whose three reels have the bytes of an earlier candidate is refused (duplicate gate).

## Metric `rel_quality` (higher is better)

The studio's blind judge (ONE question, shipped game or generated mockup, no reference beside the image): your three
reels and today's three new-logo reels, each with three invisible twins, production's Safran reels (old logo) with
three twins and two real slot reels, under fresh random codes in the SAME calls, 2 calls x 5 runs per file.
`rel_quality` = (your Safran reels minus production's Safran reels) + min(0, your Aurora minus today's Aurora) +
min(0, your Rosee minus today's Rosee): 0 = the goal (Safran back to production's level, nothing lost on the others);
today's code scores about -1.1. The feedback gives every number, the judge's tells, and a difference analyst's notes on
Safran (a reviewer that sees it beside two real slot reels and fills a criteria grid; advice, never the score).
Read `judge.md` and `lessons.md` first.
