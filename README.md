# Product recall forecasting

Private repository: [salviromain/product-recall-forecast](https://github.com/salviromain/product-recall-forecast).

Predict which vehicle make, model, model year and component groups will receive a recall report in the next 12 months. Measure whether information extracted from complaint narratives improves on structured complaint data and a conventional text model.

**Budget:** $15 total additional project spending. AWS remains in scope as a small, on-demand demonstration; no recurring deployment is planned.

**Status:** public NHTSA pilot data downloaded and audited; forecasting feasibility is conditional on label and component-mapping validation. No model has been trained and no AWS resources have been deployed.

- [Start here: the project in plain English](docs/project-guide.md)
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
