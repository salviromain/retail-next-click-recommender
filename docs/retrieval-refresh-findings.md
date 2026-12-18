# Does a time-correct retrieval refresh improve coverage?

**Yes: time-correct full refresh improves top-200 candidate coverage on both development samples.** This is a separately declared development experiment. The completed v1 benchmark is unchanged. **AWS calls/spending: zero. Final period September 24–30: not accessed or scored. No learned reranker trained.**

## The comparison in plain English

The old system kept using shopping history frozen before September 1. The refreshed system updates its catalog and behavioral relationships each morning using sessions completed before that morning. It then recommends products for later visits. Today’s visit and future days cannot enter the model serving that visit.

We compared exactly the same **64,050 validation queries and 59,551 stress queries**, from **20,000 sampled sessions per week**, with all misses retained. The primary outcome is whether the observed next item appears anywhere in the 200 candidates. That measures what a future reranker has a chance to rank; it is not a sales or live click-through measure.

## Main result: same fixed fusion algorithm, fresher inputs

All limits, methods and fusion weights are the same as v1. No parameters were tuned on these results. The predeclared primary comparison uses fusion, the earlier validation-selected baseline, rather than switching to whichever refreshed method happens to score best.

| Development block | Policy | Recall@100 | Recall@200 | Mean-session Hit@10 | Click Hit@10 |
| --- | --- | ---: | ---: | ---: | ---: |
| validation | Frozen before September 1 | 53.00% | 56.67% | 42.60% | 38.14% |
| validation | Popularity/catalog refresh only | 53.90% | 59.40% | 42.62% | 38.17% |
| validation | Full daily behavioral refresh | 83.54% | 87.56% | 62.33% | 59.65% |
| development_stress | Frozen before September 1 | 52.16% | 55.28% | 41.56% | 38.69% |
| development_stress | Popularity/catalog refresh only | 53.59% | 57.89% | 41.66% | 38.75% |
| development_stress | Full daily behavioral refresh | 84.18% | 87.91% | 63.69% | 61.24% |

Recall@200 is click-weighted: each query contributes one next-item target. Mean-session Hit@10 first averages query hits within each session and then gives sessions equal weight. These two columns have different weighting and should not be subtracted from one another as a reranking opportunity estimate.

![Refresh comparison](../reports/recommendation/daily-retrieval-refresh-v2/refresh-comparison.png)

- validation: **+30.89 percentage points**, descriptive paired session-bootstrap 95% interval **[+30.27, +31.52]**; 20,273 recovered next-click targets and 487 lost targets.
- development_stress: **+32.63 percentage points**, descriptive paired session-bootstrap 95% interval **[+31.97, +33.29]**; 19,855 recovered next-click targets and 423 lost targets.

The intervals resample complete sessions and recompute total hits/total queries in each replicate. They are descriptive: products and days are shared, the periods are short, and these development samples have already been inspected. They do not establish prospective final-test performance or business uplift.

## Why the cutoffs are time-correct

We fit **14 snapshots**, one for each evaluation session-start date, September 10–23. Each uses an expanding history starting July 19 and **observed session end strictly before the snapshot's midnight UTC**. We assign the snapshot by the visit's start date and keep it fixed throughout that visit, including across midnight.

No snapshot contains one of the sessions it serves. Independent verification checked every fitted session identity against the historical cutoff, historical ordering and assigned evaluation sessions, and reproduced real predictions from every snapshot. The newest fitted history is still before September 23 midnight; final-period data is physically absent from the source development database.

Older evaluation-day sessions can become history for later daily models after they complete. This reproduces a daily refresh without changing parameters; it is not a single model frozen for an entire evaluation week. Completion uses observed session-end metadata from the offline log, and assumes recorded past events are available by the cutoff. An ingestion-delay or session-closure-delay sensitivity is not part of this experiment.

## Catalog freshness versus behavioral refresh

The middle policy updates popularity and its fallback catalog while leaving transition, co-occurrence and historical-neighbor lists at v1. It is a popularity/catalog ablation, not a pure item-membership experiment. Full refresh updates all those behavioral relationships using the same earlier completed sessions.

| Block | Targets seen in frozen history | Targets seen in refreshed history | Frozen history or observed prefix | Refreshed history or observed prefix |
| --- | ---: | ---: | ---: | ---: |
| validation | 69.78% | 99.64% | 77.01% | 99.72% |
| development_stress | 62.72% | 99.81% | 72.53% | 99.86% |

Here, catalog means item IDs observed in permitted historical clicks, not a complete live inventory or product-launch record. “History or observed prefix” is the maximum target eligibility under that information policy, not achieved candidate recall. A product absent from both cannot be emitted by these ID-based sources. Recall below that eligibility bound also reflects retrieval scoring and candidate truncation.

Recovered targets were absent from the old top-200 list but present after full refresh. Lost targets did the opposite. This decomposition groups them by historical availability and counts both directions rather than displaying only wins:

| Block | Target category | Queries | Recovered targets | Lost targets |
| --- | --- | ---: | ---: | ---: |
| validation | newly_seen_in_completed_history | 19,125 | 12,879 | 5 |
| validation | known_in_frozen_history | 44,692 | 7,394 | 482 |
| validation | prefix_only_or_unseen_after_refresh | 233 | 0 | 0 |
| development_stress | newly_seen_in_completed_history | 22,088 | 14,397 | 0 |
| development_stress | known_in_frozen_history | 37,351 | 5,458 | 422 |
| development_stress | prefix_only_or_unseen_after_refresh | 112 | 0 | 1 |

The expanding window adds recent sessions and increases total historical volume at the same time. This run cannot separate a fixed-size recent-window effect from a more-data effect. A lower error rate here is therefore evidence for this refresh policy, not proof that every refresh cadence or window will win.

