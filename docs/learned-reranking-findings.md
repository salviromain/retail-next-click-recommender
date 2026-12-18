# Does learned reranking add value?

This is a local development experiment with daily historical retrieval snapshots. The learner changes the order of exactly the same 200 candidates. September 24–30 remains excluded; additional AWS spending is **$0**.

## Result

A Hit@10 means the actual next product is in the ten recommendations. Mean-session Hit@10 gives every visit equal weight. MRR rewards putting the actual next product nearer the top. Recall@200 measures whether retrieval supplied the product at all; reranking cannot fix a missing candidate.

Validation selected **lambdarank_leaves15_trees200**, then its unchanged fitted artifact was scored on the later development week. The strongest validation-selected refreshed reference is **fusion**.

| Period | Daily fusion mean-session Hit@10 | Selected learner | Gain | Fusion / learner mean-session MRR@10 | Recall@200, both |
| --- | ---: | ---: | ---: | ---: | ---: |
| Validation | 62.33% | 63.78% | +1.46 pp | 0.3398 / 0.3564 | 87.56% |
| Development stress | 63.69% | 65.33% | +1.63 pp | 0.3601 / 0.3724 | 87.91% |

Fusion is also the strongest validation-selected behavioral reference. The two named comparisons therefore use the same baseline and provide one distinct comparison.

![Same-pool comparison](../reports/recommendation/causal-learned-reranking-v3/reranking-comparison.png)

## Predeclared decision rule

A strong result requires at least +2 absolute mean-session Hit@10 points against both same-pool fusion and the strongest validation-selected reference, no more than 1% relative mean-session MRR loss, no more than 2 points of different-item click Hit@10 loss, and a positive paired session-bootstrap interval.

| Stress comparison | Hit@10 gain | Relative MRR change | Different-item click Hit@10 gain | Paired 95% interval, Hit@10 gain | Passes all criteria |
| --- | ---: | ---: | ---: | ---: | --- |
| same_pool_fusion | +1.63 pp | +3.41% | +2.01 pp | [+1.42, +1.84] pp | No |
| strongest_refreshed_reference | +1.63 pp | +3.41% | +2.01 pp | [+1.42, +1.84] pp | No |

**Learned ordering adds a modest measured development gain: 1.63 Hit@10 points over refreshed fusion.** The selected learner does not meet the full predeclared strong-result rule; assess the individual thresholds above. Keep the refreshed reference available and retain this frozen selection for any separately declared final evaluation.

Intervals use 2,000 paired session-bootstrap replicates. They describe these sampled development sessions; shared items, temporal dependence and model selection limit broader inference.

## Every declared validation model

| Model | Mean-session Hit@10 | Mean-session MRR@10 | Click Hit@10 | Different-item click Hit@10 | Fit seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| logistic_C0.1 | 63.36% | 0.3426 | 60.58% | 53.52% | 106.1 |
| logistic_C1 | 63.35% | 0.3426 | 60.58% | 53.52% | 162.0 |
| lambdarank_leaves7_trees100 | 63.55% | 0.3501 | 60.96% | 53.68% | 56.4 |
| lambdarank_leaves7_trees200 | 63.69% | 0.3538 | 61.14% | 53.89% | 109.9 |
| lambdarank_leaves15_trees100 | 63.78% | 0.3545 | 61.14% | 53.89% | 63.9 |
| lambdarank_leaves15_trees200 | 63.78% | 0.3564 | 61.24% | 54.01% | 123.0 |

The validation Hit@10 difference between lambdarank_leaves15_trees200 and lambdarank_leaves15_trees100 is only 0.0001 percentage points. This does not establish a robust advantage over the neighboring configuration. We retain the frozen selection for stress; smaller-model serving tradeoffs remain to be measured.

Selection used mean-session Hit@10, then mean-session MRR@10, then predeclared configuration order. Only the winner was scored on stress. No validation refit or stress retuning occurred.

## Later-period diagnostics

| Stress slice | Queries | Fusion click Hit@10 | Learner click Hit@10 |
| --- | ---: | ---: | ---: |
| different_next_item | 49,419 | 53.34% | 55.35% |
| repeat_current_item | 10,132 | 99.81% | 99.97% |
| unseen_in_snapshot | 112 | 17.86% | 25.00% |
| prefix_length_1 | 19,998 | 63.71% | 65.38% |
| prefix_length_2_5 | 26,512 | 62.60% | 64.19% |
| prefix_length_over_5 | 13,041 | 54.70% | 56.67% |

| Prediction date, UTC | Queries | Fusion mean-session Hit@10 | Learner mean-session Hit@10 |
| --- | ---: | ---: | ---: |
| 2014-09-17 | 8,533 | 64.70% | 66.36% |
| 2014-09-18 | 7,376 | 64.69% | 65.85% |
| 2014-09-19 | 5,552 | 62.64% | 64.38% |
| 2014-09-20 | 8,004 | 62.69% | 64.16% |
| 2014-09-21 | 15,740 | 63.63% | 65.49% |
| 2014-09-22 | 12,372 | 63.30% | 64.99% |
| 2014-09-23 | 1,974 | 65.56% | 67.28% |

Slice scores are descriptive and do not replace the predeclared overall decision. A session can contribute queries to more than one prediction date; daily macro scores are not components to average into the overall session metric.

## What the dataset and checks establish

Training uses the original **49,999 prefixes / 16,004 complete sessions**, regenerated into **9,999,800 candidate rows** from nine September 1–9 snapshots. The target is retrieved for 43,636 groups (87.27%); 6,363 missing-target groups are omitted only from optimization. Fitting uses 8,727,200 rows, 23 features and two CPU threads per model.

