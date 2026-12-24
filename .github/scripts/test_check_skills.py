"""The skills check, on skills the tests write."""

import tempfile
import unittest
from pathlib import Path

import check_skills

SKILL = "---\nname: demo\ndescription: >-\n  Does things.\n---\n\n# Demo\n\n## Help\n\nShow the page.\n"


class Problems(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.skill = Path(folder.name) / "demo"
        (self.skill / "references").mkdir(parents=True)
        (self.skill / "references" / "help.md").write_text("# demo\n", encoding="utf-8")
        self.readme = "ln -sfn ~/projects/claude-skills/demo ~/.claude/skills/demo\n"

    def problems(self, text: str = SKILL) -> list[str]:
        (self.skill / "SKILL.md").write_text(text, encoding="utf-8")
        return check_skills.problems(self.skill, self.readme)

    def test_a_complete_skill_has_none(self) -> None:
        self.assertEqual(self.problems(), [])

    def test_every_way_to_write_a_description_is_fine(self) -> None:
        for written in (
            "Does things.",
            '"Does things."',
            ">- # folded\n  Does things.",
            "|\n\n  # Does",
            "\n  Does things.",
        ):
            self.assertEqual(self.problems(SKILL.replace(">-\n  Does things.", written)), [], written)

    def test_an_empty_description_is_not_one(self) -> None:
        for written in ('""', "''", "~", "null", "# later", ">-", "|\n  \n", "\n  # later"):
            found = self.problems(SKILL.replace(">-\n  Does things.", written))
            self.assertEqual(found, ["demo/SKILL.md: the frontmatter needs one description, with text"], written)

    def test_each_missing_piece_is_named(self) -> None:
        for change, said in (
            (SKILL.replace("name: demo", "name: other"), "needs `name: demo`"),
            (SKILL.replace("name: demo", "name: demo\nname: other"), "needs `name: demo`"),
            (SKILL.replace("name: demo", "name: demo\ndescription: Other."), "one description"),
            (SKILL.replace("description: >-\n  Does things.\n", ""), "one description"),
            (SKILL.replace("## Help", "## Usage"), "no '## Help' section"),
        ):
            found = self.problems(change)
            self.assertEqual(len(found), 1, found)
            self.assertIn(said, found[0])

    def test_the_help_page_and_the_install_line_are_needed(self) -> None:
        (self.skill / "references" / "help.md").unlink()
        self.readme = ""
        self.assertEqual(self.problems(), ["demo: no references/help.md", "README.md: no install line for demo"])
