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
FRONTMATTER = re.compile(r"\A---\n(.*?\n)---\n", re.S)
BLOCK_HEADER = re.compile(r"[>|][+\-1-9]{0,2}")
COMMENT = re.compile(r"(?:^|(?<=\s))#.*", re.M)
EMPTY = {"", '""', "''", "~", "null"}


def field(frontmatter: str, key: str) -> str | None:
    """The text of a top-level key, on its line or on the indented lines below;
    None when it is missing, empty or given twice."""
    found = re.findall(rf"^{key}:(?!\S)(.*)\n((?:(?:[ \t].*)?\n)*)", frontmatter, re.M)
    if len(found) != 1:
        return None
    line, below = found[0]
    line = COMMENT.sub("", line).strip()
    text = below.strip() if BLOCK_HEADER.fullmatch(line) else f"{line} {COMMENT.sub('', below)}".strip()
    return None if text.lower() in EMPTY else text


def problems(skill: Path, readme: str) -> list[str]:
    name = skill.name
    text = (skill / "SKILL.md").read_text(encoding="utf-8")
    match = FRONTMATTER.match(text)
    frontmatter = match[1] if match else ""
    found = []
    if field(frontmatter, "name") != name:
        found.append(f"{name}/SKILL.md: the frontmatter needs `name: {name}`, once")
    if not field(frontmatter, "description"):
        found.append(f"{name}/SKILL.md: the frontmatter needs one description, with text")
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
