# Retail next-click recommender

Recommend the ten products a shopper is most likely to view next, using the clicks already made during the current visit.

The project develops **candidate retrieval → learned reranking → top-ten recommendations**, evaluates on later shopping sessions, and packages the selected model for a small AWS demonstration. The dataset supplies anonymous item IDs, so the demo will show IDs and behavioral ranking signals.

**Status:** data audit and three local references complete. Learned reranking, final evaluation and AWS deployment are planned. **Additional AWS spending: $0. Budget: $15 total.**

## Start here

- [The project in plain English](docs/project-guide.md)
- [Step-by-step plan and completion criteria](docs/project-plan.md)
- [Baselines and measured starting point](docs/baselines.md)
- [Temporal evaluation and protected final test](docs/evaluation-protocol.md)
- [Architecture and AWS deliverable](docs/architecture.md)
- [Budget and cost controls](docs/cost-estimate.md)
- [Verified dataset findings](docs/yoochoose-feasibility.md)
- [Milestones and recruiter evidence](docs/implementation-roadmap.md)
- [GitHub implementation issues](docs/github-roadmap.md)

## What we have measured

The full YOOCHOOSE training clicks mirror passed checksum, archive and schema checks: **33,003,944 clicks, 9,249,729 sessions, 52,739 items**, collected in 2014. In a fixed September 17–23 pilot, these methods scored the same 897,931 next-click examples from 299,975 evaluable sessions.

| Fixed reference | Next item in top 10 | MRR@10 | Next item among 100 candidates |
| --- | ---: | ---: | ---: |
| Training popularity | 1.81% | 0.0089 | 9.87% |
| Last item + popularity | 18.29% | 0.1739 | 24.96% |
| Item transitions + popularity | **55.58%** | **0.2936** | **75.62%** |

These are click-weighted feasibility scores, not learned-reranker results. Mean-session Hit@10 for transitions is 59.40%; different-item Hit@10 is 46.98%. The next experiment uses stricter timestamp checks and different training blocks: recompute every reference on its common cohort. These numbers are context, not a promised final score.

Evidence: [audit](reports/yoochoose/audit.json), [independent verification](reports/yoochoose/verification.json), [findings and provenance](docs/yoochoose-feasibility.md). **September 24–30 remains unscored**; the last calendar day is partial. The pilot is now development evidence.

## What a good result demonstrates

Test whether learned ranking improves the order of the same candidates and whether the complete system beats the strongest selected behavioral reference on later sessions. Include retrieval misses, cold-item failures, repeat/different-item clicks, uncertainty, inference time and actual demo cost. Report a failure to improve honestly.

The aspirational target is at least **two percentage points of mean-session Hit@10 improvement**, with limited MRR/different-item degradation and a positive descriptive paired interval. This is a decision criterion, not an achieved result. [Exact criteria](config/recommendation-project.json).

## Run current local work

Use Python 3.12 and a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
make check
make test
```

`make check` validates the protocol, checked-in evidence hashes and local documentation links without raw clicks, network or AWS access. `make test` runs active next-click guards. A manually triggered [GitHub check workflow](.github/workflows/checks.yml) runs the same checks; verify available Actions minutes before using it.

The download and audit are already complete. `make download` retrieves/verifies the 343 MB archive into ignored data/raw/yoochoose/. `make verify-audit` recomputes saved pilot metrics when the original local CSV/database/predictions exist. A clean clone contains aggregates, not those local files. The audit refuses to overwrite its scored report; see [reproduction notes](docs/yoochoose-feasibility.md#reproduction-and-files). These commands do not train a reranker or open the final test.

## Repository layout

```text
config/       Audit settings and new recommendation protocol
scripts/      Working audit, verification and project checks
reports/      Aggregate YOOCHOOSE evidence
infra/aws/    AWS delivery specification; implementation pending
archive/      Prior recall code, results and planning snapshots
```

Active plans are in docs/ and active guards are in tests/. Local raw events, predictions and models stay under ignored data/.

GitHub: [salviromain/retail-next-click-recommender](https://github.com/salviromain/retail-next-click-recommender). The original repository history is retained and visibility stays private. The local folder keeps its existing name to preserve the attached workspace and local data paths.

## Scope and limits

This is anonymous session-based next-click ranking. Logged clicks do not establish exposure, causal CTR uplift or sales gains. The clicks file has no persistent customer ID, descriptive product text or photographs. See the [source/provenance note](docs/yoochoose-feasibility.md#what-was-actually-downloaded-and-checked).

AWS remains a core delivery goal: versioned artifacts in private S3, authenticated Lambda inference, bounded logs and teardown. Modeling starts locally; CI deploys no cloud resources. An optional one-off SageMaker demonstration must fit the same total budget. [AWS plan](docs/architecture.md#aws-demonstration).

The prior recall investigation is preserved in [archive/recall](archive/recall/README.md). Its findings and original plans are historical evidence.
