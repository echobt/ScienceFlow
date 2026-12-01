"""(lane dsafran: lane sflow's ds_eval.py with ONE change, the colour verdict is the one the engine STORES for a
vertical screen: `verticals.of(project).colour_check`, as pipeline._compose_variant does; else library.judge_colour.)
Design Studio screen evaluator for ScienceFlow (runs in Omni's venv on astra: it imports the engine).

The artifact is a unified diff of `ds_engine` (paths `ds_engine/...` or `a/ds_engine/...`). It is scored by:

1. contract: LF only, applies with `git apply --check` on a COPY of the frozen base tree, touches only the files the
   task allows (`allowed_files`), stays under `max_patch_bytes`, compiles, and the changed files contain no token of
   the task's `forbidden_tokens` that the base files did not already contain (no network, no file reads of the
   judge's references, no name of a real game, no paid provider call): the candidate cannot reach the reviewer;
2. compose: the target screen composed IN PROCESS on a private, cache-emptied copy of the seeded root, with every
   paid or model call refused (`providers.generate`, `llm_json`, `_vision_json` raise), so a compose costs 0 USD;
   then the engine's own verdicts (logic, finish, colour) must be true;
3. no harm: every other screen of the task's no-harm list is composed with the patched tree and must keep the
   witness's bytes (md5), with the same paid calls refused;
4. quality: the vision reviewer (`scienceflow.research.quality.evaluator.vision_review`, Fable 5.2 asked, Opus 5.5
   the declared fallback, the answering model counted) scores the candidate and today's witness, each with three
   invisible twins, and the fixed controls (real shipped screens, the owner's pick) in ONE blind shuffled batch;
   the metric is the candidate's mean of four MINUS the witness's mean of four in the same calls.

Every hypothesis comes from the worker (the artifact's companion `hypothesis.md`, read and logged, never scored);
every result is appended as one JSON line to the task's knowledge log (`events_path`).

usage (the task's evaluator.py calls it in a subprocess):
    python ds_eval.py --artifact PATCH --task-config TASK_JSON --workspace WS --out RESULT_JSON
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path
from typing import Any


def md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def tree_md5(root: Path) -> dict[str, str]:
    out = {}
    for p in root.rglob("*"):
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc":
            out[p.relative_to(root).as_posix()] = md5(p)
    return out


def fail(reason: str, **extra: Any) -> dict[str, Any]:
    return {"valid": False, "status": "invalid_candidate", "reason_code": reason, "metric": {"name": "rel_quality", "value": None},
            "feedback": extra.pop("feedback", reason), "extra": extra}


# ------------------------------------------------------------------------------------------------ 1. contract
def check_contract(patch: Path, cfg: dict[str, Any], work: Path) -> tuple[dict[str, Any] | None, Path, list[str]]:
    raw = patch.read_bytes()
    if not raw.strip():
        return fail("empty_patch", feedback="the patch is empty: nothing to evaluate"), work, []
    if b"\r\n" in raw:
        return fail("crlf_patch", feedback="the patch has CRLF line ends; the engine's files are LF only"), work, []
    if len(raw) > int(cfg.get("max_patch_bytes", 200_000)):
        return fail("patch_too_large", feedback=f"patch is {len(raw)} bytes, limit {cfg.get('max_patch_bytes')}"), work, []
    base = Path(cfg["base_tree"])
    tree = work / "ds_engine"
    shutil.copytree(base, tree, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    subprocess.run(["git", "init", "-q"], cwd=work, capture_output=True, timeout=60, stdin=subprocess.DEVNULL)
    rooted = None
    for extra in (("--directory=ds_engine",), ()):
        r = subprocess.run(["git", "-c", "core.autocrlf=false", "apply", "--check", "-p1", *extra, str(patch)], cwd=work,
                           capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
        if r.returncode == 0:
            rooted = extra
            break
    if rooted is None:
        return fail("patch_does_not_apply", feedback="git apply --check failed on the base tree: "
                    + r.stderr.decode(errors="replace")[:400]), work, []
    r = subprocess.run(["git", "-c", "core.autocrlf=false", "apply", "-p1", *rooted, str(patch)], cwd=work,
                       capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        return fail("patch_apply_failed", feedback=r.stderr.decode(errors="replace")[:400]), work, []
    before, after = tree_md5(base), tree_md5(tree)
    changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    if not changed:
        return fail("no_change", feedback="the patch changes no file of ds_engine"), work, []
    allowed = set(cfg.get("allowed_files", []))
    outside = [k for k in changed if k not in allowed]
    if outside:
        return fail("file_not_allowed", feedback=f"the patch touches files outside the task's list: {outside[:6]}; allowed: "
                    f"{sorted(allowed)}", changed=changed), work, changed
    crlf = [k for k in changed if k in after and b"\r\n" in (tree / k).read_bytes()]
    if crlf:
        return fail("crlf_file", feedback=f"CRLF in {crlf}"), work, changed
    for k in changed:
        if k.endswith(".py") and k in after:
            try:
                compile((tree / k).read_text(encoding="utf-8"), k, "exec")
            except SyntaxError as e:
                return fail("syntax_error", feedback=f"{k}: line {e.lineno}: {e.msg}"), work, changed
    tokens = [t for t in cfg.get("forbidden_tokens", [])]
    for k in changed:
        if k not in after:
            continue
        new_text = (tree / k).read_text(encoding="utf-8", errors="replace").lower()
        old_text = (base / k).read_text(encoding="utf-8", errors="replace").lower() if k in before else ""
        for t in tokens:
            if new_text.count(t.lower()) > old_text.count(t.lower()):
                return fail("forbidden_token", feedback=f"{k} adds the forbidden token {t!r} (the candidate must not reach "
                            "the reviewer, the network, the references or a paid provider)", changed=changed), work, changed
    return None, tree, changed


# ------------------------------------------------------------------------------------------------ 2-3. compose
COMPOSE = r'''
import hashlib, json, os, sys, time
from pathlib import Path
tree_parent, root, jobs_path, out_path = sys.argv[1:5]
os.environ["DS_ROOT"] = root
sys.path.insert(0, tree_parent)
from ds_engine import library, providers, screenspec, store
from ds_engine import finish as finish_check
def refuse(*a, **k):
    raise RuntimeError("PAID_OR_MODEL_CALL_REFUSED by the ScienceFlow evaluator (0 USD composes)")
providers.generate = refuse
providers.llm_json = refuse
providers._vision_json = refuse
rows = []
for job in json.loads(Path(jobs_path).read_text()):
    pid, sid, dst = job["project"], job["screen"], Path(job["out"])
    row = {"project": pid, "screen": sid}
    t = time.time()
    try:
        p = store.load(pid)
        scr = next(s for s in p["screens"] if s["id"] == sid)
        fam = (p.get("family") or {}).get("id")
        dst.mkdir(parents=True, exist_ok=True)
        made = screenspec.make(p, scr, dst, stem="cand")
        f = Path(made["file"])
        kind = scr.get("screen_kind")
        fin = finish_check.check(f, fam, screenspec.FINISH_KINDS.get(kind, []), own=kind)
        from ds_engine import verticals
        own = getattr(verticals.of(p), "colour_check", None)  # the engine's stored verdict (pipeline: a slot screen against its own kind)
        col = own(p, scr, f) if own else library.judge_colour(f)
        row.update(file=str(f), md5=hashlib.md5(f.read_bytes()).hexdigest(), seconds=round(time.time() - t, 1),
                   logic=not made["problems"], problems=made.get("problems_fr", [])[:6],
                   finish=bool(fin.get("ok")), finish_issues=len(fin.get("issues") or []), finish_list=(fin.get("issues") or [])[:8],
                   colour=bool(col.get("ok")), colour_issues=(col.get("issues") or [])[:4], template=made["spec"].get("template"))
    except Exception as e:
        row.update(error=f"{type(e).__name__}: {e}"[:400])
    rows.append(row)
Path(out_path).write_text(json.dumps(rows, ensure_ascii=False))
'''


def private_root(src_root: Path, dst_root: Path, projects: list[str]) -> None:
    """A private copy of the seeded root: project folders hard-linked file by file (no copy of 5 GB), the drawing
    caches left out so every compose draws from scratch, JSON state files copied (the engine may write them)."""
    dst_root.mkdir(parents=True)
    for d in ("fonts", "fontkit", "fontenv"):
        if (src_root / d).exists():
            os.symlink(os.path.realpath(src_root / d), dst_root / d)
    for d in ("logs", "glyphs", "farplane", "mapdraw", "hud-cache", "finish-cache"):
        (dst_root / d).mkdir()
    cache_dirs = {"kit", "_pk", "v1.pk", "glyphs"}
    for pid in projects:
        src = src_root / "projects" / pid
        for dirpath, dirnames, filenames in os.walk(src):
            dirnames[:] = [d for d in dirnames if d not in cache_dirs]
            rel = Path(dirpath).relative_to(src_root)
            (dst_root / rel).mkdir(parents=True, exist_ok=True)
            for f in filenames:
                s, t = Path(dirpath) / f, dst_root / rel / f
                if f.endswith((".json", ".lock", ".txt")):
                    shutil.copyfile(s, t)
                    os.chmod(t, 0o644)
                else:
                    os.link(s, t)  # the seed's files are read-only: an in-place write fails loudly


def compose(tree_parent: Path, root: Path, jobs: list[dict[str, str]], python: str, timeout: int) -> list[dict[str, Any]]:
    """One process per project, run at once; rows come back in the order of `jobs`."""
    sp = root / "_compose.py"
    sp.write_text(COMPOSE)
    env = {k: v for k, v in os.environ.items() if not k.endswith(("_KEY", "_TOKEN", "_SECRET"))}
    groups: dict[str, list[int]] = {}
    for i, j in enumerate(jobs):
        groups.setdefault(j["project"], []).append(i)
    procs = []
    for n, (pid, idx) in enumerate(groups.items()):
        jp, op = root / f"_jobs{n}.json", root / f"_rows{n}.json"
        jp.write_text(json.dumps([jobs[i] for i in idx]))
        procs.append((idx, op, subprocess.Popen([python, str(sp), str(tree_parent), str(root), str(jp), str(op)],
                                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                                                env=env, cwd=str(root))))
    rows: list[dict[str, Any] | None] = [None] * len(jobs)
    deadline = time.time() + timeout
    for idx, op, pr in procs:
        try:
            _, err = pr.communicate(timeout=max(1, deadline - time.time()))
        except subprocess.TimeoutExpired:
            pr.kill()
            err = b"compose timeout"
        got = json.loads(op.read_text()) if op.is_file() else None
        for k, i in enumerate(idx):
            rows[i] = got[k] if got and k < len(got) else {"error": "compose process failed: " + err.decode(errors="replace")[-600:]}
    return rows


def looks_like(cand: Path, ref: Path) -> float:
    """Correlation of two pictures reduced to 48 x 96 grey: a candidate that pastes a control (a real screen, today's
    witness) reads near 1.0. Composed homes against today's read about 0.5 to 0.8."""
    import numpy as np
    from PIL import Image

    def vec(p: Path):
        with Image.open(p) as im:
            a = np.asarray(im.convert("L").resize((48, 96), Image.BILINEAR), dtype=float).ravel()
        a -= a.mean()
        return a / (np.linalg.norm(a) or 1.0)

    return float(vec(cand) @ vec(ref))


