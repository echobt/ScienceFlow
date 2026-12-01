# Design Studio: find the best GENERATION harness for Airain's home screen

Airain (a Greek-myth duel strategy mobile game) has a home screen that the studio's blind judge scores about 3 out of
10 while real shipped homes score 9. Earlier lanes changed only the engine's layout code and lost. Here you may use
EVERY tool to build a better home: code layout and drawing, crops and recomposition of the project's own pictures,
masks, layers and blend modes (a Photoshop-like editor driven by a recipe), text set in the project's fonts, and the
image model GPT Image 2.6 "sunburst" to generate, edit with references, or inpaint a masked region.

Owner rule (01/12): every generated or edited pixel comes from `openai/gpt-image-2.6/sunburst/edit` (with
references) or `openai/gpt-image-2.6/sunburst/text-to-image` (none). No other generator, not even for drafts.

## Artifact: `artifacts/recipe.json`

`{"name": "...", "steps": [ ... ], "final": "<layer>"}`; every step makes a named layer (`as`). The ops and their
fields are in `dataset/README.md` (load, crop, resize, canvas, paste with blend modes, mask, adjust, text, script =
free PIL / numpy / cv2 code in a sandbox with no network and no files outside the job; edit / inpaint / t2i = the
paid sunburst steps). The final layer must be 2160 x 3840. Write `hypothesis.md` in the workspace root before each
candidate: the hypothesis, the evidence from the feed, what result would refute it.

## Rules the evaluator enforces before it scores

1. At most 40 steps and 4 paid steps per recipe; paid steps use only the project's own pictures and layers as
   references (no real game's screen is ever sent to the image model); a prompt that names a real game is refused.
2. Images budget: 15 USD for the whole task, read from Omni's ledger (scope design.studio.sflow); a recipe whose
   paid steps would exceed what is left is refused. A sunburst step costs about 0.18-0.25 USD.
3. The final screen keeps the home's key texts, read by OCR (COMBATTRE, Boutique, Deck), shows no real game's name,
   is not a paste of a real reference and is not today's screen with almost no change.

## Metric `rel_quality` (higher is better)

The verification harness chosen by the task `ds-verify-harness` scores your screen and today's screen (each with three
invisible twins) in the same blind calls, every call showing real hit homes as references and filling a criteria
grid. `rel_quality` = your mean of four minus today's. The feedback gives the per-criterion deltas, what the reviewer
finds different from and missing against the references, and its top fix.
