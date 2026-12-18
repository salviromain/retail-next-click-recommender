# Does complaint text help on a fresh holdout?

Local TF-IDF experiment completed after freezing the protocol and selected artifacts. **AWS calls: none. Additional AWS spend: $0.**

## Decision

**The selected text model does not meet the frozen promising-candidate criteria. This fresh test does not establish that adding conventional text features makes the recall-forecasting project worth further paid development.**

At the fixed 20-group-per-month review budget, the selected non-text reference caught **9 distinct campaigns**, and the selected text model caught **11**. Group-alert precision was **44.4% versus 39.4%**, respectively. The relative average-precision difference was **-14.3%**. These are rankings and alert outcomes, not individual-vehicle failure probabilities.

## What made this a fresh comparison

The previous screening inspected 2022–2023 forecasts and outcomes through 2024. This experiment uses **January–August 2025 forecast anchors**, which had not been scored or used to choose the models. Each has a full 365-day outcome window plus a 90-day ingestion buffer in the saved December 16, 2026 recall snapshot.

Train on January 2016–September 2021, choose models on January–September 2023, then refit selected models using January 2016–September 2023. Training labels plus the delay buffer mature before validation; refit labels plus that buffer mature before the holdout begins. The model-selection artifacts were frozen at 2026-12-18T02:50:59.984690+00:00; holdout evaluation ran at 2026-12-18T02:52:35.769654+00:00.

Protocol configuration hash: 3217f3b8b6a37c48e2fb18e50b1356ed6e17ba503012ca67b7341747dacf7efe. The saved selection manifest and locally retained artifact hashes are checked by the evaluate command. The holdout was not used to choose a new model or revise the grid. Further development would consume this holdout as development evidence; it cannot be reused as an untouched final test.

This is fresh **prediction performance**, not a prospective trial. Current complaint/recall snapshots may contain revisions, and some future recall records were already present in the previously acquired database. Earlier aggregate access to those records was not an inspection of this period's forecast metrics.

## Data and features

The predefined scope remains nine makes, 36 familiar models, eight exact component roots, model years 2000–2024 and vehicle age at most 15. The outcome is the next newly reported component campaign in 365 days, including groups with prior recalls. The cohort requires a prior vehicle complaint and generates all eligible systems, including zero-complaint systems.

Exclude complaints whose narrative mentions the word prefix recall. Use max(received, file-added) plus 90 days as the availability proxy. The same trailing 365-day membership supplies numeric counts and text; tests assert matching counts and forbid future complaints. 2026 narratives are excluded from the 2025 predictors.

The non-text statistical models use vehicle/system/age, complaint trends, structured safety-event fields and known past-recall reporting history. Count/growth rankings are also eligible reference methods. Text adds TF-IDF word unigrams/bigrams, fitted on unique contributing training complaints and refitted only on eligible pre-holdout complaints. There are 6,000 refit terms from 85,651 unique complaints. The latest vocabulary-fit availability date is 2023-09-30.

Fixed rules mask predefined make/model names, campaign IDs, URLs, long identifiers and standalone numbers while preserving failure language and negation. Text vectors are summed over the exact same-system window and L2-normalized. Missing same-system text produces a zero vector. No pretrained model, embeddings, external corpus or LLM is used.

## Frozen selection and final results

Select within text and non-text classes by distinct campaigns caught at 20 alerts per month on validation, breaking ties by average precision then alert precision. Six non-text candidates and six text candidates were allowed. The held-out comparison contains only the selected best non-text model, selected structured logistic reference and selected text model; duplicate references are shown once.

The holdout contains **32,384 vehicle/system/month rows**, **8 months**, and positive prevalence **2.21%**. All compared models score the same rows. Average precision (AP) is a ranking metric, not classification accuracy. Distinct campaign counts are administrative IDs; related campaigns are not necessarily independent defects.

| Frozen model | Positive group alerts | Distinct campaigns caught | AP |
| --- | ---: | ---: | ---: |
| Selected strongest non-text reference (structured_logistic_C0.1) | 71/160 (44.4%) | 9/48 | 19.13% |
| Selected structured + TF-IDF text (text_C1_weight1) | 63/160 (39.4%) | 11/48 | 16.39% |

Repeated successful alerts can represent the same campaign. Precision and campaign coverage answer different questions. The selected model cannot be replaced after seeing these numbers by whichever unselected candidate would score better. Existing prior-period results are not this holdout's benchmark.

![Frozen non-text and text comparison](../reports/text_holdout/holdout-comparison.png)

## Stability and uncertainty

