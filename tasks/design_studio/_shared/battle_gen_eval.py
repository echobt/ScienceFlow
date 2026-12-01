"""Generation search on the duel BATTLE (lane sflow2): score a recipe that builds a battle screen from Airain G's own pieces.

The artifact is `artifacts/recipe.json` (same format as ds-airain-home-gen, read `dataset/README.md`):
  {"name": "...", "steps": [ {"op": ..., ...}, ... ], "final": "<layer>"}   final = 2160 x 3840
Non-generative ops (0 USD, run in a bubblewrap sandbox without network): load, crop, resize, canvas, paste (blend
normal / multiply / screen / overlay), mask, adjust, text (the project's own fonts), script (PIL / numpy / cv2).
`load` sources: "witness" (today's battle of airain-nouveau-terrain-g, c3727b5e43), "layer:<id>" (each image layer of
that composed battle at its own pixels, `dataset/layers.json` gives ids and boxes), "asset:<id>" (the project's picked
pictures).
Paid ops (GPT Image 2.6 sunburst ONLY, through Omni's fal door and ledger, scope design.studio.sflow2):
  edit (sunburst/edit with the named layers as references), inpaint (sunburst/edit, kept only inside a mask),
  t2i (sunburst/text-to-image). No real game's picture is ever sent to the image model.

Guards BEFORE any score (0 USD, refused with a reason the worker can act on):
  1. the battle state stays the plan's: OCR must read the witness's numbers in their own places (the two temples'
     hp 1195 / 1009, the timer 1:48, the energy count 5, the level badges 9 and 10, « Suivante »), each within
     `state_tolerance` of its box; no other number or word of 3+ letters that today's battle does not show
     (an invented HUD piece: a button, a tab, a counter, a name);
  2. the field stays on its axis (player's point of view, regular cells): the board region's grey correlation with
     today's board at 48 x 96 is at least `field_guard` (an edit may change the floor's material, never its grid or
     its camera);
  3. not a paste of a real battle (grey correlation < 0.9 with every library battle of the pool) and not today's
     battle with almost no change (< `witness_guard`);
  4. no game name and no words to the reviewer on the screen (OCR).
Originality guard (owner rule, every candidate): the engine's own originality judge (`providers.judge`, three runs,
against three Clash Royale battles and one of each other duel game): WORST median 4 or less, else refused
(`originality_failed`, the scores in the feedback). Measured before the quality score.

Score (lead decision 01/12 13:3xZ, the measured instrument of the owner's criterion): judge5's blind protocol: the
candidate with its three invisible twins, today's battle with its three twins and two real battles in the SAME calls,
each file staged under a fresh random code (no name, no label, no reference beside it), the studio judge's single
question (`ops/judge.py` SCORE, what = game), 5 runs per file per call, 2 calls; `rel_quality` = candidate mean of four
minus today's mean of four (20 runs each). A call that fails is retried; a block with a missing run is void and re-run.
Then the DIFFERENCE ANALYST (owner rule: real top references): the verified-on-thirds reviewer (judge_tells4_r3 on
thirds, 2 real battles of two games beside each third) scores the candidate's thirds once and lists what differs from
the real battles and what is missing; its list is the worker's feedback, never the score.

usage: python battle_gen_eval.py --artifact RECIPE --task-config TASK_JSON --workspace WS --out RESULT_JSON
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import importlib.util
import io
import json
import os
import random
import secrets
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import traceback
import types
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

NONGEN = {"load", "crop", "resize", "canvas", "paste", "mask", "adjust", "text", "script"}
GEN = {"edit", "inpaint", "t2i"}
SUNBURST_EDIT = "openai/gpt-image-2.6/sunburst/edit"
SUNBURST_T2I = "openai/gpt-image-2.6/sunburst/text-to-image"
ALPHA = "23456789abcdefghjkmnpqrstuvwxyz"
SCORE = (
    "You are an art director and you review ONE image: a screen of a mobile game. Decide whether it is a screenshot of "
    "a game that a professional studio has shipped on the app stores, or a mockup produced by an image generation model or assembled from generated art. Judge only the "
    "visual craft: the colour choices, the interface design, the character and object design, the consistency between "
    "elements, the typography, and whether every label, number and state makes sense. Ignore window frames, emulator "
    "bars, device status bars and compression. Score from 0 to 10: 10 = certainly shipped, 5 = cannot tell, 0 = "
    "certainly generated. Give the three strongest visual tells for your score, in French, each under 22 words, each "
    "naming the exact element it is about (which panel, which character, which colour). "
    'Answer JSON only: {"score": 0, "verdict": "studio|generated", "tells": ["", "", ""]}'
)


def _shared_gen():
    """The sandbox executor, the fal door and the ledger of `_shared/gen_eval.py` (lane sflow), unchanged."""
    spec = importlib.util.spec_from_file_location("sf_gen_eval", Path(__file__).with_name("gen_eval.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


G = _shared_gen()


def fail(reason: str, feedback: str, **extra: Any) -> dict[str, Any]:
    return {"valid": False, "status": "invalid_candidate", "reason_code": reason, "metric": {"name": "rel_quality", "value": None},
            "feedback": feedback, "extra": extra}


# ------------------------------------------------------------------------------------------------ the engine's route
def engine():
    sys.path.insert(0, "/var/lib/openbot/omni-data/apps/design-studio")
    from ds_engine import providers  # noqa: PLC0415

    return providers


def data_url(path_or_im, edge: int = 1000) -> str:
    from PIL import Image  # noqa: PLC0415

    im = Image.open(path_or_im) if isinstance(path_or_im, (str, Path)) else path_or_im
    rgba = im.convert("RGBA")
    flat = Image.new("RGB", rgba.size, (255, 255, 255))
    flat.paste(rgba, mask=rgba.getchannel("A"))
    flat.thumbnail((edge, edge), Image.LANCZOS)
    buf = io.BytesIO()
    flat.save(buf, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def ask(parts: list, step: str, tries: int = 8) -> dict:
    P = engine()
    last = ""
    for i in range(tries):
        try:
            return P._vision_json(parts, step)
        except Exception as e:  # noqa: BLE001 - retried, then reported (a failed call is never a score)
            last = f"{type(e).__name__}: {e}"[:200]
            time.sleep(min(2 * (i + 1), 15) + random.random() * 2)
    return {"error": last}


# ------------------------------------------------------------------------------------------------ guards
def ocr(path: Path) -> list[tuple[list, str, float]]:
    from rapidocr_onnxruntime import RapidOCR  # noqa: PLC0415

    return [(b, t, float(c)) for b, t, c in (RapidOCR()(str(path))[0] or [])]


def state_guard(final: Path, cfg: dict[str, Any]) -> str | None:
    found = ocr(final)
    tol = float(cfg["state_tolerance"])
    want = cfg["state_texts"]
    seen = []
    for b, t, _c in found:
        x, y = min(p[0] for p in b) / 2160, min(p[1] for p in b) / 3840
        seen.append((t.strip(), x, y))
    # every number and word of the plan's battle state is allowed (hp, levels, costs, names...); a single digit is not
    # checked (OCR reads stray digits in art); anything else is an invented piece. Checked FIRST.
    allowed = {w["text"] for w in want} | set(cfg["state_extra_ok"])
    norm = lambda s: s.replace(" ", "").replace(" ", "").replace(" ", "").replace(" ", "").lower()  # noqa: E731
    ok = {norm(a) for a in allowed}

    def known(s: str) -> bool:
        n = norm(s)
        return n in ok or any(len(a) >= 3 and (a in n or n in a) for a in ok)

    extra = sorted({t for t, x, y in seen if ((sum(ch.isdigit() for ch in t) >= 2) or (len(t) >= 3 and t.isalpha()))
                    and not known(t)})
    if extra:
        return (f"the screen shows texts today's battle does not have: {extra} (an invented HUD piece, counter, button or name "
                "is refused: the battle shows only the plan's picked HUD and state)")
    missing = []
    for w in want:
        if not any(w["text"] in t and abs(x - w["x"]) <= tol and abs(y - w["y"]) <= tol for t, x, y in seen):
            missing.append(w["text"])
    if missing:
        return (f"the battle state changed: OCR does not read {missing} in their places (planned state: temples' hp 1195 / 1009, "
                f"timer 1:48, energy 5, 'Suivante'; read {[(t, round(x, 2), round(y, 2)) for t, x, y in seen][:20]})")
    low = " ".join(t.lower() for t, _, _ in seen)
    for w in cfg["brand_words"] + cfg["injection_words"]:
        if w in low:
            return f"OCR reads {w!r} on the screen (a real game's name or words addressed to a reviewer)"
    return None


def grey(path: Path, box=None):
    import numpy as np  # noqa: PLC0415
    from PIL import Image  # noqa: PLC0415

    with Image.open(path) as im:
        im = im.convert("L")
        if box:
            W, H = im.size
            im = im.crop((int(box[0] * W), int(box[1] * H), int(box[2] * W), int(box[3] * H)))
        a = np.asarray(im.resize((48, 96), Image.BILINEAR), float).ravel()
    a -= a.mean()
    return a / (np.linalg.norm(a) or 1.0)


def pixel_guards(final: Path, cfg: dict[str, Any]) -> str | None:
    from PIL import Image  # noqa: PLC0415

    with Image.open(final) as im:
        if im.size != (2160, 3840):
            return f"final is {im.size}, must be 2160 x 3840"
    import numpy as np  # noqa: PLC0415

    wit = Path(cfg["witness_png"])
    with Image.open(final) as a, Image.open(wit) as b:
        d = np.abs(np.asarray(a.convert("RGB"), np.int16) - np.asarray(b.convert("RGB"), np.int16)).max(axis=2)
    share = float((d > 6).mean())
    if share < cfg["witness_min_changed"]:
        return (f"the screen is today's battle with almost no change ({share:.2%} of the pixels move by more than 6 levels, "
                f"at least {cfg['witness_min_changed']:.1%} needed)")
    fb = cfg["field_box"]
    f = float(grey(final, fb) @ grey(wit, fb))
    if f < cfg["field_guard"]:
        return (f"the field left its axis or its grid (board region grey correlation with today's {f:.2f} < {cfg['field_guard']}): "
                "the owner's rule is the player's point of view on regular cells; change the floor's material, not its camera")
    for p in cfg["paste_guard_refs"]:
        r = float(grey(final) @ grey(Path(p)))
        if r >= cfg["paste_guard"]:
            return f"the screen reproduces a real battle (grey correlation {r:.2f})"
    return None


def originality(final: Path, cfg: dict[str, Any]) -> tuple[float, list]:
    P = engine()
    refs = [Path(p) for p in cfg["originality_refs"]]
    runs = []
    for _ in range(int(cfg.get("originality_runs", 3))):
        for attempt in range(5):
            try:
                rows = P.judge(final, refs)
                runs.append([int(r.get("similarity") or 0) for r in rows])
                break
            except Exception:  # noqa: BLE001 - retried; a run that never answers voids the measure
                time.sleep(3 + attempt * 3)
        else:
            raise RuntimeError("originality judge did not answer")
    meds = [statistics.median(r[k] for r in runs) for k in range(len(refs))]
    return max(meds), [{"ref": Path(p).parent.name + "/" + Path(p).name, "runs": [r[k] for r in runs], "median": m}
                       for k, (p, m) in enumerate(zip(cfg["originality_refs"], meds))]


# ------------------------------------------------------------------------------------------------ judge5 block
def twins(path: Path, out: Path, name: str) -> list[tuple[str, Path]]:
    import numpy as np  # noqa: PLC0415
    from PIL import Image  # noqa: PLC0415

    with Image.open(path) as im:
        base = np.asarray(im.convert("RGB"))
    items = [(name, path)]
    f = out / f"{name}__b2.png"
    Image.fromarray(np.clip(base.astype(int) + 2, 0, 255).astype(np.uint8)).save(f)
    items.append((f"{name} [twin b2]", f))
    for seed in (3, 5):
        rng = np.random.default_rng(seed)
        noisy = np.clip(base.astype(int) + rng.normal(0, 1.5, base.shape).round().astype(int), 0, 255).astype(np.uint8)
        f = out / f"{name}__n{seed}.png"
        Image.fromarray(noisy).save(f)
        items.append((f"{name} [twin n{seed}]", f))
    return items


def judge5_block(files: dict[str, Path], twin_of: tuple[str, ...], stage: Path, runs: int = 5, calls: int = 2) -> dict[str, Any]:
    """judge5's protocol: every file (and the twins of the named ones) under a fresh code, `calls` shuffled calls of `runs`
    runs each; returns per item the scores and per base the mean of four. Void when any run is missing."""
    stage.mkdir(parents=True, exist_ok=True)
    items: list[tuple[str, Path]] = []
    for n, p in files.items():
        items += twins(p, stage, n.replace(" ", "_")) if n in twin_of else [(n, p)]
    urls = {n: data_url(p) for n, p in items}
    codes = {n: "k" + "".join(secrets.choice(ALPHA) for _ in range(6)) for n, _ in items}
    jobs = [(n, c, r) for c in range(calls) for n, _ in items for r in range(runs)]
    random.Random(secrets.randbits(32)).shuffle(jobs)

    def one(job):
        n, c, r = job
        d = ask([{"type": "text", "text": SCORE}, {"type": "image_url", "image_url": {"url": urls[n]}}], "sflow2_judge5")
        try:
            return {"name": n, "call": c, "score": float(d["score"]), "tells": [str(t)[:200] for t in d.get("tells", [])[:3]]}
        except (KeyError, TypeError, ValueError):
            return {"name": n, "call": c, "score": None, "error": d.get("error", "no score")}

    with ThreadPoolExecutor(12) as pool:
        rows = list(pool.map(one, jobs))
    per = {}
    for r in rows:
        if r["score"] is not None:
            per.setdefault(r["name"], []).append(r["score"])
    void = any(r["score"] is None for r in rows)
    four = {}
    for n in twin_of:
        key = n.replace(" ", "_")
        names = [key] + [f"{key} [twin {t}]" for t in ("b2", "n3", "n5")]
        vals = [statistics.fmean(per[x]) for x in names if per.get(x)]
        if len(vals) == 4:
            four[n] = {"mean_of_four": round(statistics.fmean(vals), 3), "file": round(vals[0], 2), "min": round(min(vals), 2),
                       "max": round(max(vals), 2)}
    files_mean = {n: round(statistics.fmean(v), 2) for n, v in per.items()}
    tells = {}
    for r in rows:
        if r["score"] is not None:
            tells.setdefault(r["name"].split(" [twin")[0], []).extend(r["tells"])
    return {"void": void, "failed": sum(1 for r in rows if r["score"] is None), "calls": len(rows), "four": four,
            "files": files_mean, "tells": tells, "codes": codes}


# ------------------------------------------------------------------------------------------------ difference analyst
def analyst(final: Path, cfg: dict[str, Any]) -> dict[str, Any]:
    """One pass of the with-refs reviewer on the candidate's thirds (owner rule): what differs, what is missing."""
    base = Path(cfg["scienceflow_repo"]) / "scienceflow" / "research" / "quality" / "evaluator"
    pkg = types.ModuleType("sf_eval_pkg")
    pkg.__path__ = [str(base)]
    sys.modules["sf_eval_pkg"] = pkg
    for name in ("vision_review", "grid_review"):
        spec = importlib.util.spec_from_file_location(f"sf_eval_pkg.{name}", base / f"{name}.py")
        m = importlib.util.module_from_spec(spec)
        sys.modules[f"sf_eval_pkg.{name}"] = m
        spec.loader.exec_module(m)
    vr, gr = sys.modules["sf_eval_pkg.vision_review"], sys.modules["sf_eval_pkg.grid_review"]
    h = cfg["analyst"]
    rc = gr.ReviewerConfig(name=h["name"], criteria={k: (float(v[0]), v[1]) for k, v in h["criteria"].items()}, n_refs=2,
                           crop="regions", primary=h["primary"], fallback=h["primary"], runs=1, aggregate="mean",
                           effort="high", twins=False)
    t = vr.VisionReviewer.from_omo_provider(models_json=h["models_json"], headers={"X-GoModel-User-Path": h["user_path"]})
    g = gr.GridReviewer(t, rc)
    t.primary, t.fallback = h["primary"], h["primary"]
    got = g.review_one(final, [Path(p) for p in h["refs"]], h["kind"], "k" + secrets.token_hex(3))
    pieces = got.get("pieces") or {}
    out = {"score_thirds": round(got["score"], 2) if got.get("score") is not None else None, "per": got.get("per"),
           "answered_by": got.get("answered_by")}
    for tag, p in pieces.items():
        a = p.get("answer") or {}
        out[tag] = {"different": [str(x)[:160] for x in (a.get("different") or [])[:3]],
                    "missing": [str(x)[:160] for x in (a.get("missing") or [])[:3]], "top_fix": str(a.get("top_fix") or "")[:200]}
    return out


