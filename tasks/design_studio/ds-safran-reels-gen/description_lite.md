# Design Studio: Caravane Safran's REELS screen with its NEW logo, as a shipped slot

Caravane Safran is a caravanserai-at-dusk online slot (5 x 4 reels, copper frame, indigo sky, saffron and turquoise).
The owner chose a new logo for it (a designer lockup: engraved copper capitals « CARAVANE / SAFRAN », Cinzel Decorative,
stacked, no object). Alone the new logo wins clearly (6.3 against 3.0 for the old one, within 1 point of real slot logos).
But on the REELS screen it LOSES: the studio's blind judge gives the reels with the new logo **5.47** (mean of the file
and three invisible twins, two blocks), production's reels with the old logo **6.60**, real hit slots 8.0-8.2 in the same
calls. The judge names « the empty, blurred violet backdrop » the word-only logo leaves alone in view (« Fond violet
quasi vide avec murs orange flous derrière le cadre : décor pauvre »). Your job: a version of THIS reels screen, with
the new logo kept exactly as it is, that the judge scores at least as high as production's (rel_quality >= 0), and
higher if you can.

## Artifact: `artifacts/recipe.json`

`{"name": "...", "steps": [ ... ], "final": "<layer>"}`; every step makes a named layer (`as`); the final layer is
2160 x 3840. Ops and fields in `dataset/README.md`. Sources (`load`): `witness` (today's reels with the new logo),
`layer:<id>` (each image layer of that screen at its own pixels: backdrop, frame, kit buttons, logo...; ids, boxes and
pixel sizes in `dataset/layers.json`), `derived:<name>` (the same screen rendered by the engine WITHOUT parts:
`fg` = everything but the backdrop, transparent where the backdrop shows; `fg_notitle` = the same without the logo and
the max-win claim; `title` = the logo and the claim alone, in place, transparent; `logo_drawn` = the logo alone as drawn,
cropped; `no_title` = the opaque screen without logo and claim), `asset:<id>` (the project's picked pictures:
`dataset/assets.json`, e.g. `bg_base` the dusk courtyard, `loading_bg`, `bg_bonus`, `reel_frame`, `kit_plate` an empty
wide plaque of the slot's own carved kit, `feature_art_bonus` a caravan gate emblem...), `gen:<md5 prefix>` (a picture
an earlier recipe PAID for, kept by the evaluator, 0 USD: `dataset/knowledge/gen_cache.jsonl` lists them with their
prompts). Fonts for `text`: `display` = the game's Cinzel Decorative 900, `body` = Outfit 500, `display_alt` = Cinzel
900, `body_bold` = Outfit 900. Paid ops: `edit` / `inpaint` / `t2i` = GPT Image 2.6 « sunburst » ONLY (at most 4 per
recipe, about 0.19 USD each, budget 20 USD for the whole task, read from Omni's ledger). Write `hypothesis.md` in the
workspace root before each candidate: the hypothesis, the evidence from the feed, what result would refute it.

## Six starting directions (one per worker: W00 takes 1, W01 takes 2 ... W05 takes 6; then follow the evidence)

1. **The backdrop behind and around the logo**: depth, a horizon, the caravan world (domes, arcades, lanterns, dunes,
   tents, a moon), calm under the title (a quiet, darker zone right behind the letters), the upper third no longer an
   empty gradient. A sunburst edit / t2i of the BACKDROP only (with `asset:bg_base` as reference), then `derived:fg`
   pasted back on top unchanged.
2. **The logo set INTO the scene**: a plaque, a banner, a lit cartouche or an arch under / behind the title, as real
   slot titles sit (a sign on the frame, a carved board, an arch of the building). Use `asset:kit_plate` or a paid
   picture of a plaque WITHOUT letters, then paste `derived:title` (or `layer:logo`) on it.
3. **The logo's colours against the backdrop**: the copper letters on violet read thin; a darker, warmer or cooler zone
   behind them, a rim light, a soft dark glow / drop shadow under the title (code), the backdrop's hue moved near the
   title. The logo's pixels may be lit or shaded a little, never re-lettered.
4. **The reel frame and its top crown joining the logo**: a crest, an arch or a cornice on the frame's top bar that
   holds the title (code or an inpaint of the band between the frame top and the title), the title lowered onto it.
5. **The light**: a key light on the title, a vignette, a warm lantern glow from the horizon, shadows of the frame on
   the backdrop, the reels' panel sitting in the scene (code first: 0 USD).
6. **Free direction**: anything else the feed and the analyst's notes suggest (several directions combined, the title
   larger and lower, the claim set on its own small plate...).

## Rules the evaluator enforces BEFORE it scores (refused with the reason)

1. The reels' state stays the plan's: OCR must read the line win $2.00, BUY $100.00, BALANCE $978.00, BET $1.00 and WIN
   $2.00 in their places, « MAX WIN 10,000x » and the title « CARAVANE » « SAFRAN » in the upper half; no other number or
   word (no new HUD element, button, counter, label, tagline or name).
2. The picked logo stays ON the screen as it is: the logo as drawn today is found by a masked match at a scale of 0.6
   to 1.9 anywhere in the upper 55 % (>= 0.80; today's file 0.94, the same title 1.4x larger and moved 0.97, a screen
   without it 0.20): paste it back from `derived:title` / `derived:logo_drawn` / `layer:logo` AFTER any paid step. You
   may scale it, move it, set it on a plaque, light or shade it a little; you may NOT re-letter, redraw or replace it.
3. The reel grid (symbols, win line) and the HUD under the frame keep today's layout (grey correlation >= 0.97 / 0.93).
4. Not a real screen pasted, not today's screen with almost no change (>= 0.2 % of the pixels move by more than 6
   levels); no game name, no words to a reviewer on the screen. No real game's picture is ever sent to the image model.
5. Originality (owner rule): the engine's judge, three runs, against one reels screen of each of 8 real slot games:
   WORST median 4 or less (today 3).
6. Duplicate gate: a recipe whose steps, or whose final picture, was already scored is refused at once.

## Metric `rel_quality` (higher is better)

The studio's blind judge (ONE question: shipped game or generated mockup; NO reference beside the image): your screen
with three invisible twins, production's reels (old logo) with three twins, today's new-logo reels with three twins and
two real hit slot reels, all under fresh random codes in the SAME calls, 2 calls x 5 runs per file. `rel_quality` =
your mean of four MINUS production's mean of four (0 = as good as production; the new-logo reels you start from sit at
about -1.1). The feedback also gives a DIFFERENCE ANALYST's notes: a reviewer that sees your screen beside two real hit
slot reels (other games than the judge's) and fills a criteria grid (palette, title lockup integration, backdrop depth
and calm, reel frame finish, HUD finish, hierarchy, originality, reads as shipped) with « different / missing / top
fix ». Its notes are advice, not the score.
