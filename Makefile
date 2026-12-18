PYTHON ?= .venv/bin/python

.PHONY: check test verify-audit report download

check:
	$(PYTHON) scripts/check_project.py

test:
	$(PYTHON) -m unittest discover -s tests -v

verify-audit:
	$(PYTHON) scripts/verify_yoochoose_results.py

report:
	$(PYTHON) scripts/report_yoochoose.py

download:
	$(PYTHON) scripts/download_yoochoose.py
