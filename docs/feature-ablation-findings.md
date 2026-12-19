# Which signals drive the reranking gain?

This is a retrained feature-family ablation of the frozen 15-leaf, 200-tree LambdaRank recipe. All candidates, training queries, labels, weights, historical snapshots and preprocessing stay fixed. Both score periods are development evidence. **Final test untouched; AWS spending $0.**

## What we learned

The full model reproduces the prior result: **65.33%** mean-session Hit@10 versus **63.69%** fixed fusion, a **+1.63-point** later-development gain. Its exact model-text hash and all 123,601 prior development query ranks reproduce.

The largest single-family loss on the later week comes from **transitions**: +0.97 Hit@10 points lost when removed. Families whose removal has a positive simultaneous descriptive band on **both** periods: **transitions**. The full table below also shows small, mixed or negative effects.

The fusion-only learner changes Hit@10 by **+0.00 points** versus fixed fusion. Jointly removing fusion order and direct transition features loses **+1.88 points** versus the full model. These controls help distinguish learning from one combined position from combining additional source information.

In plain English, transition signals describe which products shoppers clicked after the currently viewed products, with a separate version giving recent visits more weight. The results support those product-to-product patterns as the clearest additional ordering signal. Fusion position summarizes overlapping source information: leaving the direct signals available can compensate when that summary column is removed.

The small apparent improvements from removing fusion order, session neighbors, popularity or session context have simultaneous bands that include zero. They do not establish a better replacement model. Prefix/repeat removal hurts validation, while its later-week band includes zero. Keep these distinctions when explaining the result.

These are conditional contributions to this fixed ranking recipe. A small removal effect means other available features can substitute; it does not make the underlying retrieval source unnecessary. Removal losses are not additive shares of the original gain: the retrained models can use different interactions. No ablation variant is selected or promoted using these results.

## All declared models

Mean-session Hit@10 gives every visit equal weight. A positive loss is full-model Hit@10 minus ablated Hit@10: removal hurts. A negative loss means removal improved this development score.

| Retrained variant | Inputs | Validation Hit@10 | Later Hit@10 | Later loss vs full | Later simultaneous 95% band, loss | Later gain vs fixed fusion |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Full model, reproduced | 23 | 63.78% | 65.33% | +0.00 pp | — | +1.63 pp |
| Remove fusion order | 22 | 63.82% | 65.34% | -0.01 pp | [-0.15, +0.13] pp | +1.64 pp |
| Remove transitions | 19 | 62.95% | 64.36% | +0.97 pp | [+0.70, +1.23] pp | +0.66 pp |
| Remove item neighbors | 19 | 63.66% | 65.20% | +0.13 pp | [-0.03, +0.28] pp | +1.51 pp |
| Remove session neighbors | 21 | 63.86% | 65.38% | -0.06 pp | [-0.22, +0.11] pp | +1.69 pp |
| Remove prefix / repeat | 17 | 63.56% | 65.23% | +0.10 pp | [-0.03, +0.22] pp | +1.54 pp |
| Remove popularity / support | 19 | 63.78% | 65.39% | -0.06 pp | [-0.19, +0.08] pp | +1.69 pp |
| Remove session context | 21 | 63.82% | 65.36% | -0.03 pp | [-0.13, +0.06] pp | +1.67 pp |
| Fusion rank only | 1 | 62.33% | 63.69% | +1.63 pp | — | +0.00 pp |
| Remove fusion + transitions | 18 | 61.84% | 63.45% | +1.88 pp | [+1.56, +2.20] pp | -0.24 pp |

![Family-removal losses](../reports/recommendation/reranking-feature-ablation-v4/family-removal-loss.png)

Intervals are descriptive paired-session bootstrap results with 2,000 shared resamples. Models stay fixed during evaluation-session resampling; these intervals do not include training-fit uncertainty. Simultaneous bands cover the seven family removals and joint removal within each period using the maximum standardized centered bootstrap error; the CSV/JSON also retain ordinary pointwise intervals. The two periods are not jointly corrected. Shared products, temporal dependence and prior validation model selection limit interpretation.

## Secondary outcomes on the later development week

| Variant | Mean-session MRR@10 | Different-item click Hit@10 | Recall@200 |
| --- | ---: | ---: | ---: |
| Full model, reproduced | 0.3724 | 55.35% | 87.91% |
| Remove fusion order | 0.3725 | 55.32% | 87.91% |
| Remove transitions | 0.3673 | 54.05% | 87.91% |
| Remove item neighbors | 0.3723 | 55.27% | 87.91% |
| Remove session neighbors | 0.3710 | 55.48% | 87.91% |
| Remove prefix / repeat | 0.3711 | 55.20% | 87.91% |
| Remove popularity / support | 0.3727 | 55.42% | 87.91% |
| Remove session context | 0.3719 | 55.40% | 87.91% |
| Fusion rank only | 0.3601 | 53.34% | 87.91% |
| Remove fusion + transitions | 0.3620 | 52.32% | 87.91% |

