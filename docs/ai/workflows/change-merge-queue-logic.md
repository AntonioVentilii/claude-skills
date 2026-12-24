# Change the merge-queue logic

For a gate, a setting or a subcommand of
[`merge-queue/scripts/`](../../../merge-queue/scripts/). A change to what a gate decides
changes what the skill merges: ask Antonio first ([`governance.md`](../governance.md)).

1. Write the failing test first in
   [`merge-queue/tests/test_mq.py`](../../../merge-queue/tests/test_mq.py), with the builders in
   [`reusability.md`](../reusability.md#merge-queue-teststest_mqpy).
2. Change the pure function that owns the gate ([`gates.py`](../../../merge-queue/scripts/gates.py) and
   the modules it imports). Keep `gh`
   calls in the I/O functions and pass their results in ([`patterns.md`](../patterns.md#scripts)).
3. A new setting goes in `DEFAULTS`
   ([`settings.py`](../../../merge-queue/scripts/settings.py)), with a comment on why it exists, and in the list of keys in the
   `_doc` of [`config/repos.json`](../../../merge-queue/config/repos.json), which promises that every
   `DEFAULTS` key can be set there.
4. A new flag goes in `_parser()` of `mq.py` with its `help`, and in the flag table of
   [`merge-queue/SKILL.md`](../../../merge-queue/SKILL.md) and the examples of its help page when
   users say it.
5. Update the gate's explanation in `SKILL.md` (section 3) so it matches what the script now does.
6. Run `python3 -m unittest discover -s merge-queue/tests`. Do not try the change on a live
   repository unless Antonio asks.
