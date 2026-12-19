# Time-correct retrieval refresh experiment

This is a separate development experiment, declared after observing the completed v1 benchmark. Its settings are [retrieval-refresh.json](../config/retrieval-refresh.json). Preserve v1 models, predictions, manifests and code unchanged. The previously inspected validation/stress weeks remain development evidence.

## Causal snapshot rule

For each sampled evaluation session, choose the midnight UTC at the beginning of its **start date**, and keep that model version for the whole visit. Fit using all sessions starting on/after July 19 and completed **strictly before** that midnight. A visit crossing midnight never switches to a snapshot that could contain its own earlier events. Check historical session IDs against every evaluation session assigned to the snapshot.

Use only the physically separate, read-only v1 development database. It has no September 24–30 events or targets. Reject final-test split requests before opening artifacts or databases. Materialize no final-period snapshot. Record source hashes and verify they are unchanged afterward.

## Fixed comparison

Score exactly the same v1 query IDs and prefixes, including misses and unfamiliar targets. Reuse all eight methods and their existing hyperparameters, candidate limits and fixed fusion weights. Do not tune on the new results.

Compare three policies:

1. **Frozen v1:** original saved predictions and the original fitted model.
2. **Popularity/catalog refresh:** keep transition, co-occurrence and session-neighbor sources frozen; update popularity and fallback catalog from earlier completed sessions. This is a popularity/catalog ablation, not a pure catalog-membership effect.
3. **Full daily refresh:** recompute all behavioral sources from the same causal snapshot history.

Primary: fusion candidate recall@200, click-weighted, full refresh versus frozen v1. Also report recall@100, mean-session coverage, ranking quality, all eight method comparisons, daily/slice behavior, recovered/lost targets, fit/runtime and artifact sizes. Report paired session-bootstrap intervals, recomputing the click-weighted ratio on resampled sessions. Temporal/shared-item dependence limits inference.

Separate coverage gains for targets newly observed in historical sessions from gains on the old catalog. A target is never inserted because it is the label. Labels are examined only after prediction lists exist. These are logged-click development results, not live conversion effects or a learned-reranker result.

The expanding window changes the age and quantity of historical data together; this experiment does not isolate a fixed-size recent window. If refresh wins, future ranker-training features must be regenerated with the same causal availability rule. No learned ranker is trained here, no final test is opened, and AWS spending is zero.
