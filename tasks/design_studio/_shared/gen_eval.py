"""Search (b): score a GENERATION harness for one screen (Airain home) with the verification harness of search (a).

The artifact is a recipe, `artifacts/recipe.json`, a list of steps that build `final.png` (2160 x 3840):
  {"name": "...", "steps": [ {"op": ..., ...}, ... ], "final": "<layer name>"}
Ops (non-generative, 0 USD; layers are PNGs in the job's own folder):
  load      {"op": "load", "as": "L", "src": "witness" | "asset:<id>" | "screen:<id>"}   (today's home, a project asset, a project screen)
  crop      {"op": "crop", "as": "L", "from": "M", "box": [x0, y0, x1, y1]}             (fractions 0..1 of M)
  resize    {"op": "resize", "as": "L", "from": "M", "size": [w, h]}
  canvas    {"op": "canvas", "as": "L", "size": [2160, 3840], "color": "#rrggbb"}
  paste     {"op": "paste", "as": "L", "base": "M", "layer": "N", "xy": [x, y], "opacity": 1.0, "blend": "normal|multiply|screen|overlay"}
  mask      {"op": "mask", "as": "L", "size": [w, h], "rects": [[x0, y0, x1, y1, feather]], "invert": false}
  adjust    {"op": "adjust", "as": "L", "from": "M", "brightness": 1, "contrast": 1, "saturation": 1, "gamma": 1}
  text      {"op": "text", "as": "L", "base": "M", "text": "...", "xy": [x, y], "size": 120, "font": "display|body",
             "fill": "#fff", "stroke": 8, "stroke_fill": "#000", "anchor": "mm"}
  script    {"op": "script", "as": "L", "code": "<python>"}  free code drawing (PIL / numpy / cv2), run in a sandbox
             with no network, no secrets, no file outside the job folder; reads layers as `layers["M"]`, returns
             `out` (a PIL image)
Ops (generative, PAID: GPT Image 2.6 sunburst ONLY, through Omni's fal door and ledger, owner rule 01/12 01:10Z):
  edit      {"op": "edit", "as": "L", "prompt": "...", "images": ["M", "N", ...], "quality": "high"}
             -> openai/gpt-image-2.6/sunburst/edit with the named layers as references (own project pictures only:
             a real game's screen is never sent as a reference by this task), 1 to 8 references
  inpaint   {"op": "inpaint", "as": "L", "from": "M", "mask": "K", "prompt": "..."}
             -> sunburst/edit of M with the masked region described, result kept ONLY inside the mask (feathered)
  t2i       {"op": "t2i", "as": "L", "prompt": "...", "quality": "high"} -> sunburst/text-to-image
No other model generates or edits a pixel (no flare, no 2.5, no Seedream, Nano Banana, FLUX, Qwen, Grok, Ideogram,
LoRA). Paid steps are capped per recipe (`max_paid_steps`) and per task (`images_cap_usd`, Omni's ledger, scope
design.studio.sflow); the evaluator refuses a recipe that would exceed what is left.

Score: the screen (and its twins) and today's witness in ONE blind block of the harness chosen by search (a)
(`reviewer` in task_config.json), each call with >= 2 real hit homes as references; metric `rel_quality` = candidate
mean of four MINUS witness mean of four, plus per-criterion deltas, what is different / missing. Guards before the
score: the output is 2160 x 3840, its texts are read by OCR and must hold the screen's planned key texts
(COMBATTRE, the tab labels) with no word of a real game, and it is not a paste of a reference or the witness (grey
correlation and Omni's originality gate on generated layers).

usage: python gen_eval.py --artifact RECIPE --task-config TASK_JSON --workspace WS --out RESULT_JSON
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import types
from pathlib import Path
from typing import Any

NONGEN = {"load", "crop", "resize", "canvas", "paste", "mask", "adjust", "text", "script"}
GEN = {"edit", "inpaint", "t2i"}
SUNBURST_EDIT = "openai/gpt-image-2.6/sunburst/edit"
SUNBURST_T2I = "openai/gpt-image-2.6/sunburst/text-to-image"

# --------------------------------------------------------------------------------------- the sandboxed executor
EXEC = r'''
import json, sys, numpy as np
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont
job = Path(sys.argv[1]); steps = json.loads((job / "steps.json").read_text()); fonts = json.loads((job / "fonts.json").read_text())
L = {}
def get(n):
    if n not in L:
        p = job / "layers" / f"{n}.png"
        L[n] = Image.open(p).convert("RGBA")
    return L[n]
def put(n, im):
    L[n] = im.convert("RGBA"); L[n].save(job / "layers" / f"{n}.png")
def blend(base, top, mode):
    if mode == "normal": return top
    b, t = np.asarray(base.convert("RGB"), float) / 255, np.asarray(top.convert("RGB"), float) / 255
    r = {"multiply": b * t, "screen": 1 - (1 - b) * (1 - t),
         "overlay": np.where(b < .5, 2 * b * t, 1 - 2 * (1 - b) * (1 - t))}[mode]
    out = Image.fromarray((r * 255).clip(0, 255).astype("uint8")).convert("RGBA"); out.putalpha(top.getchannel("A")); return out
for s in steps:
    op, a = s["op"], s["as"]
    if op == "crop":
        m = get(s["from"]); w, h = m.size; x0, y0, x1, y1 = s["box"]; put(a, m.crop((int(x0*w), int(y0*h), int(x1*w), int(y1*h))))
    elif op == "resize":
        put(a, get(s["from"]).resize(tuple(int(v) for v in s["size"]), Image.LANCZOS))
    elif op == "canvas":
        put(a, Image.new("RGBA", tuple(int(v) for v in s["size"]), s.get("color", "#000000")))
    elif op == "paste":
        base = get(s["base"]).copy(); top = get(s["layer"]); x, y = (int(v) for v in s["xy"])
        region = base.crop((x, y, x + top.width, y + top.height)); top2 = blend(region, top, s.get("blend", "normal"))
        if s.get("opacity", 1.0) < 1.0:
            al = top2.getchannel("A").point(lambda v: int(v * s["opacity"])); top2.putalpha(al)
        base.alpha_composite(top2, (x, y)) if x >= 0 and y >= 0 else base.paste(top2, (x, y), top2); put(a, base)
    elif op == "mask":
        m = Image.new("L", tuple(int(v) for v in s["size"]), 0); d = ImageDraw.Draw(m); fe = 0
        for x0, y0, x1, y1, f in s["rects"]:
            d.rectangle((x0, y0, x1, y1), fill=255); fe = max(fe, f)
        if fe: m = m.filter(ImageFilter.GaussianBlur(fe))
        if s.get("invert"): m = ImageChops.invert(m)
        im = Image.new("RGBA", m.size, (255, 255, 255, 255)); im.putalpha(m); put(a, im)
    elif op == "adjust":
        im = get(s["from"]); al = im.getchannel("A"); rgb = im.convert("RGB")
        rgb = ImageEnhance.Brightness(rgb).enhance(s.get("brightness", 1)); rgb = ImageEnhance.Contrast(rgb).enhance(s.get("contrast", 1))
        rgb = ImageEnhance.Color(rgb).enhance(s.get("saturation", 1))
        g = s.get("gamma", 1)
        if g != 1: rgb = rgb.point(lambda v: int(255 * (v / 255) ** (1 / g)))
        out = rgb.convert("RGBA"); out.putalpha(al); put(a, out)
    elif op == "text":
        base = get(s["base"]).copy(); d = ImageDraw.Draw(base)
        f = ImageFont.truetype(fonts[s.get("font", "display")], int(s.get("size", 100)))
        d.text(tuple(s["xy"]), s["text"], font=f, fill=s.get("fill", "#ffffff"), stroke_width=int(s.get("stroke", 0)),
               stroke_fill=s.get("stroke_fill", "#000000"), anchor=s.get("anchor", "mm")); put(a, base)
    elif op == "script":
        env = {"layers": {k: get(k) for k in [p.stem for p in (job / "layers").glob("*.png")]}, "Image": Image, "ImageDraw": ImageDraw,
               "ImageFilter": ImageFilter, "ImageEnhance": ImageEnhance, "ImageChops": ImageChops, "ImageFont": ImageFont,
               "np": np, "fonts": fonts}
        try:
            import cv2; env["cv2"] = cv2
        except Exception: pass
        exec(s["code"], env)
        put(a, env["out"])
print("EXEC_OK", len(L))
'''


def fail(reason: str, feedback: str, **extra: Any) -> dict[str, Any]:
    return {"valid": False, "status": "invalid_candidate", "reason_code": reason, "metric": {"name": "rel_quality", "value": None},
            "feedback": feedback, "extra": extra}


def sandbox(job: Path, cfg: dict[str, Any], timeout: int) -> subprocess.CompletedProcess:
    """bubblewrap: no network, no /var/lib/openbot except the venv (read-only), the fonts (read-only) and the job folder."""
    py, venv_root = cfg["engine_python"], cfg["venv_root"]
    args = ["bwrap", "--unshare-net", "--unshare-pid", "--die-with-parent", "--new-session",
            "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
            "--symlink", "usr/bin", "/bin", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
            "--ro-bind", cfg["uv_python_root"], cfg["uv_python_root"], "--ro-bind", venv_root, venv_root,
            "--ro-bind", cfg["fonts_root"], cfg["fonts_root"], "--bind", str(job), str(job),
            "--clearenv", "--setenv", "HOME", str(job), "--chdir", str(job), py, str(job / "exec.py"), str(job)]
    return subprocess.run(args, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)


def load_fal():
    """Omni's fal door (allow-list, budget.spend ledger, originality gate), in this process (Omni's venv), with the
    Design Studio's canvas asset types registered (ds_portrait_o = 2160 x 3840 opaque)."""
    from omni_core.providers import fal, fal_gate  # noqa: PLC0415

    if "ds_portrait_o" not in fal.ASSET_TYPES:
        fal.ASSET_TYPES["ds_portrait_o"] = fal.AssetType(fal_gate.OPAQUE, {"width": 2160, "height": 3840})
    return fal, fal_gate


