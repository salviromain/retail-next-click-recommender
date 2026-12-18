PYTHON ?= .venv/bin/python

.PHONY: check test verify-audit report download temporal-dataset baseline-fit baseline-evaluate training-export verify-baselines baseline-report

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

temporal-dataset:
	$(PYTHON) scripts/build_temporal_dataset.py

baseline-fit:
	$(PYTHON) scripts/run_local_baselines.py fit

baseline-evaluate:
	$(PYTHON) scripts/run_local_baselines.py evaluate

training-export:
	$(PYTHON) scripts/run_local_baselines.py export

verify-baselines:
	$(PYTHON) scripts/verify_temporal_baselines.py

baseline-report:
	MPLCONFIGDIR=.mplconfig $(PYTHON) scripts/report_local_baselines.py
