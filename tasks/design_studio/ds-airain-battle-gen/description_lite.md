# Design Studio: find a better BATTLE screen for Airain (the game screen, as the player sees the match)

Airain is a Greek-myth real-time duel strategy mobile game: two camps, a board of 9 x 14 cells seen from the player's
side, temples, colossi, lightning altars to hold, troops, a hand of four cards with costs, an energy gauge, a timer.
Today's battle (the owner's « Refaire terrain et ATH » copy, field D, HUD « Jetons à Crans ») scores about 7.6 of 10 on
the studio's blind judge (mean of the file and three invisible twins, 20 runs), real battles of hit games score 9.0 in
the same calls. Your job: a version of THIS battle that the judge scores higher, by 0.5 or more.

## Artifact: `artifacts/recipe.json`

`{"name": "...", "steps": [ ... ], "final": "<layer>"}`; every step makes a named layer (`as`); the final layer is
2160 x 3840. Ops and fields in `dataset/README.md`: load (`witness` = today's battle; `layer:<id>` = one image layer of
today's composed battle at its own pixels, ids and boxes in `dataset/layers.json`; `asset:<id>` = the project's picked
pictures, list in `dataset/assets.md`), crop, resize, canvas, paste (blend normal / multiply / screen / overlay), mask,
adjust, text (fonts `display` Anton, `body` Barlow Condensed, `display_alt`, `body_bold`), script (PIL / numpy / cv2 in
a sandbox without network); paid: edit / inpaint / t2i = GPT Image 2.6 « sunburst » ONLY (at most 4 per recipe, about
0.18-0.25 USD each, budget 30 USD for the whole task, read from Omni's ledger). Write `hypothesis.md` in the workspace
root before each candidate: the hypothesis, the evidence from the feed, what result would refute it.

## Six starting directions (one per worker: W00 takes 1, W01 takes 2 ... W05 takes 6; then follow the evidence)

1. **Layers and crops, 0 USD**: recompose today's battle from its own layers at their own pixels (bars, plates, cards,
   gauge, clock), no paid step: spacing, scale, shadows, the bottom tray's material drawn by code.
2. **Sunburst edit of the HUD band only**: edit the bottom band (hand, gauge, next card) with the project's own card and
   frame pictures as references, paste it back inside a mask; the board untouched.
3. **Inpaint of the top band**: the camps' plates, bars and the timer re-rendered by inpaint inside a mask, numbers then
   re-set by `text` in the project's fonts so the state stays exact.
4. **The plan's own pieces recomposed**: the picked assets (temples, colossi, altars, units, card art, frames) placed
   again on today's board, at better scale or with contact shadows, by code; at most one paid step.
5. **Field lighting**: the floor's material and light (today the judge names a flat, repetitive chequered orange floor):
   a sunburst edit or inpaint of the FLOOR only (cells kept, grid kept, camera kept), then today's pieces and HUD pasted
   back on top.
6. **Unit and tower finish**: the units and buildings at a shipped game's finish (contact shadows, rim light, scale
   against the cells), by inpaint of small masked regions or by code, HUD untouched.

## Rules the evaluator enforces BEFORE it scores (refused with the reason)

1. The battle state stays the plan's: OCR must still read the two temples' hp 1195 / 1009, the timer 1:48, the energy
   count 5 and « Suivante » in their places (the level badges must stay, but OCR reads them unreliably, so they are not checked); no number or word that today's battle state does
   not have (no invented button, tab, counter, card or name).
2. The field stays on its axis: the board region must keep its grid and camera (grey correlation with today's board
   0.85 or more; the same field with other HUDs reads 0.93-0.97, another field 0.20-0.42).
3. Not a real battle pasted, not today's battle with almost no change (at least 0.2 % of the pixels must move by
   more than 6 levels); no game name and no words to a reviewer on the screen.
4. Originality (owner rule): the engine's originality judge, three runs, against three Clash Royale battles and one of
   each other duel game: WORST median 4 or less (today's battle: 4).
5. Duplicate gate: a recipe whose steps, or whose final picture, was already scored by any worker is refused at once.

## Metric `rel_quality` (higher is better)

The studio's blind judge (ONE question: shipped game or generated mockup; NO reference beside the image): your battle
with three invisible twins, today's battle with its three twins, and two real battles, all under fresh random codes in
the SAME calls, 2 calls x 5 runs per file. `rel_quality` = your mean of four minus today's. Measured on this judge: the
battles it gives 8 (today's) drop to 2-4 when the HUD's own top row comes back or the board looks like a flat
mock-up (« plateau plat », « anneau d'avatar vide »), so it punishes a version that reads as a mock-up, hard.
The feedback also gives a DIFFERENCE ANALYST's notes: a reviewer that sees each third of your battle beside two real
battles of hit games and lists what differs and what is missing. Its notes are advice, not the score; the references
it sees are never sent to the image model and never pasted.