| Holdout block | Model | Positive group alerts | Campaigns caught | AP |
| --- | --- | ---: | ---: | ---: |
| January-April | structured_logistic_C0.1 | 30/80 | 6/32 | 16.92% |
| January-April | text_C1_weight1 | 29/80 | 5/32 | 15.49% |
| May-August | structured_logistic_C0.1 | 41/80 | 5/39 | 23.32% |
| May-August | text_C1_weight1 | 34/80 | 7/39 | 19.47% |

The paired descriptive campaign-recall difference interval is **[-6.2, +14.6] percentage points**. It resamples administrative campaigns conditional on the frozen alert sets; related campaigns can violate independence. The approximate vehicle-family bootstrap AP-difference interval is [-8.87, +1.14] percentage points. It preserves repeated rows within a family but does not eliminate cross-family campaign dependence. These intervals and half-period checks are descriptive; the two time blocks have overlapping future outcome windows and are not independent replications.

The frozen promising-candidate rule required at least two extra campaigns, at least 10% relative AP gain and no more than two percentage points of alert-precision loss versus the selected best non-text reference. It did not pass. The stronger interval rule did not pass. These are project decision rules, not universal statistical thresholds or business-value estimates.

## Leakage checks and limits

- Vocabulary, inverse document frequencies, category encodings and scalers are fitted using pre-holdout data only. The 90-day text availability and full outcome maturity were checked explicitly.
- Positive outcome campaign IDs shared between refit and holdout: 0. Identical normalized narrative hashes shared between contributing refit and holdout corpora: 16 out of 14551 unique normalized holdout texts. Common templates can match after masking; this diagnostic alone is not evidence of leakage.
- Report-date coverage was checked before evaluation. The saved archive has populated recent years/months and extends past the required delay buffer. That is not proof that every eligible recall is present.
- Current snapshots can revise historical narratives, names, dates and recall scope. A reporting lag cannot restore the original historical versions. Broad make/model/year/system groups also combine trims, build ranges and different failure mechanisms.
- Only eight forecast months and a narrow roster were evaluated. Missing model aliases, excluded engines/brakes/fuel categories and unverified vehicle-exposure denominators limit generalization.
- Predicted probabilities were not calibrated. No claim is made that an individual car will fail, a specific complaint caused a recall, or safety incidents would be prevented.

## Recommendation

Keep the AWS budget untouched. I would pause this version of the recall-prediction project and reconsider its outcome, cohort or intended use before more modeling. A descriptive complaint-trend tool could still be useful, but it is a different claim. This test does not prove that every possible text method or LLM must fail.

The original AWS goal remains possible as a technical demonstration, but predictive claims must follow these results. No paid infrastructure is necessary to preserve this experiment, its code or its findings. Your $15 additional AWS allowance remains untouched.

## Development results, shown for audit

These older validation results chose the frozen candidates. They are not fresh-test evidence.

| Candidate | Distinct campaigns caught | Alert precision | AP |
| --- | ---: | ---: | ---: |
| complaint_count | 3 | 6.1% | 5.18% |
| complaint_growth | 10 | 21.1% | 6.64% |
| structured_logistic_C0.1 | 11 | 38.9% | 14.05% |
| structured_logistic_C1 | 11 | 39.4% | 13.95% |
| structured_logistic_C10 | 11 | 39.4% | 13.92% |
| structured_boosting | 1 | 1.7% | 7.52% |
| text_C0.1_weight1 | 9 | 38.9% | 14.77% |
| text_C1_weight1 | 11 | 30.0% | 12.39% |
| text_C10_weight1 | 10 | 17.2% | 7.40% |
| text_C0.1_weight3 | 10 | 30.0% | 12.67% |
| text_C1_weight3 | 10 | 17.2% | 7.60% |
| text_C10_weight3 | 6 | 6.7% | 5.02% |

## Files and reproduction

Protocol: docs/text-holdout-protocol.md. Fixed settings: config/text-holdout.json. Development selection, source metadata, code/config/artifact hashes and validation results: reports/text_holdout/selection.json. New-source metadata and held-out metrics: reports/text_holdout/holdout-results.json. Recent-source consistency check: reports/text_holdout/source-coverage.json. Comparison CSV and chart are in the same directory.

Scripts: test_local_text.py develop, check_holdout_sources.py, test_local_text.py evaluate, report_text_holdout.py. Local model artifacts and individual text/predictions remain ignored under data/processed/text_holdout/. The evaluate stage checks the frozen hashes and refuses a second unmarked opening; --reproduce scores the same locked artifacts without selecting another model. A clean rerun requires the local raw sources and saved fitted artifacts. The original protocol is already in Git history before holdout evaluation.
