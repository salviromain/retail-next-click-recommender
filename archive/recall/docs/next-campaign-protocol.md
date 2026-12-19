# Exploratory next-campaign follow-up

December 17, 2026. Defined after inspecting the first-component-recall screen. This is explicitly a post-screen exploratory analysis, not an independent confirmation or a new untouched test.

Change the outcome to the **next newly reported campaign for the vehicle/component group** within 365 days, allowing groups with earlier recalls. At each anchor, identify the earliest subsequent report date and its campaign IDs; do not label every future campaign as the same first event. Preserve exact broad-root matching and all other vehicle/age/cohort rules. A campaign ID is consolidated to its earliest report date within the study's acquired scoped records; latest-snapshot scope revisions remain a limitation.

Add known past component-reporting-occasion count, past-year reporting-occasion count and time since the latest prior component report to both the vehicle/system/age reference and structured models. Campaign IDs first reported on the same date are bundled as one reporting occasion for these history-count proxies; the outcome retains their IDs. These history features use only events dated on or before the anchor. This prevents interpreting the predictive value of existing recall history as a contribution from complaints.

Reuse the same five fixed model/ranking definitions, same train/validation/screening years and same three timing scenarios. Select structured logistic versus boosting using 2020 validation only. No new parameter search and no test-driven scope expansion. Compare matched logistic models with/without complaint features using the same approximate family-cluster bootstrap. Report counts, alert precision, average precision and campaign coverage separately from first-recall results.

This follow-up can suggest a more useful outcome definition, but positive results would still need validation on newly reserved, chronologically separated data after freezing the revised task. Do not substitute its most favorable metric for the negative/mixed first-recall findings. No paid cloud calls or LLM experiments are included.
