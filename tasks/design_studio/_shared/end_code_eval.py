"""Code search on the duel END (lane dend7): score a patch of ds_engine on the ends of THREE projects of the family.

The artifact is `artifacts/candidate.patch` (unified diff, LF, paths ds_engine/...). Scored by:
1. contract (lane sflow's ds_eval.check_contract, unchanged): applies on the frozen base 49 tree, compiles, touches only the
   allowed files (the duel end's templates and one NEW file), no CRLF, adds no forbidden token;
2. compose (ds_eval.compose, in process, a private cache-emptied copy of the frozen seed root, every paid or model call
   refused, 0 USD): the three target ends (Airain nouveau-jeu-562891, Filon filon-e49078, filon-ath-essai) with the engine's
   verdicts true; the family end dhr-airain-frais1 may change but keeps base 49's verdicts (logic and finish true);
3. no harm: every OTHER duel screen of the four projects (home, battle, deck, shop, map, chest opening: they import the end
   kit) keeps base 49's bytes;
4. originality (owner rule): the engine's originality judge, 3 runs, CR 130 / 205 / 206, Rush Royale 081, TFT 133, WR 146,
   and our other game's end (Filon's base 49 end for Airain's, Airain's for Filon's): WORST median over the reals 4 or less on
   every changed target, against the other game not above base 49's own (9);
5. score = judge5's blind block: each CHANGED target end and its base-49 end, each with three twins, and two real ends, in
   the SAME calls, 2 x 5 runs per file; an unchanged end has rel 0 exactly (not judged). rel_quality = Airain's rel minus
   the family penalty: max(0, -0.15 - rel_Filon) + max(0, -0.15 - rel_ath) (the brief: Filon's and ath's ends not lower than
   base 49's by more than 0.15);
6. duplicate gate: three ends with the bytes of an earlier candidate are refused.
usage: python end_code_eval.py --artifact PATCH --task-config TASK_JSON --workspace WS --out RESULT_JSON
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
EG = _load("sf_end_gen_eval", "end_gen_eval.py")


PROBE = "scienceflow-evaluator-probe"   # the workspace of ScienceFlow's preflight runs of the validation samples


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
        if PROBE in str(ev.get("workspace")):   # a preflight probe is not a worker's candidate
            continue
        if k and ev.get("reason_code") not in ("reviewer_void", "evaluator_exception"):
            out[k] = f"{ev.get('at')} metric {ev.get('metric')} {ev.get('reason_code') or 'scored'}"
    return out


def evaluate(patch: Path, cfg: dict[str, Any], ws: Path) -> dict[str, Any]:
    t0 = time.time()
    work = Path(tempfile.mkdtemp(prefix="sfec_", dir=cfg["scratch_dir"]))
    try:
        bad, tree, changed = DS.check_contract(patch, cfg, work)
        if bad:
            return bad
        tg, fam, nh = cfg["targets"], cfg.get("family_ends", []), cfg["no_harm"]
        projects = sorted({j["project"] for j in tg + fam + nh})
        root = work / "root"
        DS.private_root(Path(cfg["seed_root"]), root, projects)
        jobs = [{"project": j["project"], "screen": j["screen"], "out": str(work / "out" / f"{n}{i}")}
                for n, lst in (("t", tg), ("f", fam), ("nh", nh)) for i, j in enumerate(lst)]
        rows = DS.compose(work, root, jobs, cfg["engine_python"], int(cfg["compose_timeout_sec"]))
        trows, frows, nrows = rows[:len(tg)], rows[len(tg):len(tg) + len(fam)], rows[len(tg) + len(fam):]
        for t, r in zip(tg, trows):
            if "error" in r:
                return fail("compose_failed", f"{t['project']} end did not compose: {r['error']}", changed=changed)
            verd = {k: r[k] for k in ("logic", "finish", "colour")}
            if not all(verd.values()):
                return fail("verdict_false", f"{t['project']} end: engine verdicts {verd}; logic {r.get('problems')}; finish "
                            f"{r.get('finish_list')}; colour {r.get('colour_issues')}", changed=changed)
        fam_bad = [f"{j['project']}: {r.get('error') or {k: r.get(k) for k in ('logic', 'finish', 'colour')}}" for j, r in zip(fam, frows)
                   if "error" in r or not all(r.get(k) for k in j.get("must", ("logic", "finish")))]
        if fam_bad:
            return fail("family_verdict_false", f"the family's other end must keep base 49's verdicts: {fam_bad}", changed=changed)
        harm = [{"screen": f"{j['project']}/{j['screen']}", "want": j["md5"][:10], "got": (r.get("md5") or r.get("error", ""))[:60]}
                for j, r in zip(nh, nrows) if r.get("md5") != j["md5"]]
        if harm:
            return fail("no_harm_failed", f"other duel screens changed: {harm[:8]} ({len(harm)} in all): the rule must change the "
                        "duel END only", changed=changed, harm=harm)
        same = [t["project"] for t, r in zip(tg, trows) if r["md5"] == t["witness_md5"]]
        if tg[0]["project"] in same:
            return fail("same_as_witness", "Airain's end came out with base 49's exact bytes: the patch changes nothing on it", changed=changed)
        key = hashlib.md5("|".join(r["md5"] for r in trows).encode()).hexdigest()
        seen = seen_md5s(cfg)
        if key in seen:
            return fail("duplicate_picture", f"these three ends were already scored ({seen[key]}): change the hypothesis",
                        changed=changed, targets_md5=key)
        keep = Path(cfg["events_path"]).parent / "candidates"
        keep.mkdir(parents=True, exist_ok=True)
        cands, orig = {}, {}
        for t, r in zip(tg, trows):
            if r["md5"] == t["witness_md5"]:
                continue
            dst = keep / f"{r['md5'][:10]}_{t['project'][:12]}.png"
            if not dst.exists():
                shutil.copyfile(r["file"], dst)
            cands[t["project"]] = dst
            c2 = dict(cfg, family_ref=t["family_ref"])
            worst, famv, rows_o = EG.originality(dst, c2)
            orig[t["project"]] = {"worst": worst, "family": famv, "refs": rows_o}
            if worst > float(cfg["originality_max"]) or famv > float(cfg["family_max"]):
                return fail("originality_failed", f"{t['project']}: originality WORST {worst} over the real ends (limit "
                            f"{cfg['originality_max']}), {famv} against our other game's end (limit {cfg['family_max']}): {rows_o}",
                            changed=changed, targets_md5=key, originality=orig)
        files, tw = {}, []
        for i, t in enumerate(tg):
            if t["project"] in cands:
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
            if t["project"] not in cands:
                per[t["project"]] = {"rel": 0.0, "unchanged": True, "md5": trows[i]["md5"]}
                continue
            c4, w4 = q["four"][f"cand{i}"], q["four"][f"today{i}"]
            per[t["project"]] = {"candidate": c4, "today": w4, "rel": round(c4["mean_of_four"] - w4["mean_of_four"], 3),
                                 "md5": trows[i]["md5"], "tells": q["tells"].get(f"cand{i}", [])[:8],
                                 "tells_today": q["tells"].get(f"today{i}", [])[:4]}
        a, f2, t3 = (per[t["project"]]["rel"] for t in tg)
        penalty = max(0.0, -0.15 - f2) + max(0.0, -0.15 - t3)
        rel = round(a - penalty, 3)
        an = {}
        if tg[0]["project"] in cands:
            try:
                x = BG.analyst(cands[tg[0]["project"]], cfg)
                an = {k: x.get(k) for k in ("top", "middle", "bottom")}
            except Exception as e:  # noqa: BLE001 - advice only
                an = {"error": f"{type(e).__name__}: {e}"[:200]}
        reals = {k: q["files"].get(k) for k in cfg["reals"]}
        famrows = {j["project"]: {"base49": j["md5"][:10], "now": r.get("md5", "")[:10], "verdicts": {k: r.get(k) for k in ("logic", "finish", "colour")}}
                   for j, r in zip(fam, frows)}

        def line(pid, v):
            if v.get("unchanged"):
                return f"{pid}: unchanged (rel 0)"
            return (f"{pid}: {v['candidate']['mean_of_four']:.2f} (file {v['candidate']['file']}, twins {v['candidate']['min']}-"
                    f"{v['candidate']['max']}) vs base 49's {v['today']['mean_of_four']:.2f} = {v['rel']:+.2f}; tells {v['tells']}")
        return {"valid": True, "status": "ok", "metric": {"name": "rel_quality", "value": rel, "lower_is_better": False},
                "feedback": (f"judge5 blind block (20 runs per file, twins, 2 real ends unlabelled in the same calls): Airain {a:+.2f}, "
                             f"Filon {f2:+.2f}, ath {t3:+.2f}, family penalty {penalty:.2f}, metric {rel:+.2f} (goal: Airain's end 7.0 or "
                             "more with Filon and ath not lower than base 49 by more than 0.15). Per game: "
                             + "; ".join(line(pid, v) for pid, v in per.items())
                             + f". Reals {reals}. Originality {[(p, o['worst'], o['family']) for p, o in orig.items()]}. Difference analyst on "
                             f"Airain (NOT the score): {json.dumps(an, ensure_ascii=False)[:2500]}. Changed files {changed}; no-harm {len(nh)} "
                             f"other duel screens at base 49's bytes; the family's other end: {famrows}."),
                "extra": {"per_game": per, "penalty": penalty, "reals": reals, "originality": orig, "analyst": an, "changed_files": changed,
                          "family_ends": famrows, "targets_md5": key, "candidate_png": {p: str(f) for p, f in cands.items()},
                          "judge5_calls": q["calls"], "seconds": round(time.time() - t0, 1)}}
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
          "patch": patch.read_text(encoding="utf-8", errors="replace")[:30000] if patch.is_file() else None,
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
    except Exception as e:  # noqa: BLE001 - reported with its trace
        result = {"valid": False, "status": "evaluator_error", "reason_code": "evaluator_exception", "candidate_ready": False,
                  "metric": {"name": "rel_quality", "value": None}, "feedback": f"{type(e).__name__}: {e}",
                  "extra": {"trace": traceback.format_exc()[-2000:]}}
    if result.get("reason_code") != "reviewer_void" and PROBE not in str(ws):   # preflight probes stay out of the live log
        log_event(cfg, ws, patch, result)
    Path(a.out).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
