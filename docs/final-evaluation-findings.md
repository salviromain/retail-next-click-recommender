# Frozen final evaluation: does the gain hold up?

**The reranking gain holds up directionally on the reserved final period under the frozen policy.**

The selected learner reaches **64.80%** mean-session Hit@10 versus **63.19%** fusion: **+1.61 percentage points**, with a descriptive paired 95% interval of **[+1.48, +1.74] points**. Relative mean-session MRR changes **4.11%** and different-item click Hit@10 changes **+1.94 points**.

The two-point strong-result target is **not met**. The selected artifact, all 23 features and scaler were frozen before final access and were not refitted. No alternative learner or ablation variant was evaluated on final data. **AWS spending: $0.**

A hit means the actual next product appears in the ten recommendations. Mean-session Hit@10 gives every visit equal weight. MRR rewards placing that product nearer the top. These are offline next-click results, not live CTR or sales effects.

## Development and final results

| Period | Sessions | Queries | Fusion mean-session Hit@10 | Learner | Gain | Paired 95% interval, gain |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Validation | 20,000 | 64,050 | 62.33% | 63.78% | +1.46 pp | [+1.26, +1.66] pp |
| Development stress | 20,000 | 59,551 | 63.69% | 65.33% | +1.63 pp | [+1.42, +1.84] pp |
| Final test | 50,000 | 158,902 | 63.19% | 64.80% | +1.61 pp | [+1.48, +1.74] pp |

![Frozen final comparison](../reports/recommendation/frozen-final-evaluation-v5/final-comparison.png)

The cohorts differ by time and sample size. Their gains describe stability across those periods; this is not a formal test that the gain magnitudes are equal. Fusion is both the validation-selected strongest behavioral reference and the original ordering of the exact same candidate pool, so the two named comparisons are one distinct comparison.

## What was frozen and opened

The prospective [release freeze](../reports/recommendation/frozen-final-evaluation-v5/freeze.json) was committed before [final access](../reports/recommendation/frozen-final-evaluation-v5/access.json). Tested code revision: `16f217a3ebdb74a2bab6c13fd79ff478bafb3748`. It identifies the source database/archive, all code/config/protocol/preflight hashes, dependencies, selected model/scaler and every prior control/report. The selected model SHA256 is `c0eced95f926898a0a250906ad47c03a4371cdde4f8d3aaa1e764261746e1bcc`.

The learner is the original v3 15-leaf, 200-tree LambdaRank model trained only on September 1–9; no validation/stress refit or feature change occurred. The preflight reproduced all 59,551 development-stress queries, a September 23 retrieval artifact exactly, 100 selected-model predictions and the original paired interval. Synthetic and independent metric checks ran before final access.

The reserved interval is September 24–30, 2014 UTC, with October 1 exclusive. The predetermined hash sampler selected **50,000 complete sessions / 158,902 eligible prefixes** from 171,680 evaluable sessions / 543,545 eligible queries. This is a sampled final test. The source contributes 59,170 complete visits with no eligible pair, excludes 109 pairs for timestamp ambiguity, and has 29 sessions crossing the starting boundary. Retain all repeats, unfamiliar targets and retrieval misses in this cohort.

The raw clicks were already checksum-verified and exactly deduplicated by the earlier audit. New final materialization uses the identical sealed audited source. The existing development database remains byte-identical. Original configurations/reports with final_scored=false are preserved historical controls; the active current status is this v5 final release.

## Sequential retrieval policy

Retrieval refreshes at each visit’s start-day midnight, using only sessions starting on/after July 19 and completed strictly before that cutoff. The chosen snapshot stays fixed for the whole visit. **Earlier completed final-week visits may enter later retrieval snapshots.** This was declared before access and applies identically to fusion and the learner. It evaluates a sequentially refreshed recommender; ranker weights/scaling never learn from final labels. No evaluated visit or future visit enters its own retrieval model.

The source/cohort was sealed first; seven retrieval artifact hashes were then committed before scoring. Candidates and all features were computed before labels were read. Every candidate ID and selected-model score was saved locally, permitting independent rank verification without another experimental scoring run.

## Full-period secondary metrics

| Metric | Fusion | Selected learner |
| --- | ---: | ---: |
| Mean-session MRR@10 | 0.3570 | 0.3717 |
| Click Hit@10 | 59.35% | 61.04% |
| Click MRR@10 | 0.2962 | 0.3186 |
| Click NDCG@10 | 0.3668 | 0.3881 |
| Fixed-pool recall@200 | 87.05% | 87.05% |
| Different-item click Hit@10 | 51.60% | 53.54% |
| Repeat-item click Hit@10 | 99.57% | 99.99% |

Fusion recommends 21,487 distinct top-ten items from the 41,590-item union of historical snapshot catalogs plus observed prefix IDs (51.66%). This is descriptive recommendation diversity, not randomized exposure or business reach.

Learner recommends 20,893 distinct top-ten items from the 41,590-item union of historical snapshot catalogs plus observed prefix IDs (50.24%). This is descriptive recommendation diversity, not randomized exposure or business reach.

## Partial-date sensitivity and daily stability