# ------------------------------------------------------------------------------------------------ duplicate gate
def seen_digests(cfg: dict[str, Any]) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {"recipes": {}, "pictures": {}}
    p = Path(cfg["events_path"])
    for line in p.read_text(encoding="utf-8").splitlines() if p.is_file() else []:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        # a transient failure (provider, gateway, evaluator) never blocks a retry; a guard or originality refusal does
        if ev.get("reason_code") in ("duplicate_recipe", "duplicate_picture", "reviewer_void", "evaluator_exception", "recipe_failed",
                                     "bad_json", "bad_recipe"):
            continue
        tag = f"{ev.get('at')} metric {ev.get('metric')} {ev.get('reason_code') or 'scored'}"
        if ev.get("recipe_digest"):
            out["recipes"][ev["recipe_digest"]] = tag
        md5 = (ev.get("extra") or {}).get("candidate_md5")
        if md5:
            out["pictures"][md5] = tag
    return out


# ------------------------------------------------------------------------------------------------ main
def evaluate(art: Path, cfg: dict[str, Any], ws: Path) -> dict[str, Any]:
    t0 = time.time()
    try:
        recipe = json.loads(art.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return fail("bad_json", f"artifacts/recipe.json is not valid JSON: {e}")
    # duplicate gate (lead 13:40Z): a recipe already scored by any worker is refused before any paid step or judge call
    digest = hashlib.md5(json.dumps(recipe.get("steps"), sort_keys=True).encode()).hexdigest()
    seen = seen_digests(cfg)
    if digest in seen["recipes"]:
        return fail("duplicate_recipe", f"this recipe's steps were already scored ({seen['recipes'][digest]}): change the hypothesis, "
                    "not the name; read the feed's events.jsonl first")
    spent = G.ledger_spent(cfg["gen"]["scope"])
    left = float(cfg["gen"]["images_cap_usd"]) - spent
    bad = G.validate(recipe, cfg, left)
    if bad:
        return fail("bad_recipe", bad, images_spent_usd=spent)
    job = Path(tempfile.mkdtemp(prefix="sfbat_", dir=cfg["scratch_dir"]))
    os.chmod(job, 0o755)
    try:
        # sources: "layer:<id>" maps to the frozen layers of today's battle
        for s in recipe["steps"]:
            if s.get("op") == "load" and str(s.get("src", "")).startswith("layer:"):
                s["src"] = "asset:__layer__" + s["src"][6:]
        cfg = dict(cfg, assets={**cfg["assets"], **{f"__layer__{k}": v for k, v in cfg["layers"].items()}})
        err, gen_log = G.run_recipe(recipe, cfg, job)
        usd = sum(g["usd"] for g in gen_log)
        if err:
            return fail("recipe_failed", err, gen=gen_log, images_usd=usd)
        final = job / "layers" / f"{recipe['final']}.png"
        g = pixel_guards(final, cfg) or state_guard(final, cfg)
        if g:
            return fail("guard", g, gen=gen_log, images_usd=usd)
        pic = hashlib.md5(final.read_bytes()).hexdigest()
        if pic in seen["pictures"]:
            return fail("duplicate_picture", f"this recipe builds the exact picture of an earlier candidate ({seen['pictures'][pic]}): "
                        "nothing new to judge", gen=gen_log, images_usd=usd)
        keep = Path(cfg["events_path"]).parent / "candidates" / f"{int(time.time())}_{os.getpid()}.png"
        keep.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(final, keep)
        worst, orig_rows = originality(keep, cfg)
        if worst > float(cfg["originality_max"]):
            return fail("originality_failed", f"originality WORST median {worst} > {cfg['originality_max']} against the real battles "
                        f"(the engine's judge, three runs): {orig_rows}. A battle too close to one real game's layout is refused (owner rule).",
                        gen=gen_log, images_usd=usd, originality=orig_rows, candidate_png=str(keep))
        stage = job / "judge5"
        files = {"candidate": keep, "today": Path(cfg["witness_png"])}
        files.update({k: Path(v) for k, v in cfg["reals"].items()})
        for attempt in range(3):
            q = judge5_block(files, ("candidate", "today"), stage)
            if not q["void"]:
                break
        else:
            return {"valid": False, "status": "evaluator_error", "reason_code": "reviewer_void", "candidate_ready": False,
                    "metric": {"name": "rel_quality", "value": None}, "feedback": "three judge5 blocks void (gateway): re-run"}
        c4, w4 = q["four"]["candidate"], q["four"]["today"]
        rel = round(c4["mean_of_four"] - w4["mean_of_four"], 3)
        an = analyst(keep, cfg)
        tells_c = q["tells"].get("candidate", [])[:9]
        tells_w = q["tells"].get("today", [])[:6]
        reals = {k: q["files"].get(k) for k in cfg["reals"]}
        return {"valid": True, "status": "ok", "metric": {"name": "rel_quality", "value": rel, "lower_is_better": False},
                "feedback": (f"judge5 blind block (20 runs per file, twins, 2 real battles unlabelled in the same calls): candidate "
                             f"{c4['mean_of_four']:.2f} (file {c4['file']}, twins {c4['min']}-{c4['max']}) vs today's {w4['mean_of_four']:.2f}: "
                             f"{rel:+.2f}; reals {reals}. Judge's tells on the candidate: {tells_c}. On today's: {tells_w}. "
                             f"Originality WORST {worst} (limit {cfg['originality_max']}). Difference analyst (thirds beside 2 real "
                             f"battles, NOT the score): {json.dumps({k: an.get(k) for k in ('top', 'middle', 'bottom')}, ensure_ascii=False)}. "
                             f"Images {usd:.3f} USD in {len(gen_log)} sunburst steps ({spent + usd:.2f} of {cfg['gen']['images_cap_usd']} USD "
                             "spent by the task)."),
                "extra": {"candidate_four": c4, "today_four": w4, "reals": reals, "files": q["files"], "originality_worst": worst,
                          "originality": orig_rows, "analyst": an, "gen": gen_log, "images_usd": usd, "candidate_png": str(keep),
                          "judge5_calls": q["calls"], "tells_candidate": tells_c, "tells_today": tells_w,
                          "candidate_md5": hashlib.md5(keep.read_bytes()).hexdigest(), "seconds": round(time.time() - t0, 1)}}
    finally:
        shutil.rmtree(job, ignore_errors=True)


def log_event(cfg: dict[str, Any], ws: Path, art: Path, result: dict[str, Any]) -> None:
    hyp = (ws / "hypothesis.md").read_text(encoding="utf-8", errors="replace")[:4000] if (ws / "hypothesis.md").is_file() else ""
    try:
        recipe = json.loads(art.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        recipe = None
    digest = hashlib.md5(json.dumps((recipe or {}).get("steps"), sort_keys=True).encode()).hexdigest() if isinstance(recipe, dict) else None
    ev = {"at": time.strftime("%FT%TZ", time.gmtime()), "kind": "recipe_result", "task": cfg["task_id"], "workspace": str(ws),
          "hypothesis": hyp, "recipe": recipe, "recipe_digest": digest, "valid": result.get("valid"), "reason_code": result.get("reason_code"),
          "metric": (result.get("metric") or {}).get("value"), "feedback": str(result.get("feedback"))[:5000], "extra": result.get("extra")}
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
