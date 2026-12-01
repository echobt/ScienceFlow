"""Search (a): score a VERIFICATION HARNESS (a GridReviewer variant) on a frozen calibration set.

The artifact is `artifacts/harness.json`, a reviewer variant:
  {"name": "...", "criteria": {"key": [weight, "description"], ...}, "n_refs": 2..4, "crop": "whole"|"regions",
   "primary": "<model>", "runs": 1..5, "aggregate": "mean"|"median", "effort": "low"|"medium"|"high"}
The calibration set (task_config.json `calibration`, root-owned, the workers never see the file names):
  - real:  real shipped screens of hit games (held out: never used as the in-call references of their own kind);
  - ours:  our screens with a known blind-judge score (MERGE_NOTES / lane tables, same bytes), weak and strong;
  - pairs: owner picks (the owner chose A over B on the same screen) and past judge pairs.
Each item is reviewed WITH >= 2 real references of its kind from the task's reference pool (never itself).

Metrics (all from the same block; the harness pays them all):
  sep    = AUC that a real screen scores above one of ours (1.0 = always), and the gap mean(real) - mean(ours);
  rank   = Spearman correlation of our screens' scores with their known judge scores;
  picks  = fraction of owner / judge pairs ordered like the owner / the judge;
  stable = 1 - mean spread of the twins (0.5 = a spread of 0.5 point), from 3 twins of 3 items;
  cost   = gateway USD of the block (tokens x the model's price, from the calls' usage).
fitness = 0.35*sep_auc + 0.25*max(rank,0) + 0.25*picks + 0.15*stable - 0.02*max(0, cost - cost_ref)
A block with a failed call is void and re-run (never scored). The worker reads every per-item score and reason.

usage: python verify_eval.py --artifact HARNESS_JSON --task-config TASK_JSON --workspace WS --out RESULT_JSON
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import statistics
import sys
import time
import traceback
from pathlib import Path
from typing import Any

# USD per 1M tokens (input, output) of Opus 5.5 as gomodel prices it: the 55 reviewer calls of 01/12 00:08-00:14Z cost
# 0.821 USD for 57 530 in / 29 545 out tokens, and single rows give 20 USD/M out -> 4 USD/M in. Fable 5.2 has no priced
# reviewer row tonight (every Fable request was answered by Opus): a Fable answer is costed at Opus' price and flagged.
OPUS_PRICE = (4.0, 20.0)


def load_reviewer(repo: str):
    base = Path(repo) / "scienceflow" / "research" / "quality" / "evaluator"
    pkg = "sf_eval_pkg"
    import types

    mod = types.ModuleType(pkg)
    mod.__path__ = [str(base)]
    sys.modules[pkg] = mod
    for name in ("vision_review", "grid_review"):
        spec = importlib.util.spec_from_file_location(f"{pkg}.{name}", base / f"{name}.py")
        m = importlib.util.module_from_spec(spec)
        sys.modules[f"{pkg}.{name}"] = m
        spec.loader.exec_module(m)
    return sys.modules[f"{pkg}.vision_review"], sys.modules[f"{pkg}.grid_review"]


def fail(reason: str, feedback: str, **extra: Any) -> dict[str, Any]:
    return {"valid": False, "status": "invalid_candidate", "reason_code": reason, "metric": {"name": "harness_fitness", "value": None},
            "feedback": feedback, "extra": extra}


def auc(pos: list[float], neg: list[float]) -> float:
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def spearman(a: list[float], b: list[float]) -> float:
    def ranks(x):
        order = sorted(range(len(x)), key=lambda i: x[i])
        r = [0.0] * len(x)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and x[order[j + 1]] == x[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2
            i = j + 1
        return r
    ra, rb = ranks(a), ranks(b)
    ma, mb = statistics.fmean(ra), statistics.fmean(rb)
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    den = (sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb)) ** 0.5
    return num / den if den else 0.0


def validate(h: dict[str, Any], cfg: dict[str, Any]) -> str | None:
    lim = cfg["limits"]
    if not isinstance(h, dict):
        return "the harness must be a JSON object"
    crit = h.get("criteria")
    if not isinstance(crit, dict) or not 3 <= len(crit) <= lim["max_criteria"]:
        return f"criteria: a mapping of 3 to {lim['max_criteria']} criteria"
    for k, v in crit.items():
        if not (isinstance(v, list) and len(v) == 2 and isinstance(v[0], (int, float)) and v[0] > 0 and isinstance(v[1], str)
                and 10 <= len(v[1]) <= 300 and k.isidentifier()):
            return f"criterion {k!r}: [weight > 0, description of 10-300 chars], key an identifier"
    if not lim["min_refs"] <= int(h.get("n_refs", 2)) <= lim["max_refs"]:
        return f"n_refs must be {lim['min_refs']}..{lim['max_refs']} (owner rule: at least two real references per call)"
    if h.get("crop", "whole") not in ("whole", "regions"):
        return "crop: whole | regions"
    if h.get("primary", cfg["models"][0]) not in cfg["models"]:
        return f"primary must be one of {cfg['models']}"
    if not 1 <= int(h.get("runs", 3)) <= lim["max_runs"]:
        return f"runs 1..{lim['max_runs']}"
    if h.get("aggregate", "mean") not in ("mean", "median"):
        return "aggregate: mean | median"
    if h.get("effort", "high") not in ("low", "medium", "high"):
        return "effort: low | medium | high"
    calls = len(cfg["calibration"]["items"]) * int(h.get("runs", 3)) * (3 if h.get("crop") == "regions" else 1)
    if calls > lim["max_calls"]:
        return f"this harness needs {calls} calls on the calibration set, limit {lim['max_calls']}"
    blob = json.dumps(h).lower()
    for t in cfg.get("forbidden_tokens", []):
        if t in blob:
            return f"the harness names {t!r}: it must judge pictures, not recognise the calibration files"
    return None


def evaluate(art: Path, cfg: dict[str, Any], ws: Path) -> dict[str, Any]:
    t0 = time.time()
    try:
        h = json.loads(art.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return fail("bad_json", f"artifacts/harness.json is not valid JSON: {e}")
    bad = validate(h, cfg)
    if bad:
        return fail("bad_harness", bad)
    spent = 0.0
    ev_path = Path(cfg["events_path"])
    if ev_path.is_file():
        for line in ev_path.read_text(encoding="utf-8").splitlines():
            try:
                spent += float((json.loads(line).get("extra") or {}).get("cost_usd") or 0)
            except ValueError:
                pass
    if spent >= float(cfg["gateway_cap_usd"]):
        return fail("budget_cap", f"the task's reviewer budget is spent: {spent:.2f} of {cfg['gateway_cap_usd']} USD; "
                    "no more harness can be scored in this run")
    vr, gr = load_reviewer(cfg["scienceflow_repo"])
    rc = gr.ReviewerConfig(name=str(h.get("name", "variant"))[:60],
                           criteria={k: (float(v[0]), v[1]) for k, v in h["criteria"].items()},
                           n_refs=int(h.get("n_refs", 2)), crop=h.get("crop", "whole"),
                           primary=h.get("primary", cfg["models"][0]), fallback=cfg.get("fallback"),
                           runs=int(h.get("runs", 3)), aggregate=h.get("aggregate", "mean"), effort=h.get("effort", "high"),
                           twins=False)
    rev = cfg["reviewer"]
    t = vr.VisionReviewer.from_omo_provider(models_json=rev["models_json"],
                                             headers={"X-GoModel-User-Path": rev.get("user_path", "/agents/scienceflow/verify")})
    log = Path(cfg["events_path"]).with_name("verify_calls.jsonl")
    g = gr.GridReviewer(t, rc, log_path=log)
    cal = cfg["calibration"]
    pool = {k: [Path(p) for p in v] for k, v in cal["ref_pool"].items()}
    items, refs_for, kind_of = {}, {}, {}
    for it in cal["items"]:
        p = Path(it["path"])
        # never itself; other games first, then its own game, so every item gets the same number of references
        cands = [r for r in pool[it["kind"]] if r != p and r.parent.name != p.parent.name]
        cands += [r for r in pool[it["kind"]] if r != p and r.parent.name == p.parent.name]
        items[it["id"]] = p
        refs_for[it["id"]] = cands[: rc.n_refs]
        kind_of[it["id"]] = cal["kind_names"][it["kind"]]
    twin_ids = cal["twin_items"]
    stable_cfg = gr.ReviewerConfig(**{**rc.__dict__, "twins": True, "runs": 1})
    for attempt in range(3):
        out = g.score_items(items, refs_for, kind_of, parallel=int(rev.get("parallel", 10)))
        g2 = gr.GridReviewer(t, stable_cfg, log_path=log)
        tw = g2.score_items({i: items[i] for i in twin_ids}, refs_for, kind_of, twins_for=tuple(twin_ids),
                            parallel=int(rev.get("parallel", 10)))
        if not out["void"] and not tw["void"]:
            break
    else:
        return {"valid": False, "status": "evaluator_error", "reason_code": "reviewer_void", "candidate_ready": False,
                "metric": {"name": "harness_fitness", "value": None},
                "feedback": f"three blocks void (failed calls {out['failed_calls']}+{tw['failed_calls']}): gateway trouble, re-run"}
    sc = {i: out["items"][i]["score"] for i in items}
    meta = {it["id"]: it for it in cal["items"]}
    real = [sc[i] for i in sc if meta[i]["group"] == "real"]
    ours = [sc[i] for i in sc if meta[i]["group"] == "ours"]
    sep_auc = auc(real, ours)
    gap = statistics.fmean(real) - statistics.fmean(ours)
    known = [(sc[i], meta[i]["known"]) for i in sc if meta[i]["group"] == "ours" and meta[i].get("known") is not None]
    rank = spearman([a for a, _ in known], [b for _, b in known])
    pair_ok = []
    for pr in cal["pairs"]:
        a, b = sc[pr["better"]], sc[pr["worse"]]
        pair_ok.append(1.0 if a > b else 0.5 if a == b else 0.0)
    picks = statistics.fmean(pair_ok)
    spreads = [tw["mean_of_four"][i]["max"] - tw["mean_of_four"][i]["min"] for i in twin_ids if i in tw["mean_of_four"]]
    spread = statistics.fmean(spreads) if spreads else 9.0
    stable = max(0.0, 1.0 - spread)
    tok_in = sum((r.get("tokens") or [0, 0])[0] or 0 for r in out["rows"] + tw["rows"])
    tok_out = sum((r.get("tokens") or [0, 0])[1] or 0 for r in out["rows"] + tw["rows"])
    answered = {}
    for blk in (out, tw):
        for k, v in blk["answered_by"].items():
            answered[k] = answered.get(k, 0) + v
    fable_calls = sum(v for k, v in answered.items() if "fable" in k)
    cost = tok_in / 1e6 * OPUS_PRICE[0] + tok_out / 1e6 * OPUS_PRICE[1]
    fitness = 0.35 * sep_auc + 0.25 * max(rank, 0.0) + 0.25 * picks + 0.15 * stable - 0.02 * max(0.0, cost - cfg["cost_ref_usd"])
    per_item = [{"id": i, "group": meta[i]["group"], "kind": meta[i]["kind"], "known": meta[i].get("known"), "score": round(sc[i], 2),
                 "per": out["items"][i]["per"]} for i in items]
    pairs_view = [{"better": pr["better"], "worse": pr["worse"], "source": pr["source"], "scores": [round(sc[pr["better"]], 2), round(sc[pr["worse"]], 2)]}
                  for pr in cal["pairs"]]
    res = {"valid": True, "status": "ok", "metric": {"name": "harness_fitness", "value": round(fitness, 4), "lower_is_better": False},
           "feedback": (f"fitness {fitness:.3f}: sep AUC {sep_auc:.3f} (real {statistics.fmean(real):.2f} vs ours "
                        f"{statistics.fmean(ours):.2f}, gap {gap:.2f}); rank rho {rank:.3f} on {len(known)} screens with a known "
                        f"judge score; pairs {picks:.2f} ({sum(1 for x in pair_ok if x == 1)} of {len(pair_ok)}); twin spread "
                        f"{spread:.2f} (stable {stable:.2f}); cost {cost:.2f} USD ({tok_in} in / {tok_out} out tokens); answered "
                        f"{answered}. Per item: {per_item}. Pairs: {pairs_view}."),
           "extra": {"fitness": fitness, "sep_auc": sep_auc, "gap": gap, "rank_rho": rank, "pairs": picks, "twin_spread": spread,
                     "cost_usd": cost, "cost_priced_as_opus_for_fable_calls": fable_calls, "answered_by": answered, "harness": rc.describe(), "per_item": per_item,
                     "pairs_view": pairs_view, "calls": out["calls"] + tw["calls"], "seconds": round(time.time() - t0, 1)}}
    return res


def log_event(cfg: dict[str, Any], ws: Path, art: Path, result: dict[str, Any]) -> None:
    hyp = (ws / "hypothesis.md").read_text(encoding="utf-8", errors="replace")[:4000] if (ws / "hypothesis.md").is_file() else ""
    try:
        harness = json.loads(art.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        harness = None
    ev = {"at": time.strftime("%FT%TZ", time.gmtime()), "kind": "harness_result", "task": cfg["task_id"], "workspace": str(ws),
          "hypothesis": hyp, "harness": harness, "valid": result.get("valid"), "reason_code": result.get("reason_code"),
          "metric": (result.get("metric") or {}).get("value"), "feedback": str(result.get("feedback"))[:6000],
          "extra": {k: v for k, v in (result.get("extra") or {}).items() if k != "per_item"},
          "per_item": (result.get("extra") or {}).get("per_item")}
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
    except Exception as e:  # noqa: BLE001 - reported as an evaluator error with its trace
        result = {"valid": False, "status": "evaluator_error", "reason_code": "evaluator_exception", "candidate_ready": False,
                  "metric": {"name": "harness_fitness", "value": None}, "feedback": f"{type(e).__name__}: {e}",
                  "extra": {"trace": traceback.format_exc()[-2000:]}}
    if result.get("reason_code") != "reviewer_void":
        log_event(cfg, ws, art, result)
    Path(a.out).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