## All current methods, compared on the same rows

| Block | Method | Frozen recall@200 | Refreshed recall@200 | Frozen session Hit@10 | Refreshed session Hit@10 |
| --- | --- | ---: | ---: | ---: | ---: |
| validation | Popularity | 9.40% | 19.51% | 3.99% | 3.92% |
| validation | Last item + popularity | 23.31% | 31.65% | 23.35% | 23.13% |
| validation | Transitions | 42.84% | 82.97% | 35.20% | 60.52% |
| validation | Time-decayed transitions | 43.08% | 84.10% | 35.33% | 62.01% |
| validation | Co-occurrence cosine | 39.70% | 75.53% | 21.48% | 41.36% |
| validation | Shrunk co-occurrence | 40.59% | 77.03% | 21.87% | 41.87% |
| validation | Session neighbors | 40.21% | 68.62% | 32.76% | 50.40% |
| validation | Fixed source fusion | 56.67% | 87.56% | 42.60% | 62.33% |
| development_stress | Popularity | 8.58% | 17.10% | 2.23% | 2.50% |
| development_stress | Last item + popularity | 23.99% | 30.60% | 24.12% | 24.29% |
| development_stress | Transitions | 39.42% | 83.43% | 30.88% | 62.21% |
| development_stress | Time-decayed transitions | 39.52% | 84.39% | 31.05% | 63.65% |
| development_stress | Co-occurrence cosine | 36.10% | 74.55% | 17.68% | 40.26% |
| development_stress | Shrunk co-occurrence | 36.56% | 75.82% | 18.08% | 40.95% |
| development_stress | Session neighbors | 36.56% | 65.61% | 28.30% | 48.41% |
| development_stress | Fixed source fusion | 55.28% | 87.91% | 41.56% | 63.69% |

Methods remain popularity, last-item reminders, transitions, decayed transitions, cosine/co-occurrence shrinkage, bounded session KNN and fixed fusion. They use no product text or external embedding. Per-source ranks/support and historical neighbor overlap keep recommendations explainable.

## Daily stability

| Prediction date | Queries | Frozen fusion recall@200 | Refreshed fusion recall@200 | Refreshed session Hit@10 |
| --- | ---: | ---: | ---: | ---: |
| 2014-09-10 | 10,496 | 70.71% | 87.95% | 61.95% |
| 2014-09-11 | 3,033 | 68.78% | 88.79% | 62.00% |
| 2014-09-12 | 8,225 | 63.54% | 87.23% | 61.32% |
| 2014-09-13 | 9,868 | 54.12% | 83.99% | 60.41% |
| 2014-09-14 | 17,094 | 47.82% | 88.57% | 62.39% |
| 2014-09-15 | 13,185 | 51.94% | 88.53% | 64.08% |
| 2014-09-16 | 2,149 | 55.75% | 87.58% | 64.16% |
| 2014-09-17 | 8,533 | 54.65% | 88.66% | 64.70% |
| 2014-09-18 | 7,376 | 54.49% | 88.35% | 64.69% |
| 2014-09-19 | 5,552 | 58.77% | 86.31% | 62.64% |
| 2014-09-20 | 8,004 | 57.57% | 86.02% | 62.69% |
| 2014-09-21 | 15,740 | 53.30% | 88.39% | 63.63% |
| 2014-09-22 | 12,372 | 55.04% | 88.50% | 63.30% |
| 2014-09-23 | 1,974 | 59.22% | 87.79% | 65.56% |

Daily tables use prediction dates; the assigned snapshot is based on session start. A session crossing midnight retains the older snapshot. Slice tables for different-item clicks, repeat clicks and historical target availability are in the JSON evidence.

## Runtime and preserved evidence

The 14 local fits used **292.1 seconds** in total and produced **4.08 GB** of retained local artifacts. Scoring both refresh policies on both samples took **379.2 seconds**, including loading/diagnostics. Snapshot artifacts and per-query predictions are ignored by Git. Warm cached comparison timings in the manifests are not a serving, cold-start or AWS benchmark.

Independent verification confirms the original v1 report/model hashes and development source database are unchanged; every comparison uses the same query IDs/labels; saved aggregate metrics were independently recomputed in SQL; every daily model has only prior completed sessions and zero own-session overlap; final requests are rejected before database access. Verification covered all **14** snapshots. No original full-data audit database was opened by the refresh pipeline.

## What this means for the project

If the refreshed lists have better coverage, they give a learned ranker more useful candidates. This does **not** prove that learning to rerank improves their order. Treat refresh as a retrieval-system improvement and keep a same-candidate ordering comparison for the next experiment.

The appropriate next step is to regenerate ranker-training candidates and features from snapshots available before each training session, then compare supervised ranking with the refreshed behavioral references. Do not train using frozen v1 source scores and quietly serve refreshed source scores. Commit that training/selection protocol separately and keep September 24–30 locked until the final experiment is frozen.

## Files and reproduction

Protocol: [retrieval-refresh-protocol.md](retrieval-refresh-protocol.md). Configuration: [retrieval-refresh.json](../config/retrieval-refresh.json). Aggregate fits, scores, verification and CSV: [daily refresh evidence](../reports/recommendation/daily-retrieval-refresh-v2).

Commands: `python scripts/run_retrieval_refresh.py fit`, `python scripts/run_retrieval_refresh.py evaluate`, `python scripts/verify_retrieval_refresh.py`, and `MPLCONFIGDIR=.mplconfig python scripts/report_retrieval_refresh.py`. Fit/evaluation refuse silent overwrite; reproduction needs the frozen sources/config/code and locally retained artifacts. No final-test route exists. Reporting uses requirements-reporting.txt; tests need only requirements.txt.
