PYTHON ?= python3

.PHONY: check build browser verify
check:
	$(PYTHON) scripts/build.py --check
	$(PYTHON) -m unittest discover -s tests

verify: check
	$(PYTHON) scripts/audit_search.py
	$(PYTHON) scripts/supplement.py data/review/history/2026-12-22.2/supplement --verify
	$(PYTHON) scripts/verify_manifest.py

build:
	$(PYTHON) scripts/build.py

browser:
	$(PYTHON) tests/browser_check.py
