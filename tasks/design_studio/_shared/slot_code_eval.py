"""Code search on the slot REELS title zone (lane dsafran): score a patch of ds_engine on the reels of THREE slot games
with their new logos (Caravane Safran, Aurora Horn, Rosee de Minuit dev copies): a rule of the slot family, read from the
project, never one game.
1. contract (lane sflow's `ds_eval.check_contract`, unchanged): applies on the frozen base 49 tree, compiles, only the
   allowed files, LF, no forbidden token (network, references, providers, game or project names);
2. compose (`ds_eval.compose`, in process, private cache-emptied copy of the witness root, every paid or model call
   refused): the three reels with every engine verdict true (logic, finish, colour);
3. no harm: every screen of the six seeded slot projects that is NOT a reels or loading screen keeps the witness's bytes;
   the reels and loading screens of the three production projects and the loadings of the three copies may change (a
   family rule) but must compose with every verdict true;
4. state: OCR of each candidate reels reads the plan's numbers in their places (as today) and no new word;
5. originality: the engine's judge, 3 runs, one reels screen of each of 8 real slot games: WORST median 4 or less on each;
6. score = judge5's blind block: the three candidate reels, the three new-logo reels of today's engine, production's
   Safran reels (today's logo), each with three twins, and two real reels, in the SAME calls, 2 calls x 5 runs per file.
   rel_quality = (Safran candidate - Safran PRODUCTION) + min(0, Aurora candidate - Aurora today) + min(0, Rosee
   candidate - Rosee today): the goal is Safran's new-logo reels not under production's while the two others hold;
   the feedback gives every number, the judge's tells and the difference analyst's notes (never the score);
7. duplicate gate: the three composed reels' md5 already scored are refused.
usage: python slot_code_eval.py --artifact PATCH --task-config TASK_JSON --workspace WS --out RESULT_JSON"""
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


