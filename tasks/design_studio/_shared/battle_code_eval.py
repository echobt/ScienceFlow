"""Code search on the duel BATTLE (lane sflow2): score a patch of ds_engine on the battles of TWO games of the family.

The artifact is `artifacts/candidate.patch` (unified diff, LF, paths `ds_engine/...`). Scored by:
1. contract (lane sflow's `ds_eval.check_contract`, unchanged): applies on the frozen base tree (= production 48),
   compiles, touches only the allowed files, no CRLF, adds no forbidden token (no network, no path into the reference
   library, no game or project name, no provider call): the composer cannot reach the judge;
2. compose (lane sflow's `ds_eval.compose`, in process, private cache-emptied copy of the seeded root, every paid or
   model call refused): both target battles (Airain G and Filon F: a rule of the FAMILY, never of one game) with the
   engine's verdicts true (logic, finish, colour);
3. no harm: every other screen of the six seeded duel projects keeps the witness's bytes;
4. originality (owner rule): the engine's originality judge, 3 runs, CR 015 / 058 / 062, Rush Royale 078, TFT 031,
   WR 079: WORST median 4 or less on BOTH battles;
5. score = judge5's blind block (lead 13:3xZ): both candidate battles and both of today's battles, each with three
   twins, and two real battles, in the SAME calls, 2 x 5 runs per file; `rel_quality` = the MEAN over the two games of
   (candidate mean of four minus today's mean of four); the feedback gives each game's number, the judge's tells and
   the difference analyst's notes (with-refs reviewer on thirds, never the score);
6. duplicate gate: a patch whose two composed battles have the md5 of an earlier candidate is refused at once.

usage: python battle_code_eval.py --artifact PATCH --task-config TASK_JSON --workspace WS --out RESULT_JSON
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import shutil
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


DS = _load("sf_ds_eval", "ds_eval.py")
BG = _load("sf_battle_gen_eval", "battle_gen_eval.py")


def fail(reason: str, feedback: str, **extra: Any) -> dict[str, Any]:
    return {"valid": False, "status": "invalid_candidate", "reason_code": reason, "metric": {"name": "rel_quality", "value": None},
            "feedback": feedback, "extra": extra}


def seen_md5s(cfg: dict[str, Any]) -> dict[str, str]:
    out = {}
    p = Path(cfg["events_path"])
    for line in p.read_text(encoding="utf-8").splitlines() if p.is_file() else []:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        k = (ev.get("extra") or {}).get("targets_md5")
        if k and ev.get("reason_code") not in ("reviewer_void", "evaluator_exception"):
            out[k] = f"{ev.get('at')} metric {ev.get('metric')} {ev.get('reason_code') or 'scored'}"
    return out


def evaluate(patch: Path, cfg: dict[str, Any], ws: Path) -> dict[str, Any]:
    t0 = time.time()
    work = Path(tempfile.mkdtemp(prefix="sfbc_", dir=cfg["scratch_dir"]))
    try:
        bad, tree, changed = DS.check_contract(patch, cfg, work)
        if bad:
            return bad
        tg = cfg["targets"]
        projects = sorted({t["project"] for t in tg} | {j["project"] for j in cfg["no_harm"]})
        root = work / "root"
        DS.private_root(Path(cfg["seed_root"]), root, projects)
        jobs = [{"project": t["project"], "screen": t["screen"], "out": str(work / "out" / f"t{i}")} for i, t in enumerate(tg)]
        jobs += [{"project": j["project"], "screen": j["screen"], "out": str(work / "out" / f"nh{i}")} for i, j in enumerate(cfg["no_harm"])]
        fam = cfg.get("family_battles", [])
        jobs += [{"project": j["project"], "screen": j["screen"], "out": str(work / "out" / f"fb{i}")} for i, j in enumerate(fam)]
        projects = sorted({j["project"] for j in jobs})
        rows = DS.compose(work, root, jobs, cfg["engine_python"], int(cfg["compose_timeout_sec"]))
        trows = rows[: len(tg)]
        frows = rows[len(tg) + len(cfg["no_harm"]):]
        fam_bad = [f"{j['project']}: {r.get('error') or {k: r.get(k) for k in ('logic', 'finish', 'colour')}}" for j, r in zip(fam, frows)
                   if "error" in r or not all(r.get(k) for k in ("logic", "finish", "colour"))]
        if fam_bad:
            return fail("family_verdict_false", f"the family's other battles must compose with every verdict true: {fam_bad}", changed=changed)
        family = {j["project"]: {"today": j["md5"][:10], "now": r["md5"][:10], "changed": r["md5"] != j["md5"]} for j, r in zip(fam, frows)}
        for t, r in zip(tg, trows):
            if "error" in r:
                return fail("compose_failed", f"{t['project']} battle did not compose: {r['error']}", changed=changed)
            verd = {k: r[k] for k in ("logic", "finish", "colour")}
            if not all(verd.values()):
                return fail("verdict_false", f"{t['project']} battle: engine verdicts {verd}; logic {r.get('problems')}; finish "
                            f"{r.get('finish_list')}; colour {r.get('colour_issues')}", changed=changed)
        same = [t["project"] for t, r in zip(tg, trows) if r["md5"] == t["witness_md5"]]
        if len(same) == len(tg):
            return fail("same_as_witness", "both battles came out with today's exact bytes: the patch changes nothing on them", changed=changed)
        harm = [{"screen": f"{j['project']}/{j['screen']}", "want": j["md5"][:10], "got": (r.get("md5") or r.get("error", ""))[:60]}
                for j, r in zip(cfg["no_harm"], rows[len(tg):len(tg) + len(cfg["no_harm"])]) if r.get("md5") != j["md5"]]
        if harm:
            return fail("no_harm_failed", f"other screens changed: {harm[:8]} ({len(harm)} in all)", changed=changed, harm=harm)
        key = hashlib.md5("|".join(r["md5"] for r in trows).encode()).hexdigest()
        seen = seen_md5s(cfg)
        if key in seen:
            return fail("duplicate_picture", f"these two battles were already scored ({seen[key]}): change the hypothesis",
                        changed=changed, targets_md5=key)
        keep = Path(cfg["events_path"]).parent / "candidates"
        keep.mkdir(parents=True, exist_ok=True)
        cands = {}
        for i, (t, r) in enumerate(zip(tg, trows)):
            dst = keep / f"{r['md5'][:10]}_{t['project'][:12]}.png"
            if not dst.exists():
                shutil.copyfile(r["file"], dst)
            cands[t["project"]] = dst
        orig = {}
        for pid, f in cands.items():
            worst, rows_o = BG.originality(f, cfg)
            orig[pid] = {"worst": worst, "refs": rows_o}
            if worst > float(cfg["originality_max"]):
                return fail("originality_failed", f"{pid}: originality WORST {worst} > {cfg['originality_max']} against the real "
                            f"battles: {rows_o}", changed=changed, targets_md5=key, originality=orig)
        files = {}
        tw = []
        for i, t in enumerate(tg):
            files[f"cand{i}"] = cands[t["project"]]
            files[f"today{i}"] = Path(t["witness_png"])
            tw += [f"cand{i}", f"today{i}"]
        files.update({k: Path(v) for k, v in cfg["reals"].items()})
        for _ in range(3):
            q = BG.judge5_block(files, tuple(tw), work / "judge5")
            if not q["void"]:
                break
        else:
            return {"valid": False, "status": "evaluator_error", "reason_code": "reviewer_void", "candidate_ready": False,
                    "metric": {"name": "rel_quality", "value": None}, "feedback": "three judge5 blocks void (gateway): re-run"}
        per = {}
        for i, t in enumerate(tg):
            c4, w4 = q["four"][f"cand{i}"], q["four"][f"today{i}"]
            per[t["project"]] = {"candidate": c4, "today": w4, "rel": round(c4["mean_of_four"] - w4["mean_of_four"], 3),
                                 "md5": trows[i]["md5"], "tells": q["tells"].get(f"cand{i}", [])[:6],
                                 "tells_today": q["tells"].get(f"today{i}", [])[:3]}
        rel = round(sum(v["rel"] for v in per.values()) / len(per), 3)
        an = {}
        for pid, f in cands.items():
            a = BG.analyst(f, cfg)
            an[pid] = {k: a.get(k) for k in ("top", "middle", "bottom")}
        reals = {k: q["files"].get(k) for k in cfg["reals"]}
        return {"valid": True, "status": "ok", "metric": {"name": "rel_quality", "value": rel, "lower_is_better": False},
                "feedback": (f"judge5 blind block (20 runs per file, twins, 2 real battles unlabelled in the same calls): mean over the two "
                             f"games {rel:+.2f}. Per game: " + "; ".join(
                                 f"{pid}: {v['candidate']['mean_of_four']:.2f} (file {v['candidate']['file']}, twins {v['candidate']['min']}-"
                                 f"{v['candidate']['max']}) vs today's {v['today']['mean_of_four']:.2f} = {v['rel']:+.2f}; tells {v['tells']}"
                                 for pid, v in per.items())
                             + f". Reals {reals}. Originality {[(p, o['worst']) for p, o in orig.items()]}. Difference analyst "
                             f"(NOT the score): {json.dumps(an, ensure_ascii=False)[:2500]}. Changed files {changed}; no-harm "
                             f"{len(cfg['no_harm'])} non-battle screens at today's bytes; the family's other battles (verdicts ok): {family}."),
                "extra": {"per_game": per, "reals": reals, "originality": orig, "analyst": an, "changed_files": changed, "family_battles": family,
                          "targets_md5": key, "candidate_png": {p: str(f) for p, f in cands.items()}, "judge5_calls": q["calls"],
                          "seconds": round(time.time() - t0, 1)}}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def log_event(cfg: dict[str, Any], ws: Path, patch: Path, result: dict[str, Any]) -> None:
    hyp = ""
    for name in ("hypothesis.md", "artifacts/hypothesis.md"):
        p = ws / name
        if p.is_file():
            hyp = p.read_text(encoding="utf-8", errors="replace")[:4000]
            break
    ev = {"at": time.strftime("%FT%TZ", time.gmtime()), "kind": "patch_result", "task": cfg["task_id"], "workspace": str(ws),
          "patch_md5": hashlib.md5(patch.read_bytes()).hexdigest() if patch.is_file() else None, "hypothesis": hyp,
          "valid": result.get("valid"), "reason_code": result.get("reason_code"), "metric": (result.get("metric") or {}).get("value"),
          "feedback": str(result.get("feedback"))[:5000], "extra": result.get("extra")}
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
    patch, ws = Path(a.artifact), Path(a.workspace)
    try:
        result = evaluate(patch, cfg, ws)
    except Exception as e:  # noqa: BLE001 - reported with its trace
        result = {"valid": False, "status": "evaluator_error", "reason_code": "evaluator_exception", "candidate_ready": False,
                  "metric": {"name": "rel_quality", "value": None}, "feedback": f"{type(e).__name__}: {e}",
                  "extra": {"trace": traceback.format_exc()[-2000:]}}
    if result.get("reason_code") != "reviewer_void":
        log_event(cfg, ws, patch, result)
    Path(a.out).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