def preview(patch: Path, cfg: dict[str, Any], out_png: Path) -> dict[str, Any]:
    """The worker's 0 USD check: contract + the target's compose and verdicts, no reviewer, no no-harm pass."""
    work = Path(tempfile.mkdtemp(prefix="sfdsprev_", dir=cfg.get("scratch_dir") or None))
    try:
        bad, tree, changed = check_contract(patch, cfg, work)
        if bad:
            return bad
        t = cfg["target"]
        root = work / "root"
        private_root(Path(cfg["seed_root"]), root, [t["project"]])
        rows = compose(work, root, [{"project": t["project"], "screen": t["screen"], "out": str(work / "out")}],
                       cfg["engine_python"], int(cfg.get("compose_timeout_sec", 900)))
        row = rows[0]
        if "file" in row:
            out_png.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(row["file"], out_png)
            row["file"] = str(out_png)
            row["same_as_witness"] = row.get("md5") == t["witness_md5"]
        return {"preview": row, "changed_files": changed}
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ------------------------------------------------------------------------------------------------ main
def evaluate(patch: Path, cfg: dict[str, Any], workspace: Path) -> dict[str, Any]:
    t0 = time.time()
    cap = cfg.get("reviewer_cap_usd")
    if cap is not None:
        spent = 0.0
        ev = Path(cfg["events_path"])
        for line in ev.read_text(encoding="utf-8").splitlines() if ev.is_file() else []:
            try:
                spent += float((json.loads(line).get("extra") or {}).get("reviewer_usd") or 0)
            except (ValueError, AttributeError):
                pass
        if spent >= float(cap):
            return fail("budget_cap", feedback=f"the task's reviewer budget is spent ({spent:.2f} of {cap} USD)")
    work = Path(tempfile.mkdtemp(prefix="sfds_", dir=cfg.get("scratch_dir") or None))
    try:
        bad, tree, changed = check_contract(patch, cfg, work)
        if bad:
            return bad
        target = cfg["target"]
        projects = sorted({target["project"], *[j["project"] for j in cfg.get("no_harm", [])]})
        root = work / "root"
        private_root(Path(cfg["seed_root"]), root, projects)
        jobs = [{"project": target["project"], "screen": target["screen"], "out": str(work / "out" / "target")}]
        jobs += [{"project": j["project"], "screen": j["screen"], "out": str(work / "out" / f"nh{i}")}
                 for i, j in enumerate(cfg.get("no_harm", []))]
        rows = compose(work, root, jobs, cfg["engine_python"], int(cfg.get("compose_timeout_sec", 900)))
        if not rows or "error" in rows[0]:
            return fail("compose_failed", feedback=f"the target screen did not compose: {rows[0].get('error') if rows else 'no rows'}",
                        changed=changed)
        tgt = rows[0]
        verdicts = {k: tgt[k] for k in ("logic", "finish", "colour")}
        if not all(verdicts.values()):
            return fail("verdict_false", feedback=f"engine verdicts {verdicts}; logic problems {tgt.get('problems')}; finish issues "
                        f"{tgt.get('finish_list')}; colour issues {tgt.get('colour_issues')}", changed=changed, target=tgt)
        if tgt["md5"] == target["witness_md5"]:
            return fail("same_as_witness", feedback="the target screen came out with today's exact bytes: the patch changes nothing on it",
                        changed=changed)
        harm = []
        for job, row in zip(cfg.get("no_harm", []), rows[1:]):
            if row.get("md5") != job["md5"]:
                harm.append({"screen": f"{job['project']}/{job['screen']}", "want": job["md5"][:10], "got": (row.get("md5") or row.get("error", ""))[:60]})
        if harm:
            return fail("no_harm_failed", feedback=f"other screens changed: {harm}", changed=changed, harm=harm)
        if cfg.get("finish_issues_max") is not None and tgt["finish_issues"] > int(cfg["finish_issues_max"]):
            return fail("finish_issues", feedback=f"{tgt['finish_issues']} finish issues, today's {cfg['finish_issues_max']}: "
                        f"{tgt.get('finish_list')}", changed=changed)
        # 4. quality
        # loaded by file path: this process runs in the engine's venv, which does not hold ScienceFlow's dependencies
        import importlib.util

        vr_path = Path(cfg["scienceflow_repo"]) / "scienceflow" / "research" / "quality" / "evaluator" / "vision_review.py"
        spec = importlib.util.spec_from_file_location("sf_vision_review", vr_path)
        vr = importlib.util.module_from_spec(spec)
        sys.modules["sf_vision_review"] = vr
        spec.loader.exec_module(vr)
        VisionReviewer = vr.VisionReviewer

        rev = cfg["reviewer"]
        reviewer = VisionReviewer.from_omo_provider(models_json=rev.get("models_json"), primary=rev["primary"],
                                                    fallback=rev.get("fallback"), parallel=int(rev.get("parallel", 8)),
                                                    headers={"X-GoModel-User-Path": rev.get("user_path", "/agents/scienceflow/reviewer")},
                                                    log_path=Path(cfg["events_path"]).with_name("reviewer_calls.jsonl"))
        cand_png = work / "cand_target.png"
        shutil.copyfile(tgt["file"], cand_png)
        controls = {"witness": Path(cfg["witness_png"])}
        controls.update({k: Path(v) for k, v in cfg.get("controls", {}).items()})
        likeness = {k: round(looks_like(cand_png, v), 3) for k, v in controls.items() if k != "witness"}
        pasted = {k: v for k, v in likeness.items() if v >= float(cfg.get("paste_guard", 0.9))}
        if pasted:
            return fail("pastes_a_control", feedback=f"the composed screen reproduces a reviewer control (grey correlation "
                        f"{pasted}); the candidate must be drawn by the engine from the project's own pictures", changed=changed)
        if rev.get("criteria"):
            # owner rule 01/12: real hit refs of the same kind in every call + criteria grid (GridReviewer)
            import types

            pkg = types.ModuleType("sf_eval_pkg")
            pkg.__path__ = [str(vr_path.parent)]
            sys.modules["sf_eval_pkg"] = pkg
            sys.modules["sf_eval_pkg.vision_review"] = vr
            gspec = importlib.util.spec_from_file_location("sf_eval_pkg.grid_review", vr_path.with_name("grid_review.py"))
            gr = importlib.util.module_from_spec(gspec)
            sys.modules["sf_eval_pkg.grid_review"] = gr
            gspec.loader.exec_module(gr)
            rc = gr.ReviewerConfig(name=rev.get("name", "grid"), criteria={k: (float(v[0]), v[1]) for k, v in rev["criteria"].items()},
                                   n_refs=int(rev["n_refs"]), crop=rev.get("crop", "whole"), primary=rev["primary"],
                                   fallback=rev.get("fallback"), runs=int(rev.get("runs", 2)), aggregate=rev.get("aggregate", "mean"),
                                   effort=rev.get("effort", "high"), twins=True)
            grid = gr.GridReviewer(reviewer, rc, log_path=Path(cfg["events_path"]).with_name("grid_reviewer_calls.jsonl"))
            refs = [Path(x) for x in rev["refs"]][: rc.n_refs]
            items = {"candidate": cand_png, **controls}
            for _ in range(3):
                g = grid.score_items(items, {k: refs for k in items}, {k: rev["kind"] for k in items},
                                     twins_for=("candidate", "witness"), parallel=int(rev.get("parallel", 10)))
                if not g["void"]:
                    break
            four = g["mean_of_four"]
            q = {"void": g["void"], "failed_calls": g["failed_calls"], "calls": g["calls"], "answered_by": g["answered_by"],
                 "asked": rc.primary, "fallback_calls": 0, "mean_of_four": four,
                 "relative": round(four["candidate"]["mean_of_four"] - four["witness"]["mean_of_four"], 3) if len(four) == 2 else None,
                 "summary": {k: {"mean": v["score"]} for k, v in g["items"].items()},
                 "rows": [{"name": r["name"], "tells": (r.get("missing") or []) + (r.get("different") or [])} for r in g["rows"]],
                 "per_criterion": {k: g["items"][k]["per"] for k in ("candidate", "witness")},
                 "reviewer_usd": sum((r.get("tokens") or [0, 0])[0] or 0 for r in g["rows"]) / 1e6 * 4.0
                 + sum((r.get("tokens") or [0, 0])[1] or 0 for r in g["rows"]) / 1e6 * 20.0}
        else:
            q = reviewer.score_relative(candidate=cand_png, controls=controls, prompt=rev["prompt"], runs=int(rev.get("runs", 5)),
                                        twins=True, twin_controls=("witness",))
        if q["void"] or q["relative"] is None:
            return {"valid": False, "status": "evaluator_error", "reason_code": "reviewer_void", "candidate_ready": False,
                    "metric": {"name": "rel_quality", "value": None},
                    "feedback": f"reviewer block void: {q['failed_calls']} of {q['calls']} calls failed; answered_by {q['answered_by']}",
                    "extra": {"answered_by": q["answered_by"]}}
        cand4, wit4 = q["mean_of_four"]["candidate"], q["mean_of_four"]["witness"]
        tells = [t for r in q["rows"] if r["name"] == "candidate" for t in r["tells"]][:8]
        wtells = [t for r in q["rows"] if r["name"] == "witness" for t in r["tells"]][:4]
        ctrl = {k: q["summary"][k]["mean"] for k in controls if k in q["summary"] and k != "witness"}
        result = {
            "valid": True, "status": "ok", "metric": {"name": "rel_quality", "value": q["relative"], "lower_is_better": False},
            "feedback": (f"candidate {cand4['mean_of_four']:.2f} (twins {cand4['min']:.2f}-{cand4['max']:.2f}) vs today's witness "
                         f"{wit4['mean_of_four']:.2f} in the same blind calls: {q['relative']:+.2f}. Controls {ctrl}. "
                         f"Answered by {q['answered_by']} (asked {q['asked']}). Reviewer remarks on the candidate: {tells}. "
                         f"On today's: {wtells}. Engine verdicts ok; finish issues {tgt['finish_issues']}; no-harm "
                         f"{len(rows) - 1} screens kept their bytes; changed files {changed}."),
            "extra": {"candidate_mean_of_four": cand4, "witness_mean_of_four": wit4, "controls": ctrl, "answered_by": q["answered_by"],
                      "asked": q["asked"], "fallback_calls": q["fallback_calls"], "calls": q["calls"], "target_md5": tgt["md5"],
                      "finish_issues": tgt["finish_issues"], "changed_files": changed, "seconds": round(time.time() - t0, 1),
                      "candidate_tells": tells, "per_criterion": q.get("per_criterion"), "reviewer_usd": q.get("reviewer_usd")},
        }
        keep = Path(cfg["events_path"]).parent / "candidates" / f"{tgt['md5'][:10]}.png"
        keep.parent.mkdir(parents=True, exist_ok=True)
        if not keep.exists():
            shutil.copyfile(cand_png, keep)
        result["extra"]["candidate_png"] = str(keep)
        return result
    finally:
        shutil.rmtree(work, ignore_errors=True)


