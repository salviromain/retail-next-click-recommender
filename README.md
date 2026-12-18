# Product recall forecasting

Private repository: [salviromain/product-recall-forecast](https://github.com/salviromain/product-recall-forecast).

Predict which vehicle make, model, model year and component groups will receive a recall report in the next 12 months. Measure whether information extracted from complaint narratives improves on structured complaint data and a conventional text model.

**Budget:** $15 total additional project spending. AWS remains in scope as a small, on-demand demonstration; no recurring deployment is planned.

**Separate feasibility study:** [YOOCHOOSE next-click audit](docs/yoochoose-feasibility.md) downloads and verifies the retail clickstream, tests fixed references locally and reserves the final week unscored. This explores a possible recommendation project; it does not replace the recall study. AWS spending for the audit is $0.

**Status (December 17, 2026):** completed the free local text test on previously unscored January–August 2025 forecasts. Adding TF-IDF text caught 11/48 campaigns versus 9/48 without text, but alert precision fell from 44.4% to 39.4% and average precision fell from 19.13% to 16.39%. It failed the decision rule frozen before evaluation; approximate improvement intervals include zero. Pause paid forecasting development and keep the AWS budget untouched. This does not establish how an LLM would perform. No AWS resources have been deployed.

- [Start here: the project in plain English](docs/project-guide.md)
- [Latest: fresh local text-feature test and recommendation](docs/text-holdout-findings.md)
- [Frozen text-test protocol](docs/text-holdout-protocol.md)
- [New: actual recall-signal feasibility findings](docs/recall-signal-findings.md)
- [Exploratory follow-up: next recall campaign](docs/next-campaign-findings.md)
- [Feasibility protocol and fixed study choices](docs/feasibility-protocol.md)
- [Step-by-step objectives and recruiter portfolio roadmap](docs/implementation-roadmap.md)
- [Editable detailed roadmap](docs/implementation-roadmap.docx)
- [Editable Word guide](docs/product-recall-project-guide.docx)
- [Costs, assumptions and spending controls](docs/cost-estimate.md)
- [Data verification and findings](docs/data-feasibility.md)
- [Project plan and evaluation design](docs/project-plan.md)
- [Machine-readable pilot audit](reports/nhtsa_pilot_audit.json)

Reproduce the bounded audit with Python 3.8 or later and internet access:

```bash
python3 scripts/verify_nhtsa.py
```

The first run downloads approximately 95 MiB of public source files into ignored `data/raw/`. Later runs reuse those files. Use `--refresh` to replace the local snapshot and regenerate the report. The report records source URLs, download timestamps, HTTP metadata, byte sizes and SHA-256 hashes. Downloaded complaint narratives are not included in version control.

The audit checks ZIP integrity, current schemas, dates, identifiers, narrative presence and coarse linkage. It does not establish historical publication availability, label accuracy, class balance or forecasting performance.

The local forecasting screen is separate from that initial audit. Install [the analysis dependencies](requirements-feasibility.txt) in a virtual environment. Acquire the 2015–2019 complaint and pre-2010 recall archives from the official catalog as well; exact URLs/hashes are recorded in [the results](reports/feasibility/results.json). Then run:

```bash
python scripts/assess_recall_signal.py --download-inputs
python scripts/diagnose_recall_signal.py
python scripts/write_feasibility_report.py
python scripts/assess_next_campaign.py
python scripts/write_next_campaign_report.py
python -m unittest discover -s tests -v
```

Aggregate results and charts are committed under reports/feasibility/ and reports/text_holdout/. Individual narratives, review examples, fitted artifacts and prediction rows remain local under ignored data/processed/. The December 16 guide/roadmap are planning snapshots; the latest text-test findings take precedence when deciding whether to build. The inspected 2022–2023 and January–August 2025 forecast periods now form development evidence. Further modeling needs another reserved evaluation period.

The local text experiment has separate development and evaluation stages:

```bash
python scripts/check_holdout_sources.py
python scripts/test_local_text.py develop
# Commit the frozen selection before opening held-out results.
python scripts/test_local_text.py evaluate
MPLCONFIGDIR=.mplconfig python scripts/report_text_holdout.py
```

Development refuses to overwrite an existing selection. In this checkout the experiment is already complete; use `evaluate --reproduce` only with the original ignored fitted artifacts and matching raw archives. Exact source URLs/hashes and all validation candidates are saved in reports/text_holdout/selection.json; the fresh complaint archive is recorded in holdout-results.json. Do not refresh sources or retune models and describe the same 2025 period as untouched. A clean clone retains the aggregate audit, but needs the original local artifacts and source snapshots to reproduce predictions.
