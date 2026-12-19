# Locked local text-feature experiment

Defined before inspecting 2025 prediction performance. Uses config/text-holdout.json and the existing nine-make, 36-model, eight-component scope. This evaluates conventional text features, not an LLM or AWS deployment.

## Dates and freshness

Predict the next component campaign within 365 days. Train on monthly anchors from January 2016 through September 2021, select models using January–September 2023, and refit selected models using January 2016–September 2023. Evaluate once on January–August 2025. The existing December 16, 2026 recall snapshot supplies complete 365-day outcomes plus a 90-day buffer for those holdout anchors. Development labels plus that buffer mature before validation, and refit labels plus the buffer mature before the first holdout forecast.

The earlier 2022–2023 screening is development evidence. No 2025 prediction performance has been inspected. Some future recall records existed in the previously acquired raw archive; the fresh claim concerns unscored forecast anchors, not a previously unseen raw database or a prospective trial. The complaint partition for 2025–2026 is new to this project. Only complaints available by each anchor minus the 90-day lag may enter predictors; 2026 narratives must never enter 2025 features.

## Conservative inputs and text features

Exclude any complaint whose narrative mentions the word prefix recall. Use max(received, added) plus 90 days as the availability proxy. Deduplicate complaint/component assignments and apply the same eligibility and lookback to every model. Retain past-recall history in all structured statistical models.

Fit TF-IDF unigrams/bigrams with at most 6,000 terms, minimum document frequency 10 and maximum document frequency 95%. Fit vocabulary and inverse document frequencies only on unique complaints contributing to the training period; during final refit, fit again using only eligible refit complaints. Mask predefined make/model names, campaign codes, URLs, long identifiers and standalone numbers using fixed rules. Do not use recall descriptions as text predictors. Preserve ordinary failure language and negation.

For each row, sum the TF-IDF vectors of its unique same-system complaints within the trailing window and normalize that sum to unit length. A row with no such complaint has an all-zero text vector. Compare the same eligible rows with and without these text features. Assert that text-window membership counts equal structured complaint counts.

## Model selection and holdout lock

Non-text candidates: count/growth rankings; structured logistic regression at C=0.1, 1 and 10; and the fixed small boosting model. Text candidates: structured-plus-text logistic regression at those same three strengths and text weights 1 or 3. No other text model or tuning grid will be added after seeing holdout performance.

Select within each class using the number of distinct campaigns captured among the top 20 groups per month on validation, with average precision and alert precision as tie-breakers. Refit the selected best non-text and selected text model on the eligible refit data. Also retain the selected structured logistic model as a matched-family reference. Save a selection manifest, configuration hash and artifact hashes before the evaluate command can access the holdout.

## Evaluation and decision

Primary: distinct campaigns caught at the fixed monthly alert budget. Also report campaign recall, positive group-alert precision, average precision, prevalence, months and campaigns represented, and quarterly/half-period stability. Separate repeated successful alerts from distinct campaigns. Provide approximate paired campaign-capture and vehicle-family AP intervals with dependence caveats; no calibrated risk-probability claim.

A promising candidate must catch at least two extra campaigns over the best validation-selected non-text baseline, improve AP by at least 10% relatively, and lose no more than two percentage points of alert precision. Stronger evidence also requires a positive descriptive interval for campaign recall and adequate event support. Otherwise report mixed/negative evidence without choosing a different text model from the test results. These are frozen project decision rules, not universal statistical thresholds.

Check shared development/holdout campaigns and repeated normalized narratives. Disclose current-snapshot revisions, broad variant matching, narrow scope and the short holdout. If the result is insufficient, keep the AWS budget untouched. All work is local; raw text and per-row predictions remain ignored under data/processed/.
