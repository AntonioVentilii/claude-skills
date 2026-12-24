# Testing

## What is tested

- **`merge-queue/scripts/mq.py`**: [`merge-queue/tests/test_mq.py`](../../merge-queue/tests/test_mq.py),
  with the standard `unittest`. The tests call the pure functions of `mq.py` (`evaluate_pr`,
  `eval_copilot`, `classify_head_change` and the rest) and those of
  [`briefing.py`](../../merge-queue/scripts/briefing.py) (`brief_lines`, `why_text`, `plan_text`) on
  pull requests built by the builders in
  [`reusability.md`](./reusability.md#merge-queue-teststest_mqpy). No test calls `gh` or GitHub; the
  few that need git build a throwaway repository with `git_repo_with_merges()`.
- **How the scripts call GitHub**: [`test_github.py`](../../merge-queue/tests/test_github.py) checks the
  `gh` command line with only the process replaced, and
  [`test_pull_requests.py`](../../merge-queue/tests/test_pull_requests.py) the paging, on a fake of
  GitHub's answers.
- **[`table.py`](../../merge-queue/scripts/table.py)**:
  [`test_table.py`](../../merge-queue/tests/test_table.py), line by line.
- **The checks of the gate**: `test_check_limits.py` and `test_check_skills.py`, next to the scripts
  they test in [`.github/scripts/`](../../.github/scripts/).
- **The shape of every skill**: [`check_skills.py`](../../.github/scripts/check_skills.py) (`make skills`).
- **The meaning of skill text** (`SKILL.md`, references, help pages) has no automatic test. Read the change as the
  model would, top to bottom, and check that every path it names exists inside the skill's folder.

## How to write a test

- A module has its own `test_<module>.py`, which imports it from
  [`context.py`](../../merge-queue/tests/context.py). `test_mq.py` holds the tests of what is still in
  `mq.py`.
- Put it in the `TestCase` class of its gate, or in a new class named after the case it covers.
- Build the input with `pr(...)`, `review(...)`, `thread(...)` and `ctx(...)`, changing only the
  fields the case is about, and assert on `next`, `blockers` or the text the user sees.
- A gate that changes gets a test of the new behaviour in the same pull request.

## Commands

```bash
make test      # every test, no network
python3 -m unittest discover -s merge-queue/tests -k Copilot   # only the tests matching a name
```

Git 2.38 or later is needed for the tests that redo merges (`git merge-tree`).