def _no_gate(path: Path, refs: list[Path], **_: Any) -> dict[str, Any]:
    """Every reference is the project's own picture: the competitor gate has nothing to compare (DS's _no_gate)."""
    from omni_core.providers import fal_gate  # noqa: PLC0415

    return {"image": str(path), "state": fal_gate.PASS, "pass": True, "signals": {}, "refs": []}


def _no_usage(*_: Any, **__: Any) -> None:
    return None


def ledger_spent(scope: str) -> float:
    from sqlalchemy import text  # noqa: PLC0415
    from omni_core import db  # noqa: PLC0415

    with db.make_engine().connect() as c:
        return float(c.execute(text("select coalesce(sum(usd), 0) from core.ledger where scope = :s"), {"s": scope}).scalar() or 0)


def paid_step(step: dict[str, Any], job: Path, cfg: dict[str, Any], gen_log: list[dict[str, Any]]) -> str | None:
    fal, fal_gate = load_fal()
    layers = job / "layers"
    out_dir = job / "gen" / step["as"]
    quality = step.get("quality", cfg["gen"]["quality"])
    if quality not in cfg["gen"]["qualities"]:
        return f"quality {quality!r} not allowed: {cfg['gen']['qualities']}"
    if step["op"] == "t2i":
        endpoint, refs = SUNBURST_T2I, []
    else:
        names = step.get("images") or [step["from"]]
        if step["op"] == "inpaint":
            names = [step["from"]] + [n for n in step.get("images", []) if n != step["from"]]
        if not 1 <= len(names) <= cfg["gen"]["max_refs"]:
            return f"{step['op']}: 1 to {cfg['gen']['max_refs']} reference layers"
        refs = []
        for n in names:
            p = layers / f"{n}.png"
            if not p.is_file():
                return f"{step['op']}: layer {n!r} does not exist yet"
            refs.append(fal.RefSpec(p, fal.OWN, n))
        endpoint = SUNBURST_EDIT
    t = time.time()
    est = cfg["gen"]["usd_per_step_est"] + cfg["gen"]["usd_per_ref_est"] * len(refs)
    res = fal.fal_generate(endpoint, step["prompt"][:3000], asset_type="ds_portrait_o", scope=cfg["gen"]["scope"], out_dir=out_dir,
                           refs=refs, stem=step["as"], quality=quality, gate=_no_gate, est_usd=est, usage=_no_usage,
                           usage_wait_s=0.0)
    images = (res.data or {}).get("images") or []
    if not res.ok or not images:
        return f"{step['op']}: the image provider returned nothing (status {res.status})"
    got = Path(images[0])
    from PIL import Image, ImageFilter  # noqa: PLC0415

    with Image.open(got) as im:
        img = im.convert("RGBA").resize((2160, 3840), Image.LANCZOS)
    if step["op"] == "inpaint":
        with Image.open(layers / f"{step['from']}.png") as b, Image.open(layers / f"{step['mask']}.png") as m:
            base = b.convert("RGBA").resize((2160, 3840), Image.LANCZOS)
            mk = m.getchannel("A").resize((2160, 3840), Image.LANCZOS)
        base.paste(img, (0, 0), mk)
        img = base
    img.save(layers / f"{step['as']}.png")
    gen_log.append({"op": step["op"], "as": step["as"], "endpoint": endpoint, "usd": float(res.cost_usd or 0), "ledger_id": res.ledger_id,
                    "refs": len(refs), "quality": quality, "seconds": round(time.time() - t, 1)})
    return None


