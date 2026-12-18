# Temporal dataset and explainable baseline findings

**Local development milestone complete. AWS calls: none. AWS spending: $0. Final-test events/queries materialized: 0. Final test scored: no.**

## What is now built

A physically separate development database, complete temporal prefix/next-click tables, a whole-session training sample, eight fitted behavioral references, validation/stress scorecards, actual candidate-feature files for reranking, and a local explanation command. No learned ranker or cloud endpoint was trained/deployed by this step.

Validation selected **Fixed source fusion** under the predeclared mean-session Hit@10 rule. It achieved **42.60%** on validation and **41.56%** on development stress. The stress block did not select or tune the models. These are sampled development results, not a final held-out claim or live CTR improvement.

## Dataset and temporal boundaries

The read-only source was the previously audited YOOCHOOSE database. Its source archive SHA-256 matches the fixed protocol. Only events from sessions completed before September 24 were copied; the source's previously audited session-boundary metadata supplied containment. The original database hash is unchanged. No reserved event content or target entered the new snapshot. Downstream model code opens only this development snapshot and rejects final-test split requests before database access.

| Block | Complete sessions | Events | Unambiguous adjacent pairs | Pairs excluded for time ambiguity |
| --- | ---: | ---: | ---: | ---: |
| retrieval_fit | 2,620,044 | 8,799,781 | 6,179,406 | 331 |
| ranker_train | 494,910 | 1,695,185 | 1,200,162 | 113 |
| validation | 434,747 | 1,530,935 | 1,096,064 | 124 |
| development_stress | 378,822 | 1,276,830 | 897,840 | 168 |

Internal-boundary sessions excluded: 104. Exact duplicates were removed in the audited source; the import asserts uniqueness. Adjacent pairs are excluded when either endpoint belongs to a tied timestamp block. It does not bridge over excluded events. Repeats remain eligible. Input lists contain the complete observed prefix, never the next item or final session length. Session-prefix counts are used only for offline weighting/eligibility.

Retrieval uses all **2,620,044 July 19–August 31 sessions**, **36,652 items** and **7,226,473 binary session/item memberships**. Generators and static statistics are frozen before September 1. Later periods are ranker training September 1–9, validation September 10–16 and development stress September 17–23. September 24–30 stays outside this pipeline.

The complete development query table contains 3,194,066 eligible examples. The sampled ranking table has **49,999 prefixes from 16,004 complete sessions** and **9,999,800 candidate rows**. Evaluation uses **20,000 fixed hashed sessions per block**, retaining all their eligible prefixes: 64,050 validation and 59,551 stress examples. This is not the full later-period cohort. Sampling used only session IDs, the fixed seed and eligibility, with the same rows for every method.

## Fair baseline comparison

| Method | Validation session Hit@10 | Stress session Hit@10 | Validation click Hit@10 | Stress click Hit@10 | Validation recall@200 | Stress recall@200 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Popularity | 3.99% | 2.23% | 2.97% | 1.63% | 9.40% | 8.58% |
| Last item + popularity | 23.35% | 24.12% | 17.92% | 18.14% | 23.31% | 23.99% |
| Transitions | 35.20% | 30.88% | 30.55% | 28.50% | 42.84% | 39.42% |
| Time-decayed transitions | 35.33% | 31.05% | 30.71% | 28.74% | 43.08% | 39.52% |
| Co-occurrence cosine | 21.48% | 17.68% | 21.72% | 19.85% | 39.70% | 36.10% |
| Shrunk co-occurrence | 21.87% | 18.08% | 22.13% | 20.19% | 40.59% | 36.56% |
| Session neighbors | 32.76% | 28.30% | 29.45% | 27.25% | 40.21% | 36.56% |
| Fixed source fusion | 42.60% | 41.56% | 38.14% | 38.69% | 56.67% | 55.28% |

Mean-session Hit@10 averages query hits inside each session, then sessions equally. Click-weighted Hit@10 averages all prefixes. Missing targets and unfamiliar items stay in both denominators. MRR, NDCG, recall@100, catalog coverage and additional slices are in the JSON/CSV evidence. No sampled negative-item shortcut is used for scoring: lists are generated from historical sources across the available catalog.