Every model scores the same 64,050 validation queries / 20,000 sessions and 59,551 later-development queries / 20,000 sessions. Retrieval misses remain failures. Recall@200 stays exactly 87.56% / 87.91% for every variant. Daily, repeat/different-item, unseen-item and prefix-length slices are retained in each result JSON. The unseen-target slice is small and does not establish general cold-product performance.

## Ties and residual source information

The original fusion order remains the tie-break for every model, even when fusion is removed as an input. Pool membership and training candidate row order also stay fixed. Therefore this does not remove every path by which a source affects recommendations.

| Later-development variant | Queries with a target-score tie across rank ten | Fixed-tie Hit@10 | Pessimistic / optimistic tie-bound Hit@10 |
| --- | ---: | ---: | ---: |
| Full model, reproduced | 1 | 65.33% | 65.33% / 65.33% |
| Remove fusion order | 3 | 65.34% | 65.34% / 65.34% |
| Remove transitions | 3 | 64.36% | 64.35% / 64.36% |
| Remove item neighbors | 7 | 65.20% | 65.20% / 65.21% |
| Remove session neighbors | 4 | 65.38% | 65.38% / 65.38% |
| Remove prefix / repeat | 1 | 65.23% | 65.23% / 65.23% |
| Remove popularity / support | 5 | 65.39% | 65.38% / 65.39% |
| Remove session context | 0 | 65.36% | 65.36% / 65.36% |
| Fusion rank only | 0 | 63.69% | 63.69% / 63.69% |
| Remove fusion + transitions | 12 | 63.45% | 63.44% / 63.47% |

The bounds move the target first or last among candidates with exactly its score; they are sensitivity bounds, not statistical intervals. Heavily tied models inherit more fallback-order information. These bounds expose that dependence without changing the common scoring rule.

The widest later-week tie-bound range across these models is only **0.024 Hit@10 points**. Ties therefore do not account for the much larger transition/joint-removal losses in these cohorts.

## Method and verification

Seven disjoint families cover all 23 inputs: fusion order; ordinary/time-decayed transitions; co-occurrence item neighbors; similar-session neighbors; prefix/repeat signals; historical popularity/support; and observed session context. Ten predeclared fits include a full reproduction, seven removals, fusion-only and joint fusion/transition removal.

All models retrain on the same September 1–9 data: 43,636 retrieved-target groups / 8,727,200 candidate rows. The same 6,363 missing-target training groups are omitted only from optimization. Removed columns are absent from fitted feature schemas, not replaced by zero. Retained columnwise means/scales come from the original training-only scaler and were recomputed/verified. Each fit uses 200 trees, 15 leaves, the identical regularization/objective/settings, seed 2718 and two CPU threads. No model is fitted on validation or stress and no hyperparameters change.

Daily snapshots use only sessions completed strictly before midnight UTC on each visit’s start date, held fixed for that visit. The already-verified v3 matrices and candidate pools were reused; no final-period feature construction or generator update occurs.

Independent verification rechecks source matrix/model hashes, exact full-model reproduction, feature masks and parameters; recomputes all variants’ overall/different-item metrics with SQL; independently recomputes paired bootstrap intervals/bands; and independently sorts one real query for every variant on both periods, including tie bounds. All prior source/report hashes and the v3 selected model stay unchanged. The development database contains zero final events and targets.

## What this supports and what remains

This provides stronger evidence about model dependence than global tree importance alone. Correlated features and fusion summaries can mask individual removal effects; joint removal helps probe that overlap. Global gain importances for each retrained model are in substitution-importances.csv as a descriptive view of which retained signals the trees use. They do not measure causal effects or unique source value.

This experiment keeps the original selected model fixed and reports all variants. It does not establish a new final winner, an optimal recipe for each feature subset, live CTR/sales uplift, calibrated click probabilities or production serving latency. The original full model’s +1.63-point development gain remains below the predeclared two-point strong-result target. A model change needs a separately recorded decision and a committed release freeze before any final evaluation.

## Reproduction

Install requirements-ranking.txt; plotting additionally needs requirements-reporting.txt. The fit requires the completed ignored v3 matrices/model artifacts. A clean clone includes aggregate evidence and hashes, without those local files. Completed stages refuse silent replacement; fitting can resume only already-sealed matching per-model receipts.

```bash
make ablation-prepare
make ablation-fit
# Commit the ten-model manifest before scoring.
make ablation-evaluate SPLIT=validation
make ablation-evaluate SPLIT=development_stress
make verify-ablation
make ablation-report
make check
make test
```

These commands describe the completed stage order. Verification needs retained local artifacts; report generation reads aggregate files only. No command uses AWS or exposes a final-test route. In the CSV, the inherited candidate_recall_at_100 field describes a model’s first 100 ranked outputs; recall@200 measures the unchanged full candidate pool.

See [pre-fit protocol](feature-ablation-protocol.md), [configuration](../config/feature-ablation.json), [aggregate evidence](../reports/recommendation/reranking-feature-ablation-v4), [comparison CSV](../reports/recommendation/reranking-feature-ablation-v4/comparison.csv), [verification](../reports/recommendation/reranking-feature-ablation-v4/verification.json) and [original reranking findings](learned-reranking-findings.md).