Each snapshot includes sessions completed strictly before midnight UTC on the evaluated visit’s start date and stays fixed for that entire visit. No evaluated session enters its own snapshot. The same causal feature function and candidate policy serve training, validation and stress. Earlier completed development visits may enter subsequent snapshots; ranker weights and preprocessing remain training-only.

Validation uses 64,050 queries from 20,000 complete sessions; stress uses 59,551 from 20,000. These are the original deterministic evaluation cohorts. All retrieval misses remain zero-hit examples. Candidate IDs, query/session IDs, dates, targets, labels and weights are excluded from model input. Candidate construction occurs before labels are attached.

Reciprocal source ranks and log-transformed counts/scores are standardized using optimization-eligible training rows only. Pairwise learning repeats inverse-session-prefix query weights across each 200-row group; pointwise fitting divides query weight among rows and balances training classes. Scores are ranking preferences, not calibrated click probabilities.

Independent verification scans all candidate rows for unique pools, correct labels/weights and no positive injection; recomputes real features and snapshot boundaries; reproduces all eight refreshed baseline ranks on every evaluation query; recomputes learned metrics with separate SQL; and reproduces one real selected-model query and its additive explanation. Source development data contain zero final-period events. V1/v2 code and report hashes are unchanged.

## Explaining the model

The following global importances describe which available signals the selected model uses. Tree split gain and standardized linear coefficients have different units. Correlated signals can share or substitute importance; this is neither a causal explanation nor evidence of product quality.

In plain English, `fusion_rank` is the original position after combining the retrieval sources. `time_decay_transition_rank` is the position suggested by recent product-to-product click patterns. Co-occurrence signals describe products viewed in the same earlier visits, while session-neighbor signals come from earlier visits similar to the observed prefix. Global importance describes use of a signal; the local contribution example explains how those signals move an individual score.

| Signal | Importance | Kind |
| --- | ---: | --- |
| fusion_rank | 1.625e+06 | tree split gain; correlated features are not independent causes |
| time_decay_transition_rank | 1.295e+06 | tree split gain; correlated features are not independent causes |
| cooccurrence_shrunk_rank | 1.282e+05 | tree split gain; correlated features are not independent causes |
| cooccurrence_shrunk_score | 5.211e+04 | tree split gain; correlated features are not independent causes |
| session_knn_score | 4.484e+04 | tree split gain; correlated features are not independent causes |
| prefix_rank | 3.872e+04 | tree split gain; correlated features are not independent causes |
| session_knn_rank | 3.298e+04 | tree split gain; correlated features are not independent causes |
| time_decay_transition_score | 2.89e+04 | tree split gain; correlated features are not independent causes |
| cooccurrence_cosine_score | 1.981e+04 | tree split gain; correlated features are not independent causes |
| transition_rank | 1.875e+04 | tree split gain; correlated features are not independent causes |

A local real-query example records the three highest-scoring candidate IDs, their original fusion ranks and five largest additive contributions. Contributions plus the intercept/base value reproduce model scores numerically. It stays under ignored `data/processed/recommendation/causal-learned-reranking-v3/learned-explanation-example.json`; individual browsing sequences are not committed.

## Limits and next deliverables

This isolates ranking value from retrieval value, with a linear model as a simpler comparison. A retrained feature-family removal ablation is not part of these six configurations. Daily and repeat/different-item, unseen-item and prefix-length slices are retained in the aggregate JSON. Training and batch evaluation timings are not a production latency benchmark; local serving parity, initialization/memory measurements and AWS packaging remain to be built.

Both evaluation periods were already development evidence. The 2014 dataset supplies anonymous item IDs and observed clicks, without randomized exposure, stable customer identity or product descriptions. These results do not establish live CTR, sales gains or general retail performance. Before final access, define the daily refresh policy for the reserved dates, any refit schedule and the exact selected artifacts in a new committed freeze. The current experiment does not create a final-test reader.

## Evidence and reproduction

Install Python 3.12 dependencies from `requirements-ranking.txt`; plotting additionally uses `requirements-reporting.txt`. A clean clone contains aggregate reports and hashes, without raw events, matrices or model artifacts. The completed generation, fit, validation and stress stages refuse silent overwrites.

```bash
python -m pip install -r requirements-ranking.txt -r requirements-reporting.txt
make rerank-snapshots
make rerank-features SPLIT=ranker_train
make verify-rerank-features SPLIT=ranker_train
make rerank-features SPLIT=validation
make verify-rerank-features SPLIT=validation
make rerank-features SPLIT=development_stress
make verify-rerank-features SPLIT=development_stress
make rerank-fit
make rerank-validate
# Commit models.json, validation.json and selection.json before stress scoring.
make rerank-stress
make verify-rerank
make rerank-report
make check
make test
```

The commands assume the completed v1 development database and v2 retrieval artifacts already exist. They describe the stage order, not an instruction to overwrite this completed run. Use the verification/report targets to check retained artifacts; a new experiment needs its own declared run. The independent verifier needs retained ignored local artifacts. The chart/report generator reads aggregate files only; offline project checks need neither events nor cloud access. In the CSV, the inherited `candidate_recall_at_100` field means the target is in that method’s first 100 outputs; only recall@200 describes coverage of the fixed full reranking pool.

See [the protocol](learned-reranking-protocol.md), [fixed six-model configuration](../config/learned-reranking.json), [all run evidence](../reports/recommendation/causal-learned-reranking-v3), [comparison CSV](../reports/recommendation/causal-learned-reranking-v3/comparison.csv), [selection](../reports/recommendation/causal-learned-reranking-v3/selection.json) and [verification](../reports/recommendation/causal-learned-reranking-v3/verification.json).
