"""ScienceFlow task-package evaluator of the one-asset edit task (lane dedit3): a thin bridge to `_shared/asset_edit_eval.py`.

ScienceFlow runs this in its own venv; the engine needs Omni's venv (Pillow, numpy, omni_core, playwright), so the real
work runs in a subprocess with `engine_python` from task_config.json. The bridge adds no score of its own.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any


def evaluate(*, artifact_path: Path, workspace_dir: Path, task_dir: Path, dataset_dir: Path, config: dict[str, Any]) -> dict[str, Any]:
    _ = dataset_dir, config
    cfg_path = Path(task_dir) / "task_config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    shared = Path(task_dir).parent / "_shared" / "asset_edit_eval.py"
    with tempfile.TemporaryDirectory(prefix="sfae_out_") as tmp:
        out = Path(tmp) / "result.json"
        r = subprocess.run([cfg["engine_python"], str(shared), "--artifact", str(artifact_path), "--task-config", str(cfg_path),
                            "--workspace", str(workspace_dir), "--out", str(out)],
                           capture_output=True, timeout=int(cfg.get("evaluator_timeout_sec", 1650)), stdin=subprocess.DEVNULL)
        if not out.is_file():
            return {"valid": False, "status": "evaluator_error", "reason_code": "bridge_no_result", "candidate_ready": False,
                    "metric": {"name": "rel_quality", "value": None},
                    "feedback": "asset_edit_eval produced no result: " + r.stderr.decode(errors="replace")[-800:]}
        return json.loads(out.read_text(encoding="utf-8"))