The latest observed event is **2014-09-30 02:59:59.430000 UTC**. September 30 is partial. The primary decision uses the full predeclared interval; the following rows reuse the same frozen predictions and never determine model choice.

| Fixed prediction subset | Sessions | Queries | Fusion Hit@10 | Learner Hit@10 | Gain |
| --- | ---: | ---: | ---: | ---: | ---: |
| Complete visits ending before September 30 | 49,835 | 158,313 | 63.19% | 64.80% | +1.61 pp |
| Predictions on September 30 | 161 | 519 | 64.60% | 63.59% | -1.01 pp |

The partial date has only **161 visits / 519 queries**. Its Hit@10 change is **-1.01 points**, with a wide descriptive 95% interval **[-3.74, +1.30] points** that includes zero. Keep this small, uncertain slice visible; the complete-day sensitivity leaves the overall gain essentially unchanged.

| Prediction date, UTC | Queries | Fusion mean-session Hit@10 | Learner | Gain |
| --- | ---: | ---: | ---: | ---: |
| 2014-09-24 | 38,599 | 63.39% | 64.98% | +1.58 pp |
| 2014-09-25 | 35,987 | 64.16% | 65.74% | +1.58 pp |
| 2014-09-26 | 27,837 | 64.00% | 65.47% | +1.47 pp |
| 2014-09-27 | 26,717 | 60.62% | 62.45% | +1.82 pp |
| 2014-09-28 | 13,434 | 62.59% | 64.50% | +1.91 pp |
| 2014-09-29 | 15,809 | 62.82% | 64.30% | +1.48 pp |
| 2014-09-30 | 519 | 64.60% | 63.59% | -1.01 pp |

A visit can contribute to more than one prediction date; daily macro scores are not weights to average into the overall visit metric. The complete-day sensitivity keeps entire sampled visits ending before September 30, while the partial-date row groups prediction timestamps and can include visits started earlier.

## Slices, verification and limits

| Slice | Queries | Fusion click Hit@10 | Learner click Hit@10 |
| --- | ---: | ---: | ---: |
| different_next_item | 133,238 | 51.60% | 53.54% |
| repeat_current_item | 25,664 | 99.57% | 99.99% |
| unseen_in_snapshot | 632 | 8.86% | 16.46% |
| prefix_length_1 | 49,997 | 63.02% | 64.77% |
| prefix_length_2_5 | 68,557 | 60.78% | 62.50% |
| prefix_length_over_5 | 40,348 | 52.36% | 53.94% |
| target_history_clicks_1_5 | 893 | 24.08% | 27.77% |
| target_history_clicks_6_50 | 5,343 | 31.91% | 35.22% |
| target_history_clicks_over_50 | 152,034 | 60.73% | 62.33% |

The verifier independently derives the hash-selected cohort and checks every observed prefix/adjacent target, all saved candidate pools/scores/target ranks, SQL metrics, paired bootstrap intervals, all seven snapshot history memberships/catalog/support, catalog coverage and fixed real-query score reproductions. It verifies every prior report/artifact identity and the unchanged selected model. No alternate model is tested after these results.

Intervals use 2,000 paired whole-session resamples with models fixed. Shared products, temporal dependence, training-fit uncertainty and selection uncertainty remain; this is one short historical holdout from one anonymous 2014 dataset. Rare/unseen-item slices can be small. Source IDs have no descriptive product content or persistent customer identity. Results support this offline next-click task, not live CTR, sales or calibrated probabilities.

The first-100 coverage field describes each method’s first 100 outputs; recall@200 is the unchanged full candidate pool. Runtime is offline evidence: component feature/prediction timers exclude snapshot loading, while wall_seconds_this_invocation includes loading and aggregation. The saved runtime note’s loading exclusion applies to component timers, not that wall timer. Production warm/cold serving latency remains unmeasured. AWS delivery and teardown are still pending.

## Audit trail and safe reproduction

The ordinary preflight/freeze/open/fit/score commands refuse to replace their completed stages. The final result exists once, with an exclusive scoring ledger. Explicit technical resume is restricted to an unfinished stage under identical committed code/data/model/config and matching checkpoints. Verification and report regeneration inspect frozen outputs; they do not reopen model selection.

```bash
# With the original full-history release checkout and retained ignored local artifacts:
make verify-final
make final-report
make check
make test
```

A clean clone contains aggregate reports and hashes only. Verification requires the retained source/snapshots/predictions/model and the original Git history; report regeneration uses aggregate files and requirements-reporting.txt. No command creates AWS resources. Do not rerun earlier report-writing verifiers in this sealed checkout: prior report bytes are part of the release identity.

The executed stage order was preflight → commit → freeze → commit → one final opening/cohort → commit → seven snapshots → commit → one scoring run → independent verification. See [prospective protocol](final-evaluation-protocol.md), [configuration](../config/final-evaluation.json), [release freeze](../reports/recommendation/frozen-final-evaluation-v5/freeze.json), [result](../reports/recommendation/frozen-final-evaluation-v5/result.json), [verification](../reports/recommendation/frozen-final-evaluation-v5/verification.json) and [aggregate comparison](../reports/recommendation/frozen-final-evaluation-v5/comparison.csv).
