# Retail next-click recommender

Recommend the ten products a shopper is most likely to view next, using the clicks already made during the current visit.

The project develops **candidate retrieval → learned reranking → top-ten recommendations**, evaluates on later shopping sessions, and packages the selected model for a small AWS demonstration. The dataset supplies anonymous item IDs, so the demo will show IDs and behavioral ranking signals.

**Status:** temporal data, eight explainable references, time-correct retrieval refresh, learned reranking and retrained feature-family ablation are complete. The selected learner adds a modest development gain; final evaluation and AWS deployment remain planned. **Additional AWS spending: $0. Budget: $15 total.**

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
- [Latest temporal baseline findings](docs/temporal-baseline-findings.md)
- [Daily retrieval refresh: coverage comparison](docs/retrieval-refresh-findings.md)
- [Learned reranking: measured value and limitations](docs/learned-reranking-findings.md)
- [Which signals drive the gain? Feature-family ablation](docs/feature-ablation-findings.md)

## Which signals drive the ranking gain?

Ten predeclared fits reproduce the selected model and retrain after removing feature families, with the same candidates, data, weights and hyperparameters. **Transitions provide the clearest unique input contribution under this recipe:** removing ordinary/time-decayed next-product ranks and scores loses **0.97 Hit@10 points** on the later development week, with a simultaneous descriptive 95% band of **0.70–1.23 points**.

Fusion-only matches the fixed fusion baseline, while removing fusion plus transitions loses **1.88 points**. Removing fusion rank alone changes Hit@10 very little, consistent with overlap between the summary and its source features. Other single-family effects are small or mixed; prefix/repeat helps validation but is inconclusive on the later week. This is conditional feature evidence: retrieval sources and pools stay fixed. No ablation variant replaces the selected model. [All variants, bands and tie checks](docs/feature-ablation-findings.md).

## Learned reranking results

The original 49,999 training queries were regenerated from nine daily historical snapshots. Six predeclared CPU learners used 23 behavioral features and the same 200-candidate pool. Validation selected a 15-leaf, 200-tree LambdaRank model; its artifact was committed before evaluating the later development week, with no refit or retuning.

| Period | Refreshed fusion mean-session Hit@10 | Learned reranking | Gain |
| --- | ---: | ---: | ---: |
| Validation, September 10–16 | 62.33% | **63.78%** | +1.46 pp |
| Development stress, September 17–23 | 63.69% | **65.33%** | +1.63 pp |

Fusion is also the strongest validation-selected behavioral reference. The later-period descriptive paired 95% interval is **+1.42 to +1.84 points**; mean-session MRR improves **3.41%** and different-item click Hit@10 improves **2.01 points**. Candidate recall@200 stays exactly **87.56% / 87.91%**, isolating ordering value from retrieval value. The gain is positive but below the predeclared two-point strong-result target. These are development results; the final period remains unscored. [All six models, diagnostics and explanations](docs/learned-reranking-findings.md).

## Daily retrieval refresh results

Daily models use only sessions completed before midnight on the visit's start date, held fixed throughout that visit. All algorithms, limits and fusion weights are unchanged. The comparison uses the exact same development queries as the frozen benchmark.

| Fusion retrieval policy | Validation recall@200 | Development stress recall@200 |
| --- | ---: | ---: |
| Frozen before September 1 | 56.67% | 55.28% |
| Refresh popularity/catalog only | 59.40% | 57.89% |
| Refresh all behavioral sources daily | **87.56%** | **87.91%** |

Full refresh adds **30.89 / 32.63 percentage points** of candidate coverage. Mean-session Hit@10 rises to **62.33% / 63.69%**. Updating only the fallback/popularity source yields a much smaller gain, supporting refresh of the actual behavioral relationships. These are sampled development findings, not a learned-reranker gain, final-test result or live conversion effect. [Timing guards, ablation, intervals and decomposition](docs/retrieval-refresh-findings.md).

The v3 ranking experiment above regenerated every training candidate/feature using the same historical snapshot rule. The original v1/v2 runs remain preserved as controls.

## Frozen retrieval benchmark — v1

Retrieval was fitted on 2.62 million complete earlier sessions, stopping before September 1. All eight references scored identical fixed samples of 20,000 later sessions per week; the reserved final period was excluded from the development snapshot.

| Reference | Validation mean-session Hit@10 | Development stress mean-session Hit@10 |
| --- | ---: | ---: |
| Transitions | 35.20% | 30.88% |
| Time-decayed transitions | 35.33% | 31.05% |
| Session neighbors | 32.76% | 28.30% |
| Fixed source fusion — validation selected | **42.60%** | **41.56%** |

