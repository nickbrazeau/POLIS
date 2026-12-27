PYTHON ?= python3

.PHONY: check build browser verify verify-edition
check:
	$(PYTHON) scripts/build.py --check
	$(PYTHON) -m unittest discover -s tests

verify: check
	$(PYTHON) scripts/audit_search.py
	$(PYTHON) scripts/supplement.py data/review/history/2026-12-26.1/supplement --verify
	$(PYTHON) scripts/supplement.py data/review/history/2026-12-22.2/supplement --verify
	$(PYTHON) scripts/verify_manifest.py

verify-edition: verify
	$(PYTHON) scripts/reference_review.py
	$(PYTHON) scripts/reference_coverage.py
	$(PYTHON) scripts/expanded_review.py
	$(PYTHON) scripts/expanded_coverage.py
	$(PYTHON) scripts/citation_review.py
	$(PYTHON) scripts/citation_graph.py
	$(PYTHON) scripts/controlled_coverage.py --check
	$(PYTHON) scripts/search_diagnostics.py
	$(PYTHON) scripts/supplementary_records.py
	$(PYTHON) scripts/supplementary_search.py data/review/history/2026-12-26.19/supplemental/repeat --verify --compare data/review/history/2026-12-26.19/supplemental/first
	$(PYTHON) scripts/host_data.py --check
	$(PYTHON) scripts/host_extension.py --check
	$(PYTHON) scripts/host_collection.py --check
	$(PYTHON) scripts/symptom_coverage.py --check
	$(PYTHON) scripts/availability.py --check
	$(PYTHON) scripts/audit_identifiers.py data/review/history/2026-12-23.1/pubmed-aliases.csv --verify
	$(PYTHON) scripts/audit_links.py data/review/history/2026-12-23.1/links.csv --verify
	$(PYTHON) scripts/audit_links.py data/review/history/2026-12-22.2/links.csv --verify
	$(PYTHON) scripts/audit_terms.py --verify
	$(PYTHON) scripts/audit_quality.py

build:
	$(PYTHON) scripts/build.py

browser:
	$(PYTHON) tests/browser_check.py
