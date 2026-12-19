# Recommendation evaluation protocol

The fixed machine-readable choices are in [recommendation-project.json](../config/recommendation-project.json). This protocol precedes learned reranker training. The feasibility pilot is already development evidence; its original frozen settings remain in [yoochoose-audit.json](../config/yoochoose-audit.json).

The static-retrieval design below remains the v1 control. The separately declared [daily refresh protocol](retrieval-refresh-protocol.md) tests causal updates on the same development rows and [improves coverage](retrieval-refresh-findings.md). It does not open the final period or silently change v1. A future supervised-ranking protocol must declare its refreshed training features and final update/freeze policy before running those stages.

## Dates and what can be fitted

Use UTC timestamps and exclusive interval ends. Keep each session fully contained in one block; exclude boundary-spanning sessions. There must be no shared session IDs across blocks.

| Stage | Start | End, exclusive | Permitted use |
| --- | --- | --- | --- |
| Retrieval fit | July 19, 2014 | September 1 | Fit generators and static item statistics |
| Ranker training | September 1 | September 10 | Fit reranker/preprocessing on candidates from frozen generators |
| Validation | September 10 | September 17 | Choose models, pool rules and declared configurations |
| Development stress | September 17 | September 24 | Previously scored pilot; diagnosis and development only |
| Final test | September 24 | October 1 | Unscored; access after final selection/artifacts are committed |

All generators/static statistics remain frozen at the end of retrieval fitting, including during ranker refit. This makes ranking examples out of time relative to retrieval and avoids in-sample retrieval scores that already know their labels. Once choices are fixed, refit ranker weights/transforms using September 1–23, then evaluate the selected models on the reserved interval. Do not refresh retrieval with final clicks.

The dataset ends September 30 around 03:00 UTC. The reservation is seven calendar dates, not seven complete observed days. Report each date, the partial date separately, and a complete-day sensitivity with the same frozen predictions. Do not choose models based on whichever final slice looks best.

## Define an eligible query

Sort within session by timestamp and original file order. Remove exact session/timestamp/item/category duplicates. Construct immediate adjacent events and exclude a pair if either endpoint has multiple events at its timestamp in that session. Do not bridge excluded events to manufacture a different immediate next item. Keep repeat-item clicks with distinct unambiguous times.

Inputs contain only the observed prefix; the label is the immediate next item. A prefix can have one click. Sessions without an eligible next-click pair do not yield queries; report these counts. Keep target items absent from training as evaluation failures unless independently retrieved from already observed prefix items. No future frequency filtering, final session length feature or target injection is allowed. Session containment and timestamp ambiguity are offline data-quality rules, not model inputs.

The stricter timestamp policy differs from the original audit. Recompute all methods on identical new rows; retain the old table as feasibility evidence only.

## Candidate generation and training labels

Freeze deterministic generators, source scores and candidate-fusion order before ranker fitting. Use up to 200 unique candidates per query, and report recall@100/200. Candidate selection cannot use label membership. An unclicked candidate is an unobserved next-click outcome, not a verified dislike.

Use one ranking group per prefix. The observed next item receives relevance 1 when present; other candidates receive 0 for this prediction target. All-zero retrieval-miss groups can be omitted from ranker optimization, but stay in every end-to-end evaluation denominator. Report how many groups were omitted. Query IDs, labels, dates, row ordering and group sizes must be saved locally and validated.

Initial experiments use a seeded sample of complete training sessions, all their eligible prefixes, and a recorded limit of 50,000 queries/ten million candidate rows. Reduce session count before fitting if limits are exceeded; do not truncate sessions using target information. Use inverse eligible-prefix counts for session weighting. For pointwise fitting distribute query weight across candidate rows. Record exactly how the ranking library applies weights. Evaluation uses the full eligible development/final cohort or an independently declared fixed session sample; never sample based on success.

## Metrics and model selection

For one next-item label, Hit@10 is 1 if the label appears in the ten recommendations. MRR@10 is reciprocal rank up to ten, otherwise zero. NDCG@10 discounts a hit by log rank. With one relevant item, click-weighted recall@10 equals Hit@10; do not present them as two independent achievements.

Primary: compute Hit@10 per query, average within each session, then average sessions. Secondary: mean-session MRR@10, click-weighted Hit/MRR, NDCG@10, candidate recall@100/200, recommended-catalog coverage and warm/cold latency. Define different-item Hit@10 as click-weighted on pairs where next item differs from current, matching the original slice convention.

Choose the strongest behavioral reference and learned model on validation by primary score, then mean-session MRR, then simplicity. Always include matched-pool fusion order to isolate ranking value. Use the already observed pilot only as development stress evidence. Record additional experiments; before final testing publish a new frozen selection if development changes choices. Never describe inspected development periods as untouched tests.

The aspirational strong-result rule requires two absolute mean-session Hit@10 points over both selected strongest reference and matched-pool order, mean-session MRR relative change at least -1%, different-item Hit@10 change at least -2 points, and a positive descriptive paired interval. These are project decision criteria, not promised gains or universal business thresholds.

## Final freeze and reporting

Save the source bytes/hash, eligibility/split/config versions, feature definitions, generator/preprocessing/model hashes, code revision, selected configurations and metric definitions in a committed manifest before final access. Final evaluation must refuse changed artifacts, any selected candidate not named in that manifest, and a second unmarked opening. The future implementation must enforce these guards; it does not exist yet.

Development snapshot isolation, split-request guards and the first frozen behavioral-model manifests are now implemented and [verified](temporal-baseline-findings.md). There is no final-test evaluator in the development commands. The final evaluation implementation and its explicit release/freeze procedure remain pending.

Score only selected models once, on the same rows. Provide paired session bootstrap intervals with 2,000 replicates, daily scores and slices for repeats, different items, unknown targets, prefix length and item support. Shared products, temporal trends and only one short final interval limit independence; small bootstrap intervals do not establish general retail performance. A reproduction must use identical hashes and be labeled reproduction.

No live CTR, revenue, causal preference or calibrated click-probability claim is supported. A final result without learned-model improvement is a valid finding.
