"""Size and writing limits of the code standard, on every file git tracks.

- A Python file holds at most MAX_LINES["*.py"] lines, a SKILL.md at most MAX_LINES["SKILL.md"].
- No em dash, and no en dash used as a break between spaces (rule 14).

Files that broke a limit when the gate arrived are listed in limits-baseline.json with their count
then. They may not get worse, and the baseline must be lowered as soon as they get better, so it
only ever shrinks.
"""

from __future__ import annotations

import fnmatch
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASELINE_PATH = Path(__file__).resolve().parent / "limits-baseline.json"
MAX_LINES = {"*.py": 300, "SKILL.md": 500}
DASH = re.compile(r"\u2014|\s\u2013\s")
TEXT_SUFFIXES = {".md", ".py", ".json", ".toml", ".yml", ".yaml", ".txt", ""}


def tracked_files() -> list[str]:
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return [p for p in out.splitlines() if Path(p).suffix in TEXT_SUFFIXES]


def line_limit(path: str) -> int | None:
    name = Path(path).name
    return next((limit for pattern, limit in MAX_LINES.items() if fnmatch.fnmatch(name, pattern)), None)


def measure(paths: list[str]) -> dict[str, dict[str, int]]:
    lines: dict[str, int] = {}
    dashes: dict[str, int] = {}
    for path in paths:
        text = (ROOT / path).read_text(encoding="utf-8")
        limit = line_limit(path)
        count = len(text.splitlines())
        if limit is not None and count > limit:
            lines[path] = count
        found = len(DASH.findall(text))
        if found:
            dashes[path] = found
    return {"lines": lines, "dashes": dashes}


def compare(kind: str, now: dict[str, int], baseline: dict[str, int]) -> list[str]:
    errors = []
    for path, count in sorted(now.items()):
        allowed = baseline.get(path, 0)
        if count > allowed:
            errors.append(f"{path}: {kind} {count}, allowed {allowed}")
    for path, allowed in sorted(baseline.items()):
        count = now.get(path, 0)
        if count < allowed:
            errors.append(f"{path}: {kind} down to {count}, lower its baseline in {BASELINE_PATH.name} to {count}")
    return errors


def main() -> int:
    baseline = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    now = measure(tracked_files())
    errors = compare("lines", now["lines"], baseline["lines"]) + compare("dashes", now["dashes"], baseline["dashes"])
    for error in errors:
        print(error)
    if errors:
        print(f"Limits: {', '.join(f'{p} {n}' for p, n in MAX_LINES.items())} lines; no dash as a break (rule 14).")
        return 1
    print("Limits OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
