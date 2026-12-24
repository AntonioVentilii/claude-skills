# The local gates, the same commands CI runs (.github/workflows/checks.yml).
# Tools: pip install -r .github/requirements-checks.txt; duplication also needs Node (npx).
PYTHON ?= python3
# Every folder that holds Python.
PYTHON_DIRS = merge-queue/scripts merge-queue/tests .github/scripts
JSCPD = npx -y jscpd@4.3.0
# The branch a pull request targets: its limits baseline may only shrink against this one.
BASE ?= origin/main

.PHONY: check lint format-check typecheck test limits skills duplication

check: lint format-check typecheck test limits skills duplication

lint:
	ruff check .

format-check:
	ruff format --check .

typecheck:
	mypy $(PYTHON_DIRS)

test:
	$(PYTHON) -m unittest discover -s merge-queue/tests
	$(PYTHON) -m unittest discover -s .github/scripts

limits:
	$(PYTHON) .github/scripts/check_limits.py --base $(BASE)

skills:
	$(PYTHON) .github/scripts/check_skills.py

# Python clones through pylint (jscpd does not read Python here), skill text through jscpd.
duplication:
	pylint --disable=all --enable=duplicate-code --min-similarity-lines=6 $(PYTHON_DIRS)
	$(JSCPD) --format markdown --pattern "**/*.md" --min-tokens 50 --threshold 1 --reporters console --gitignore .
