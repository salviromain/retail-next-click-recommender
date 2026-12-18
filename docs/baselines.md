# Baselines and what we need to beat

## Frozen final comparison

The [prospectively frozen final evaluation](final-evaluation-findings.md) is complete: 50,000 sampled complete visits / 158,902 prefixes, with all retrieval misses retained. The unchanged v3 selected model reaches 64.80% mean-session Hit@10 versus fusion's 63.19%, a +1.61-point gain with a descriptive paired 95% interval of +1.48 to +1.74 points. MRR improves 4.11%, different-item click Hit@10 improves 1.94 points and recall@200 stays 87.05% for both methods.

The directional gain holds, below the two-point strong-result target. The exact model/scaler were not refitted; daily retrieval uses only already-completed history, including prior final visits for later snapshots as declared before access. No alternate models were scored on final. The final period is consumed; only fixed-output verification remains appropriate.

## Learned ordering of the refreshed pool

The six-model [causal reranking experiment](learned-reranking-findings.md) is complete. Validation selected the 15-leaf, 200-tree LambdaRank model. Mean-session Hit@10 improves from 62.33% to 63.78% on validation and from 63.69% to 65.33% on later development stress. The stress gain is +1.63 points, with a descriptive paired 95% interval of +1.42 to +1.84 points. MRR improves 3.41% and different-item click Hit@10 improves 2.01 points.

Fusion is the strongest validation-selected behavioral reference and the original order of exactly the learner's pool. Recall@200 is unchanged at 87.56% / 87.91% on development. This is a modest measured ordering gain, below the predeclared two-point target. Final data were excluded from this development experiment and later evaluated separately above.

The subsequent [feature-family ablation](feature-ablation-findings.md) reproduces the selected model exactly and reports all ten fixed fits. Direct transition features provide the clearest conditional contribution: removing them loses 0.83 / 0.97 Hit@10 points on validation/later development; removing both fusion and transitions loses 1.95 / 1.88 points. Fusion-only reproduces the fixed fusion metrics. Other single-family effects are small or mixed; source information can remain through correlated features and fixed retrieval. The v3 selected model is unchanged.

## Time-correct refresh comparison

The unchanged fusion algorithm with daily historical snapshots reaches recall@200 of 87.56% / 87.91%, versus frozen-v1 56.67% / 55.28%, on the exact same development queries. Its mean-session Hit@10 is 62.33% / 63.69%. Popularity/catalog-only refresh reaches recall@200 of 59.40% / 57.89%; refreshing the behavioral sources provides most of the improvement. [Full evidence](retrieval-refresh-findings.md).

The refresh experiment measures retrieval value. The supervised comparison above uses newly generated causal training features and unchanged evaluation snapshots. The original static design/results below remain a preserved control, and no final test was accessed.

## Frozen-v1 benchmark

The temporal dataset, all eight local methods and the candidate-feature export are implemented. Fixed source fusion was selected on validation: 42.60% mean-session Hit@10, versus 35.33% for time-decayed transitions; the selected fusion achieved 41.56% on development stress. Both blocks use 20,000 sampled complete sessions and retain all their eligible prefixes. This v1 experiment excluded the final period.

See [the full findings](temporal-baseline-findings.md) for the common cohort, all methods, explanation formulas, paired intervals, slices and latency. Static retrieval stops before September 1; catalog freshness limits recall@200 to 56.67% / 55.28% for the selected fusion. V2 refresh and v3 learned ranking are separate experiments; they preserve this control.

## Measured pilot

The fixed pilot trained on July 19–September 16 and evaluated September 17–23, 2014: 897,931 pairs and 299,975 evaluable sessions. It removed exact duplicates and immediate equal-time pairs; a stricter timestamp-block sensitivity left results effectively unchanged. [Evidence](../reports/yoochoose/audit.json).

| Reference | Click Hit@10 | Mean-session Hit@10 | MRR@10 | Candidate recall@100 |
| --- | ---: | ---: | ---: | ---: |
| Popularity | 1.81% | 2.34% | 0.0089 | 9.87% |
| Last item + popularity | 18.29% | 24.39% | 0.1739 | 24.96% |
| Item transitions + popularity | 55.58% | 59.40% | 0.2936 | 75.62% |

The transition method uses earlier adjacent-item counts. It is substantially stronger than popularity and achieves 46.98% different-item Hit@10. No learned reranker or final-period score is present in this table.

## New experiment references

Every method uses the [same development cohort](evaluation-protocol.md). V1 fits generators before September 1; v2/v3 use declared daily historical snapshots. Different dates, eligibility and pools mean these scores cannot be directly compared with the pilot's 55.58%.

| Method | Purpose | Status |
| --- | --- | --- |
| Training click popularity | Nonpersonalized reference | Implemented and evaluated |
| Last item + popularity | Exposes repeated-view gains | Implemented and evaluated |
| First-order transitions | Strong simple behavior model | Implemented, including time-decay variant |
| Session-cooccurrence neighbors | Relationships beyond adjacent clicks | Cosine and support-shrunk variants evaluated |
| Session KNN | Similar historical sessions | Implemented and evaluated; bounded recency-weighted variant |
| Fixed candidate fusion order | Original order of the exact reranking pool | Implemented; validation-selected reference |
| Logistic scoring | Small learned reference | Two declared configurations fitted and evaluated |
| LightGBM LambdaRank | Learned relative candidate ordering | Four declared configurations fitted; validation winner evaluated on stress |

The central ablation compares **the same candidates with and without learned ranking**. A separate comparison tests the complete system against the strongest validation-selected behavioral reference. Winning against popularity alone is insufficient.

## Candidate contract

Combine transition, session-neighbor, observed-prefix and popularity candidates. Deduplicate and truncate deterministically to 200. Keep repeat items. Prefix products first observed at inference may be candidates; adding a future target because it is the label is forbidden.

Save source ranks/scores and fusion order. Measure recall@100/200 and missing-target frequency. Retrieval misses remain zero-hit queries in end-to-end evaluation. The pilot's 75.62% recall@100 is the click-weighted ceiling for perfect reordering of that specific list; the new union has its own measured ceiling.

## Features and models

Start with regularized logistic scoring and a small [LightGBM ranker](https://lightgbm.readthedocs.io/en/stable/pythonapi/lightgbm.LGBMRanker.html). Each prefix is a query group. Declare the feature list and at most six configurations before fitting.

Features use source scores/ranks and item support available from each query's permitted historical snapshot, similarity to past prefix items, repeat indicators, prefix recency and elapsed visit time. Descriptive product content is absent. Unclicked candidates are unobserved next-click outcomes, not proof of dislike.

## Strong-result target

Primary: mean-session Hit@10. Also report click-weighted Hit/MRR, mean-session MRR, NDCG, candidate recall, coverage, slices, uncertainty and latency. The aspirational rule requires at least two absolute points of mean-session Hit@10 gain over both matched-pool ordering and the strongest selected reference, at most 1% relative mean-session MRR loss, at most two points different-item Hit@10 loss and a positive descriptive paired interval.

V3 establishes a modest development gain, with positive MRR/different-item changes and a positive descriptive interval. Its +1.63-point stress gain falls short of the two-point threshold. V5 froze the selected artifact and confirmed +1.61 points on final; keep the refreshed fusion as its fixed reference and preserve that completed release.
