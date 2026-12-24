# Add a skill

Ask Antonio first: a new skill is a new top-level folder (rule 7).

1. Pick the name: lowercase words joined by `-`. It is the folder, the `name:` and the slash command.
2. Create `<name>/SKILL.md` with the frontmatter: `name`, and a `description` that says what the
   skill does, the phrases that should trigger it in English and in Italian, and the help phrases
   ([`patterns.md`](../patterns.md#skill-text)).
3. Write the body: the steps Claude follows, then a `## Help` section near the top, as in
   [`sapiens/SKILL.md`](../../../sapiens/SKILL.md).
4. Create `<name>/references/help.md`: what the skill does in a few lines and a "You type / What
   happens" table.
5. Move detail needed at one step only into `references/`, templates the user copies into `assets/`,
   and logic that must decide the same way every time into `scripts/` with tests in `tests/`
   ([`structure.md`](../structure.md)).
6. In the root [`README.md`](../../../README.md), add the skill to the list and its `ln -sfn` line to
   the install block. Add it to the layout in [`AGENTS.md`](../../../AGENTS.md) and to
   [`structure.md`](../structure.md) and [`reusability.md`](../reusability.md).
7. Run the local gates in [`pr-and-ci.md`](../pr-and-ci.md) and open the pull request.
