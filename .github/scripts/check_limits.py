"""Size and writing limits of the code standard, on every file git tracks.

- A Python file holds at most MAX_LINES["*.py"] lines, a SKILL.md at most MAX_LINES["SKILL.md"].
- No em dash, and no en dash used as a break between spaces (rule 14).
"""

from __future__ import annotations

import fnmatch
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAX_LINES = {"*.py": 300, "SKILL.md": 500}
DASH = re.compile(r"\u2014|\s\u2013\s")
TEXT_SUFFIXES = {".md", ".py", ".json", ".toml", ".yml", ".yaml", ".txt", ""}


def tracked_files() -> list[str]:
    # -z: without it git quotes a name with an accent, and the file would go unchecked.
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    paths = [p for p in out.split("\0") if p and Path(p).suffix in TEXT_SUFFIXES]
    return [p for p in paths if (ROOT / p).exists()]  # deleted, and not yet committed


def line_limit(path: str) -> int | None:
    name = Path(path).name
    return next((limit for pattern, limit in MAX_LINES.items() if fnmatch.fnmatch(name, pattern)), None)


def problems(paths: list[str]) -> list[str]:
    errors = []
    for path in paths:
        text = (ROOT / path).read_text(encoding="utf-8")
        limit = line_limit(path)
        count = len(text.splitlines())
        if limit is not None and count > limit:
            errors.append(f"{path}: {count} lines, allowed {limit}")
        dashes = len(DASH.findall(text))
        if dashes:
            errors.append(f"{path}: {dashes} dash(es) used as a break")
    return errors


def main() -> int:
    errors = problems(tracked_files())
    for error in errors:
        print(error)
    if errors:
        print(f"Limits: {', '.join(f'{p} {n}' for p, n in MAX_LINES.items())} lines; no dash as a break (rule 14).")
        return 1
    print("Limits OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
