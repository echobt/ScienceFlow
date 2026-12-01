"""Blind vision reviewer for task evaluators: a picture's score RELATIVE to fixed controls judged in the same calls.

Why relative: a vision model's absolute score drifts between calls and days; a candidate means something only
against today's witness and against real references scored in the same request batch (the Design Studio's
METHOD, sections 10.18-10.24). Why twins: a score is kept only if invisible copies of the same picture (+2 levels,
Gaussian noise sd 1.5 with two seeds) keep it; a picture whose twins disagree by more than the spread is fragile.
Why blind: every picture is sent under a fresh random code, in a shuffled order, never with its file name, its
model name or its lane; the prompt never says which one is the candidate.

The reviewer calls an OpenAI-compatible chat endpoint with images (gomodel here). The answering model is read from
each response's ``model`` field and returned per call: a request for Fable 5.2 may be answered by Opus 5.5 after the
gateway's failover, and the evaluator must report that, never assume it.

Public API (used by task evaluators; no ScienceFlow import needed, stdlib + Pillow + httpx only):

    review = VisionReviewer.from_omo_provider(primary="bedrock/global.anthropic.claude-fable-5-2",
                                              fallback="bedrock/global.anthropic.claude-opus-5-5")
    result = review.score_relative(candidate=Path("cand.png"),
                                   controls={"witness": Path("today.png"), "real_cr": Path("cr.jpg")},
                                   prompt=SCORE_PROMPT, runs=5, twins=True)
    result["relative"]        # candidate mean of four (file + 3 twins) minus the witness mean of four
    result["answered_by"]     # {"global.anthropic.claude-opus-5-5": 38, ...}
"""

from __future__ import annotations

import base64
import io
import json
import os
import random
import re
import secrets
import statistics
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
from PIL import Image

FABLE = "bedrock/global.anthropic.claude-fable-5-2"
OPUS = "bedrock/global.anthropic.claude-opus-5-5"
EDGE = 1000
ALPHA = "23456789abcdefghjkmnpqrstuvwxyz"


