"""Build the knowledge feed of ds-airain-home-gen (astra, openbot).

feed/README.md                 the recipe ops (full reference) and the rules
feed/witness/today.png         today's home (the witness), feed/witness/ocr.md its texts and boxes (where things are)
feed/assets/index.md           every project picture a recipe may `load` (asset:<id> / screen:<id>), with size
feed/assets/thumbs/<id>.jpg    a 384 px thumbnail of each (to choose what to crop and recompose)
feed/refs/real_*.jpg           real hit homes (NOT the reviewer's in-call references), knowledge/real_screens.md their annotations
feed/knowledge/lanes.md, lessons.md, merge_notes.md   from the screen task's feed (what lost, what the judge punishes)
feed/knowledge/harness.md      the verification harness that scores you (criteria, weights, refs count) and why it was chosen
feed/knowledge/events.jsonl    LIVE: every recipe of this task and its measured result (both workers)
feed/tools/dry_run.sh          0 USD check of a recipe: runs its NON-paid steps, writes the layers' previews
usage: build_gen_feed.py FEED TASK_JSON SCREEN_FEED HARNESS_NOTE_MD
"""
import json
import shutil
import sys
from pathlib import Path

from PIL import Image

feed, cfg = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
screen_feed, harness_note = Path(sys.argv[3]), Path(sys.argv[4])
if feed.exists():
    shutil.rmtree(feed)
for d in ("witness", "assets/thumbs", "refs", "knowledge", "tools"):
    (feed / d).mkdir(parents=True)
shutil.copyfile(cfg["witness_png"], feed / "witness" / "today.png")
from rapidocr_onnxruntime import RapidOCR  # noqa: E402

ocr = RapidOCR()(cfg["witness_png"])[0] or []
(feed / "witness" / "ocr.md").write_text("# Today's home: texts read by OCR, with boxes (x0,y0-x1,y1 in 2160 x 3840)\n\n" + "\n".join(
    f"- {t!r} at {int(min(p[0] for p in b))},{int(min(p[1] for p in b))}-{int(max(p[0] for p in b))},{int(max(p[1] for p in b))}"
    for b, t, _ in ocr) + "\n", encoding="utf-8")
idx = ["# Project pictures a recipe may load\n", "| source | size | thumb |", "|---|---|---|"]
for kind, table in (("asset", cfg["assets"]), ("screen", cfg["screens"])):
    for k, p in sorted(table.items()):
        with Image.open(p) as im:
            size = im.size
            th = im.convert("RGB")
            th.thumbnail((384, 384))
            th.save(feed / "assets" / "thumbs" / f"{kind}_{k}.jpg", quality=80)
        idx.append(f"| `{kind}:{k}` | {size[0]} x {size[1]} | thumbs/{kind}_{k}.jpg |")
(feed / "assets" / "index.md").write_text("\n".join(idx) + "\n", encoding="utf-8")
for f in ("lanes.md", "lessons.md", "merge_notes.md", "real_screens.md"):
    shutil.copyfile(screen_feed / "knowledge" / f, feed / "knowledge" / f)
for p in sorted((screen_feed / "refs").iterdir()):
    shutil.copyfile(p, feed / "refs" / p.name)
shutil.copyfile(harness_note, feed / "knowledge" / "harness.md")
ev = Path(cfg["events_path"])
ev.parent.mkdir(parents=True, exist_ok=True)
ev.touch()
(feed / "knowledge" / "events.jsonl").symlink_to(ev)
tool = Path(cfg["scienceflow_repo"]) / "tasks" / "design_studio" / "_shared" / "gen_dry_run.py"
(feed / "tools" / "dry_run.sh").write_text(
    f"#!/bin/bash\n# 0 USD: runs the recipe's NON-paid steps (paid steps are replaced by a grey placeholder layer) in the\n"
    f"# evaluator's sandbox and writes 768 px previews of every layer to ./dry_run/. usage: bash dataset/tools/dry_run.sh artifacts/recipe.json\n"
    f"{cfg['engine_python']} {tool} \"$1\" {Path(sys.argv[2]).resolve()} \"$PWD/dry_run\"\n", encoding="utf-8")
(feed / "tools" / "dry_run.sh").chmod(0o755)
ops = Path(cfg["scienceflow_repo"]) / "tasks" / "design_studio" / "_shared" / "gen_eval.py"
doc = ops.read_text(encoding="utf-8").split('"""')[1]
(feed / "README.md").write_text(f"""# Knowledge feed: ds-airain-home-gen

Read in this order: `knowledge/lanes.md` (six lanes tried layout code on this home and lost), `knowledge/lessons.md`,
`knowledge/harness.md` (what scores you), `witness/today.png` + `witness/ocr.md`, `assets/index.md` + thumbs (what you
can load), `refs/` + `knowledge/real_screens.md` (real hit homes), `knowledge/events.jsonl` (LIVE results of this task).
Check a recipe for 0 USD with `bash dataset/tools/dry_run.sh artifacts/recipe.json` before you submit it.

## The evaluator's contract (verbatim)
{doc}
""", encoding="utf-8")
print("GEN_FEED_READY", sum(1 for p in feed.rglob("*") if p.is_file() or p.is_symlink()), "files")
