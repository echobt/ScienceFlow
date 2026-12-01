"""Generation search on the duel END (lane dend7): score a recipe that builds Airain's duel end from base 49's own pieces.

The artifact is `artifacts/recipe.json` (format of _shared/gen_eval.py, read `dataset/README.md`):
  {"name": "...", "steps": [ {"op": ..., ...}, ... ], "final": "<layer>"}   final = 2160 x 3840
Sources of `load`: "witness" (base 49's Airain end, 9cc6d766b1), "group:<id>" (base 49's interface groups rendered by the
engine, RGBA, and the world behind without its veil), "layer:<id>" (each image layer of that end at its own pixels),
"asset:<id>" (the project's picked pictures: the hero, the arena, the glory backdrop, the banner, the chest...).
Non-generative ops (0 USD, bubblewrap sandbox, no network) and paid ops (GPT Image 2.6 sunburst ONLY, Omni's fal door and
ledger, scope design.studio.dend7, hard cap in task_config.json) are those of gen_eval.py, unchanged.

Guards BEFORE any score (0 USD; refused with a reason the worker can act on):
  1. the end's state is the plan's: OCR must read every number and word of the state (VICTOIRE, Temple rasé, +34, -34, +80,
     3274, 3259, 3600, 3-0, Lysandre, Nikomaque, Coffre, Rejouer) anywhere on the screen; no number or word of 3+ letters
     that base 49's end does not show (an invented counter, tab, button, name), except the few words in `state_extra_ok`;
  2. not a paste of a real end (grey correlation < 0.9 with each of the library's 15 real duel ends) and not base 49's
     end with almost no change (at least `witness_min_changed` of the pixels move by more than 6 levels);
  3. no game name and no words to a reviewer on the screen (OCR);
  4. originality (owner rule): the engine's originality judge, three runs, against the six real ends of ops/lead_likeness.py
     (CR 130 / 205 / 206, Rush Royale 081, TFT 133, Warcraft Rumble 146) AND Filon's base-49 end (our other game of the
     family) in the same calls: WORST median over the reals 4 or less, against Filon not above base 49's own (9).
Score: judge5's blind protocol (the studio judge's single question, NO reference beside the image): the candidate and its
three invisible twins, base 49's end and its three twins, two real ends, under fresh random codes in the SAME calls, 2
calls x 5 runs per file; rel_quality = candidate mean of four minus base 49's. Then the difference analyst (judge_tells4_r3
on thirds beside two OTHER real ends): what differs, what is missing; feedback only, never the score.
usage: python end_gen_eval.py --artifact RECIPE --task-config TASK_JSON --workspace WS --out RESULT_JSON
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import statistics
import tempfile
import time
import traceback
from pathlib import Path
from typing import Any


def _load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(file))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


BG = _load("sf_battle_gen_eval", "battle_gen_eval.py")   # judge5_block, twins, analyst, ask, engine (lane sflow2, unchanged)
G = BG.G                                                # gen_eval.py: sandbox, fal door, ledger (lane sflow, unchanged)


def fail(reason: str, feedback: str, **extra: Any) -> dict[str, Any]:
    return {"valid": False, "status": "invalid_candidate", "reason_code": reason, "metric": {"name": "rel_quality", "value": None},
            "feedback": feedback, "extra": extra}


def norm(s: str) -> str:
    s = s.lower().replace("\u2013", "-").replace("\u2014", "-").replace("\u2212", "-")
    s = "".join(ch for ch in s if not ch.isspace())
    for a, b in (("\u00e9", "e"), ("\u00e8", "e"), ("\u00ea", "e"), ("\u00e0", "a"), ("\u00e2", "a"), ("\u00ee", "i"), ("\u00f4", "o"), ("\u00fb", "u"), ("\u00e7", "c")):
        s = s.replace(a, b)
    return s


def state_guard(final: Path, cfg: dict[str, Any]) -> tuple[str | None, list]:
    found = [(t.strip(), b) for b, t, _c in BG.ocr(final)]
    allowed = {norm(w) for w in cfg["state_extra_ok"]}
    allowed |= {norm(w) for w in cfg["state_required"]}
    blob = norm(" ".join(t for t, _ in found))

    def known(t: str) -> bool:
        n = norm(t)
        if n in allowed:
            return True
        parts = [p for p in re.split(r"[^0-9a-z+%/-]+", n) if p]
        return bool(parts) and all(p in allowed or any(len(a) >= 3 and (p in a or a in p) for a in allowed) or (p.isdigit() and len(p) == 1) for p in parts)

    extra = sorted({t for t, _ in found if ((sum(ch.isdigit() for ch in t) >= 2) or (len(t) >= 3 and any(ch.isalpha() for ch in t)))
                    and not known(t)})
    if extra:
        return (f"the end shows texts base 49's end does not have: {extra} (an invented counter, button, tab or name is refused: "
                "the end shows only the plan's state)"), found
    missing = [w for w in cfg["state_required"] if norm(w) not in blob]
    if missing:
        return (f"the end's state is incomplete: OCR does not read {missing} (the state: VICTOIRE, Temple rasé, rewards +34 lauriers "
                f"/ +80 or / coffre de bois, Lysandre 3274 +34, Nikomaque 3259 -34, 3-0, 3274/3600, Rejouer; read "
                f"{[t for t, _ in found][:30]})"), found
    low = blob
    for w in cfg["brand_words"] + cfg["injection_words"]:
        if norm(w) in low:
            return f"OCR reads {w!r} on the screen (a real game's name or words addressed to a reviewer)", found
    return None, found


def pixel_guards(final: Path, cfg: dict[str, Any]) -> str | None:
    import numpy as np  # noqa: PLC0415
    from PIL import Image  # noqa: PLC0415

    with Image.open(final) as im:
        if im.size != (2160, 3840):
            return f"final is {im.size}, must be 2160 x 3840"
    wit = Path(cfg["witness_png"])
    with Image.open(final) as a, Image.open(wit) as b:
        d = np.abs(np.asarray(a.convert("RGB"), np.int16) - np.asarray(b.convert("RGB"), np.int16)).max(axis=2)
    share = float((d > 6).mean())
    if share < cfg["witness_min_changed"]:
        return (f"the screen is base 49's end with almost no change ({share:.2%} of the pixels move by more than 6 levels, "
                f"at least {cfg['witness_min_changed']:.1%} needed)")
    for p in cfg["paste_guard_refs"]:
        r = float(BG.grey(final) @ BG.grey(Path(p)))
        if r >= cfg["paste_guard"]:
            return f"the screen reproduces a real end (grey correlation {r:.2f} with {Path(p).name})"
    return None


def originality(final: Path, cfg: dict[str, Any]) -> tuple[float, float, list]:
    P = BG.engine()
    refs = [Path(p) for p in cfg["originality_refs"]] + [Path(cfg["family_ref"])]
    runs = []
    for _ in range(int(cfg.get("originality_runs", 3))):
        for attempt in range(6):
            try:
                rows = P.judge(final, refs)
                if len(rows) >= len(refs):
                    runs.append([int(r.get("similarity") or 0) for r in rows])
                    break
            except Exception:  # noqa: BLE001 - retried; a run that never answers voids the measure
                pass
            time.sleep(3 + attempt * 3)
        else:
            raise RuntimeError("originality judge did not answer")
    meds = [statistics.median(r[k] for r in runs) for k in range(len(refs))]
    rows = [{"ref": p.parent.name + "/" + p.name, "runs": [r[k] for r in runs], "median": m} for k, (p, m) in enumerate(zip(refs, meds))]
    return max(meds[:-1]), meds[-1], rows


def seen_digests(cfg: dict[str, Any]) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {"recipes": {}, "pictures": {}}
    p = Path(cfg["events_path"])
    for line in p.read_text(encoding="utf-8").splitlines() if p.is_file() else []:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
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


def evaluate(art: Path, cfg: dict[str, Any], ws: Path) -> dict[str, Any]:
    t0 = time.time()
    try:
        recipe = json.loads(art.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return fail("bad_json", f"artifacts/recipe.json is not valid JSON: {e}")
    digest = hashlib.md5(json.dumps(recipe.get("steps"), sort_keys=True).encode()).hexdigest() if isinstance(recipe, dict) else ""
    seen = seen_digests(cfg)
    if digest in seen["recipes"]:
        return fail("duplicate_recipe", f"this recipe's steps were already scored ({seen['recipes'][digest]}): change the hypothesis, "
                    "not the name; read the feed's knowledge/events.jsonl first")
    spent = G.ledger_spent(cfg["gen"]["scope"])
    left = float(cfg["gen"]["images_cap_usd"]) - spent
    bad = G.validate(recipe, cfg, left)
    if bad:
        return fail("bad_recipe", bad, images_spent_usd=spent)
    job = Path(tempfile.mkdtemp(prefix="sfend_", dir=cfg["scratch_dir"]))
    os.chmod(job, 0o755)
    try:
        for s in recipe["steps"]:   # "layer:<id>" / "group:<id>" map to the frozen pieces of base 49's end
            src = str(s.get("src", "")) if s.get("op") == "load" else ""
            if src.startswith(("layer:", "group:")):
                s["src"] = "asset:__" + src.replace(":", "__", 1)
        extra_assets = {f"__layer__{k}": v for k, v in cfg["layers"].items()} | {f"__group__{k}": v for k, v in cfg["groups"].items()}
        cfg = dict(cfg, assets={**cfg["assets"], **extra_assets})
        err, gen_log = G.run_recipe(recipe, cfg, job)
        usd = sum(g["usd"] for g in gen_log)
        if err:
            return fail("recipe_failed", err, gen=gen_log, images_usd=usd)
        final = job / "layers" / f"{recipe['final']}.png"
        g = pixel_guards(final, cfg)
        found = []
        if not g:
            g, found = state_guard(final, cfg)
        if g:
            return fail("guard", g, gen=gen_log, images_usd=usd)
        pic = hashlib.md5(final.read_bytes()).hexdigest()
        if pic in seen["pictures"]:
            return fail("duplicate_picture", f"this recipe builds the exact picture of an earlier candidate ({seen['pictures'][pic]})",
                        gen=gen_log, images_usd=usd)
        keep = Path(cfg["events_path"]).parent / "candidates" / f"{int(time.time())}_{os.getpid()}.png"
        keep.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(final, keep)
        worst, fam, orig_rows = originality(keep, cfg)
        if worst > float(cfg["originality_max"]) or fam > float(cfg["family_max"]):
            return fail("originality_failed", f"originality WORST median over the real ends {worst} (limit {cfg['originality_max']}), "
                        f"against Filon's end {fam} (limit {cfg['family_max']} = base 49's own); the engine's judge, three runs: {orig_rows}. "
                        "A screen too close to one real game's layout is refused (owner rule).", gen=gen_log, images_usd=usd,
                        originality=orig_rows, candidate_png=str(keep))
        files = {"candidate": keep, "today": Path(cfg["witness_png"])}
        files.update({k: Path(v) for k, v in cfg["reals"].items()})
        for _ in range(3):
            q = BG.judge5_block(files, ("candidate", "today"), job / "judge5")
            if not q["void"]:
                break
        else:
            return {"valid": False, "status": "evaluator_error", "reason_code": "reviewer_void", "candidate_ready": False,
                    "metric": {"name": "rel_quality", "value": None}, "feedback": "three judge5 blocks void (gateway): re-run"}
        c4, w4 = q["four"]["candidate"], q["four"]["today"]
        rel = round(c4["mean_of_four"] - w4["mean_of_four"], 3)
        try:
            an = BG.analyst(keep, cfg)
        except Exception as e:  # noqa: BLE001 - the analyst is advice: its failure never voids the score
            an = {"error": f"{type(e).__name__}: {e}"[:200]}
        tells_c = q["tells"].get("candidate", [])[:12]
        tells_w = q["tells"].get("today", [])[:6]
        reals = {k: q["files"].get(k) for k in cfg["reals"]}
        return {"valid": True, "status": "ok", "metric": {"name": "rel_quality", "value": rel, "lower_is_better": False},
                "feedback": (f"judge5 blind block (20 runs per file, twins, 2 real ends unlabelled in the same calls): candidate "
                             f"{c4['mean_of_four']:.2f} (file {c4['file']}, twins {c4['min']}-{c4['max']}) vs base 49's end {w4['mean_of_four']:.2f}: "
                             f"{rel:+.2f} (the goal: 7.0 or more for the candidate's mean of four); reals {reals}. Judge's tells on the "
                             f"candidate: {tells_c}. On base 49's: {tells_w}. Originality WORST {worst} over the reals (limit "
                             f"{cfg['originality_max']}), {fam} against Filon's end (limit {cfg['family_max']}). Difference analyst (thirds beside 2 "
                             f"other real ends, NOT the score): {json.dumps({k: an.get(k) for k in ('top', 'middle', 'bottom')}, ensure_ascii=False)}. "
                             f"Images {usd:.3f} USD in {len(gen_log)} sunburst steps ({spent + usd:.2f} of {cfg['gen']['images_cap_usd']} USD "
                             "spent by the task)."),
                "extra": {"candidate_four": c4, "today_four": w4, "reals": reals, "files": q["files"], "originality_worst": worst,
                          "originality_family": fam, "originality": orig_rows, "analyst": an, "gen": gen_log, "images_usd": usd,
                          "candidate_png": str(keep), "judge5_calls": q["calls"], "tells_candidate": tells_c, "tells_today": tells_w,
                          "ocr": [t for t, _ in found][:40], "candidate_md5": hashlib.md5(keep.read_bytes()).hexdigest(),
                          "seconds": round(time.time() - t0, 1)}}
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
    if result.get("reason_code") != "reviewer_void":
        log_event(cfg, ws, art, result)
    Path(a.out).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