def jpeg_data_url(image: Image.Image | Path, edge: int = EDGE) -> str:
    """Same size and JPEG quality for every picture, so resolution and format are never a tell."""
    if isinstance(image, Path):
        with Image.open(image) as im:
            image = im.convert("RGBA")
    rgba = image.convert("RGBA")
    flat = Image.new("RGB", rgba.size, (255, 255, 255))
    flat.paste(rgba, mask=rgba.getchannel("A"))
    flat.thumbnail((edge, edge), Image.LANCZOS)
    buf = io.BytesIO()
    flat.save(buf, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def twins_of(path: Path) -> dict[str, Image.Image]:
    """Three invisible copies: +2 levels, noise sd 1.5 seed 3, noise sd 1.5 seed 5 (METHOD 10.24)."""
    import numpy as np

    with Image.open(path) as im:
        base = np.asarray(im.convert("RGB")).astype(int)
    out = {"b2": Image.fromarray(np.clip(base + 2, 0, 255).astype("uint8"))}
    for seed in (3, 5):
        rng = np.random.default_rng(seed)
        noise = rng.normal(0, 1.5, base.shape).round().astype(int)
        out[f"n{seed}"] = Image.fromarray(np.clip(base + noise, 0, 255).astype("uint8"))
    return out


def extract_json(text: str) -> dict[str, Any]:
    match = re.search(r"\{.*\}", text or "", re.S)
    if match is None:
        raise ValueError("no JSON object in the answer")
    data = json.loads(match.group(0))
    if not isinstance(data, dict):
        raise ValueError("the answer is not a JSON object")
    return data


@dataclass
class VisionReviewer:
    base_url: str
    api_key: str
    primary: str = FABLE
    fallback: str | None = OPUS
    headers: dict[str, str] = field(default_factory=dict)
    timeout_s: float = 300.0
    retries: int = 6
    parallel: int = 8
    max_tokens: int = 4000
    effort: str = "high"
    log_path: Path | None = None

    @classmethod
    def from_omo_provider(cls, *, provider: str = "gom", models_json: str | Path | None = None, **kw: Any) -> "VisionReviewer":
        """Read the gateway's URL and key from omo's models.json (never printed, never written elsewhere)."""
        path = Path(models_json or os.environ.get("SF_OMO_MODELS_JSON") or "~/.omo/agent/models.json").expanduser()
        spec = json.loads(path.read_text(encoding="utf-8"))["providers"][provider]
        headers = {"X-GoModel-User-Path": os.environ.get("SF_GOMODEL_USER_PATH", "/agents/scienceflow")}
        headers.update(kw.pop("headers", {}) or {})
        return cls(base_url=str(spec["baseUrl"]).rstrip("/"), api_key=str(spec["apiKey"]), headers=headers, **kw)

    # one request -------------------------------------------------------------------------------------------
    def ask(self, parts: list[dict[str, Any]]) -> dict[str, Any]:
        """One vision request; Fable first, then the declared fallback. Returns the JSON answer and who answered."""
        last = ""
        for model in [m for m in (self.primary, self.fallback) if m]:
            for attempt in range(self.retries):
                body = {"model": model, "max_tokens": self.max_tokens, "reasoning": {"effort": self.effort},
                        "messages": [{"role": "user", "content": parts}]}
                started = time.time()
                try:
                    r = httpx.post(f"{self.base_url}/chat/completions", json=body, timeout=self.timeout_s,
                                   headers={"Authorization": f"Bearer {self.api_key}", **self.headers})
                    if r.status_code != 200:
                        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
                    data = r.json()
                    answer = extract_json(data["choices"][0]["message"].get("content") or "")
                    usage = data.get("usage") or {}
                    return {"answer": answer, "asked": model, "answered_by": str(data.get("model") or "?"),
                            "request_id": r.headers.get("x-request-id", ""), "seconds": round(time.time() - started, 1),
                            "fallback_used": model != self.primary,
                            "tokens": [usage.get("prompt_tokens"), usage.get("completion_tokens")]}
                except Exception as e:  # noqa: BLE001 - retried, then reported in the result
                    last = f"{type(e).__name__}: {e}"[:240]
                    time.sleep(min(2 * (attempt + 1), 15) + random.random() * 2)
        return {"error": last, "asked": self.primary, "answered_by": None}

    # a blind batch ------------------------------------------------------------------------------------------
    def score_relative(self, *, candidate: Path | None, controls: dict[str, Path], prompt: str, runs: int = 5,
                       twins: bool = True, twin_controls: tuple[str, ...] = ("witness",)) -> dict[str, Any]:
        """Score the candidate and every control blind, `runs` times each, in ONE shuffled batch.

        Returns, per item name: scores, median, mean; with twins the mean of four for the candidate and for each
        control named in twin_controls; `relative` = candidate mean-of-four minus witness mean-of-four; the count of
        answering models; void=True when any run failed (a block with a missing run is void, METHOD)."""
        items: dict[str, Image.Image | Path] = {}
        if candidate is not None:
            items["candidate"] = candidate
        items.update(controls)
        for name in ["candidate", *twin_controls] if twins else []:
            if name in items and isinstance(items[name], Path):
                for tag, im in twins_of(items[name]).items():
                    items[f"{name} [twin {tag}]"] = im
        codes = {}
        for name in items:
            codes[name] = "k" + "".join(secrets.choice(ALPHA) for _ in range(6))
        jobs = [(name, k) for name in items for k in range(runs)]
        random.Random(secrets.randbits(32)).shuffle(jobs)
        urls = {name: jpeg_data_url(items[name]) for name in items}

        def one(job: tuple[str, int]) -> dict[str, Any]:
            name, _ = job
            parts = [{"type": "text", "text": prompt}, {"type": "image_url", "image_url": {"url": urls[name]}}]
            got = self.ask(parts)
            score = None
            if "answer" in got:
                try:
                    score = float(got["answer"]["score"])
                except (KeyError, TypeError, ValueError):
                    got["error"] = "no score in answer"
            return {"name": name, "code": codes[name], "score": score,
                    "tells": [str(t)[:200] for t in (got.get("answer") or {}).get("tells", [])[:3]],
                    **{k: got.get(k) for k in ("asked", "answered_by", "request_id", "seconds", "fallback_used", "error")}}

        with ThreadPoolExecutor(self.parallel) as pool:
            rows = list(pool.map(one, jobs))
        if self.log_path is not None:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("a", encoding="utf-8") as f:
                for r in rows:
                    f.write(json.dumps({"at": time.strftime("%FT%TZ", time.gmtime()), **r}, ensure_ascii=False) + "\n")
        per: dict[str, list[float]] = {}
        for r in rows:
            if r["score"] is not None:
                per.setdefault(r["name"], []).append(r["score"])
        summary = {name: {"n": len(v), "median": statistics.median(v), "mean": round(statistics.fmean(v), 3),
                          "scores": sorted(v)} for name, v in per.items()}
        four = {}
        for name in ["candidate", *twin_controls] if twins else []:
            means = [summary[n]["mean"] for n in [name] + [f"{name} [twin {t}]" for t in ("b2", "n3", "n5")] if n in summary]
            if len(means) == 4:
                four[name] = {"mean_of_four": round(statistics.fmean(means), 3), "min": min(means), "max": max(means)}
        void = any(r["score"] is None for r in rows)
        relative = None
        if "candidate" in four and "witness" in four:
            relative = round(four["candidate"]["mean_of_four"] - four["witness"]["mean_of_four"], 3)
        elif not twins and "candidate" in summary and "witness" in summary:
            relative = round(summary["candidate"]["mean"] - summary["witness"]["mean"], 3)
        answered = Counter(str(r["answered_by"]) for r in rows)
        return {"summary": summary, "mean_of_four": four, "relative": relative, "void": void,
                "answered_by": dict(answered), "asked": self.primary, "calls": len(rows),
                "failed_calls": sum(1 for r in rows if r["score"] is None),
                "fallback_calls": sum(1 for r in rows if r.get("fallback_used")),
                "codes": codes, "rows": rows}


__all__ = ["FABLE", "OPUS", "VisionReviewer", "extract_json", "jpeg_data_url", "twins_of"]
