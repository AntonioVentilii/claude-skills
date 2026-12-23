# Change a skill

1. Decide whether the change alters what the skill does for whoever uses it (a rule, a gate, a
   default, a trigger phrase, an output, a step). If it does, ask Antonio first
   ([`governance.md`](../governance.md)).
2. Find where the behaviour lives. A rule that `merge-queue` decides lives in a module of its
   `scripts/`, and the `SKILL.md` only explains it: change the script
   ([`change-merge-queue-logic.md`](./change-merge-queue-logic.md)), then the explanation.
3. Change the text in one place. If the same fact is written in the `SKILL.md`, a reference and the
   help page, keep it in the page that owns it and point to it from the others (rule 5).
4. Update `references/help.md` when what the user types or sees changes, and the skill's line in the
   root [`README.md`](../../../README.md) when its summary changes.
5. Read the changed skill top to bottom as the model would: every step still follows, and every
   path it names exists inside its folder.
6. Run the local gates in [`pr-and-ci.md`](../pr-and-ci.md) and open the pull request, saying in the
   body what changes for the user.
