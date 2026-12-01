"""ONE asset edited at a time, judged on its screen (lane dedit3, the owner's « designer » idea, third try).

The artifact is `artifacts/edit.json`:
  {"name": "...", "subject": "C|R|M|S", "asset": "<asset id>", "steps": [ ... ], "final": "<layer>"}
`subject` is a screen of the task (C Airain's chest opening, R Airain's duel end, M Canal Mirabelle's shop, S Caravane
Safran's reels with its new logo); `asset` is one of the project's picked pictures that this screen draws (the feed lists
them: `dataset/subjects.md`). The steps build the NEW version of that one asset (same canvas, same size, same
transparency as today's picture):
  non-generative (0 USD, bubblewrap sandbox, no network): load (`asset:<id>`: a picked picture of THE SAME project),
  crop, resize, canvas, paste, mask, adjust, text, script (lane sflow's executor, unchanged);
  paid (GPT Image 2.6 SUNBURST edit only, Omni's fal door, scope `gen.scope`, at most `gen.max_paid_steps`):
  {"op": "edit", "as": L, "images": [own layers, the asset first], "real": [real cut-out keys], "prompt": "...",
   "quality": "high|xhigh"} and {"op": "inpaint", ..., "from": L, "mask": K} (kept inside the mask only). Real cut-outs
  (`real`) are sent ONLY as references of a paid step, tagged competitor_style_only, so the door's originality gate
  runs on the result (the engine's own asset gate); they are never a load source and never pixels of the asset.

Scored by (each refusal says why, the worker can act on it):
 1. the asset's own checks, as the engine's asset step makes them: same size and mode as today's picture; the door's
    gate (`block` refused); the engine's build judge (`providers.judge_build`, a major error refused with its fixes);
    the vertical's asset checks (a slot frame or symbol: its veil check); no word drawn in the asset that today's
    picture or the game's title does not have (OCR);
 2. the screen composed IN PROCESS on a private, cache-emptied copy of the frozen seed root (base 49's projects), the
    frozen base-49 engine, every paid or model call refused (the text model's one answer of Canal's shop is base 49's
    kept answer), the new version installed as the asset's pick in that copy ONLY; every screen of the project that
    draws the asset is composed too: the engine's verdicts (logic, finish, colour) stay true on each where they are
    true today; the subject's text layers are today's (same words in the same layers); at least 0.2 % of the
    subject's pixels move; no finish indicator of the subject newly out of the real range by more than a point;
 3. originality (owner rule): the engine's own check (`originality.screen`, 3 runs, the same real screens as
    production's check) on the composed subject: WORST median at most `max(4, today's)` (never more like a real screen
    than today; `criterion_ok` says whether it is 4 or less, the owner's line);
 4. score = judge5's blind block: the new subject with three invisible twins, today's subject with its twins, two real
    screens of the kind, fresh codes, 2 calls x 5 runs per file; when the asset is drawn on Airain's shop (the
    WITNESS), the new shop and today's shop with their twins are in the SAME calls. `rel_quality` = new subject mean of
    four minus today's; when the shop loses more than 0.3, the excess is taken off the metric. Canal's shop is judged
    without its tab bar band (lead 19:4xZ: an invented tab being removed by another lane), on both files alike;
 5. the difference analyst (reviewer WITH two real screens of the kind, on thirds): its notes go into the feedback,
    never into the score;
 6. duplicate gate: the same (subject, asset, new picture) already scored is refused at once.

usage: python asset_edit_eval.py --artifact EDIT_JSON --task-config TASK_JSON --workspace WS --out RESULT_JSON
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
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


G = _load("sf_gen_eval", "gen_eval.py")          # sandbox executor, ledger (lane sflow), unchanged
BG = _load("sf_battle_gen_eval", "battle_gen_eval.py")   # judge5_block, analyst (lane sflow2), unchanged
DS = _load("sf_ds_eval", "ds_eval.py")           # private_root (lane sflow), unchanged

COUNTS = ("hues", "n80")


def fail(reason: str, feedback: str, **extra: Any) -> dict[str, Any]:
    return {"valid": False, "status": "invalid_candidate", "reason_code": reason, "metric": {"name": "rel_quality", "value": None},
            "feedback": feedback, "extra": extra}


# ------------------------------------------------------------------------------------------------ the engine, in process
def engine(cfg: dict[str, Any], root: Path):
    os.environ["DS_ROOT"] = str(root)
    tree = str(Path(cfg["base_tree"]).parent)
    if tree not in sys.path:
        sys.path.insert(0, tree)
    from ds_engine import finish, library, originality, providers, store, verticals  # noqa: PLC0415
    from omni_core.providers import fal  # noqa: PLC0415
    return {"finish": finish, "library": library, "originality": originality, "providers": providers, "store": store,
            "verticals": verticals, "fal": fal}


COMPOSE = r'''
import hashlib, json, os, sys, time
from pathlib import Path
tree_parent, root, jobs_path, out_path, answers = sys.argv[1:6]
os.environ["DS_ROOT"] = root
sys.path.insert(0, tree_parent)
ANSWERS = json.loads(answers)
from ds_engine import library, providers, screenspec, store, verticals
CUR = {}
def refuse(*a, **k):
    raise RuntimeError("PAID_OR_MODEL_CALL_REFUSED by the evaluator (0 USD composes)")
def kept(text, **k):
    if CUR.get("case") in ANSWERS:
        return dict(ANSWERS[CUR["case"]])
    raise RuntimeError("MODEL_CALL_REFUSED by the evaluator: this screen has no kept answer")
providers.generate = refuse; providers.llm_json = kept; providers._vision_json = refuse
rows = []
for job in json.loads(Path(jobs_path).read_text()):
    pid, sid, dst = job["project"], job["screen"], Path(job["out"])
    CUR["case"] = f"{pid}/{sid}"
    row = {"project": pid, "screen": sid}
    t = time.time()
    try:
        p = store.load(pid)
        scr = next(s for s in p["screens"] if s["id"] == sid)
        dst.mkdir(parents=True, exist_ok=True)
        made = screenspec.make(p, scr, dst, stem="cand")
        f = Path(made["file"])
        own = getattr(verticals.of(p), "colour_check", None)
        col = own(p, scr, f) if own else library.judge_colour(f)
        texts = {l["id"]: str(l.get("text")) for l in made["spec"]["layers"] if l.get("type") == "text"}
        row.update(file=str(f), md5=hashlib.md5(f.read_bytes()).hexdigest(), seconds=round(time.time() - t, 1),
                   logic=not made["problems"], problems=made.get("problems_fr", [])[:6],
                   finish=bool((made.get("finish") or {}).get("ok")), finish_issues=((made.get("finish") or {}).get("issues") or [])[:8],
                   colour=bool(col.get("ok")), colour_issues=(col.get("issues") or [])[:4], texts=texts)
    except Exception as e:
        row.update(error=f"{type(e).__name__}: {e}"[:400])
    rows.append(row)
Path(out_path).write_text(json.dumps(rows, ensure_ascii=False))
'''


def compose(cfg: dict[str, Any], work: Path, root: Path, jobs: list[dict[str, str]], procs: int = 4) -> list[dict[str, Any]]:
    """The jobs in up to `procs` processes at once (the engine composes several screens of a project at once itself);
    rows come back in the order of `jobs`."""
    sp = root / "_compose.py"
    sp.write_text(COMPOSE)
    env = {k: v for k, v in os.environ.items() if not k.endswith(("_KEY", "_TOKEN", "_SECRET"))}
    groups = [list(range(len(jobs)))[i::procs] for i in range(min(procs, len(jobs)))]
    running = []
    for n, idx in enumerate(groups):
        jp, op = root / f"_jobs{n}.json", root / f"_rows{n}.json"
        jp.write_text(json.dumps([jobs[i] for i in idx]))
        running.append((idx, op, subprocess.Popen([cfg["engine_python"], str(sp), str(Path(cfg["base_tree"]).parent), str(root), str(jp),
                                                   str(op), json.dumps(cfg.get("answers", {}))], stdout=subprocess.PIPE,
                                                  stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, env=env, cwd=str(root))))
    rows: list[dict[str, Any] | None] = [None] * len(jobs)
    deadline = time.time() + int(cfg["compose_timeout_sec"])
    for idx, op, pr in running:
        try:
            _, err = pr.communicate(timeout=max(1, deadline - time.time()))
        except subprocess.TimeoutExpired:
            pr.kill()
            err = b"compose timeout"
        got = json.loads(op.read_text()) if op.is_file() else None
        for k, i in enumerate(idx):
            rows[i] = got[k] if got and k < len(got) else {"error": "compose process failed: " + err.decode(errors="replace")[-800:]}
    return rows


# ------------------------------------------------------------------------------------------------ guards
def words_of(path: Path) -> set[str]:
    from PIL import Image  # noqa: PLC0415
    from rapidocr_onnxruntime import RapidOCR  # noqa: PLC0415

    with Image.open(path) as im:
        rgba = im.convert("RGBA")
    flat = Image.new("RGB", rgba.size, (118, 118, 118))
    flat.paste(rgba, mask=rgba.getchannel("A"))
    flat.thumbnail((1600, 1600))
    tmp = Path(tempfile.mkstemp(suffix=".png")[1])
    flat.save(tmp)
    try:
        found = RapidOCR()(str(tmp))[0] or []
    finally:
        tmp.unlink(missing_ok=True)
    out = set()
    for _b, t, c in found:
        for w in str(t).replace("'", " ").split():
            w = "".join(ch for ch in w if ch.isalnum())
            if len(w) >= 3 and float(c) >= 0.6:
                out.add(w.lower())
    return out


def changed_share(a: Path, b: Path) -> float:
    import numpy as np  # noqa: PLC0415
    from PIL import Image  # noqa: PLC0415

    with Image.open(a) as x, Image.open(b) as y:
        p = np.asarray(x.convert("RGB"), np.int16)
        q = np.asarray(y.convert("RGB").resize(x.size), np.int16)
    return float((np.abs(p - q).max(-1) > 6).mean())


def outs(fin: dict[str, Any]) -> dict[str, float]:
    """Per zone.key: how far the indicator is out of the real range (points of %, or count units), 0 when inside."""
    res = {}
    vals = fin.get("values") or {}
    for z, v in vals.items():
        if z.endswith("_range") or not isinstance(v, dict):
            continue
        rng = vals.get(z + "_range") or {}
        for k, x in v.items():
            if k in rng:
                lo, hi = rng[k]
                d = (lo - x) if x < lo else (x - hi) if x > hi else 0.0
                res[f"{z}.{k}"] = round(d if k in COUNTS else d * 100, 2)
    return res


def judge_view(path: Path, crop: list[float] | None, out: Path) -> Path:
    if not crop:
        return path
    from PIL import Image  # noqa: PLC0415

    with Image.open(path) as im:
        w, h = im.size
        im.convert("RGB").crop((int(crop[0] * w), int(crop[1] * h), int(crop[2] * w), int(crop[3] * h))).save(out)
    return out


def seen(cfg: dict[str, Any]) -> dict[str, str]:
    out = {}
    p = Path(cfg["events_path"])
    for line in p.read_text(encoding="utf-8").splitlines() if p.is_file() else []:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        k = (ev.get("extra") or {}).get("key")
        if k and ev.get("metric") is not None:   # only a SCORED picture blocks a repeat (a guard refusal can be re-sent)
            out[k] = f"{ev.get('at')} metric {ev.get('metric')}"
    return out


# ------------------------------------------------------------------------------------------------ the asset's new version
def validate(ed: Any, cfg: dict[str, Any], left_usd: float) -> str | None:
    if not isinstance(ed, dict) or not isinstance(ed.get("steps"), list) or not ed.get("final"):
        return "edit.json: {name, subject, asset, steps: [...], final: layer}"
    sub = cfg["subjects"].get(str(ed.get("subject")))
    if sub is None:
        return f"subject must be one of {sorted(cfg['subjects'])}"
    if ed.get("asset") not in sub["assets"]:
        return f"asset {ed.get('asset')!r} is not drawn on subject {ed['subject']}: one of {sorted(sub['assets'])}"
    a = sub["assets"][ed["asset"]]
    ver = ed.get("version") or (a.get("drawn") or [a["picked"]])[0]
    if ver not in a["versions"]:
        return f"version {ver!r} of {ed['asset']} does not exist: one of {sorted(a['versions'])} (the subject draws {a.get('drawn')})"
    ed["version"] = ver
    steps = ed["steps"]
    if not 1 <= len(steps) <= cfg["max_steps"]:
        return f"1 to {cfg['max_steps']} steps"
    names, paid = set(), 0
    for i, s in enumerate(steps):
        if not isinstance(s, dict) or s.get("op") not in (G.NONGEN | {"load", "edit", "inpaint"}) or not str(s.get("as", "")).isidentifier():
            return f"step {i}: an op of {sorted(G.NONGEN | {'load', 'edit', 'inpaint'})} and an identifier 'as'"
        if s["op"] == "load":
            src_ = str(s.get("src", ""))
            if src_.startswith("kept:"):   # a picture a paid step already made for this subject and asset: reused at 0 USD
                nm = src_[5:]
                if "/" in nm or not nm.startswith(f"{ed['subject']}_{ed['asset']}_") or not (Path(cfg["events_path"]).parent / "candidates" / nm).is_file():
                    return f"step {i}: `kept:<name>` names a kept picture of THIS subject and asset (`{ed['subject']}_{ed['asset']}_<md5>.png`, see the events' feedback)"
                names.add(s["as"])
                continue
            aid_, _, v_ = src_[6:].partition("@")
            ok = src_.startswith("asset:") and aid_ in sub["project_assets"] and (not v_ or (aid_ == ed["asset"] and v_ in a["versions"]))
            if not ok:
                return (f"step {i}: load reads `asset:<id>` of THIS project (or `asset:{ed['asset']}@vN`, another version of the edited "
                        "asset); real cut-outs are references of a paid step, never pixels")
        if s["op"] in ("edit", "inpaint"):
            paid += 1
            low = str(s.get("prompt", "")).lower()
            if not low.strip():
                return f"step {i}: a paid step needs a prompt"
            for w in cfg["brand_words"]:
                if w in low:
                    return f"step {i}: the prompt names {w!r} (a real game or studio): describe the craft, never the game"
            bad = [k for k in s.get("real") or [] if k not in sub["real_cutouts"].get(ed["asset"], {})]
            if bad:
                return f"step {i}: real cut-outs {bad} are not in this asset's list ({sorted(sub['real_cutouts'].get(ed['asset'], {}))})"
            if len(s.get("images") or []) + len(s.get("real") or []) > cfg["gen"]["max_refs"]:
                return f"step {i}: at most {cfg['gen']['max_refs']} references"
        if s["op"] == "script" and len(s.get("code", "")) > cfg["max_script_chars"]:
            return f"step {i}: script longer than {cfg['max_script_chars']} chars"
        names.add(s["as"])
    if ed["final"] not in names:
        return f"final layer {ed['final']!r} is never made"
    if paid > cfg["gen"]["max_paid_steps"]:
        return f"{paid} paid steps, at most {cfg['gen']['max_paid_steps']} per candidate"
    if paid * cfg["gen"]["usd_per_step_est"] > left_usd:
        return f"the paid steps (~{paid * cfg['gen']['usd_per_step_est']:.2f} USD) exceed what is left of the image budget ({left_usd:.2f} USD)"
    return None


def paid_step(E: dict[str, Any], step: dict[str, Any], job: Path, cfg: dict[str, Any], sub: dict[str, Any], asset: dict[str, Any],
              gen_log: list[dict[str, Any]]) -> str | None:
    """One GPT Image 2.6 sunburst edit through Omni's fal door, the engine's own asset type, refs and gate."""
    from PIL import Image  # noqa: PLC0415

    P, fal = E["providers"], E["fal"]
    layers = job / "layers"
    quality = step.get("quality", cfg["gen"]["quality"])
    if quality not in cfg["gen"]["qualities"]:
        return f"quality {quality!r} not allowed: {cfg['gen']['qualities']}"
    names = list(step.get("images") or [])
    if step["op"] == "inpaint":
        names = [step["from"]] + [n for n in names if n != step["from"]]
    if not names:
        return f"{step['op']}: at least one own layer (the asset first)"
    refs = []
    (job / "refs").mkdir(exist_ok=True)
    for n in names:
        p = layers / f"{n}.png"
        if not p.is_file():
            return f"{step['op']}: layer {n!r} does not exist yet"
        r = job / "refs" / f"{n}.png"   # as the engine's make_ref: alpha kept, at most REF_EDGE_OWN wide
        with Image.open(p) as im:
            sm = im.convert("RGBA")
        sm.thumbnail((int(cfg["ref_edge_own"]), int(cfg["ref_edge_own"])), Image.LANCZOS)
        sm.save(r)
        refs.append(P.Ref(r, label=n))
    for k in step.get("real") or []:
        refs.append(P.Ref(Path(sub["real_cutouts"][asset["id"]][k]["file"]), competitor=True, label=sub["real_cutouts"][asset["id"]][k]["game"]))
    competitor = any(r.competitor for r in refs)
    transparent = bool(asset["transparent"])
    out_dir = job / "gen" / step["as"]
    out_dir.mkdir(parents=True, exist_ok=True)
    t = time.time()
    try:
        res = fal.fal_generate(cfg["edit_endpoint"], str(step["prompt"])[:3000], asset_type=f"ds_{asset['canvas']}_{'t' if transparent else 'o'}",
                               refs=[P._spec(r) for r in refs], scope=cfg["gen"]["scope"], out_dir=out_dir, stem=step["as"],
                               quality=quality, vlm=P.judge_asset if competitor else None,
                               brand_words=E["config"].BRAND_WORDS if competitor else (),
                               gate=P._asset_gate if competitor else P._no_gate,
                               est_usd=cfg["gen"]["usd_per_step_est"] + cfg["gen"]["usd_per_ref_est"] * len(refs),
                               usage=P._no_usage, usage_wait_s=0.0)
    except Exception as e:  # noqa: BLE001 - reported to the worker, nothing scored
        return f"PROVIDER: {type(e).__name__}: {str(e)[:300]}"
    images = (res.data or {}).get("images") or []
    if not res.ok or not images:
        return f"PROVIDER: the image provider returned nothing (status {res.status})"
    gate = None
    if competitor:
        gate = ((res.data.get("reports") or [{}])[0]).get("state")
    got = Path(images[0])
    with Image.open(got) as im:
        img = im.convert("RGBA").resize(tuple(asset["size"]), Image.LANCZOS)
    if step["op"] == "inpaint":
        with Image.open(layers / f"{step['from']}.png") as b, Image.open(layers / f"{step['mask']}.png") as m:
            base = b.convert("RGBA").resize(tuple(asset["size"]), Image.LANCZOS)
            mk = m.getchannel("A").resize(tuple(asset["size"]), Image.LANCZOS)
        base.paste(img, (0, 0), mk)
        img = base
    img.save(layers / f"{step['as']}.png")
    gen_log.append({"op": step["op"], "as": step["as"], "usd": float(res.cost_usd or 0), "ledger_id": res.ledger_id, "refs": len(refs),
                    "real_refs": len(step.get("real") or []), "gate": gate, "quality": quality, "seconds": round(time.time() - t, 1)})
    if gate == "block":
        return "GATE: the door's originality gate BLOCKED the result against the real cut-outs sent (too close to one of them)"
    return None


def build_asset(E: dict[str, Any], ed: dict[str, Any], cfg: dict[str, Any], sub: dict[str, Any], asset: dict[str, Any], job: Path):
    """Runs the steps (sandboxed non-generative batches, paid steps here). Returns (error, final picture, gen_log)."""
    from PIL import Image  # noqa: PLC0415

    (job / "layers").mkdir(parents=True, exist_ok=True)
    (job / "exec.py").write_text(G.EXEC)
    (job / "fonts.json").write_text(json.dumps(cfg["fonts"]))
    gen_log: list[dict[str, Any]] = []
    batch: list[dict[str, Any]] = []

    def flush() -> str | None:
        if not batch:
            return None
        (job / "steps.json").write_text(json.dumps(batch))
        r = G.sandbox(job, cfg, int(cfg["exec_timeout_sec"]))
        batch.clear()
        if r.returncode != 0 or b"EXEC_OK" not in r.stdout:
            return "a step failed in the sandbox: " + r.stderr.decode(errors="replace")[-700:]
        return None

    for s in ed["steps"]:
        if s["op"] == "load":
            if s["src"].startswith("kept:"):
                src = Path(cfg["events_path"]).parent / "candidates" / s["src"][5:]
                with Image.open(src) as im:
                    im.convert("RGBA").save(job / "layers" / f"{s['as']}.png")
                continue
            aid_, _, v_ = s["src"][6:].partition("@")
            if aid_ == asset["id"]:   # the edited asset: the version the subject draws (or the one named)
                src = asset["versions"][v_ or ed["version"]]
            else:
                src = sub["project_assets"][aid_]
            with Image.open(src) as im:
                im.convert("RGBA").save(job / "layers" / f"{s['as']}.png")
        elif s["op"] in ("edit", "inpaint"):
            err = flush() or paid_step(E, s, job, cfg, sub, asset, gen_log)
            if err:
                return err, None, gen_log
        else:
            batch.append(s)
    err = flush()
    if err:
        return err, None, gen_log
    final = job / "layers" / f"{ed['final']}.png"
    if not final.is_file():
        return f"final layer {ed['final']!r} was not written", None, gen_log
    return None, final, gen_log


def asset_checks(E: dict[str, Any], final: Path, asset: dict[str, Any], sub: dict[str, Any], cfg: dict[str, Any], project: dict[str, Any]):
    """The engine's own checks of a new asset version: size and mode, build judge, vertical checks, words. (error, checks)."""
    from PIL import Image  # noqa: PLC0415

    P, F = E["providers"], E["finish"]
    with Image.open(final) as im:
        size, mode_alpha = im.size, im.convert("RGBA").getchannel("A").getextrema()
    if list(size) != list(asset["size"]):
        return f"the new version is {size[0]} x {size[1]}, today's picture is {asset['size'][0]} x {asset['size'][1]}: keep its canvas", {}
    checks: dict[str, Any] = {"measure": P.measure(final)}
    if asset["transparent"]:
        if mode_alpha[0] > 8:
            return "today's picture is a cut-out on a transparent background; the new version has no transparent pixel", checks
        b = P.judge_build(final, str(asset.get("subject") or ""))
        checks["build"] = {k: v for k, v in b.items() if k != "fixes"}
        if b.get("ok") is False:
            return f"BUILD: the engine's build judge found major errors: {b.get('issues')}; fixes: {b.get('fixes')}", checks
        try:
            checks["finish"] = F.asset_check(final, role=asset["role"], family=sub["family"])
        except Exception as e:  # noqa: BLE001 - a failed measure is reported, it never loses the picture
            checks["finish"] = {"error": f"{type(e).__name__}: {e}"[:160]}
    item = next(a for a in project["assets"] if a["id"] == asset["id"])
    try:
        extra = E["verticals"].of(project).checks(project, "asset", final, item) or {}
    except Exception as e:  # noqa: BLE001
        extra = {"error": f"{type(e).__name__}: {e}"[:160]}
    checks["vertical"] = extra
    veil = extra.get("frame_veil") if isinstance(extra, dict) else None
    if veil and veil.get("ok") is False:
        return f"the slot asset check refuses it: {veil.get('issues')}", checks
    new = words_of(final) - set(asset.get("words") or []) - set(cfg["title_words"].get(sub["project"], []))
    if new:
        return f"WORDS: the new version draws words today's picture does not have: {sorted(new)} (no invented text)", checks
    return None, checks


