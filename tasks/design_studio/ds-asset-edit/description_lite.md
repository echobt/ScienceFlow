# Design Studio: edit ONE asset of a game screen, the way a production artist would, and make the SCREEN read as shipped

The owner's idea (29/11): « à partir d'un prototype, les transformer en assets et réarranger comme ferait un designer via
Photoshop »; « gpt image 2.6 est très bon pour l'edit ... il ne va pas modifier ce que tu ne lui demandes pas de modifier ».
Measured before: editing a WHOLE screen loses (the model redraws every picture: -1.8 to -4.4); editing the furniture of a
screen gains on one draw and loses on the next. Where an edit WON: ONE asset alone (the slot logo: a prototype, then one
clean-up edit, then one recolour: +2.1 to +3.4 alone). This task asks: does ONE asset, edited by GPT Image 2.6 sunburst
and put back into its screen by the engine, make the screen better?

## The subjects (one per worker to start: W00 C, W01 R, W02 M, W03 S; then follow the evidence)

| code | screen | today (judge5, file + 3 twins) | what the reviewer with real screens names first |
|---|---|---|---|
| C | Airain's chest opening (`ouverture_coffre`) | 7.93 (reals 9.0) | the wooden title board, the locked cards, the reward tiles' gold heap and flasks, the chest |
| R | Airain's duel end (`resultat`) | 5.13 (reals 9.0) | red crosses on the rival towers, the VICTOIRE title with no support, the flat score disc, the reward strip |
| M | Canal Mirabelle's shop (`boutique`) | 7.40 (reals 9.0) | the blurred map behind, the bundle's three floating items, the coin packs' coins, the price buttons |
| S | Caravane Safran's reels with its NEW logo (`reels_base`) | 5.48 (reals 8.0 / 8.2) | the empty violet backdrop with blurred orange walls, the win highlight, the BONUS camel |

`dataset/subjects.md` lists, per subject, EVERY picture the screen draws that you may edit (`asset`), its size, its role,
the other screens that draw it, and the real cut-outs of the same role you may send as references. Much of a screen is
drawn by CODE (plates, slabs, buttons, bars, crosses, discs, the shop wall, the win line): those are not assets and no
edit reaches them; read `dataset/subjects.md` to know which piece comes from which picture. Example: R's two player plates
and its reward strip take their material from ONE picture, `panneau_cadre`; S's backdrop is `bg_base`.

## Artifact: `artifacts/edit.json`

`{"name": "...", "subject": "C", "asset": "<asset id>", "steps": [ ... ], "final": "<layer>"}`. The steps build the NEW
version of that one asset at today's canvas and size, with today's transparency; it REPLACES the version of the asset the
subject draws (`subjects.md`: some pictures are drawn by version, not by pick) in a private copy, and every screen that draws that
version follows. Optional `"version": "vN"` names another version to replace. Ops (fields in `dataset/README.md`):
load (`asset:<id>`, pictures of the same project only), crop, resize, canvas, paste, mask, adjust, text, script (PIL /
numpy / cv2 in a sandbox, 0 USD); PAID: `edit` and `inpaint` = GPT Image 2.6 « sunburst » edit ONLY (at most 3 per
candidate, about 0.19-0.25 USD each; budget 15 USD for the whole task, read from Omni's ledger), with your own layers as
references (the asset first) and up to 3 real cut-outs of the same role (`real`: keys from `dataset/subjects.md`; sent as
style references only: the door's originality gate then checks the result). Write `hypothesis.md` in the workspace root
before each candidate: the hypothesis, the evidence from the feed, what result would refute it.

## Rules the evaluator enforces BEFORE it scores (refused with the reason)

1. The asset's own checks, as the engine's asset step makes them: same size; transparency kept; the engine's build judge
   (a major build error is refused, with its fixes); the slot asset checks; no word drawn that today's picture or the
   game's title does not have.
2. The screen is composed by the ENGINE with your version as the asset's pick (0 USD, base 49's engine), and so is every
   other screen of the project that draws the asset: the engine's verdicts (logic, finish, colour) stay true where they
   are true today; the subject's words are today's; at least 0.2 % of its pixels move; no finish indicator newly out of
   the real range by more than a point.
3. Originality (owner rule): the engine's own originality judge on the composed screen, 3 runs: WORST median at most 4
   (or at most today's own level when today is already above 4).
4. Duplicate gate: the same new picture of the same asset on the same subject, already scored, is refused at once.

## Metric `rel_quality` (higher is better)

The studio's blind judge (ONE question: shipped game or generated mockup, NO reference beside the image): your screen
with three invisible twins, today's screen with its three twins, and two real screens of the kind, all under fresh random
codes in the SAME calls, 2 calls x 5 runs per file. `rel_quality` = your mean of four minus today's. When your asset is
also drawn on Airain's SHOP (the no-regression witness: a chest, a card face), the new shop and today's shop are in the
same calls: a shop loss beyond 0.3 is taken off your metric. Canal's shop is judged without its tab-bar band (on both
files). The feedback also gives a DIFFERENCE ANALYST's notes (a reviewer that sees each third of your screen beside two
real screens of the kind): advice, never the score.