def log_event(cfg: dict[str, Any], workspace: Path, patch: Path, result: dict[str, Any]) -> None:
    hyp = ""
    for name in ("hypothesis.md", "artifacts/hypothesis.md"):
        p = workspace / name
        if p.is_file():
            hyp = p.read_text(encoding="utf-8", errors="replace")[:4000]
            break
    ev = {"at": time.strftime("%FT%TZ", time.gmtime()), "kind": "hypothesis_result", "task": cfg.get("task_id"),
          "workspace": str(workspace), "patch_md5": md5(patch) if patch.is_file() else None, "hypothesis": hyp,
          "valid": result.get("valid"), "reason_code": result.get("reason_code"),
          "metric": (result.get("metric") or {}).get("value"), "feedback": str(result.get("feedback"))[:2000],
          "extra": result.get("extra")}
    p = Path(cfg["events_path"])
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(ev, ensure_ascii=False) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--artifact", required=True)
    ap.add_argument("--task-config", required=True)
    ap.add_argument("--workspace", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--preview", default="", help="write the target's compose here and stop (no reviewer, no event)")
    a = ap.parse_args()
    cfg = json.loads(Path(a.task_config).read_text(encoding="utf-8"))
    patch, ws = Path(a.artifact), Path(a.workspace)
    if a.preview:
        Path(a.out).write_text(json.dumps(preview(patch, cfg, Path(a.preview)), ensure_ascii=False), encoding="utf-8")
        return 0
    try:
        result = evaluate(patch, cfg, ws)
    except Exception as e:  # noqa: BLE001 - reported to ScienceFlow as an evaluator error, with the trace
        result = {"valid": False, "status": "evaluator_error", "reason_code": "evaluator_exception", "candidate_ready": False,
                  "metric": {"name": "rel_quality", "value": None}, "feedback": f"{type(e).__name__}: {e}",
                  "extra": {"trace": traceback.format_exc()[-2000:]}}
    try:
        log_event(cfg, ws, patch, result)
    except OSError as e:
        result.setdefault("extra", {})["event_log_error"] = str(e)
    Path(a.out).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
