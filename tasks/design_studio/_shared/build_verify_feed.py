"""Build the knowledge feed of ds-verify-harness (astra, openbot): what we know about judging our screens.

feed/README.md               the task in one page, how to read the feed
feed/baselines.md            the two measured baselines on the calibration set (numbers, per item, per pair)
feed/calibration.md          the items (id, group, kind, known judge score) and pairs (never the file paths)
feed/knowledge/judge_lessons.md  METHOD.md sections on the judge (10.18-10.24: twins, blind codes, drift, controls)
feed/knowledge/grid_review.py    the reviewer's code (how the prompt is built, how the grid is scored)
feed/knowledge/events.jsonl  LIVE: every harness tried in this task and its measured result (both workers)
usage: build_verify_feed.py FEED TASK_JSON SELFTEST_DIR METHOD_MD
"""
import json
import re
import shutil
import sys
from pathlib import Path

feed, cfg = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
selftest, method = Path(sys.argv[3]), Path(sys.argv[4])
if feed.exists():
    shutil.rmtree(feed)
(feed / "knowledge").mkdir(parents=True)
cal = cfg["calibration"]
lines = ["# Calibration set (ids and kinds only; the evaluator holds the files)\n",
         "| id | group | kind | known judge score |", "|---|---|---|---|"]
for it in cal["items"]:
    lines.append(f"| {it['id']} | {it['group']} | {it['kind']} | {it.get('known', '')} |")
lines += ["\n## Pairs (better > worse)\n"] + [f"- {p['better']} > {p['worse']}: {p['source']}" for p in cal["pairs"]]
lines += ["\nKnown scores: the studio's single-question blind judge (Fable/Opus era, mean of two blocks, twins), same "
          "bytes. Real items are held out of the references shown with their own kind's calls when possible. "
          f"Twins are measured on {', '.join(cal['twin_items'])}."]
(feed / "calibration.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
base = ["# Baselines measured on this calibration set (01/12 01:55Z, same evaluator)\n"]
for name in ("grid8", "single"):
    p = selftest / f"{name}.json"
    if not p.is_file():
        continue
    r = json.loads(p.read_text())
    ex = r.get("extra") or {}
    base.append(f"## {name}: fitness {r['metric']['value']}\n\nharness: `{json.dumps(ex.get('harness'))}`\n\n"
                f"sep_auc {ex['sep_auc']:.3f}, gap {ex['gap']:.2f}, rank_rho {ex['rank_rho']:.3f}, pairs {ex['pairs']:.3f}, "
                f"twin spread {ex['twin_spread']:.2f}, cost {ex['cost_usd']:.2f} USD, answered {ex['answered_by']}\n")
    base.append("| id | group | kind | known | score |\n|---|---|---|---|---|")
    base += [f"| {i['id']} | {i['group']} | {i['kind']} | {i.get('known') or ''} | {i['score']} |" for i in ex["per_item"]]
    base.append("\n" + "\n".join(f"- pair {v['better']} > {v['worse']}: {v['scores']} ({v['source']})" for v in ex["pairs_view"]) + "\n")
base.append("Reading: both baselines separate real hits from ours perfectly, but compress our screens into 5-7 and order "
            "the owner's picks AGAINST the owner (the owner picked 26/11 versions the reviewers like less). Room to gain: rank_rho, pairs.\n")
(feed / "baselines.md").write_text("\n".join(base), encoding="utf-8")
text = method.read_text(encoding="utf-8")
parts = re.split(r"(?m)^(?=#{2,3} )", text)
keep = [p for p in parts if re.search(r"10\.(1[89]|2[0-4])\b|jumeaux|twins|judge|juge", p[:200], re.I)]
(feed / "knowledge" / "judge_lessons.md").write_text("# METHOD.md: the judge's lessons (verbatim)\n\n" + "\n".join(keep)[:60000], encoding="utf-8")
shutil.copyfile(Path(cfg["scienceflow_repo"]) / "scienceflow" / "research" / "quality" / "evaluator" / "grid_review.py",
                feed / "knowledge" / "grid_review.py")
ev = Path(cfg["events_path"])
ev.parent.mkdir(parents=True, exist_ok=True)
ev.touch()
(feed / "knowledge" / "events.jsonl").symlink_to(ev)
(feed / "README.md").write_text("""# Knowledge feed: ds-verify-harness

Find the reviewer variant that best judges the Design Studio's screens. Read in this order: `baselines.md` (what the
current reviewers do on this set and where they fail), `calibration.md` (the items and pairs), `knowledge/grid_review.py`
(how your harness becomes a prompt and a score), `knowledge/judge_lessons.md` (what the studio learnt about blind
judging: twins, codes, drift, controls), `knowledge/events.jsonl` (LIVE: every harness tried here and its result).

Owner rule: every call shows >= 2 real hit screens of the same kind; the reviewer fills a criteria grid with reasons;
the score is computed from the grid. Your levers: the criteria (what, how many, weights, wording), the number of
references, whole screen vs thirds, the model, runs and their aggregate, the reasoning effort.
""", encoding="utf-8")
print("VERIFY_FEED_READY", sum(1 for p in feed.rglob("*") if p.is_file() or p.is_symlink()), "files; lessons chars", len("\n".join(keep)))