def install(cfg: dict[str, Any], root: Path, pid: str, aid: str, final: Path, version: str, tag: str) -> str:
    """The new picture REPLACES the version it was made from, in the private copy only: that version's entry points to a
    NEW file (a new name, so every picture the engine derives beside it is drawn anew, and no hard link to the seed is
    ever written). The engine draws some assets by version, not by pick (a duel chest tier: the version of the tier's
    material, `_duel_menu.chest_file`); replacing the drawn version is what puts the edit on the screen. The pick is
    unchanged. For the owner, the same picture is a NEW unpicked version of the asset."""
    p = root / "projects" / pid / "project.json"
    proj = json.loads(p.read_text(encoding="utf-8"))
    a = next(x for x in proj["assets"] if x["id"] == aid)
    v = next(x for x in a["variants"] if x["id"] == version)
    name = f"{version}_dedit3_{tag}.png"
    d = root / "projects" / pid / "assets" / aid
    shutil.copyfile(final, d / name)
    v["file"] = f"/files/{pid}/assets/{aid}/{name}"
    p.write_text(json.dumps(proj, ensure_ascii=False), encoding="utf-8")
    return version


# ------------------------------------------------------------------------------------------------ main
def evaluate(art: Path, cfg: dict[str, Any], ws: Path) -> dict[str, Any]:
    t0 = time.time()
    try:
        ed = json.loads(art.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return fail("bad_json", f"artifacts/edit.json is not JSON: {e}")
    left = float(cfg["gen"]["images_cap_usd"]) - G.ledger_spent(cfg["gen"]["scope"])
    bad = validate(ed, cfg, left)
    if bad:
        return fail("invalid_edit", bad)
    sk, aid = ed["subject"], ed["asset"]
    sub = cfg["subjects"][sk]
    asset = sub["assets"][aid]
    pid = sub["project"]
    work = Path(tempfile.mkdtemp(prefix="sfae_", dir=cfg["scratch_dir"]))
    try:
        root = work / "root"
        DS.private_root(Path(cfg["seed_root"]), root, [pid])
        E = engine(cfg, root)
        from ds_engine import config as dsconfig  # noqa: PLC0415
        E["config"] = dsconfig
        project = E["store"].load(pid)
        err, final, gen_log = build_asset(E, ed, cfg, sub, asset, work / "job")
        usd = round(sum(g["usd"] for g in gen_log), 4)
        if err:
            code = "provider_failed" if err.startswith("PROVIDER") else "gate_blocked" if err.startswith("GATE") else "step_failed"
            return fail(code, err, gen=gen_log, usd=usd)
        err, achecks = asset_checks(E, final, asset, sub, cfg, project)
        amd5 = hashlib.md5(final.read_bytes()).hexdigest()
        key = hashlib.md5(f"{sk}|{aid}|{ed['version']}|{amd5}".encode()).hexdigest()
        keep = Path(cfg["events_path"]).parent / "candidates"
        keep.mkdir(parents=True, exist_ok=True)
        akeep = keep / f"{sk}_{aid}_{amd5[:10]}.png"
        if not akeep.exists():
            shutil.copyfile(final, akeep)
        if err:
            code = "build_failed" if err.startswith("BUILD") else "invented_words" if err.startswith("WORDS") else "asset_check_failed"
            return fail(code, err, gen=gen_log, usd=usd, asset_checks=achecks, asset_png=str(akeep), key=key)
        hit = seen(cfg).get(key)
        if hit:
            return fail("duplicate_picture", f"this new version of {aid} on {sk} was already scored ({hit}): change the hypothesis",
                        key=key, usd=usd)
        vid = install(cfg, root, pid, aid, final, ed["version"], amd5[:10])
        # EVERY screen of the project, the subject first: a sequential probe of which screen opens which picture misses
        # pictures cached by an earlier screen, so no list decides the no-harm set; md5 against base 49 says what changed
        screens = [sub["screen"]] + [s for s in cfg["base_screens"][pid] if s != sub["screen"]]
        jobs = [{"project": pid, "screen": s, "out": str(work / "out" / s)} for s in screens]
        rows = compose(cfg, work, root, jobs)
        base = cfg["base_screens"][pid]
        byscreen = {s: r for s, r in zip(screens, rows)}
        tgt = byscreen[sub["screen"]]
        if "error" in tgt:
            return fail("compose_failed", f"{sub['screen']} did not compose with the new version: {tgt['error']}", key=key, usd=usd)
        broke = []
        for s, r in byscreen.items():
            b = base[s]
            if "error" in r:
                broke.append(f"{s}: {r['error'][:200]}")
                continue
            lost = [k for k in ("logic", "finish", "colour") if b["ok"].get(k) and not r.get(k)]
            if lost:
                broke.append(f"{s}: verdict {lost} false now (logic {r.get('problems')}; finish {r.get('finish_issues')}; colour {r.get('colour_issues')})")
        changed = {s: r.get("md5", "")[:10] for s, r in byscreen.items() if r.get("md5") != base[s]["md5"]}
        if broke:
            return fail("verdict_false", f"the engine's verdicts turn false with the new {aid}: {broke}", key=key, usd=usd, changed=changed)
        if tgt["texts"] != sub["texts"]:
            diff = {k: (sub["texts"].get(k), tgt["texts"].get(k)) for k in set(sub["texts"]) | set(tgt["texts"])
                    if sub["texts"].get(k) != tgt["texts"].get(k)}
            return fail("state_changed", f"the screen's words changed: {dict(list(diff.items())[:8])}", key=key, usd=usd)
        share = changed_share(Path(tgt["file"]), Path(sub["png"]))
        if share < float(cfg["min_changed"]):
            return fail("same_as_today", f"only {share:.2%} of {sub['screen']}'s pixels move (at least {cfg['min_changed']:.1%}). Your picture "
                        f"replaced version {ed['version']} of {aid}; {sub['screen']} draws versions {asset.get('drawn')} of it; the "
                        f"screens that changed: {changed}. A small icon moves few pixels: edit a larger piece, or one drawn there.",
                        key=key, usd=usd, changed=changed)
        fin_new = E["finish"].check(Path(tgt["file"]), sub["family"], sub["finish_kinds"], own=sub["kind"])
        o_new, o_base = outs(fin_new), sub["finish_outs"]
        newly = {k: v for k, v in o_new.items() if v > 1.0 and o_base.get(k, 0.0) == 0.0}
        worse = {k: v for k, v in o_new.items() if o_base.get(k, 0.0) > 0 and v > o_base[k] + 1.0}   # reported, not refused
        if newly:
            today_out = {k: v for k, v in o_base.items() if v}
            return fail("finish_newly_out", f"finish indicators of {sub['screen']} newly out of the real range by more than a point: "
                        f"{newly} (today's out: {today_out}). Your picture is kept as `kept:{akeep.name}` (re-use it at 0 USD).",
                        key=key, usd=usd)
        cand_png = keep / f"{sk}_{aid}_{amd5[:10]}_screen.png"
        shutil.copyfile(tgt["file"], cand_png)
        o = E["originality"].screen(cand_png, sub["family"], sub["kind"], runs=int(cfg["originality_runs"]))
        if o.get("error"):
            return {"valid": False, "status": "evaluator_error", "reason_code": "reviewer_void", "candidate_ready": False,
                    "metric": {"name": "rel_quality", "value": None}, "feedback": f"originality judge failed: {o['error']}"}
        omax = max(4, int(sub["orig_today"]))
        orig = {"worst": o["worst"], "against": o.get("against"), "today": sub["orig_today"], "criterion_ok": o["worst"] <= 4,
                "rows": [(r["game"], Path(r["file"]).name, r["median"]) for r in o.get("rows", [])]}
        if o["worst"] > omax:
            return fail("originality_failed", f"originality WORST {o['worst']} against {o.get('against')} ({o.get('reason')}); "
                        f"today's {sub['screen']} reads {sub['orig_today']}; at most {omax}: {orig['rows']}", key=key, usd=usd, originality=orig)
        # judge5's blind block
        jdir = work / "j"
        jdir.mkdir()
        files = {"cand": judge_view(cand_png, sub.get("judge_crop"), jdir / "cand.png"),
                 "today": judge_view(Path(sub["png"]), sub.get("judge_crop"), jdir / "today.png")}
        tw = ["cand", "today"]
        wit = cfg["witness"]
        shop_new = byscreen.get(wit["screen"]) if pid == wit["project"] and sub["screen"] != wit["screen"] else None
        if shop_new is not None and shop_new.get("md5") != wit["md5"]:
            files["shop_new"] = Path(shop_new["file"])
            files["shop_today"] = Path(wit["png"])
            tw += ["shop_new", "shop_today"]
        else:
            shop_new = None
        files.update({f"real{i}": Path(r) for i, r in enumerate(sub["reals"])})
        for _ in range(3):
            q = BG.judge5_block(files, tuple(tw), jdir / "stage")
            if not q["void"]:
                break
        else:
            return {"valid": False, "status": "evaluator_error", "reason_code": "reviewer_void", "candidate_ready": False,
                    "metric": {"name": "rel_quality", "value": None}, "feedback": "three judge5 blocks void (gateway): re-run"}
        c4, t4 = q["four"]["cand"], q["four"]["today"]
        rel = round(c4["mean_of_four"] - t4["mean_of_four"], 3)
        shop = None
        metric = rel
        if shop_new is not None:
            sd = round(q["four"]["shop_new"]["mean_of_four"] - q["four"]["shop_today"]["mean_of_four"], 3)
            shop = {"new": q["four"]["shop_new"], "today": q["four"]["shop_today"], "delta": sd, "ok": sd >= -0.3}
            if sd < -0.3:
                metric = round(rel + (sd + 0.3), 3)
        reals = {k: q["files"].get(k) for k in files if k.startswith("real")}
        try:
            an = BG.analyst(cand_png, {**cfg, "analyst": {**cfg["analyst"], "kind": sub["analyst_kind"], "refs": sub["analyst_refs"]}})
        except Exception as e:  # noqa: BLE001 - advice only
            an = {"error": f"{type(e).__name__}: {e}"[:200]}
        an_short = {k: an.get(k) for k in ("top", "middle", "bottom") if k in an}
        fb = (f"{sk} ({sub['screen']}) with a new version of {aid}: judge5 blind block (twins, 2 real screens unlabelled in the same calls): "
              f"{c4['mean_of_four']:.2f} (file {c4['file']}, twins {c4['min']}-{c4['max']}) vs today's {t4['mean_of_four']:.2f} "
              f"(file {t4['file']}) = {rel:+.2f}. Tells on yours: {q['tells'].get('cand', [])[:6]}. Tells on today's: "
              f"{q['tells'].get('today', [])[:3]}. Reals {reals}. "
              + (f"WITNESS Airain shop: {shop['new']['mean_of_four']:.2f} vs {shop['today']['mean_of_four']:.2f} = {shop['delta']:+.2f} "
                 f"({'kept' if shop['ok'] else 'LOST more than 0.3: the excess is taken off the metric'}); tells on the new shop "
                 f"{q['tells'].get('shop_new', [])[:3]}. " if shop else "The witness shop does not draw this asset (unchanged). ")
              + f"Originality WORST {o['worst']} (today {sub['orig_today']}; owner's line 4) against {o.get('against', {}).get('game')}. "
              f"Finish indicators already out today that moved further out by more than a point (reported, not refused): {worse}. "
              f"Your picture is kept as `kept:{akeep.name}`. "
              f"Screens of the project changed by the new {aid}: {changed}; their verdicts stay true. Asset checks: "
              f"build {achecks.get('build', {}).get('minor') or 'ok'}; finish {(achecks.get('finish') or {}).get('issues')}. "
              f"Image cost {usd} USD. Difference analyst (NOT the score): {json.dumps(an_short, ensure_ascii=False)[:2500]}")
        return {"valid": True, "status": "ok", "metric": {"name": "rel_quality", "value": metric, "lower_is_better": False},
                "feedback": fb,
                "extra": {"subject": sk, "asset": aid, "new_version": vid, "key": key, "asset_md5": amd5, "asset_png": str(akeep),
                          "screen_png": str(cand_png), "screen_md5": tgt["md5"], "rel": rel, "candidate": c4, "today": t4, "shop": shop,
                          "reals": reals, "originality": orig, "changed": changed, "asset_checks": achecks, "gen": gen_log, "usd": usd,
                          "tells": {k: v[:6] for k, v in q["tells"].items() if not k.startswith("real")}, "finish_worse": worse,
                          "analyst": an, "judge5_calls": q["calls"], "seconds": round(time.time() - t0, 1)}}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def log_event(cfg: dict[str, Any], ws: Path, art: Path, result: dict[str, Any]) -> None:
    if "scienceflow-evaluator-probe-" in str(ws) or cfg.get("no_log"):
        return  # the preflight's sample runs never enter the workers' knowledge log
    hyp = ""
    for name in ("hypothesis.md", "artifacts/hypothesis.md"):
        p = ws / name
        if p.is_file():
            hyp = p.read_text(encoding="utf-8", errors="replace")[:4000]
            break
    try:
        edit = json.loads(art.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        edit = None
    ev = {"at": time.strftime("%FT%TZ", time.gmtime()), "kind": "asset_edit_result", "task": cfg["task_id"], "workspace": str(ws),
          "edit": edit, "hypothesis": hyp, "valid": result.get("valid"), "reason_code": result.get("reason_code"),
          "metric": (result.get("metric") or {}).get("value"), "feedback": str(result.get("feedback"))[:6000], "extra": result.get("extra")}
    p = Path(cfg["events_path"])
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(ev, ensure_ascii=False, default=str) + "\n")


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
                  "extra": {"trace": traceback.format_exc()[-2500:]}}
    if result.get("reason_code") != "reviewer_void":
        log_event(cfg, ws, art, result)
    Path(a.out).write_text(json.dumps(result, ensure_ascii=False, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