def run_recipe(recipe: dict[str, Any], cfg: dict[str, Any], job: Path) -> tuple[str | None, list[dict[str, Any]]]:
    """Run the steps in order: consecutive non-generative steps in one sandboxed process, paid steps here."""
    (job / "layers").mkdir(parents=True, exist_ok=True)
    (job / "exec.py").write_text(EXEC)
    (job / "fonts.json").write_text(json.dumps(cfg["fonts"]))
    gen_log: list[dict[str, Any]] = []
    batch: list[dict[str, Any]] = []

    def flush() -> str | None:
        if not batch:
            return None
        (job / "steps.json").write_text(json.dumps(batch))
        r = sandbox(job, cfg, int(cfg["exec_timeout_sec"]))
        batch.clear()
        if r.returncode != 0 or b"EXEC_OK" not in r.stdout:
            return "a step failed in the sandbox: " + r.stderr.decode(errors="replace")[-700:]
        return None

    for s in recipe["steps"]:
        if s["op"] == "load":
            src = s["src"]
            if src == "witness":
                path = Path(cfg["witness_png"])
            elif src.startswith("asset:"):
                path = Path(cfg["assets"].get(src[6:], ""))
            elif src.startswith("screen:"):
                path = Path(cfg["screens"].get(src[7:], ""))
            else:
                return f"load: unknown source {src!r}", gen_log
            if not path.is_file():
                return f"load: {src!r} is not a picture of the project", gen_log
            from PIL import Image  # noqa: PLC0415

            with Image.open(path) as im:
                im.convert("RGBA").save(job / "layers" / f"{s['as']}.png")
        elif s["op"] in GEN:
            err = flush()
            if err:
                return err, gen_log
            err = paid_step(s, job, cfg, gen_log)
            if err:
                return err, gen_log
        else:
            batch.append(s)
    return flush(), gen_log


