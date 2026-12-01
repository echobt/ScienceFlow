"""Criteria-grid vision reviewer: every call shows real top products of the same kind next to the image under review.

Owner rule (01/12): « always real top-product refs + a criteria grid ». One call = one image under review (blind code,
never its file name, lane or model) + K reference images of REAL shipped hit products of the same screen kind (the
library's real screens, labelled as real shipped references). The model fills a criteria grid, each criterion scored
0-10 with a short reason, says what is different from and what is missing against the references, and the final score
is COMPUTED here from the grid (weighted mean), never taken from the model. Every per-criterion score is returned as
a structured row so a task can store it as an event.

Variants of this reviewer are themselves an object of research (task `ds-verify-harness`): the criteria set, the
number of references, whole screen vs region crops, the model, the runs, the twins. `ReviewerConfig` carries them.

Relative use (unchanged from vision_review): the candidate and today's witness (and controls) are scored in the same
shuffled batch, each with three invisible twins (+2 levels; noise sd 1.5 seeds 3 and 5); the metric is the
candidate's mean of four minus the witness's.

A call that fails (HTTP error, gateway switch, unparsable answer) is retried; a row still failed after the retries is
NOT a score: the block is void and must be re-run (never recorded as a 0, a fail or a gap).
"""

from __future__ import annotations

import json
import random
import secrets
import statistics
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image

from .vision_review import ALPHA, VisionReviewer, jpeg_data_url, twins_of

# The default grid: owner's list (01/12) + METHOD's lessons. Weights sum to 1.
CRITERIA: dict[str, tuple[float, str]] = {
    "palette": (0.12, "colour and palette: a deliberate, limited palette, value contrast, saturation control, light"),
    "hierarchy": (0.14, "visual hierarchy: one clear focal point and primary action, then secondary, then tertiary"),
    "hud_finish": (0.16, "HUD and interface finish: panels, buttons, bars, icons, counters drawn with a shipped "
                         "game's polish (bevels, shadows, consistent corner radii, pixel-clean edges)"),
    "typography": (0.12, "typography: fitting display font, legible sizes, outlines/shadows, no clipped, garbled or "
                         "nonsensical text, numbers that make sense"),
    "asset_finish": (0.14, "character and asset finish: characters, props and scenery rendered to one consistent "
                           "style and quality, no melted, smeared or half-drawn parts"),
    "composition": (0.12, "composition and readability: balanced layout, breathing room, nothing cramped or "
                          "floating, readable at phone size"),
    "originality": (0.08, "originality versus the references: its own identity, not a recoloured copy of a reference"),
    "studio_shipped": (0.12, "reads as a studio-shipped screen rather than a generated or assembled mockup"),
}

GRID_PROMPT = """You are the art director of a mobile game studio. You review ONE screen of a mobile game, the image
marked UNDER REVIEW. Before it you see {k} REFERENCE screens: real screens of hit games that shipped on the app stores
and broke through, of the same kind of screen ({kind}). Use them as the bar of a shipped product: compare the screen
under review with them explicitly. Do not reward copying them.

Score the screen UNDER REVIEW on each criterion from 0 to 10 (10 = as good as the references, 5 = clearly below a
shipped game, 0 = broken), each with a reason under 25 words naming the exact element (which panel, which button,
which character, which colour):
{criteria}

Then list what is DIFFERENT from the references and what is MISSING compared with them (each item under 20 words,
naming the element), and the single change that would raise the screen most. Ignore emulator bars, device status
bars, window frames and compression. Write the reasons in French.

Answer JSON only:
{{"criteria": {{{keys}}}, "different": ["", ""], "missing": ["", ""], "top_fix": ""}}
where each criterion value is {{"score": 0, "reason": ""}}."""


@dataclass
class ReviewerConfig:
    """One variant of the verification harness."""

    name: str = "grid8_k2_whole"
    criteria: dict[str, tuple[float, str]] = field(default_factory=lambda: dict(CRITERIA))
    n_refs: int = 2
    crop: str = "whole"  # "whole" | "regions" (top / middle / bottom thirds, each its own call, scores averaged)
    primary: str = "bedrock/global.anthropic.claude-fable-5-2"
    fallback: str | None = "bedrock/global.anthropic.claude-opus-5-5"
    runs: int = 3
    aggregate: str = "mean"  # "mean" | "median" of the runs
    twins: bool = True
    effort: str = "high"  # the reviewer model's reasoning effort: low | medium | high
    edge: int = 1000
    ref_edge: int = 700

    def describe(self) -> dict[str, Any]:
        return {"name": self.name, "criteria": sorted(self.criteria), "n_refs": self.n_refs, "crop": self.crop,
                "primary": self.primary, "fallback": self.fallback, "runs": self.runs, "aggregate": self.aggregate,
                "twins": self.twins, "effort": self.effort,
                "weights": {k: w for k, (w, _) in self.criteria.items()}}


