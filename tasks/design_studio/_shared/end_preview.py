"""0 USD preview of a duel-END patch (lane dend7, code task ds-airain-end): the evaluator's own contract and compose (in process,
private cache-emptied copy of the frozen seed root, every model call refused) on the THREE target ends only, no judge, no
no-harm pass, no event. Writes OUT_DIR/<project>.png and a 900 px JPEG of each, and prints the verdicts and the md5 against
base 49. usage: python end_preview.py PATCH TASK_JSON OUT_DIR   (run it with the engine's python, as the evaluator does)"""
import importlib.util
import json
import shutil
import sys
import tempfile
from pathlib import Path

from PIL import Image

spec = importlib.util.spec_from_file_location("ds_eval", Path(__file__).with_name("ds_eval.py"))
DS = importlib.util.module_from_spec(spec)
spec.loader.exec_module(DS)
patch, cfg, out = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text()), Path(sys.argv[3])
work = Path(tempfile.mkdtemp(prefix="sfecprev_", dir=cfg["scratch_dir"]))
try:
    bad, tree, changed = DS.check_contract(patch, cfg, work)
    if bad:
        print(json.dumps(bad, ensure_ascii=False))
        raise SystemExit(0)
    root = work / "root"
    DS.private_root(Path(cfg["seed_root"]), root, [t["project"] for t in cfg["targets"]])
    jobs = [{"project": t["project"], "screen": t["screen"], "out": str(work / "out" / f"t{i}")} for i, t in enumerate(cfg["targets"])]
    rows = DS.compose(work, root, jobs, cfg["engine_python"], int(cfg["compose_timeout_sec"]))
    out.mkdir(parents=True, exist_ok=True)
    for t, r in zip(cfg["targets"], rows):
        if "file" in r:
            dst = out / f"{t['project']}.png"
            shutil.copyfile(r["file"], dst)
            with Image.open(dst) as im:
                th = im.convert("RGB")
                th.thumbnail((900, 900))
                th.save(out / f"{t['project']}_900.jpg", quality=80)
            r["file"] = str(dst)
        r["same_as_base49"] = r.get("md5") == t["witness_md5"]
        print(json.dumps({k: r.get(k) for k in ("project", "md5", "same_as_base49", "logic", "finish", "colour", "problems", "finish_list",
                                                 "colour_issues", "error", "file")}, ensure_ascii=False))
    print("CHANGED", changed)
finally:
    shutil.rmtree(work, ignore_errors=True)
