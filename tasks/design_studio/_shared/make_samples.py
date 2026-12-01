"""Make the task's validation samples (LF unified diffs, paths ds_engine/...).

valid.patch   = lane dhome's c5 variant without its emblem (TROPHY_LINE = False: no trophy line under the arena's
                ribbon): composes with verdicts true and changes the home's bytes only (a known, cheap, genuinely
                different candidate; its score is whatever the reviewer says). TROPHY_ONCE does nothing under the
                delivered PROFILE "strip" (its preview came out at today's bytes), so it cannot be the valid sample.
invalid.patch = a patch that touches a file outside the allowed list (screenspec.py): the contract refuses it.
usage: python make_samples.py BASE_TREE OUT_DIR
"""
import difflib
import sys
from pathlib import Path

base, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)


def udiff(rel: str, old: str, new: str) -> str:
    return "".join(difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True),
                                        fromfile=f"a/ds_engine/{rel}", tofile=f"b/ds_engine/{rel}"))


rel = "templates/duel_strategy__home.py"
old = (base / rel).read_text(encoding="utf-8")
line_on, line_off = "\nTROPHY_LINE = True\n", "\nTROPHY_LINE = False\n"
assert old.count(line_on) == 1
(out / "valid.patch").write_bytes(udiff(rel, old, old.replace(line_on, line_off)).encode("utf-8"))
rel2 = "screenspec.py"
old2 = (base / rel2).read_text(encoding="utf-8")
(out / "invalid.patch").write_bytes(udiff(rel2, old2, old2 + "\n# not allowed\n").encode("utf-8"))
for f in ("valid.patch", "invalid.patch"):
    b = (out / f).read_bytes()
    print(f, len(b), "bytes, CRLF", b.count(b"\r\n"))