def grid_prompt(cfg: ReviewerConfig, kind: str, k: int) -> str:
    lines = "\n".join(f"- {key}: {desc}" for key, (_, desc) in cfg.criteria.items())
    keys = ", ".join(f'"{key}": {{"score": 0, "reason": ""}}' for key in cfg.criteria)
    return GRID_PROMPT.format(k=k, kind=kind, criteria=lines, keys=keys)


def grid_score(answer: dict[str, Any], cfg: ReviewerConfig) -> tuple[float, dict[str, float]]:
    """The final score computed from the grid (weighted mean of the criteria present); raises on a missing one."""
    got = answer.get("criteria") or {}
    per = {}
    for key in cfg.criteria:
        v = got.get(key)
        s = v.get("score") if isinstance(v, dict) else v
        per[key] = max(0.0, min(10.0, float(s)))
    total = sum(w for w, _ in cfg.criteria.values())
    return sum(per[k] * cfg.criteria[k][0] for k in per) / total, per


def regions(path_or_im: Path | Image.Image) -> dict[str, Image.Image]:
    im = Image.open(path_or_im).convert("RGB") if isinstance(path_or_im, Path) else path_or_im.convert("RGB")
    w, h = im.size
    return {"top": im.crop((0, 0, w, h // 3)), "middle": im.crop((0, h // 3, w, 2 * h // 3)),
            "bottom": im.crop((0, 2 * h // 3, w, h))}


class GridReviewer:
    """Blind, reference-anchored, grid-scored reviewer on top of VisionReviewer's transport (gomodel)."""

    def __init__(self, transport: VisionReviewer, cfg: ReviewerConfig, *, log_path: Path | None = None) -> None:
        self.t = transport
        self.t.primary, self.t.fallback, self.t.effort = cfg.primary, cfg.fallback, cfg.effort
        self.cfg = cfg
        self.log_path = log_path

    def _parts(self, image: Path | Image.Image, refs: list[Path], kind: str, code: str) -> list[dict[str, Any]]:
        parts: list[dict[str, Any]] = [{"type": "text", "text": grid_prompt(self.cfg, kind, len(refs))}]
        for i, r in enumerate(refs, start=1):
            parts += [{"type": "text", "text": f"REFERENCE {i} (real shipped hit game):"},
                      {"type": "image_url", "image_url": {"url": jpeg_data_url(r, self.cfg.ref_edge)}}]
        parts += [{"type": "text", "text": f"UNDER REVIEW (code {code}):"},
                  {"type": "image_url", "image_url": {"url": jpeg_data_url(image, self.cfg.edge)}}]
        return parts

    def review_one(self, image: Path | Image.Image, refs: list[Path], kind: str, code: str) -> dict[str, Any]:
        """One scored review of one image (regions mode = three calls, averaged). Retries unparsable grids."""
        pieces = regions(image) if self.cfg.crop == "regions" else {"whole": image}
        out: dict[str, Any] = {"pieces": {}}
        for tag, im in pieces.items():
            got: dict[str, Any] = {}
            for _ in range(3):
                got = self.t.ask(self._parts(im, refs, kind if tag == "whole" else f"{kind}, {tag} third of the screen", code))
                if "answer" not in got:
                    continue
                try:
                    score, per = grid_score(got["answer"], self.cfg)
                except (TypeError, ValueError, AttributeError):
                    got = {**got, "error": "incomplete grid"}
                    continue
                got.update(score=score, per=per)
                break
            out["pieces"][tag] = got
        ok = [p for p in out["pieces"].values() if "score" in p]
        if len(ok) != len(pieces):
            out["error"] = next((p.get("error") for p in out["pieces"].values() if "score" not in p), "failed")
            out["score"] = None
            return out
        out["score"] = statistics.fmean(p["score"] for p in ok)
        out["per"] = {k: round(statistics.fmean(p["per"][k] for p in ok), 3) for k in self.cfg.criteria}
        out["answered_by"] = [p.get("answered_by") for p in ok]
        out["tokens"] = [sum((p.get("tokens") or [0, 0])[i] or 0 for p in ok) for i in (0, 1)]
        first = ok[0]["answer"]
        out["different"] = [str(x)[:200] for x in (first.get("different") or [])[:4]]
        out["missing"] = [str(x)[:200] for x in (first.get("missing") or [])[:4]]
        out["top_fix"] = str(first.get("top_fix") or "")[:240]
        out["reasons"] = {k: str((first.get("criteria") or {}).get(k, {}).get("reason", ""))[:200] for k in self.cfg.criteria}
        return out

    def score_items(self, items: dict[str, Path | Image.Image], refs_for: dict[str, list[Path]], kind_of: dict[str, str],
                    *, twins_for: tuple[str, ...] = (), parallel: int = 8) -> dict[str, Any]:
        """Score named items blind in one shuffled batch, `runs` times each (+ twins of the named items)."""
        all_items: dict[str, Path | Image.Image] = dict(items)
        base_of = {n: n for n in items}
        if self.cfg.twins:
            for n in twins_for:
                if isinstance(items.get(n), Path):
                    for tag, im in twins_of(items[n]).items():
                        all_items[f"{n} [twin {tag}]"] = im
                        base_of[f"{n} [twin {tag}]"] = n
        codes = {n: "k" + "".join(secrets.choice(ALPHA) for _ in range(6)) for n in all_items}
        jobs = [(n, r) for n in all_items for r in range(self.cfg.runs)]
        random.Random(secrets.randbits(32)).shuffle(jobs)

        def one(job: tuple[str, int]) -> dict[str, Any]:
            n, run = job
            b = base_of[n]
            started = time.time()
            got = self.review_one(all_items[n], refs_for[b], kind_of[b], codes[n])
            return {"name": n, "base": b, "run": run, "code": codes[n], "score": got.get("score"), "per": got.get("per"),
                    "answered_by": got.get("answered_by"), "different": got.get("different"), "missing": got.get("missing"),
                    "top_fix": got.get("top_fix"), "reasons": got.get("reasons"), "error": got.get("error"),
                    "tokens": got.get("tokens"),
                    "refs": [str(p) for p in refs_for[b]], "seconds": round(time.time() - started, 1)}

        with ThreadPoolExecutor(parallel) as pool:
            rows = list(pool.map(one, jobs))
        if self.log_path is not None:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("a", encoding="utf-8") as f:
                for r in rows:
                    f.write(json.dumps({"at": time.strftime("%FT%TZ", time.gmtime()), "harness": self.cfg.describe(), **r},
                                       ensure_ascii=False) + "\n")
        agg = statistics.median if self.cfg.aggregate == "median" else statistics.fmean
        per_item: dict[str, dict[str, Any]] = {}
        for n in all_items:
            sc = [r["score"] for r in rows if r["name"] == n and r["score"] is not None]
            crit = [r["per"] for r in rows if r["name"] == n and r["per"]]
            per_item[n] = {"n": len(sc), "score": round(agg(sc), 3) if sc else None,
                           "per": {k: round(statistics.fmean(c[k] for c in crit), 3) for k in self.cfg.criteria} if crit else None}
        four = {}
        for n in twins_for:
            names = [n] + [f"{n} [twin {t}]" for t in ("b2", "n3", "n5")]
            vals = [per_item[x]["score"] for x in names if x in per_item and per_item[x]["score"] is not None]
            if self.cfg.twins and len(vals) == 4:
                four[n] = {"mean_of_four": round(statistics.fmean(vals), 3), "min": min(vals), "max": max(vals)}
        answered = Counter(a for r in rows for a in (r["answered_by"] or [None]))
        return {"items": per_item, "mean_of_four": four, "rows": rows, "void": any(r["score"] is None for r in rows),
                "failed_calls": sum(1 for r in rows if r["score"] is None), "calls": len(rows),
                "answered_by": {str(k): v for k, v in answered.items()}, "harness": self.cfg.describe()}


__all__ = ["CRITERIA", "GRID_PROMPT", "GridReviewer", "ReviewerConfig", "grid_prompt", "grid_score", "regions"]
