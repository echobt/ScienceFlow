"""Build the knowledge feed of a Design Studio ScienceFlow task: what we already know, as files a worker can read.

The feed is a folder linked read-only into every worker as `dataset/` (ScienceFlow's `inputs.path`):

  dataset/README.md                 how to read the folder, the task's rules in one page
  dataset/knowledge/lessons.md      METHOD.md sections that bear on the target screen kind (judge, twins, lessons)
  dataset/knowledge/lanes.md        each earlier lane on this screen: its verdict (first section of its report)
  dataset/knowledge/merge_notes.md  the newest MERGE_NOTES entries (what is in production and why)
  dataset/knowledge/real_screens.md the real shipped screens of this kind: per game, the annotation's layout, design
                                    rules, palette and texts (Omni's library), and why the studio judges score them 9
  dataset/knowledge/events.jsonl    every earlier hypothesis + result of this task (the evaluator appends; read-only here)
  dataset/base/ds_engine/<files>    the editable files at today's bytes (the patch is made against these)
  dataset/witness/today.png         today's screen (the witness), dataset/refs/*.jpg the real screens shown to workers

What the worker never sees: the reviewer's prompt, the controls' file names or codes, the judge's calls.

usage (astra, Omni venv): python build_feed.py FEED_DIR TASK_JSON
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

feed, cfg = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
k = cfg["knowledge"]
if feed.exists():
    shutil.rmtree(feed)
(feed / "knowledge").mkdir(parents=True)
(feed / "witness").mkdir()
(feed / "refs").mkdir()


def sections(md: str, wanted: list[str]) -> str:
    """The `## `/`### ` sections of a markdown file whose title or body matches one of the regexes."""
    parts = re.split(r"(?m)^(?=#{2,3} )", md)
    keep = [p for p in parts if any(re.search(w, p, re.I) for w in wanted)]
    return "\n".join(keep)


method = Path(k["method_md"]).read_text(encoding="utf-8")
lessons = sections(method, k["method_patterns"])
(feed / "knowledge" / "lessons.md").write_text(
    "# Lessons from the studio's METHOD.md that bear on this screen (verbatim sections)\n\n"
    "Every claim here was measured with the same blind judge and twins; a lesson that says « lost » means a version\n"
    "scored under today's screen in the same calls.\n\n" + lessons[: int(k.get("method_max_chars", 60000))], encoding="utf-8")

lanes_out = ["# Earlier lanes on this screen: their verdicts (first section of each report, verbatim)\n"]
for rep in k["lane_reports"]:
    p = Path(rep)
    if not p.is_file():
        continue
    text = p.read_text(encoding="utf-8")
    m = re.search(r"(?ms)^## 1\..*?(?=^## 2\.)", text)
    lanes_out.append(f"\n## {p.parent.name}\n\n" + (m.group(0) if m else text[:6000])[:9000])
(feed / "knowledge" / "lanes.md").write_text("\n".join(lanes_out), encoding="utf-8")

notes = Path(k["merge_notes_md"]).read_text(encoding="utf-8")
entries = re.split(r"(?m)^(?=## )", notes)
(feed / "knowledge" / "merge_notes.md").write_text(
    "# Newest MERGE_NOTES entries (verbatim)\n\n" + "".join(entries[-int(k.get("merge_entries", 4)):])[:40000], encoding="utf-8")

ann_root = Path(k["annotations_root"])
real = ["# Real shipped screens of this kind (Omni's annotated library)\n",
        "Each entry: the game, the file shown in `dataset/refs/`, and the annotation's layout, design rules, palette, texts.\n"
        "The studio's blind judge scores these 9.0 in the same calls as ours (they are the bar, not a template to copy:\n"
        "the engine's originality check refuses a close variant of one real screen).\n"]
for i, ref in enumerate(k["real_screens"]):
    src = Path(ref["image"])
    shown = feed / "refs" / f"real_{i + 1}{src.suffix}"
    shutil.copyfile(src, shown)
    ann = ann_root / ref["package"] / (Path(ref["image"]).stem + ".annot.json")
    a = json.loads(ann.read_text(encoding="utf-8")).get("annotation", {}) if ann.is_file() else {}
    keep = {key: a.get(key) for key in ("screen_kind", "layout", "design_rules", "palette", "hud", "typography", "texts") if a.get(key)}
    real.append(f"\n## real_{i + 1}{src.suffix}: {ref['game']}\n\n```json\n{json.dumps(keep, ensure_ascii=False, indent=1)[:7000]}\n```\n")
(feed / "knowledge" / "real_screens.md").write_text("\n".join(real), encoding="utf-8")

ev = Path(cfg["events_path"])
ev.parent.mkdir(parents=True, exist_ok=True)
ev.touch()
# LIVE: every worker reads every measured hypothesis of both workers as soon as the evaluator writes it
(feed / "knowledge" / "events.jsonl").symlink_to(ev)
(feed / "tools").mkdir()
(feed / "tools" / "preview.sh").write_text(f"""#!/bin/bash
# 0 USD check of a patch: the contract (applies, allowed files, no forbidden token), the target's compose and the
# engine's verdicts (logic, finish with its issues, colour), the md5 (same as today's = no visible change). No reviewer.
# usage: bash dataset/tools/preview.sh artifacts/candidate.patch     -> prints one JSON object (about 20 s)
set -euo pipefail
out=$(mktemp -d /var/lib/openbot/work/scienceflow/ds-airain-home/scratch/prev_XXXXXX)
{cfg["engine_python"]} {Path(__file__).resolve().parent / "ds_eval.py"} --artifact "$1" --task-config {Path(sys.argv[2]).resolve()} --workspace "$PWD" --out "$out/r.json" --preview "$out/preview.png" >/dev/null 2>&1 || true
cat "$out/r.json"; echo
""", encoding="utf-8")
(feed / "tools" / "preview.sh").chmod(0o755)

base = Path(cfg["base_tree"])
for rel in cfg["allowed_files"]:
    dst = feed / "base" / "ds_engine" / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(base / rel, dst)
shutil.copyfile(cfg["witness_png"], feed / "witness" / "today.png")

t = cfg["target"]
(feed / "README.md").write_text(f"""# Knowledge feed: {cfg['task_id']}

