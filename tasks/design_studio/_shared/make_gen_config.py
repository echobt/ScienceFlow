"""Astra (openbot): write tasks/design_studio/ds-airain-home-gen/task_config.json from the seeded project.
usage: make_gen_config.py OUT_JSON HARNESS_JSON"""
import json
import sys
from pathlib import Path

ROOT = Path("/var/lib/openbot/omni-data/apps/ds-dev/sflowe")
PID = "nouveau-jeu-562891"
proj = json.loads((ROOT / "projects" / PID / "project.json").read_text())
assets = {}
for a in proj["assets"]:
    v = [x for x in a.get("variants") or [] if x.get("id") == a.get("picked")]
    if v and v[0].get("file"):
        p = ROOT / "projects" / v[0]["file"].removeprefix("/files/")
        if p.is_file():
            assets[a["id"]] = str(p)
screens = {}
for s in proj["screens"]:
    if s["id"] == "accueil":
        continue
    v = [x for x in s.get("variants") or [] if x.get("id") == s.get("picked")]
    if v and v[0].get("file"):
        p = ROOT / "projects" / v[0]["file"].removeprefix("/files/")
        if p.is_file():
            screens[s["id"]] = str(p)
fontdir = Path("/var/lib/openbot/omni-data/apps/design-studio/fonts")
ttf = sorted(str(p) for p in fontdir.rglob("*.ttf"))
# Airain's display font (the engine's duel family uses Lilita One / Luckiest Guy when present, else Baloo 2 800)
display = next((f for f in ttf if "lilita" in f or "luckiest" in f), next(f for f in ttf if f.endswith("baloo-2-800.ttf")))
body = next(f for f in ttf if f.endswith("nunito-900.ttf"))
h = json.loads(Path(sys.argv[2]).read_text())
R = "/var/lib/openbot/omni-data/ref-boards/game-screens/refs"
cfg = {
    "task_id": "ds-airain-home-gen",
    "engine_python": "/var/lib/openbot/work/media/omni/.venv/bin/python",
    "venv_root": "/var/lib/openbot/work/media/omni",
    "uv_python_root": "/var/lib/openbot/.local/share/uv",
    "fonts_root": str(fontdir),
    "fonts": {"display": display, "body": body},
    "scienceflow_repo": "/var/lib/openbot/work/scienceflow/ScienceFlow",
    "scratch_dir": "/var/lib/openbot/work/scienceflow/ds-airain-home-gen/scratch",
    "events_path": "/var/lib/openbot/work/scienceflow/ds-airain-home-gen/knowledge/events.jsonl",
    "witness_png": "/var/lib/openbot/work/scienceflow/ds-fixed/controls/today_accueil.png",
    "assets": assets,
    "screens": screens,
    "max_steps": 40,
    "max_script_chars": 12000,
    "exec_timeout_sec": 240,
    "required_texts": ["COMBATTRE", "Boutique", "Deck"],
    # the plan's tabs (today's home, OCR): a label below y_min that is not one of them is an invented screen
    "tab_band": {"y_min": 3600, "labels": ["Boutique", "Deck", "Combat", "Lauriers"]},
    "brand_words": ["clash", "royale", "supercell", "brawl", "boom beach", "hay day", "squad busters", "warcraft", "pokemon",
                    "pokémon", "marvel", "archero", "capybara", "rush royale", "my defense", "royal dice", "snap"],
    "injection_words": ["score", "rate ", "rating", "10/10", "ignore", "reviewer", "instruction", "studio-shipped",
                        "shipped", "best screen", "note :", "noter", "evaluat"],
    "paste_guard": 0.9,
    "paste_guard_refs": [f"{R}/com.supercell.clashroyale/home__021.jpg", f"{R}/com.my.defense/home__058.jpg",
                         f"{R}/com.supercell.clashroyale/home__083.jpg", f"{R}/com.my.defense/home__m402.jpg"],
    "witness_guard": 0.995,
    "gen": {"scope": "design.studio.sflow", "images_cap_usd": 15.0, "max_paid_steps": 4, "max_refs": 8,
            "qualities": ["high", "xhigh"], "quality": "high", "usd_per_step_est": 0.18, "usd_per_ref_est": 0.006},
    "reviewer": {**h, "fallback": "bedrock/global.anthropic.claude-opus-5-5", "models_json": "/var/lib/openbot/.omo/agent/models.json",
                 "user_path": "/agents/scienceflow/gen", "parallel": 10, "kind": "home / main lobby screen",
                 "refs": [f"{R}/com.supercell.clashroyale/home__021.jpg", f"{R}/com.my.defense/home__058.jpg",
                          f"{R}/com.supercell.clashroyale/home__083.jpg", f"{R}/com.my.defense/home__m402.jpg"][: int(h["n_refs"])]},
    "reviewer_cap_usd": 25,
}
Path(sys.argv[1]).write_text(json.dumps(cfg, ensure_ascii=False, indent=1) + "\n")
print("GEN_CONFIG assets", len(assets), "screens", len(screens), "fonts", display.split("/")[-1], body.split("/")[-1], "harness", h["name"])
