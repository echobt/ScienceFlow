"""0 USD dry run of a duel-END recipe (lane dend7, task ds-airain-end-gen): the evaluator's own source mapping and sandbox, paid
steps replaced by a grey placeholder, then the pixel and state guards (OCR) exactly as the evaluator runs them; no judge, no
originality, no event. Writes OUT_DIR/final.png and 768 px previews of every layer.
usage: python end_dry_run.py RECIPE TASK_JSON OUT_DIR   (run it with the engine's python, as the evaluator does)"""
import importlib.util
import json
import shutil
import sys
import tempfile
from pathlib import Path

from PIL import Image

spec = importlib.util.spec_from_file_location("end_gen_eval", Path(__file__).with_name("end_gen_eval.py"))
EG = importlib.util.module_from_spec(spec)
spec.loader.exec_module(EG)
recipe = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
cfg = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
out = Path(sys.argv[3])
bad = EG.G.validate(recipe, cfg, left_usd=1e9)
if bad:
    print(json.dumps({"ok": False, "error": bad}))
    raise SystemExit(0)


def placeholder(step, job, _cfg, log):
    Image.new("RGBA", (2160, 3840), (128, 128, 128, 255)).save(job / "layers" / f"{step['as']}.png")
    log.append({"op": step["op"], "as": step["as"], "dry_run": "grey placeholder, 0 USD"})
    return None


EG.G.paid_step = placeholder
for s in recipe["steps"]:
    src = str(s.get("src", "")) if s.get("op") == "load" else ""
    if src.startswith(("layer:", "group:")):
        s["src"] = "asset:__" + src.replace(":", "__", 1)
cfg = dict(cfg, assets={**cfg["assets"], **{f"__layer__{k}": v for k, v in cfg["layers"].items()},
                        **{f"__group__{k}": v for k, v in cfg["groups"].items()}})
job = Path(tempfile.mkdtemp(prefix="sfenddry_", dir=cfg["scratch_dir"]))
job.chmod(0o755)
try:
    err, log = EG.G.run_recipe(recipe, cfg, job)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for p in sorted((job / "layers").glob("*.png")):
        with Image.open(p) as im:
            th = im.convert("RGB")
            th.thumbnail((768, 768))
            th.save(out / f"{p.stem}.jpg", quality=85)
    res = {"ok": err is None, "error": err, "paid_steps_replaced": log, "previews": str(out)}
    final = job / "layers" / f"{recipe['final']}.png"
    if err is None and final.is_file():
        shutil.copyfile(final, out / "final.png")
        g = EG.pixel_guards(final, cfg)
        if not g:
            g, found = EG.state_guard(final, cfg)
            res["ocr"] = [t for t, _ in found]
        res["guards"] = g or "pass (paid layers are grey here: OCR may differ on the real run)"
    print(json.dumps(res, ensure_ascii=False))
finally:
    shutil.rmtree(job, ignore_errors=True)
