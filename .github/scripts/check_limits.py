"""Size and writing limits of the code standard, on every file git tracks.

- A Python file holds at most MAX_LINES["*.py"] lines, a SKILL.md at most MAX_LINES["SKILL.md"].
- No em dash, and no en dash used as a break between spaces (rule 14).

Files that broke a limit when the gate arrived are listed in limits-baseline.json with their count
then. They may not get worse, and the baseline must be lowered as soon as they get better. With
`--base REF` the baseline is also compared with the one on REF (the pull request's target), so a
pull request cannot raise an entry or add one: the baseline only ever shrinks.
"""

from __future__ import annotations

import argparse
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


def base_baseline(ref: str) -> dict[str, dict[str, int]] | None:
    """The baseline on `ref`, or None when that commit has no baseline yet."""
    path = BASELINE_PATH.relative_to(ROOT).as_posix()
    shown = subprocess.run(["git", "show", f"{ref}:{path}"], cwd=ROOT, capture_output=True, text=True, check=False)
    if shown.returncode == 0:
        return dict(json.loads(shown.stdout))
    if subprocess.run(["git", "rev-parse", "--verify", "--quiet", ref], cwd=ROOT, check=False).returncode != 0:
        raise SystemExit(f"Unknown base {ref}: fetch it first")
    return None


def growth(kind: str, baseline: dict[str, int], base: dict[str, int]) -> list[str]:
    return [
        f"{path}: {kind} baseline {allowed}, above {base.get(path, 0)} on the base; fix the file instead"
        for path, allowed in sorted(baseline.items())
        if allowed > base.get(path, 0)
    ]


def tracked_files() -> list[str]:
    # -z: without it git quotes a name with an accent, and the file would go unchecked.
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    paths = [p for p in out.split("\0") if p and Path(p).suffix in TEXT_SUFFIXES]
    return [p for p in paths if (ROOT / p).exists()]  # deleted, and not yet committed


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
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", metavar="REF", help="reject a baseline above the one on this commit")
    args = parser.parse_args()
    baseline = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    now = measure(tracked_files())
    errors = compare("lines", now["lines"], baseline["lines"]) + compare("dashes", now["dashes"], baseline["dashes"])
    base = base_baseline(args.base) if args.base else None
    if base is not None:
        errors += growth("lines", baseline["lines"], base["lines"])
        errors += growth("dashes", baseline["dashes"], base["dashes"])
    for error in errors:
        print(error)
    if errors:
        print(f"Limits: {', '.join(f'{p} {n}' for p, n in MAX_LINES.items())} lines; no dash as a break (rule 14).")
        return 1
    print("Limits OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
