"""Build the knowledge feed of ds-safran-reels-gen (astra, openbot). usage: build_slot_gen_feed.py FEED TASK_JSON NOTES_DIR"""
import json
import shutil
import sys
from pathlib import Path

feed, cfg, notes = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")), Path(sys.argv[3])
if feed.exists():
    shutil.rmtree(feed)
(feed / "knowledge").mkdir(parents=True)
st = Path(cfg["stage_dir"])
lay = json.loads((st / "layers.json").read_text())
rows = [{k: v for k, v in r.items() if k != "file"} | {"source": f"layer:{r['id']}" if r.get("file") else None} for r in lay["layers"]]
(feed / "layers.json").write_text(json.dumps({"canvas_of_the_spec": lay["canvas"], "final_size": [2160, 3840],
                                              "note": "box = [x, y, w, h] as shares of the screen; layers listed bottom to top; pixels = the picture's own size",
                                              "layers": rows, "derived": sorted(cfg["derived"])}, ensure_ascii=False, indent=1))
assets = json.loads((st / "assets.json").read_text(encoding="utf-8"))
(feed / "assets.json").write_text(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "file"} for k, v in assets.items()},
                                             ensure_ascii=False, indent=1), encoding="utf-8")
(feed / "state.md").write_text("# The reels' state (what the state guard checks)\n\n" + "\n".join(
    f"- {w['text']} at x {w['x']}, y {w['y']}" for w in cfg["state_texts"]) + "\n\nAllowed words and numbers (today's OCR + the plan): "
    + ", ".join(sorted(cfg["state_extra_ok"])) + "\n", encoding="utf-8")
for name in ("judge.md", "lessons.md", "steer.md"):
    shutil.copyfile(notes / name, feed / name)
ev = Path(cfg["events_path"])
ev.parent.mkdir(parents=True, exist_ok=True)
ev.touch()
(feed / "knowledge" / "events.jsonl").symlink_to(ev)
gc = ev.parent / "gen_cache.jsonl"
gc.touch()
(feed / "knowledge" / "gen_cache.jsonl").symlink_to(gc)
(feed / "README.md").write_text("""# Knowledge feed: ds-safran-reels-gen

**Read `steer.md` FIRST (the lane lead's current instructions; they change during the run).** Then `judge.md` (what the judge
rewards and punishes on THIS screen, measured), `lessons.md` (what won and lost before), `state.md` (what must stay),
`layers.json` and `assets.json` (your sources), `knowledge/events.jsonl` (LIVE: every recipe tried here by every worker and
its result; never repeat one) and `knowledge/gen_cache.jsonl` (LIVE: every paid picture kept, reusable at 0 USD as
`gen:<md5 prefix>`).

## Ops of a recipe step (`as` names the layer it makes)
- `{"op": "load", "as": "L", "src": "witness" | "layer:<id>" | "derived:<fg|fg_notitle|title|logo_drawn|no_title>" | "asset:<id>" | "gen:<md5 prefix>"}`
- `{"op": "crop", "as": "L", "from": "M", "box": [x0, y0, x1, y1]}` (shares 0..1 of M)
- `{"op": "resize", "as": "L", "from": "M", "size": [w, h]}`
- `{"op": "canvas", "as": "L", "size": [2160, 3840], "color": "#rrggbb"}`
- `{"op": "paste", "as": "L", "base": "M", "layer": "N", "xy": [x, y], "opacity": 1.0, "blend": "normal|multiply|screen|overlay"}`
- `{"op": "mask", "as": "L", "size": [w, h], "rects": [[x0, y0, x1, y1, feather]], "invert": false}` (pixels)
- `{"op": "adjust", "as": "L", "from": "M", "brightness": 1, "contrast": 1, "saturation": 1, "gamma": 1}`
- `{"op": "text", "as": "L", "base": "M", "text": "...", "xy": [x, y], "size": 120, "font": "display|body|display_alt|body_bold", "fill": "#fff", "stroke": 8, "stroke_fill": "#000", "anchor": "mm"}`
- `{"op": "script", "as": "L", "code": "<python>"}`: `layers["M"]` are PIL RGBA images, `np`, `cv2`, `Image`, `ImageDraw`,
  `ImageFilter`, `ImageEnhance`, `ImageChops`, `ImageFont`, `fonts` (role -> ttf path) are given; set `out` (a PIL image).
  No network, no file outside the job. This is your Photoshop: masks, blend modes, gradients, light, shadows, warps.
- PAID (GPT Image 2.6 sunburst only): `{"op": "edit", "as": "L", "prompt": "...", "images": ["M", ...], "quality": "high"}`
  (the named layers as references, 1 to 8), `{"op": "inpaint", "as": "L", "from": "M", "mask": "K", "prompt": "..."}` (the
  result kept only inside the mask), `{"op": "t2i", "as": "L", "prompt": "..."}`. Output 2160 x 3840. Never name a real game
  in a prompt; never ask for letters (the title is the owner's picked logo, pasted back by you).

## The screen's geometry (shares of 2160 x 3840)
- logo box [0.2, 0.022, 0.6, 0.105] (drawn 942 x 402 px at x 609, y 85), max-win claim [0.33, 0.134, 0.34, 0.026]
- reel frame [0.0157, 0.2532, 0.9685, 0.4503]; reel window [0.08, 0.292, 0.84, 0.378]
- control row y 0.747 to 0.853; readout strip y 0.885 to 0.945
""", encoding="utf-8")
print("SLOT_GEN_FEED_READY", sorted(p.name for p in feed.iterdir()))
