# Testing

## What is tested

- **The scripts of `merge-queue`**: [`merge-queue/tests/`](../../merge-queue/tests/), with the standard
  `unittest`. Each module of `scripts/` has its `test_<module>.py`. Most tests call one function on
  a pull request built with [`support.py`](../../merge-queue/tests/support.py); `test_status.py` runs
  the whole `status` on answers of GitHub that `support.py` replaces. No test calls `gh` or GitHub:
  `test_github.py` checks the command line of `gh` with only the process replaced, and
  `test_commits.py` builds a throwaway git repository.
- **The checks of the gate**: `test_check_limits.py` and `test_check_skills.py`, next to the scripts
  they test in [`.github/scripts/`](../../.github/scripts/).
- **The shape of every skill**: [`check_skills.py`](../../.github/scripts/check_skills.py) (`make skills`).
- **The meaning of skill text** (`SKILL.md`, references, help pages) has no automatic test. Read the change as the
  model would, top to bottom, and check that every path it names exists inside the skill's folder.

## How to write a test

- Put it in the `test_<module>.py` of the function it calls, which imports the module from
  [`context.py`](../../merge-queue/tests/context.py), in the `TestCase` class of its subject.
- Build the input with the builders in [`reusability.md`](./reusability.md#merge-queue-testssupportpy),
  changing only the fields the case is about, and assert on `next`, `blockers` or the text the user sees.
- A gate that changes gets a test of the new behaviour in the same pull request.

## Commands

```bash
make test      # every test, no network
python3 -m unittest discover -s merge-queue/tests -k copilot   # only the tests matching a name
```

Git 2.38 or later is needed for the tests that redo merges (`git merge-tree`).