Target: the `{t['screen']}` screen of project `{t['project']}` (Airain, a duel strategy mobile game). Today's screen is
`witness/today.png`; the studio's blind judge scores it {k.get('today_score', '?')} where real shipped screens score 9.

Read, in this order: `knowledge/lanes.md` (what was tried and lost, by how much), `knowledge/lessons.md` (what the judge
rewards and punishes), `knowledge/real_screens.md` + `refs/` (what real homes are made of), `knowledge/merge_notes.md`
(what production holds now), `knowledge/events.jsonl` (LIVE: every hypothesis of THIS task, both workers, and its
measured result, appended by the evaluator; re-read it before each new hypothesis).

Before you submit a candidate, check it for 0 USD with `bash dataset/tools/preview.sh artifacts/candidate.patch`
(about 20 s): the contract, the compose and the engine's verdicts. A candidate whose verdicts are false, or whose md5
equals today's, scores nothing; the full evaluation (no-harm pass + blind reviewer block) takes about 3 minutes.

Editable files (and ONLY these): {', '.join(cfg['allowed_files'])}, today's bytes under `base/ds_engine/`.
Every screen of the three duel projects other than the target must keep its bytes. Image generation is OFF (0 USD):
the engine composes from the pictures the project already holds; any call to an image or text model in a compose is
refused by the evaluator. A patch that reads files outside the engine, names a real game, or reaches the network is
refused before it is scored.
""", encoding="utf-8")
n = sum(1 for p in feed.rglob("*") if p.is_file())
print("FEED_READY", feed, "files", n, "lessons_chars", len(lessons), "lanes", len(lanes_out) - 1, "refs", len(k["real_screens"]))
