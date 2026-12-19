# Local recall-signal feasibility protocol

Frozen before producing model results on December 17, 2026. No AWS calls or paid services. Configuration: config/feasibility.json.

The question is whether complaint histories contain useful information for ranking later first recorded component-recall reports. This is an exploratory screening study, not a final held-out portfolio result or proof that an LLM helps.

Use the predefined common-model roster, model years 2000–2024 and age 0–15 at each forecast. Eight broad systems have identical root names in both sources; match the uppercase text before the first colon. Exclude engines, brakes and fuel-system synonyms from this first test rather than silently merging them. Vehicle-level cohort membership uses complaints known by the forecast date, not a future recall roster.

Acquire complaint partitions for 2015–2019 and 2020–2024, and both pre/post-2010 recall archives. Use product type V, valid vehicle keys and valid dates. Deduplicate complaint/component assignments and vehicle-level complaint counts. The conservative availability proxy is max(received, file-added); it is not verified historical publication time.

At each month-end, include vehicles with at least one preceding-year complaint and all eight eligible component groups. Remove a group at its first recorded component recall. Label a remaining group positive for a first report in the next 365 days; require outcomes mature through 2024-12-31. Preserve campaign IDs and distinguish campaign counts from expanded vehicle rows.

Train on 2016–2018 anchors, compare fixed model families on 2020 validation anchors, and screen 2022–2023 anchors. Features use trailing complaints only. Training labels mature before validation, and validation labels before test. Fit preprocessing on training only. Use complaint count/growth rankings, a make/model/component/vehicle-age logistic model and two models with structured complaint counts and safety-event fields. Select logistic versus boosting using primary-scenario validation average precision. No hyperparameter search against test years.

Post-run diagnostic clarification: additionally compare the two logistic models directly using their saved predictions and the same paired bootstrap. This is a matched model-family ablation, distinct from the predeclared validation-selected boosting comparison. It does not refit models or select a new winner using test results.

Predeclare two sensitivity analyses: remove complaints mentioning the word prefix recall; then also delay availability by 90 days. Regenerate and refit each scenario with the same model definitions, retaining the primary-selected structured model family. Cohort membership can change under these rules, so report denominators and do not describe cross-scenario metric changes as a paired causal effect.

Report positive prevalence, average precision, precision at the top 20 groups per month, distinct campaigns caught, first-alert lead time and concentration in large campaigns. Count distinct campaigns separately. Compare 2022 and 2023 as time-block checks. Any bootstrap uncertainty must state its clustering assumptions; use it as approximate descriptive evidence, not a guarantee that correlated campaigns are independent.

Also count the fraction of in-scope first recall events with a vehicle complaint and a same-component complaint in the preceding year, including 90-day advance-availability checks. A missing same-component complaint is not a proof that no other predictor could work. The study does not validate that a given complaint describes the precise defect later recalled.

Proceed toward the larger project if outcomes have meaningful campaign support and complaint-based rankings improve on simple references across dates and timing checks. Reconsider the target if first-recall exclusions remove most useful cases, support collapses or gains rely on recall references or near-event complaints. The previous 50-campaign-per-period target remains a provisional sufficiency check, not a statistical theorem. No conclusion is prespecified.

Keep individual narratives and prediction rows local under ignored data/processed/. Commit only code, aggregate results, selected plots and a readable findings report. The forecast years inspected here become development evidence. Their outcome windows extend through 2024, so a later final holdout must also avoid overlapping outcome information: use eligible 2025 anchors with complete follow-up and an ingestion-delay buffer, or prospective snapshots. Freeze the revised target before opening that holdout and check shared campaigns explicitly.