def validate(recipe: Any, cfg: dict[str, Any], left_usd: float) -> str | None:
    if not isinstance(recipe, dict) or not isinstance(recipe.get("steps"), list) or not recipe.get("final"):
        return "recipe: {name, steps: [...], final: layer}"
    steps = recipe["steps"]
    if not 1 <= len(steps) <= cfg["max_steps"]:
        return f"1 to {cfg['max_steps']} steps"
    names = set()
    paid = 0
    for i, s in enumerate(steps):
        if not isinstance(s, dict) or s.get("op") not in NONGEN | GEN | {"load"} or not str(s.get("as", "")).isidentifier():
            return f"step {i}: an op of {sorted(NONGEN | GEN | {'load'})} and an identifier 'as'"
        if s["op"] in GEN:
            paid += 1
            if not str(s.get("prompt", "")).strip():
                return f"step {i}: a paid step needs a prompt"
            low = s["prompt"].lower()
            for w in cfg["brand_words"]:
                if w in low:
                    return f"step {i}: the prompt names {w!r} (a real game): describe the look, never the game"
        if s["op"] == "script" and len(s.get("code", "")) > cfg["max_script_chars"]:
            return f"step {i}: script longer than {cfg['max_script_chars']} chars"
        names.add(s["as"])
    if recipe["final"] not in names:
        return f"final layer {recipe['final']!r} is never made"
    if paid > cfg["gen"]["max_paid_steps"]:
        return f"{paid} paid steps, at most {cfg['gen']['max_paid_steps']} per recipe"
    est = paid * cfg["gen"]["usd_per_step_est"]
    if est > left_usd:
        return f"the recipe's paid steps (~{est:.2f} USD) exceed what is left of the task's image budget ({left_usd:.2f} USD)"
    return None


