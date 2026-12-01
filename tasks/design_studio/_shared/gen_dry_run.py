"""0 USD dry run of a generation recipe: non-paid steps in the evaluator's sandbox, paid steps replaced by a grey
placeholder of the right size; writes 768 px previews of every layer. usage: gen_dry_run.py RECIPE TASK_JSON OUT_DIR"""
import importlib.util
import json
import shutil
import sys
import tempfile
from pathlib import Path

from PIL import Image

recipe = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
cfg = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
out = Path(sys.argv[3])
spec = importlib.util.spec_from_file_location("gen_eval", Path(__file__).with_name("gen_eval.py"))
ge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ge)
bad = ge.validate(recipe, cfg, left_usd=1e9)
if bad:
    print(json.dumps({"ok": False, "error": bad}))
    raise SystemExit(0)


def placeholder(step, job, _cfg, log):
    Image.new("RGBA", (2160, 3840), (128, 128, 128, 255)).save(job / "layers" / f"{step['as']}.png")
    log.append({"op": step["op"], "as": step["as"], "dry_run": "grey placeholder, 0 USD"})
    return None


ge.paid_step = placeholder
job = Path(tempfile.mkdtemp(prefix="sfdry_", dir=cfg["scratch_dir"]))
job.chmod(0o755)
try:
    err, log = ge.run_recipe(recipe, cfg, job)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    sizes = {}
    for p in sorted((job / "layers").glob("*.png")):
        with Image.open(p) as im:
            sizes[p.stem] = im.size
            th = im.convert("RGB")
            th.thumbnail((768, 768))
            th.save(out / f"{p.stem}.jpg", quality=85)
    res = {"ok": err is None, "error": err, "layers": sizes, "paid_steps_replaced": log, "previews": str(out)}
    final = job / "layers" / f"{recipe['final']}.png"
    if err is None and final.is_file():
        g = ge.guards(final, cfg)
        res["guards"] = g or "pass (paid layers are grey here: OCR and likeness may differ on the real run)"
    print(json.dumps(res, ensure_ascii=False))
finally:
    shutil.rmtree(job, ignore_errors=True)
