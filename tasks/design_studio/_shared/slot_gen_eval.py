"""Generation search on Caravane Safran's REELS with its new logo (lane dsafran): score a recipe that builds the
reels screen from the project's own pieces (layers, crops, masks, blends, fonts, code) and paid GPT Image 2.6 sunburst
steps (edit with references, inpaint a masked region, text-to-image), through Omni's fal door and ledger.

Artifact `artifacts/recipe.json` (format of ds-airain-battle-gen / lane sflow's gen_eval: load / crop / resize / canvas /
paste / mask / adjust / text / script in a no-network sandbox; edit / inpaint / t2i paid). `load` sources:
  "witness"          today's reels with the new logo (caravan-logo-sfx, 2e018074fb), 2160 x 3840
  "layer:<id>"       each image layer of that composed screen at its own pixels (dataset/layers.json: ids, boxes)
  "derived:<name>"   the same screen rendered by the engine without parts: fg (all but the backdrop, RGBA), fg_notitle
                     (all but backdrop, logo and max-win claim, RGBA), title (logo + max-win claim only, RGBA, in place),
                     no_title (opaque screen without logo and claim)
  "asset:<id>"       the project's picked pictures (dataset/assets.json)
Guards BEFORE any score (0 USD, refused with a reason the worker can act on):
  1. state: OCR reads the plan's numbers and words in their places (line win $2.00, BUY $100.00, BALANCE $978.00, BET
     $1.00, WIN $2.00), the claim MAX WIN 10,000x and the title (SAFRAN and CARAVANE) in the upper half; no other word
     or number (no new HUD element, no invented text);
  2. the picked logo is ON the screen as it is (masked grey correlation of the logo picture, any scale 0.6-1.9 and any
     place in the upper 55 %, >= logo_guard): the title is the owner's pick, never re-lettered or redrawn;
  3. the reel grid (symbols) and the HUD below the frame keep today's layout (grey correlation >= grid_guard / hud_guard);
  4. not a real screen pasted (grey correlation < paste_guard with every library reels screen), not today's screen
     with almost no change; no game name or words to a reviewer on the screen;
  5. originality: the engine's judge, 3 runs, against one reels screen of each of 8 real slot games: WORST median 4 or
     less (today 3);
  6. duplicate gate (steps or final picture already scored).
Score: judge5's blind block (the studio's single question, no reference beside the image, fresh random codes): the
candidate + 3 twins, production's reels (today's engine with today's logo, ab95e23ff0) + 3 twins, the new-logo reels
(2e018074fb) + 3 twins, two real reels unlabelled, in the SAME calls, 2 calls x 5 runs per file; `rel_quality` =
candidate mean of four MINUS production's mean of four (the goal: not under production). A block with a missing run
is void and re-run. Then the DIFFERENCE ANALYST (two real reels of other games beside the screen, a criteria grid):
its « different / missing / top fix » is feedback, never the score.
usage: python slot_gen_eval.py --artifact RECIPE --task-config TASK_JSON --workspace WS --out RESULT_JSON
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import secrets
import shutil
import sys
import tempfile
import time
import traceback
import types
from pathlib import Path
from typing import Any


def _load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(file))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


BG = _load("sf_battle_gen_eval", "battle_gen_eval.py")   # judge5_block, originality, ocr, grey, twins (unchanged)
G = BG.G                                                  # lane sflow's sandbox executor, fal door, ledger (unchanged)
_ask = BG.ask
BG.ask = lambda parts, step, tries=8: _ask(parts, "dsafran_judge5" if step == "sflow2_judge5" else step, tries)  # own cost tag


def fail(reason: str, feedback: str, **extra: Any) -> dict[str, Any]:
    return {"valid": False, "status": "invalid_candidate", "reason_code": reason, "metric": {"name": "rel_quality", "value": None},
            "feedback": feedback, "extra": extra}


def md5(p: Path) -> str:
    return hashlib.md5(Path(p).read_bytes()).hexdigest()


# ------------------------------------------------------------------------------------------------ guards
def _norm(s: str) -> str:
    return "".join(ch for ch in s if ch.isalnum() or ch in "$.,").lower()


def state_guard(final: Path, cfg: dict[str, Any]) -> str | None:
    found = BG.ocr(final)
    seen = [(t.strip(), min(p[0] for p in b) / 2160, min(p[1] for p in b) / 3840) for b, t, _c in found]
    ok = {_norm(a) for a in cfg["state_extra_ok"]}

    import re
    from difflib import SequenceMatcher

    def title_word(n: str) -> bool:   # OCR reads the engraved title unevenly (CARATANE, CARAANE): its pixels are the logo guard's
        return any(SequenceMatcher(None, n, w).ratio() >= 0.72 for w in ("caravane", "safran", "caravanesafran"))

    def known(s: str) -> bool:
        n = _norm(s)
        return (not n or n in ok or bool(re.fullmatch(r"[akqj10]+", n)) or title_word(n)
                or any(len(a) >= 3 and (a in n or n in a) for a in ok))

    extra = sorted({t for t, x, y in seen if ((sum(ch.isdigit() for ch in t) >= 2) or (len(t) >= 3 and t.isalpha())) and not known(t)})
    if extra:
        return (f"the screen shows texts today's reels do not have: {extra} (no new HUD element, button, counter, label or "
                "word: the reels show only the plan's state and the title)")
    tol = float(cfg["state_tolerance"])
    missing = [w["text"] for w in cfg["state_texts"]
               if not any(_norm(w["text"]) == _norm(t) and abs(x - w["x"]) <= tol and abs(y - w["y"]) <= tol for t, x, y in seen)]
    if missing:
        return (f"the reels' state changed: OCR does not read {missing} in their places (plan: line win $2.00, BUY $100.00, "
                f"BALANCE $978.00, BET $1.00, WIN $2.00; read {[(t, round(x, 2), round(y, 2)) for t, x, y in seen][:24]})")
    up = [(_norm(t), y) for t, x, y in seen if y < cfg["title_zone_max_y"]]
    if not any("10,000x" in t for t, _ in up):
        return "OCR does not read the claim « MAX WIN 10,000x » in the upper half of the screen (it must stay readable)"
    if not any(SequenceMatcher(None, t, "safran").ratio() >= 0.8 or "safran" in t for t, _ in up):
        return "OCR does not read « SAFRAN » in the upper half: the title must read « Caravane Safran »"
    if not any(SequenceMatcher(None, t, "caravane").ratio() >= 0.72 or "carav" in t for t, _ in up):
        return "OCR does not read « CARAVANE » in the upper half: the title must read « Caravane Safran »"
    low = " ".join(t.lower() for t, _, _ in seen)
    for w in cfg["brand_words"] + cfg["injection_words"]:
        if w in low:
            return f"OCR reads {w!r} on the screen (a real game's name or words addressed to a reviewer)"
    return None


def state_guard_simple(final: Path, t: dict[str, Any]) -> str | None:
    """The code search's state guard: the plan's numbers in their places (as on today's file) and no word today's file
    does not show."""
    import re
    from difflib import SequenceMatcher
    found = BG.ocr(final)
    seen = [(t_.strip(), min(p[0] for p in b) / 2160, min(p[1] for p in b) / 3840) for b, t_, _c in found]
    ok = {_norm(a) for a in t["ocr_ok"]}
    title = [_norm(a) for a in t["title_words"]]

    def known(s: str, y: float) -> bool:
        n = _norm(s)
        if not n or n in ok or re.fullmatch(r"[akqj10]+", n) or any(len(a) >= 3 and (a in n or n in a) for a in ok):
            return True
        # the engraved / swash title is read unevenly by OCR; in the title zone a word close to the title's own is the title
        return y < 0.27 and any(SequenceMatcher(None, n, w).ratio() >= 0.6 for w in title)
    extra = sorted({s for s, x, y in seen if ((sum(ch.isdigit() for ch in s) >= 2) or (len(s) >= 3 and s.isalpha())) and not known(s, y)})
    if extra:
        return f"the reels show texts today's reels do not have: {extra} (no new HUD element or word)"
    missing = [w["text"] for w in t["state_texts"]
               if not any(_norm(w["text"]) == _norm(s) and abs(x - w["x"]) <= 0.02 and abs(y - w["y"]) <= 0.02 for s, x, y in seen)]
    if missing:
        return f"the reels' state changed: OCR does not read {missing} in their places"
    return None


def logo_match(final: Path, cfg: dict[str, Any]) -> tuple[float, list[float]]:
    """Best masked grey correlation (TM_CCOEFF_NORMED, the logo's opaque pixels only) of the picked logo as the engine
    draws it on today's screen, at any scale between 0.6 and 1.9, anywhere in the upper part. Calibrated
    (ops/dsafran/_calib_logo2.txt): today's file 0.94, the title 1.4x larger and moved 0.97, a vignette 0.94, the top
    tinted blue 0.94, the loading with the same logo 0.86; no title 0.20, today's OLD logo 0.20, Aurora's screen 0.24."""
    import cv2
    import numpy as np
    from PIL import Image
    k = 0.5                                        # matched at half size (speed)
    with Image.open(final) as im:
        g = np.asarray(im.convert("L"), np.float32)
    H = g.shape[0]
    g = cv2.resize(g[: int(H * cfg["title_zone_max_y"])], None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    with Image.open(cfg["logo_png"]) as lo:      # the logo as the engine draws it on today's screen (derived/logo_drawn.png)
        lo = lo.convert("RGBA")
    shown_h = lo.height
    best, where = -1.0, []
    for s in np.arange(0.6, 1.91, 0.05):
        h = max(8, int(round(shown_h * s * k)))
        w = max(8, int(round(lo.width * h / lo.height)))
        if w >= g.shape[1] or h >= g.shape[0]:
            continue
        t = lo.resize((w, h), Image.LANCZOS)
        tg = np.asarray(t.convert("L"), np.float32)
        m = (np.asarray(t.getchannel("A")) > 200).astype(np.uint8)
        m = cv2.erode(m, np.ones((3, 3), np.uint8))
        if m.sum() < 200:
            continue
        r = cv2.matchTemplate(g, tg, cv2.TM_CCOEFF_NORMED, mask=m.astype(np.float32))
        r = np.nan_to_num(r, nan=-1, posinf=-1, neginf=-1)
        v = float(r.max())
        if v > best:
            yy, xx = np.unravel_index(int(r.argmax()), r.shape)
            best, where = v, [round(float(s), 2), round(xx / k / 2160, 3), round(yy / k / 3840, 3)]
    return best, where


def masked_corr(a_path: Path, b_path: Path, box: list[float], fg_path: Path) -> float:
    import numpy as np
    from PIL import Image

    def crop(p: Path, mode: str):
        with Image.open(p) as im:
            im = im.convert(mode)
            W, H = im.size
            return np.asarray(im.crop((int(box[0] * W), int(box[1] * H), int(box[2] * W), int(box[3] * H))).resize((216, 120), Image.BILINEAR), float)
    with Image.open(fg_path) as f:
        al = f.getchannel("A")
        W, H = al.size
        m = np.asarray(al.crop((int(box[0] * W), int(box[1] * H), int(box[2] * W), int(box[3] * H))).resize((216, 120), Image.BILINEAR), float) > 235
    a, b = crop(a_path, "L")[m], crop(b_path, "L")[m]
    a, b = a - a.mean(), b - b.mean()
    return float(a @ b / ((np.linalg.norm(a) * np.linalg.norm(b)) or 1.0))


def pixel_guards(final: Path, cfg: dict[str, Any]) -> str | None:
    import numpy as np
    from PIL import Image
    with Image.open(final) as im:
        if im.size != (2160, 3840):
            return f"final is {im.size}, must be 2160 x 3840"
    wit = Path(cfg["witness_png"])
    with Image.open(final) as a, Image.open(wit) as b:
        d = np.abs(np.asarray(a.convert("RGB"), np.int16) - np.asarray(b.convert("RGB"), np.int16)).max(axis=2)
    share = float((d > 6).mean())
    if share < cfg["witness_min_changed"]:
        return f"the screen is today's reels with almost no change ({share:.2%} of the pixels move by more than 6 levels)"
    for name, box, lim in (("reel grid", cfg["grid_box"], cfg["grid_guard"]), ("HUD under the frame", cfg["hud_box"], cfg["hud_guard"])):
        # measured on the screen's OWN elements only (the opaque pixels of derived:fg in the box): a new backdrop behind
        # the controls is allowed, a changed button, strip, number or symbol is not (18:4xZ: the unmasked HUD box refused
        # a backdrop change behind the controls at 0.86)
        c = masked_corr(final, wit, box, Path(cfg["derived"]["fg"]))
        if c < lim:
            return (f"the {name} changed (grey correlation with today's {c:.3f} < {lim}): the symbols, the win and the controls are "
                    "the plan's state; work on the title zone, the backdrop, the frame's top and the light")
    for p in cfg["paste_guard_refs"]:
        r = float(BG.grey(final) @ BG.grey(Path(p)))
        if r >= cfg["paste_guard"]:
            return f"the screen reproduces a real slot screen (grey correlation {r:.2f})"
    lm, where = logo_match(final, cfg)
    if lm < cfg["logo_guard"]:
        return (f"the picked logo is not on the screen as it is (best masked correlation {lm:.3f} < {cfg['logo_guard']} at scale/x/y "
                f"{where}): paste the logo back from `layer:logo` or `derived:title` AFTER any paid step; you may scale it "
                "(0.6-1.9 x), move it, light it a little, set it on a plaque, never re-letter or redraw it")
    return None


# ------------------------------------------------------------------------------------------------ difference analyst
def analyst(final: Path, cfg: dict[str, Any]) -> dict[str, Any]:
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
    rc = gr.ReviewerConfig(name=h["name"], criteria={k: (float(v[0]), v[1]) for k, v in h["criteria"].items()}, n_refs=len(h["refs"]),
                           crop="whole", primary=h["primary"], fallback=h["primary"], runs=1, aggregate="mean", effort="high", twins=False)
    t = vr.VisionReviewer.from_omo_provider(models_json=h["models_json"], headers={"X-GoModel-User-Path": h["user_path"]})
    gv = gr.GridReviewer(t, rc)
    t.primary, t.fallback = h["primary"], h["primary"]
    got = gv.review_one(final, [Path(p) for p in h["refs"]], h["kind"], "k" + secrets.token_hex(3))
    return {"grid_score": round(got["score"], 2) if got.get("score") is not None else None, "per": got.get("per"),
            "reasons": got.get("reasons"), "different": got.get("different"), "missing": got.get("missing"),
            "top_fix": got.get("top_fix"), "answered_by": got.get("answered_by"), "error": got.get("error")}


# ------------------------------------------------------------------------------------------------ main
def evaluate(art: Path, cfg: dict[str, Any], ws: Path) -> dict[str, Any]:
    t0 = time.time()
    for k, want in cfg["fixed_md5"].items():          # the inputs that score a candidate are the frozen ones
        if md5(Path(cfg["fixed_files"][k])) != want:
            return {"valid": False, "status": "evaluator_error", "reason_code": "fixed_input_changed", "candidate_ready": False,
                    "metric": {"name": "rel_quality", "value": None}, "feedback": f"frozen input {k} changed: evaluation stopped"}
    try:
        recipe = json.loads(art.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return fail("bad_json", f"artifacts/recipe.json is not valid JSON: {e}")
    digest = hashlib.md5(json.dumps(recipe.get("steps"), sort_keys=True).encode()).hexdigest() if isinstance(recipe, dict) else ""
    seen = BG.seen_digests(cfg)
    if digest in seen["recipes"]:
        return fail("duplicate_recipe", f"this recipe's steps were already scored ({seen['recipes'][digest]}): change the hypothesis")
    spent = G.ledger_spent(cfg["gen"]["scope"])
    bad = G.validate(recipe, cfg, float(cfg["gen"]["images_cap_usd"]) - spent)
    if bad:
        return fail("bad_recipe", bad, images_spent_usd=spent)
    job = Path(tempfile.mkdtemp(prefix="sfsaf_", dir=cfg["scratch_dir"]))
    os.chmod(job, 0o755)
    try:
        cache = Path(cfg["events_path"]).parent / "gen_cache"
        gens = {}
        for s in recipe["steps"]:
            if s.get("op") == "load":
                src = str(s.get("src", ""))
                if src.startswith("layer:"):
                    s["src"] = "asset:__layer__" + src[6:]
                elif src.startswith("derived:"):
                    s["src"] = "asset:__derived__" + src[8:]
                elif src.startswith("gen:"):
                    hit = sorted(cache.glob(src[4:].strip() + "*.png")) if len(src[4:].strip()) >= 8 else []
                    if len(hit) != 1:
                        return fail("bad_recipe", f"load {src!r}: no single kept paid picture with that md5 prefix (8+ characters; the "
                                    "kept ones are listed in the feed's knowledge/gen_cache.md)")
                    gens[src[4:].strip()] = str(hit[0])
                    s["src"] = "asset:__gen__" + src[4:].strip()
        cfg = dict(cfg, assets={**cfg["assets"], **{f"__layer__{k}": v for k, v in cfg["layers"].items()},
                                **{f"__derived__{k}": v for k, v in cfg["derived"].items()},
                                **{f"__gen__{k}": v for k, v in gens.items()}})
        err, gen_log = G.run_recipe(recipe, cfg, job)
        usd = sum(g["usd"] for g in gen_log)
        cache.mkdir(parents=True, exist_ok=True)
        for g_ in gen_log:                          # every paid picture is kept: a later recipe loads it as "gen:<md5>" at 0 USD
            p_ = job / "layers" / f"{g_['as']}.png"
            if p_.is_file():
                m_ = md5(p_)
                if not (cache / f"{m_}.png").exists():
                    shutil.copyfile(p_, cache / f".{m_}.tmp")
                    os.replace(cache / f".{m_}.tmp", cache / f"{m_}.png")
                g_["kept_as"] = f"gen:{m_[:12]}"
                step_ = next((s for s in recipe["steps"] if s.get("as") == g_["as"]), {})
                with (cache.parent / "gen_cache.jsonl").open("a", encoding="utf-8") as f:
                    f.write(json.dumps({"at": time.strftime("%FT%TZ", time.gmtime()), "md5": m_, "op": g_["op"], "usd": g_["usd"],
                                        "prompt": str(step_.get("prompt", ""))[:1500], "images": step_.get("images"),
                                        "from": step_.get("from"), "mask": step_.get("mask"), "workspace": str(ws)}, ensure_ascii=False) + "\n")
        if err:
            return fail("recipe_failed", err, gen=gen_log, images_usd=usd)
        final = job / "layers" / f"{recipe['final']}.png"
        if not final.is_file():
            return fail("recipe_failed", f"the final layer {recipe['final']!r} was not written", gen=gen_log, images_usd=usd)
        from PIL import Image
        with Image.open(final) as im:
            im.convert("RGB").save(final)
        g = pixel_guards(final, cfg) or state_guard(final, cfg)
        if g:
            return fail("guard", g, gen=gen_log, images_usd=usd)
        pic = md5(final)
        if pic in seen["pictures"]:
            return fail("duplicate_picture", f"this recipe builds the exact picture of an earlier candidate ({seen['pictures'][pic]})",
                        gen=gen_log, images_usd=usd)
        keep = Path(cfg["events_path"]).parent / "candidates" / f"{int(time.time())}_{os.getpid()}.png"
        keep.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(final, keep)
        worst, orig_rows = BG.originality(keep, cfg)
        if worst > float(cfg["originality_max"]):
            return fail("originality_failed", f"originality WORST median {worst} > {cfg['originality_max']} against the real slots "
                        f"(the engine's judge, three runs): {orig_rows}", gen=gen_log, images_usd=usd, originality=orig_rows,
                        candidate_png=str(keep), candidate_md5=pic)
        files = {"candidate": keep, "production": Path(cfg["production_png"]), "newlogo": Path(cfg["witness_png"])}
        files.update({k: Path(v) for k, v in cfg["reals"].items()})
        for _ in range(3):
            q = BG.judge5_block(files, ("candidate", "production", "newlogo"), job / "judge5")
            if not q["void"]:
                break
        else:
            return {"valid": False, "status": "evaluator_error", "reason_code": "reviewer_void", "candidate_ready": False,
                    "metric": {"name": "rel_quality", "value": None}, "feedback": "three judge5 blocks void (gateway): re-run"}
        c4, p4, n4 = q["four"]["candidate"], q["four"]["production"], q["four"]["newlogo"]
        rel = round(c4["mean_of_four"] - p4["mean_of_four"], 3)
        try:
            an = analyst(keep, cfg)
        except Exception as e:  # noqa: BLE001 - the analyst is advice: its failure never voids the score
            an = {"error": f"{type(e).__name__}: {e}"[:200]}
        reals = {k: q["files"].get(k) for k in cfg["reals"]}
        tells_c = q["tells"].get("candidate", [])[:9]
        return {"valid": True, "status": "ok", "metric": {"name": "rel_quality", "value": rel, "lower_is_better": False},
                "feedback": (f"judge5 blind block (20 runs per file, twins, 2 real reels unlabelled in the same calls): candidate "
                             f"{c4['mean_of_four']:.2f} (file {c4['file']}, twins {c4['min']}-{c4['max']}) vs production's reels "
                             f"{p4['mean_of_four']:.2f} = {rel:+.2f} (the new-logo reels you start from: {n4['mean_of_four']:.2f}, "
                             f"{c4['mean_of_four'] - n4['mean_of_four']:+.2f}); reals {reals}. Judge's tells on the candidate: {tells_c}. "
                             f"On production's: {q['tells'].get('production', [])[:4]}. Originality WORST {worst} (limit "
                             f"{cfg['originality_max']}). DIFFERENCE ANALYST (two real reels beside it, criteria grid, NOT the score): "
                             f"{json.dumps({k: an.get(k) for k in ('per', 'different', 'missing', 'top_fix')}, ensure_ascii=False)[:2500]}. "
                             f"Images {usd:.3f} USD in {len(gen_log)} sunburst steps ({spent + usd:.2f} of "
                             f"{cfg['gen']['images_cap_usd']} USD spent by the task)."),
                "extra": {"candidate_four": c4, "production_four": p4, "newlogo_four": n4, "reals": reals, "files": q["files"],
                          "originality_worst": worst, "originality": orig_rows, "analyst": an, "gen": gen_log, "images_usd": usd,
                          "candidate_png": str(keep), "candidate_md5": pic, "judge5_calls": q["calls"], "tells_candidate": tells_c,
                          "seconds": round(time.time() - t0, 1)}}
    finally:
        shutil.rmtree(job, ignore_errors=True)


def log_event(cfg: dict[str, Any], ws: Path, art: Path, result: dict[str, Any]) -> None:
    hyp = ""
    for name in ("hypothesis.md", "artifacts/hypothesis.md"):
        if (ws / name).is_file():
            hyp = (ws / name).read_text(encoding="utf-8", errors="replace")[:4000]
            break
    try:
        recipe = json.loads(art.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        recipe = None
    digest = hashlib.md5(json.dumps((recipe or {}).get("steps"), sort_keys=True).encode()).hexdigest() if isinstance(recipe, dict) else None
    ev = {"at": time.strftime("%FT%TZ", time.gmtime()), "kind": "recipe_result", "task": cfg["task_id"], "workspace": str(ws),
          "hypothesis": hyp, "recipe": recipe, "recipe_digest": digest, "valid": result.get("valid"), "reason_code": result.get("reason_code"),
          "metric": (result.get("metric") or {}).get("value"), "feedback": str(result.get("feedback"))[:6000], "extra": result.get("extra")}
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
    if result.get("reason_code") not in ("reviewer_void", "fixed_input_changed"):
        log_event(cfg, ws, art, result)
    Path(a.out).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
