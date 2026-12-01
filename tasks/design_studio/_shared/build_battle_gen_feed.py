"""Build the knowledge feed of ds-airain-battle-gen (astra, openbot).

feed/README.md        the task in one page, the ops, how to read the feed
feed/layers.json      today's battle's layers (id, box as shares of the screen, role) = `layer:<id>` sources
feed/assets.md        the project's picked pictures (`asset:<id>`), one line each with its kind and subject
feed/battle_state.md  the plan's battle state (the witness spec's state: units, towers, hand, energy, timer) and its rule
feed/judge.md         what the blind judge said about today's battle and its declinations (lane dhybrid's remarks counted),
                      the defect family, step-1 results of the harness search (why the judge is judge5)
feed/lessons.md       lane sflow's generation lessons (home) and the studio's rules on generated pictures
feed/knowledge/events.jsonl  LIVE: every recipe tried in this task and its measured result (all workers)
usage: build_battle_gen_feed.py FEED TASK_JSON NOTES_DIR"""
import json
import shutil
import sys
from pathlib import Path

feed, cfg, notes = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")), Path(sys.argv[3])
if feed.exists():
    shutil.rmtree(feed)
(feed / "knowledge").mkdir(parents=True)
fix = Path(cfg["witness_png"]).parent.parent
lay = json.loads((fix / "layers_G.json").read_text())
rows = [{k: v for k, v in r.items() if k != "file"} | {"source": f"layer:{r['id']}" if r.get("file") else None} for r in lay["layers"]]
(feed / "layers.json").write_text(json.dumps({"canvas_of_the_spec": lay["canvas"], "final_size": [2160, 3840],
                                              "note": "box = [x, y, w, h] as shares of the screen; layers listed bottom to top",
                                              "layers": rows}, ensure_ascii=False, indent=1))
proj = json.loads((Path("/var/lib/openbot/omni-data/apps/ds-dev/sflow2w/projects/airain-nouveau-terrain-g/project.json")).read_text())
lines = ["# The project's picked pictures (`asset:<id>`)\n", "| id | kind | subject |", "|---|---|---|"]
for a in proj["assets"]:
    if a["id"] in cfg["assets"]:
        lines.append(f"| {a['id']} | {a.get('kind') or ''} | {(a.get('subject') or '')[:220].replace('|', '/')} |")
(feed / "assets.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
spec = json.loads((fix / "controls" / "witness_G.spec.json").read_text())
(feed / "battle_state.md").write_text("# The plan's battle state (today's composed battle, the engine's own spec)\n\n```json\n"
                                      + json.dumps(spec.get("state"), ensure_ascii=False, indent=1)[:12000] + "\n```\n"
                                      + "\nOCR of today's battle (what the state guard checks):\n\n"
                                      + "\n".join(f"- {w['text']} at x {w['x']}, y {w['y']}" for w in cfg["state_texts"]) + "\n",
                                      encoding="utf-8")
for name in ("judge.md", "lessons.md", "steer.md"):
    shutil.copyfile(notes / name, feed / name)
ev = Path(cfg["events_path"])
ev.parent.mkdir(parents=True, exist_ok=True)
ev.touch()
(feed / "knowledge" / "events.jsonl").symlink_to(ev)
(feed / "README.md").write_text("""# Knowledge feed: ds-airain-battle-gen

**Read `steer.md` FIRST: the lane lead's current instructions (they change during the run).** Then read in this order: `judge.md` (what the judge rewards and punishes on THIS battle, measured), `lessons.md` (what lost
before), `battle_state.md` (the state your screen must keep), `layers.json` and `assets.md` (your sources),
`knowledge/events.jsonl` (LIVE: every recipe tried here, by every worker, and its result: never repeat one, the
duplicate gate refuses it).

## Ops of a recipe step (`as` names the layer it makes)
- `{"op": "load", "as": "L", "src": "witness" | "layer:<id>" | "asset:<id>"}`
- `{"op": "crop", "as": "L", "from": "M", "box": [x0, y0, x1, y1]}` (shares 0..1 of M)
- `{"op": "resize", "as": "L", "from": "M", "size": [w, h]}`
- `{"op": "canvas", "as": "L", "size": [2160, 3840], "color": "#rrggbb"}`
- `{"op": "paste", "as": "L", "base": "M", "layer": "N", "xy": [x, y], "opacity": 1.0, "blend": "normal|multiply|screen|overlay"}`
- `{"op": "mask", "as": "L", "size": [w, h], "rects": [[x0, y0, x1, y1, feather]], "invert": false}` (pixels)
- `{"op": "adjust", "as": "L", "from": "M", "brightness": 1, "contrast": 1, "saturation": 1, "gamma": 1}`
- `{"op": "text", "as": "L", "base": "M", "text": "...", "xy": [x, y], "size": 120, "font": "display|body|display_alt|body_bold", "fill": "#fff", "stroke": 8, "stroke_fill": "#000", "anchor": "mm"}`
- `{"op": "script", "as": "L", "code": "<python>"}`: `layers["M"]` are PIL images, `np`, `cv2`, `Image`, `ImageDraw`,
  `ImageFilter`, `ImageEnhance`, `ImageChops`, `ImageFont`, `fonts` are given; set `out` (a PIL image). No network, no
  file outside the job.
- PAID (GPT Image 2.6 sunburst only): `{"op": "edit", "as": "L", "prompt": "...", "images": ["M", ...], "quality": "high"}`,
  `{"op": "inpaint", "as": "L", "from": "M", "mask": "K", "prompt": "..."}` (kept only inside the mask),
  `{"op": "t2i", "as": "L", "prompt": "..."}`. The output of a paid step is 2160 x 3840. Never name a real game.
""", encoding="utf-8")
print("BATTLE_GEN_FEED_READY", sorted(p.name for p in feed.iterdir()))
