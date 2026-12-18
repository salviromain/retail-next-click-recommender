# Baselines and what we need to beat

## Time-correct refresh comparison

The unchanged fusion algorithm with daily historical snapshots reaches recall@200 of 87.56% / 87.91%, versus frozen-v1 56.67% / 55.28%, on the exact same development queries. Its mean-session Hit@10 is 62.33% / 63.69%. Popularity/catalog-only refresh reaches recall@200 of 59.40% / 57.89%; refreshing the behavioral sources provides most of the improvement. [Full evidence](retrieval-refresh-findings.md).

This is a retrieval update, not a supervised reranking result. Compare any future learned ranker against refreshed behavioral references and the ordering of exactly its own candidate pool. Regenerate training candidates/features from models available before those training sessions. The original static design/results below remain a preserved control, and no final test was accessed.

## Latest implemented benchmark

The temporal dataset, all eight local methods and the candidate-feature export are implemented. Fixed source fusion was selected on validation: 42.60% mean-session Hit@10, versus 35.33% for time-decayed transitions; the selected fusion achieved 41.56% on development stress. Both blocks use 20,000 sampled complete sessions and retain all their eligible prefixes. The final period remains unscored.

See [the full findings](temporal-baseline-findings.md) for the common cohort, all methods, explanation formulas, paired intervals, slices and latency. Static retrieval stops before September 1; catalog freshness limits recall@200 to 56.67% / 55.28% for the selected fusion. A separately versioned time-correct refresh is a priority before broad ranker tuning. No learned ranker is fitted yet.

## Measured pilot

The fixed pilot trained on July 19–September 16 and evaluated September 17–23, 2014: 897,931 pairs and 299,975 evaluable sessions. It removed exact duplicates and immediate equal-time pairs; a stricter timestamp-block sensitivity left results effectively unchanged. [Evidence](../reports/yoochoose/audit.json).

| Reference | Click Hit@10 | Mean-session Hit@10 | MRR@10 | Candidate recall@100 |
| --- | ---: | ---: | ---: | ---: |
| Popularity | 1.81% | 2.34% | 0.0089 | 9.87% |
| Last item + popularity | 18.29% | 24.39% | 0.1739 | 24.96% |
| Item transitions + popularity | 55.58% | 59.40% | 0.2936 | 75.62% |

The transition method uses earlier adjacent-item counts. It is substantially stronger than popularity and achieves 46.98% different-item Hit@10. No learned reranker or final-period score is present in this table.

## New experiment references

Recompute every method on the [new common cohort](evaluation-protocol.md), fitting generators/static features before September 1. Different dates, eligibility and pools mean new scores cannot be directly compared with the pilot's 55.58%.

| Method | Purpose | Status |
| --- | --- | --- |
| Training click popularity | Nonpersonalized reference | Implemented and evaluated |
| Last item + popularity | Exposes repeated-view gains | Implemented and evaluated |
| First-order transitions | Strong simple behavior model | Implemented, including time-decay variant |
| Session-cooccurrence neighbors | Relationships beyond adjacent clicks | Cosine and support-shrunk variants evaluated |
| Session KNN | Similar historical sessions | Implemented and evaluated; bounded recency-weighted variant |
| Fixed candidate fusion order | Original order of the exact reranking pool | Implemented; validation-selected reference |
| Logistic scoring | Small learned reference | Planned |
| LightGBM LambdaRank | Learned relative candidate ordering | Planned |

The central ablation compares **the same candidates with and without learned ranking**. A separate comparison tests the complete system against the strongest validation-selected behavioral reference. Winning against popularity alone is insufficient.

## Candidate contract

Combine transition, session-neighbor, observed-prefix and popularity candidates. Deduplicate and truncate deterministically to 200. Keep repeat items. Prefix products first observed at inference may be candidates; adding a future target because it is the label is forbidden.

Save source ranks/scores and fusion order. Measure recall@100/200 and missing-target frequency. Retrieval misses remain zero-hit queries in end-to-end evaluation. The pilot's 75.62% recall@100 is the click-weighted ceiling for perfect reordering of that specific list; the new union has its own measured ceiling.

## Features and models

Start with regularized logistic scoring and a small [LightGBM ranker](https://lightgbm.readthedocs.io/en/stable/pythonapi/lightgbm.LGBMRanker.html). Each prefix is a query group. Declare the feature list and at most six configurations before fitting.

Features can use frozen retrieval scores, pre-September item support, similarity to past prefix items, repeat indicators, prefix recency and elapsed visit time. Descriptive product content is absent. Unclicked candidates are unobserved next-click outcomes, not proof of dislike.

## Strong-result target

Primary: mean-session Hit@10. Also report click-weighted Hit/MRR, mean-session MRR, NDCG, candidate recall, coverage, slices, uncertainty and latency. The aspirational rule requires at least two absolute points of mean-session Hit@10 gain over both matched-pool ordering and the strongest selected reference, at most 1% relative mean-session MRR loss, at most two points different-item Hit@10 loss and a positive descriptive paired interval.

No learned-reranking gain is established yet. The fixed fusion improved on the individual references in development. If a simple reference wins the later learned-model comparison, select it and explain the finding.