DS = _load("sf_slot_ds_eval", "slot_ds_eval.py")   # lane sflow's ds_eval with the engine's stored colour verdict
BG = _load("sf_battle_gen_eval", "battle_gen_eval.py")
SG = _load("sf_slot_gen_eval", "slot_gen_eval.py")
_ask = BG.ask
BG.ask = lambda parts, step, tries=8: _ask(parts, "dsafran_judge5" if step == "sflow2_judge5" else step, tries)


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
    work = Path(tempfile.mkdtemp(prefix="sfsc_", dir=cfg["scratch_dir"]))
    try:
        bad, tree, changed = DS.check_contract(patch, cfg, work)
        if bad:
            return bad
        tg, nh, fam = cfg["targets"], cfg["no_harm"], cfg["family_screens"]
        jobs = [{"project": t["project"], "screen": t["screen"], "out": str(work / "out" / f"t{i}")} for i, t in enumerate(tg)]
        jobs += [{"project": j["project"], "screen": j["screen"], "out": str(work / "out" / f"nh{i}")} for i, j in enumerate(nh)]
        jobs += [{"project": j["project"], "screen": j["screen"], "out": str(work / "out" / f"fs{i}")} for i, j in enumerate(fam)]
        root = work / "root"
        DS.private_root(Path(cfg["seed_root"]), root, sorted({j["project"] for j in jobs}))
        rows = DS.compose(work, root, jobs, cfg["engine_python"], int(cfg["compose_timeout_sec"]))
        trows, nrows, frows = rows[: len(tg)], rows[len(tg): len(tg) + len(nh)], rows[len(tg) + len(nh):]
        for t, r in zip(tg, trows):
            if "error" in r:
                return fail("compose_failed", f"{t['label']} reels did not compose: {r['error']}", changed=changed)
            verd = {k: r[k] for k in ("logic", "finish", "colour")}
            if not all(verd.values()):
                return fail("verdict_false", f"{t['label']} reels: engine verdicts {verd}; logic {r.get('problems')}; finish "
                            f"{r.get('finish_list')}; colour {r.get('colour_issues')}", changed=changed)
        harm = [{"screen": f"{j['project']}/{j['screen']}", "want": j["md5"][:10], "got": (r.get("md5") or r.get("error", ""))[:80]}
                for j, r in zip(nh, nrows) if r.get("md5") != j["md5"]]
        if harm:
            return fail("no_harm_failed", f"other screens changed: {harm[:8]} ({len(harm)} in all): the rule must touch the reels "
                        "(and the loading) only", changed=changed, harm=harm)
        fam_bad = [f"{j['project']}/{j['screen']}: {r.get('error') or {k: r.get(k) for k in ('logic', 'finish', 'colour')}}"
                   for j, r in zip(fam, frows) if "error" in r or not all(r.get(k) for k in ("logic", "finish", "colour"))]
        if fam_bad:
            return fail("family_verdict_false", f"the family's other reels / loading screens must compose with every verdict true: {fam_bad}",
                        changed=changed)
        family = {f"{j['project']}/{j['screen']}": {"today": j["md5"][:10], "now": r["md5"][:10], "changed": r["md5"] != j["md5"]}
                  for j, r in zip(fam, frows)}
        if all(r["md5"] == t["witness_md5"] for t, r in zip(tg, trows)):
            return fail("same_as_witness", "the three reels came out with today's exact bytes: the patch changes nothing on them", changed=changed)
        key = hashlib.md5("|".join(r["md5"] for r in trows).encode()).hexdigest()
        seen = seen_md5s(cfg)
        if key in seen:
            return fail("duplicate_picture", f"these three reels were already scored ({seen[key]}): change the hypothesis",
                        changed=changed, targets_md5=key)
        keep = Path(cfg["events_path"]).parent / "candidates"
        keep.mkdir(parents=True, exist_ok=True)
        cands = {}
        for t, r in zip(tg, trows):
            dst = keep / f"{r['md5'][:10]}_{t['label']}.png"
            if not dst.exists():
                shutil.copyfile(r["file"], dst)
            cands[t["label"]] = dst
        for t in tg:
            g = SG.state_guard_simple(cands[t["label"]], t)
            if g:
                return fail("guard", f"{t['label']}: {g}", changed=changed, targets_md5=key)
        orig = {}
        for lab, f in cands.items():
            worst, rows_o = BG.originality(f, cfg)
            orig[lab] = {"worst": worst, "refs": rows_o}
            if worst > float(cfg["originality_max"]):
                return fail("originality_failed", f"{lab}: originality WORST {worst} > {cfg['originality_max']} against the real slots: "
                            f"{rows_o}", changed=changed, targets_md5=key, originality=orig)
        files, tw = {}, []
        for t in tg:
            files[f"cand_{t['label']}"] = cands[t["label"]]
            files[f"today_{t['label']}"] = Path(t["witness_png"])
            tw += [f"cand_{t['label']}", f"today_{t['label']}"]
        files["production_safran"] = Path(cfg["production_png"])
        tw.append("production_safran")
        files.update({k: Path(v) for k, v in cfg["reals"].items()})
        for _ in range(3):
            q = BG.judge5_block(files, tuple(tw), work / "judge5")
            if not q["void"]:
                break
        else:
            return {"valid": False, "status": "evaluator_error", "reason_code": "reviewer_void", "candidate_ready": False,
                    "metric": {"name": "rel_quality", "value": None}, "feedback": "three judge5 blocks void (gateway): re-run"}
        f4 = q["four"]
        per = {}
        for t in tg:
            lab = t["label"]
            per[lab] = {"candidate": f4[f"cand_{lab}"], "today": f4[f"today_{lab}"],
                        "rel_today": round(f4[f"cand_{lab}"]["mean_of_four"] - f4[f"today_{lab}"]["mean_of_four"], 3),
                        "md5": cands[lab].name[:10], "tells": q["tells"].get(f"cand_{lab}", [])[:6]}
        prod = f4["production_safran"]
        s_vs_prod = round(f4["cand_safran"]["mean_of_four"] - prod["mean_of_four"], 3)
        rel = round(s_vs_prod + min(0.0, per["aurora"]["rel_today"]) + min(0.0, per["rosee"]["rel_today"]), 3)
        an = {}
        for lab, f in cands.items():
            if lab == "safran":
                try:
                    a = SG.analyst(f, cfg)
                    an[lab] = {k: a.get(k) for k in ("per", "different", "missing", "top_fix")}
                except Exception as e:  # noqa: BLE001 - advice only
                    an[lab] = {"error": str(e)[:200]}
        reals = {k: q["files"].get(k) for k in cfg["reals"]}
        return {"valid": True, "status": "ok", "metric": {"name": "rel_quality", "value": rel, "lower_is_better": False},
                "feedback": (f"judge5 blind block (20 runs per file, twins, 2 real reels unlabelled in the same calls): rel_quality {rel:+.2f} = "
                             f"Safran candidate {f4['cand_safran']['mean_of_four']:.2f} vs Safran PRODUCTION (today's logo) {prod['mean_of_four']:.2f} "
                             f"({s_vs_prod:+.2f}) + Aurora / Rosee losses only. Per game vs today's new-logo reels: " + "; ".join(
                                 f"{lab}: {v['candidate']['mean_of_four']:.2f} (file {v['candidate']['file']}, twins {v['candidate']['min']}-"
                                 f"{v['candidate']['max']}) vs {v['today']['mean_of_four']:.2f} = {v['rel_today']:+.2f}; tells {v['tells'][:4]}"
                                 for lab, v in per.items())
                             + f". Reals {reals}. Originality {[(p, o['worst']) for p, o in orig.items()]}. Difference analyst on Safran "
                             f"(two real reels beside it, NOT the score): {json.dumps(an, ensure_ascii=False)[:2200]}. Changed files {changed}; "
                             f"no-harm {len(nh)} screens at today's bytes; family reels / loading (verdicts ok): {family}."),
                "extra": {"per_game": per, "production_safran": prod, "safran_vs_production": s_vs_prod, "reals": reals,
                          "originality": orig, "analyst": an, "changed_files": changed, "family": family, "targets_md5": key,
                          "candidate_png": {p: str(f) for p, f in cands.items()}, "judge5_calls": q["calls"], "seconds": round(time.time() - t0, 1)}}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def log_event(cfg: dict[str, Any], ws: Path, patch: Path, result: dict[str, Any]) -> None:
    hyp = ""
    for name in ("hypothesis.md", "artifacts/hypothesis.md"):
        if (ws / name).is_file():
            hyp = (ws / name).read_text(encoding="utf-8", errors="replace")[:4000]
            break
    ev = {"at": time.strftime("%FT%TZ", time.gmtime()), "kind": "patch_result", "task": cfg["task_id"], "workspace": str(ws),
          "patch_md5": hashlib.md5(patch.read_bytes()).hexdigest() if patch.is_file() else None, "hypothesis": hyp,
          "valid": result.get("valid"), "reason_code": result.get("reason_code"), "metric": (result.get("metric") or {}).get("value"),
          "feedback": str(result.get("feedback"))[:6000], "extra": result.get("extra")}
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
    except Exception as e:  # noqa: BLE001
        result = {"valid": False, "status": "evaluator_error", "reason_code": "evaluator_exception", "candidate_ready": False,
                  "metric": {"name": "rel_quality", "value": None}, "feedback": f"{type(e).__name__}: {e}",
                  "extra": {"trace": traceback.format_exc()[-2000:]}}
    if result.get("reason_code") != "reviewer_void":
        log_event(cfg, ws, patch, result)
    Path(a.out).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