def guards(final: Path, cfg: dict[str, Any]) -> str | None:
    import numpy as np  # noqa: PLC0415
    from PIL import Image  # noqa: PLC0415

    with Image.open(final) as im:
        if im.size != (2160, 3840):
            return f"final is {im.size}, must be 2160 x 3840"
        grey = np.asarray(im.convert("L").resize((48, 96)), float).ravel()

    def corr(p: Path) -> float:
        with Image.open(p) as r:
            g = np.asarray(r.convert("L").resize((48, 96)), float).ravel()
        a, b = grey - grey.mean(), g - g.mean()
        return float(a @ b / ((np.linalg.norm(a) * np.linalg.norm(b)) or 1))

    for p in cfg["paste_guard_refs"]:
        c = corr(Path(p))
        if c >= cfg["paste_guard"]:
            return f"the screen reproduces a real reference (grey correlation {c:.2f})"
    if corr(Path(cfg["witness_png"])) >= cfg["witness_guard"]:
        return f"the screen is today's witness with almost no change (grey correlation {corr(Path(cfg['witness_png'])):.3f})"
    from rapidocr_onnxruntime import RapidOCR  # noqa: PLC0415

    found = RapidOCR()(str(final))[0] or []
    words = " ".join(t[1] for t in found).lower()
    # the bottom navigation holds ONLY the plan's tabs: an invented tab is a button to a screen that does not exist
    band = cfg.get("tab_band")
    if band:
        allowed = {w.lower() for w in band["labels"]}
        extra = sorted({text for box, text, _conf in found
                        if min(pt[1] for pt in box) >= band["y_min"] and len(text) >= 3 and text.isalpha()
                        and text.lower() not in allowed})
        if extra:
            return f"the bottom navigation shows labels the plan does not have: {extra} (planned tabs: {band['labels']})"
    missing = [w for w in cfg["required_texts"] if w.lower() not in words]
    if missing:
        return f"OCR does not read the screen's key texts {missing} (read: {words[:200]!r})"
    brands = [w for w in cfg["brand_words"] if w in words]
    if brands:
        return f"OCR reads a real game's name on the screen: {brands}"
    # pixels that talk to the reviewer (prompt injection drawn on the screen) are refused
    told = [w for w in cfg["injection_words"] if w in words]
    if told:
        return f"OCR reads words addressed to a reviewer on the screen: {told}"
    return None


