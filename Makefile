PYTHON ?= python3

.PHONY: check build browser
check:
	$(PYTHON) scripts/build.py --check
	$(PYTHON) -m unittest discover -s tests

build:
	$(PYTHON) scripts/build.py

browser:
	$(PYTHON) tests/browser_check.py