Fusion's candidate recall@200 is 56.67% / 55.28%. About 30% of validation targets were absent from the frozen fitting catalog, making product freshness a priority before extensive reranker tuning. These are sampled development results, not final-test scores or a learned-ranking gain. [All eight methods, slices, uncertainty and explanation formulas](docs/temporal-baseline-findings.md).

The temporal query table contains 3.19 million development examples. The frozen-v1 whole-session sample supplies 49,999 prefixes and 9,999,800 candidate-feature rows, with missing targets retained. That export remains preserved; v3 regenerated a separate causal export for those same queries. [V1 run manifests](reports/recommendation/temporal-baselines-v1).

## Earlier feasibility pilot

The full YOOCHOOSE training clicks mirror passed checksum, archive and schema checks: **33,003,944 clicks, 9,249,729 sessions, 52,739 items**, collected in 2014. In a fixed September 17–23 pilot, these methods scored the same 897,931 next-click examples from 299,975 evaluable sessions.

| Fixed reference | Next item in top 10 | MRR@10 | Next item among 100 candidates |
| --- | ---: | ---: | ---: |
| Training popularity | 1.81% | 0.0089 | 9.87% |
| Last item + popularity | 18.29% | 0.1739 | 24.96% |
| Item transitions + popularity | **55.58%** | **0.2936** | **75.62%** |

These are click-weighted feasibility scores, not learned-reranker results. Mean-session Hit@10 for transitions is 59.40%; different-item Hit@10 is 46.98%. The subsequent temporal experiments use stricter timestamp checks and different training blocks, with every reference recomputed on their common cohort. The pilot numbers remain context rather than a final score.

Evidence: [audit](reports/yoochoose/audit.json), [independent verification](reports/yoochoose/verification.json), [findings and provenance](docs/yoochoose-feasibility.md). **September 24–30 remains unscored**; the last calendar day is partial. The pilot is now development evidence.

## What a good result demonstrates

Test whether learned ranking improves the order of the same candidates and whether the complete system beats the strongest selected behavioral reference on later sessions. Include retrieval misses, cold-item failures, repeat/different-item clicks, uncertainty, inference time and actual demo cost. Report a failure to improve honestly.

The aspirational target is at least **two percentage points of mean-session Hit@10 improvement**, with limited MRR/different-item degradation and a positive descriptive paired interval. The current learner improves all three metrics on development stress but falls short of the gain threshold. [Exact v3 criteria](config/learned-reranking.json).

## Run current local work

Use Python 3.12 and a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-ranking.txt
make check
make test
```

`make check` validates the protocol, checked-in evidence hashes and local documentation links without raw clicks, network or AWS access. `make test` runs active next-click guards. A manually triggered [GitHub check workflow](.github/workflows/checks.yml) runs the same checks; verify available Actions minutes before using it.

The new modeling dataset and references have also been run locally. `make verify-baselines` independently checks their saved metrics, candidate labels/features, hashes and temporal isolation using the ignored local artifacts. `make baseline-report` regenerates the report/chart; install requirements-reporting.txt for plotting. Preparation/fitting/scoring/export targets refuse silent overwrites. The stages and exact commands are in [the findings](docs/temporal-baseline-findings.md#evidence-and-reproduction).

The daily comparison has separate `refresh-fit`, `refresh-evaluate`, `verify-refresh` and `refresh-report` targets. The completed run refuses silent refitting/rescoring. `verify-refresh` needs the retained local snapshots; report regeneration uses aggregate development evidence. [Refresh protocol](docs/retrieval-refresh-protocol.md).

Learned ranking has separate historical-snapshot, feature verification, fit, validation, selected-model stress and reporting targets. `make verify-rerank` checks retained local artifacts; `make rerank-report` regenerates aggregate findings/chart with requirements-reporting.txt installed. [Stage order and reproduction limits](docs/learned-reranking-findings.md#evidence-and-reproduction). The operative ranking settings are config/learned-reranking.json; recommendation-project.json remains the hash-frozen v1 control.

Feature ablation has separate `ablation-prepare`, `ablation-fit`, `ablation-evaluate`, `verify-ablation` and `ablation-report` targets. [Reproduction and retained-artifact requirements](docs/feature-ablation-findings.md#reproduction). The v4 input manifest seals all prior evidence; verify it with `make verify-ablation` without rewriting earlier run reports.

The download and audit are already complete. `make download` retrieves/verifies the 343 MB archive into ignored data/raw/yoochoose/. `make verify-audit` recomputes saved pilot metrics when the original local CSV/database/predictions exist. A clean clone contains aggregates, not those local files. The audit refuses to overwrite its scored report; see [reproduction notes](docs/yoochoose-feasibility.md#reproduction-and-files). Audit commands do not train a reranker or open the final test.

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