The prior pilot's 55.58% click Hit@10 used retrieval fit through September 16. This run stops fitting before September 1 and uses a new cohort/tie policy. Its figures cannot establish a regression or improvement relative to that pilot; compare methods within the table above.

![Baseline comparison](../reports/recommendation/temporal-baselines-v1/baseline-comparison.png)

## How the recommendations are explained

- **Popularity:** earlier click count, with item ID breaking count ties.
- **Transitions:** count of historical immediate current-item → candidate clicks. The time-decayed variant gives historical sessions a seven-day half-life before the fitting cutoff.
- **Co-occurrence:** distinct historical session overlap normalized by the square root of the two items' session supports. The shrunk variant multiplies by overlap/(overlap+10). Repeated occurrences inside a historical session do not inflate co-occurrence.
- **Session neighbors:** overlap between the last 20 observed clicks, weighted by inverse distance from the current click, and binary historical sessions. Take the 1,000 most recent relevant historical sessions, score cosine similarity, and vote with the best 100. No evaluated sessions update the index. This independently implemented bounded method is informed by [session-KNN research](https://github.com/rn5l/session-rec), not claimed as an exact VSKNN reproduction or the strongest method in the literature.
- **Fusion:** fixed weighted reciprocal-rank combination, sum(source weight/(60+source rank)), across transition, decayed-transition, cosine, neighbor, observed-prefix and popularity sources. Native lists are combined before fallback; popularity-filled lists do not get counted as multiple independent sources. Weights and method choices were committed before validation scores.

`python scripts/explain_recommendation.py --items <observed IDs>` returns each recommended candidate's source ranks/scores, earlier click/session support and shared-item historical neighbor contributions. An actual example from ranker training is saved locally in data/processed/recommendation/temporal-baselines-v1/explanation-example.json. Individual sequences and neighbor IDs are not committed. Scores are ranking evidence, not calibrated click probabilities or semantic product descriptions.

## Stability, uncertainty and failure cases

- validation: Fixed source fusion minus Time-decayed transitions mean-session Hit@10: **+7.27 points**, descriptive 95% interval **[+6.95, +7.61]**.
- development_stress: Fixed source fusion minus Time-decayed transitions mean-session Hit@10: **+10.52 points**, descriptive 95% interval **[+10.12, +10.91]**.

Intervals resample sessions, not products or time. Shared products, one-week windows and validation selection make them descriptive. The stress block is development evidence too; neither interval is a final-test claim.

| Selected reference slice | Condition | Queries | Click Hit@10 | Recall@200 |
| --- | --- | ---: | ---: | ---: |
| validation | different_next_item | 53,981 | 27.86% | 48.59% |
| validation | repeated_current_item | 10,069 | 93.27% | 100.00% |
| validation | target_unseen_in_training | 19,358 | 14.56% | 23.65% |
| validation | prefix_length_1 | 19,999 | 42.31% | 54.30% |
| validation | prefix_length_over_5 | 15,771 | 34.37% | 62.82% |
| development_stress | different_next_item | 49,419 | 27.39% | 46.11% |
| development_stress | repeated_current_item | 10,132 | 93.81% | 100.00% |
| development_stress | target_unseen_in_training | 22,200 | 19.04% | 26.13% |
| development_stress | prefix_length_1 | 19,998 | 40.50% | 50.51% |
| development_stress | prefix_length_over_5 | 13,041 | 35.79% | 62.89% |

Unfamiliar products are a material limitation of freezing the catalog early. **30.2% of validation targets and 37.3% of stress targets were absent from retrieval fitting.** Prefix reminders can recover some such repeat views, but **23.0% / 27.5%** of targets are outside both the frozen fitting catalog and the observed prefix. They cannot be emitted under this run's information policy. This is a consequence of the deliberately frozen retrieval setup; it is not a proof that an updated production catalog could not contain them.

The selected reference's recall@200 is **56.7% / 55.3%**. That is a ceiling on click Hit@10 for any reranker restricted to these pools. Do not advertise a learned-reranking gain yet. Before optimizing many ranker configurations, prioritize candidate coverage and consider a separately declared rolling retrieval/catalog refresh using only earlier completed sessions. That would be a new development protocol/version, not a silent change to these results.

| Selected reference day | Sessions | Mean-session Hit@10 | Recall@200 |
| --- | ---: | ---: | ---: |
| 2014-09-10 | 3,421 | 53.13% | 70.71% |
| 2014-09-11 | 900 | 48.36% | 68.78% |
| 2014-09-12 | 2,644 | 47.13% | 63.54% |
| 2014-09-13 | 2,864 | 40.82% | 54.12% |
| 2014-09-14 | 4,994 | 36.03% | 47.82% |
| 2014-09-15 | 4,558 | 39.38% | 51.94% |
| 2014-09-16 | 628 | 41.50% | 55.75% |
| 2014-09-17 | 2,884 | 41.79% | 54.65% |
| 2014-09-18 | 2,652 | 42.64% | 54.49% |
| 2014-09-19 | 1,936 | 44.42% | 58.77% |
| 2014-09-20 | 2,611 | 43.80% | 57.57% |
| 2014-09-21 | 5,056 | 40.08% | 53.30% |
| 2014-09-22 | 4,300 | 39.67% | 55.04% |
| 2014-09-23 | 568 | 42.87% | 59.22% |

## Real training features, ready for the next step

The export contains 23 allowed inputs: fusion/source ranks and scores, static candidate click/session support, prefix membership/repeat/recency, observed length and elapsed time. Candidate/query/session IDs are metadata. Labels and sample weights are supervision, not features. Candidate construction and all feature computation have no target argument; labels are attached afterward.

Targets were retrieved for **39,586 training queries (79.17%)**. The **10,413** misses are retained as all-zero groups in the export and in diagnostic counts. They may be omitted from future ranking optimization, but never from end-to-end evaluation. No positive target was injected. Query weights sum to one per sampled session; pointwise row weights divide the query weight across its candidate rows.

## Runtime and verification

Fit time: 14.8 seconds. Fitted artifact: 227.0 MB. Inference was measured on arm64 / Darwin with loaded artifacts, no network and result caching bypassed on 1,000 fixed queries per block. Timings below cover **all eight lists jointly**, not a single model, API endpoint, initialization or AWS latency.

| Block | Joint warm p50, ms | Joint warm p95, ms | Total benchmark including metrics, seconds |
| --- | ---: | ---: | ---: |
| validation | 1.25 | 2.36 | 78.5 |
| development_stress | 1.03 | 1.78 | 58.6 |

The full benchmark caches at most 256 identical prefix results; uncached latency bypasses that cache. Two unfinished jobs were stopped for a documented implementation-only correction: lazy fallback iteration replaced full-catalog copies. A property test confirms identical ranking order. Artifacts and scientific parameters were unchanged; correction metadata was committed before completed validation results.

Verification recomputed every saved aggregate/daily score, checked source and development database hashes, temporal exclusion, disjoint sampled sessions, unique candidates, positive-label correctness, session weights and actual prefix feature recomputation. **9,999,800 candidate rows were checked.** The reserved period remains unscored and no AWS services were used.

## Evidence and reproduction

Protocol: [local-baselines-protocol.md](local-baselines-protocol.md). Aggregate manifests and scores: [report directory](../reports/recommendation/temporal-baselines-v1). Inputs, full query tables, samples, candidates, model artifacts and per-query predictions remain ignored under data/processed/recommendation/temporal-baselines-v1/.

Commands: `python scripts/build_temporal_dataset.py`, `python scripts/run_local_baselines.py fit`, `python scripts/run_local_baselines.py evaluate`, `python scripts/run_local_baselines.py export`, `python scripts/verify_temporal_baselines.py`, then `python scripts/report_local_baselines.py`. Dataset/fitting/scoring/export refuse silent overwrite; preserve manifests and declare a new run for changes. Rebuilding requires the original source snapshot and its audited boundary metadata. Tests run without source data. The report regeneration uses only development evidence and cannot access final data.