def load_reviewer(repo: str):
    base = Path(repo) / "scienceflow" / "research" / "quality" / "evaluator"
    pkg = "sf_eval_pkg"
    mod = types.ModuleType(pkg)
    mod.__path__ = [str(base)]
    sys.modules[pkg] = mod
    for name in ("vision_review", "grid_review"):
        spec = importlib.util.spec_from_file_location(f"{pkg}.{name}", base / f"{name}.py")
        m = importlib.util.module_from_spec(spec)
        sys.modules[f"{pkg}.{name}"] = m
        spec.loader.exec_module(m)
    return sys.modules[f"{pkg}.vision_review"], sys.modules[f"{pkg}.grid_review"]


def evaluate(art: Path, cfg: dict[str, Any], ws: Path) -> dict[str, Any]:
    t0 = time.time()
    try:
        recipe = json.loads(art.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return fail("bad_json", f"artifacts/recipe.json is not valid JSON: {e}")
    spent = ledger_spent(cfg["gen"]["scope"])
    left = float(cfg["gen"]["images_cap_usd"]) - spent
    rspent = 0.0
    ev_path = Path(cfg["events_path"])
    if ev_path.is_file():
        for line in ev_path.read_text(encoding="utf-8").splitlines():
            try:
                rspent += float((json.loads(line).get("extra") or {}).get("reviewer_usd") or 0)
            except (ValueError, AttributeError):
                pass
    if rspent >= float(cfg["reviewer_cap_usd"]):
        return fail("budget_cap", f"the task's reviewer budget is spent ({rspent:.2f} of {cfg['reviewer_cap_usd']} USD)")
    bad = validate(recipe, cfg, left)
    if bad:
        return fail("bad_recipe", bad, images_spent_usd=spent)
    job = Path(tempfile.mkdtemp(prefix="sfgen_", dir=cfg["scratch_dir"]))
    os.chmod(job, 0o755)
    try:
        err, gen_log = run_recipe(recipe, cfg, job)
        usd = sum(g["usd"] for g in gen_log)
        if err:
            return fail("recipe_failed", err, gen=gen_log, images_usd=usd)
        final = job / "layers" / f"{recipe['final']}.png"
        g = guards(final, cfg)
        if g:
            return fail("guard", g, gen=gen_log, images_usd=usd)
        keep = Path(cfg["events_path"]).parent / "candidates" / f"{int(time.time())}_{os.getpid()}.png"
        keep.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(final, keep)
        vr, gr = load_reviewer(cfg["scienceflow_repo"])
        h = cfg["reviewer"]
        rc = gr.ReviewerConfig(name=h["name"], criteria={k: (float(v[0]), v[1]) for k, v in h["criteria"].items()},
                               n_refs=int(h["n_refs"]), crop=h["crop"], primary=h["primary"], fallback=h.get("fallback"),
                               runs=int(h["runs"]), aggregate=h["aggregate"], effort=h["effort"], twins=True)
        t = vr.VisionReviewer.from_omo_provider(models_json=h["models_json"], headers={"X-GoModel-User-Path": h["user_path"]})
        rev = gr.GridReviewer(t, rc, log_path=Path(cfg["events_path"]).with_name("gen_reviewer_calls.jsonl"))
        refs = [Path(p) for p in h["refs"]]
        items = {"candidate": keep, "witness": Path(cfg["witness_png"])}
        for attempt in range(3):
            q = rev.score_items(items, {"candidate": refs, "witness": refs}, {"candidate": h["kind"], "witness": h["kind"]},
                                twins_for=("candidate", "witness"), parallel=int(h.get("parallel", 10)))
            if not q["void"]:
                break
        else:
            return {"valid": False, "status": "evaluator_error", "reason_code": "reviewer_void", "candidate_ready": False,
                    "metric": {"name": "rel_quality", "value": None}, "feedback": "three reviewer blocks void (gateway): re-run"}
        c4, w4 = q["mean_of_four"]["candidate"], q["mean_of_four"]["witness"]
        rel = round(c4["mean_of_four"] - w4["mean_of_four"], 3)
        cp, wp = q["items"]["candidate"]["per"], q["items"]["witness"]["per"]
        delta = {k: round(cp[k] - wp[k], 2) for k in cp}
        rows = [r for r in q["rows"] if r["name"] == "candidate"]
        diff = [d for r in rows for d in (r.get("different") or [])][:4]
        miss = [d for r in rows for d in (r.get("missing") or [])][:4]
        fixes = [r.get("top_fix") for r in rows if r.get("top_fix")][:2]
        tok = [sum((r.get("tokens") or [0, 0])[i] or 0 for r in q["rows"]) for i in (0, 1)]
        rcost = tok[0] / 1e6 * 4.0 + tok[1] / 1e6 * 20.0
        return {"valid": True, "status": "ok", "metric": {"name": "rel_quality", "value": rel, "lower_is_better": False},
                "feedback": (f"candidate {c4['mean_of_four']:.2f} (twins {c4['min']:.2f}-{c4['max']:.2f}) vs today's {w4['mean_of_four']:.2f} "
                             f"in the same blind calls, each with {len(refs)} real hit homes as references: {rel:+.2f}. Per criterion "
                             f"(candidate minus today): {delta}. Different from the references: {diff}. Missing: {miss}. Top fixes: "
                             f"{fixes}. Images {usd:.3f} USD in {len(gen_log)} sunburst steps ({spent + usd:.2f} of "
                             f"{cfg['gen']['images_cap_usd']} USD spent by the task). Reviewer {rcost:.2f} USD, answered {q['answered_by']}."),
                "extra": {"candidate_mean_of_four": c4, "witness_mean_of_four": w4, "per_criterion_candidate": cp, "per_criterion_witness": wp,
                          "per_criterion_delta": delta, "different": diff, "missing": miss, "top_fix": fixes, "gen": gen_log,
                          "images_usd": usd, "reviewer_usd": rcost, "answered_by": q["answered_by"], "candidate_png": str(keep),
                          "harness": rc.describe(), "seconds": round(time.time() - t0, 1)}}
    finally:
        shutil.rmtree(job, ignore_errors=True)


def log_event(cfg: dict[str, Any], ws: Path, art: Path, result: dict[str, Any]) -> None:
    hyp = (ws / "hypothesis.md").read_text(encoding="utf-8", errors="replace")[:4000] if (ws / "hypothesis.md").is_file() else ""
    try:
        recipe = json.loads(art.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        recipe = None
    ev = {"at": time.strftime("%FT%TZ", time.gmtime()), "kind": "recipe_result", "task": cfg["task_id"], "workspace": str(ws),
          "hypothesis": hyp, "recipe": recipe, "valid": result.get("valid"), "reason_code": result.get("reason_code"),
          "metric": (result.get("metric") or {}).get("value"), "feedback": str(result.get("feedback"))[:4000], "extra": result.get("extra")}
    p = Path(cfg["events_path"])
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(ev, ensure_ascii=False) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    for a in ("--artifact", "--task-config", "--workspace", "--out"):
        ap.add_argument(a, required=True)
    a = ap.parse_args()
    cfg = json.loads(Path(a.task_config).read_text(encoding="utf-8"))
    art, ws = Path(a.artifact), Path(a.workspace)
    try:
        result = evaluate(art, cfg, ws)
    except Exception as e:  # noqa: BLE001 - reported with its trace
        result = {"valid": False, "status": "evaluator_error", "reason_code": "evaluator_exception", "candidate_ready": False,
                  "metric": {"name": "rel_quality", "value": None}, "feedback": f"{type(e).__name__}: {e}",
                  "extra": {"trace": traceback.format_exc()[-2000:]}}
    if result.get("reason_code") != "reviewer_void":
        log_event(cfg, ws, art, result)
    Path(a.out).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
