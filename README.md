# Product recall forecasting

Private repository: [salviromain/product-recall-forecast](https://github.com/salviromain/product-recall-forecast).

Predict which vehicle make, model, model year and component groups will receive a recall report in the next 12 months. Measure whether information extracted from complaint narratives improves on structured complaint data and a conventional text model.

**Budget:** $15 total additional project spending. AWS remains in scope as a small, on-demand demonstration; no recurring deployment is planned.

**Status (December 17, 2026):** completed free local screens with five model/ranking methods and timing checks. The first-component-recall target has weak incremental complaint value. An exploratory next-campaign follow-up has 16.0% alert precision versus 8.1% for its vehicle/history reference, falling to 11.0% under stricter timing. Performance varies sharply by year, uncertainty includes no AP gain, and campaign coverage is limited. Continue local validation before building the AWS pipeline. No AWS resources have been deployed.

- [Start here: the project in plain English](docs/project-guide.md)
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

Aggregate results and the chart are committed under reports/feasibility/. Individual narratives, review examples and prediction rows remain local under ignored data/processed/. The December 16 guide/roadmap are planning snapshots; the December 17 feasibility findings take precedence when deciding whether to build. The inspected 2022–2023 forecast periods now form development evidence, so later work needs a new temporally separated final holdout.
