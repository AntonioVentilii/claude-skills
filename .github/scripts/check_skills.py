"""Every skill has the shape AGENTS.md promises, so an installed skill always works.

A skill is a top-level folder holding a SKILL.md. Each one needs a frontmatter whose `name` is the
folder's name and which has a `description`, a `## Help` section, a `references/help.md`, and an
`ln -sfn` line in the root README.md, which is how it gets installed: without -fn, a second run
would put a link inside the skill's own folder.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)


def frontmatter_keys(text: str) -> dict[str, str]:
    match = FRONTMATTER.match(text)
    if not match:
        return {}
    pairs = (line.split(":", 1) for line in match.group(1).splitlines() if re.match(r"^[a-z-]+:", line))
    return {key: value.strip() for key, value in pairs}


def problems(skill: Path, readme: str) -> list[str]:
    name = skill.name
    text = (skill / "SKILL.md").read_text(encoding="utf-8")
    keys = frontmatter_keys(text)
    found = []
    if keys.get("name") != name:
        found.append(f"{name}/SKILL.md: frontmatter name is {keys.get('name')!r}, expected {name!r}")
    if "description" not in keys:
        found.append(f"{name}/SKILL.md: frontmatter has no description")
    if not re.search(r"^## Help$", text, re.M):
        found.append(f"{name}/SKILL.md: no '## Help' section")
    if not (skill / "references" / "help.md").is_file():
        found.append(f"{name}: no references/help.md")
    if f"ln -sfn ~/projects/claude-skills/{name} ~/.claude/skills/{name}\n" not in readme:
        found.append(f"README.md: no install line for {name}")
    return found


def main() -> int:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    skills = sorted(p.parent for p in ROOT.glob("*/SKILL.md"))
    errors = [line for skill in skills for line in problems(skill, readme)]
    for error in errors:
        print(error)
    if errors:
        return 1
    print(f"Skills OK: {', '.join(s.name for s in skills)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
