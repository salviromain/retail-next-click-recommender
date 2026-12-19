# Proposed project: early warning from vehicle complaints

For the execution sequence, objectives, completion checks and portfolio goals, use the [implementation roadmap](implementation-roadmap.md). This document retains the underlying study design; the [current cost plan](cost-estimate.md) controls cloud scope.

The research question is whether complaint narratives improve forecasts of future recall reports beyond complaint volume, growth and existing structured safety fields. The intended user is an analyst prioritizing groups for review. A forecast concerns an administrative recall outcome, not an individual vehicle's probability of failure.

## 1. Freeze the cohort and outcome

Start with a documented list of passenger cars, SUVs and light pickups, a bounded set of makes and model years, and a small reviewed component taxonomy. Select scope using training-period support and data quality, without inspecting test-period model performance. Keep unknown components separate.

One observation is `(make, model, model_year, component_group, month_end)`. Build the eligible population from vehicles and complaints known by that month, never from a future recall roster. Initially require at least one complaint for the vehicle in the preceding year; generate every in-scope component group for those vehicles, including zero-complaint groups. The claim is limited to this complaint-observed population.

Primary outcome: the first recorded recall report for that vehicle/component group in the next 365 days, using `RCDATE` as the event-date convention. Retire a group after its first recorded recall. Load pre-2010 and post-2010 recall history to establish prior-recall exclusions; incomplete histories must be flagged. Do not mix this with predicting repeat campaigns. Maintain campaign IDs so one recall affecting many vehicles is not treated as hundreds of independent discoveries.

For anchor date `t`, features use records available by `t`; a positive has `t < recall_report_date <= t + 365 days`. A negative requires a complete 365-day outcome window and an explicit ingestion-delay buffer. Recent rows without follow-up are censored. Six-month forecasts are a later experiment.

## 2. Resolve the label problem before modeling

Normalize make/model aliases conservatively and create a versioned complaint-to-recall component crosswalk. Manually review around 200 proposed positive matches, unmatched examples and apparent negatives, stratified by year and system. Separate mapping errors from genuine absence of a matching campaign. Keep ambiguous examples out of the primary analysis and quantify exclusions.

Report monthly cohort size, eligible positive fraction, distinct campaigns, prior-recall exclusions, mapping coverage, date anomalies and complaints per group. Estimate how much apparent recall coverage disappears after applying the passenger-vehicle and first-recall restrictions.

Proposed gates, to freeze before extraction: at least 90% reviewed precision for accepted mappings; at least 50 distinct positive campaigns in both validation and final test; no dependence on a handful of campaigns. These are project design thresholds, not claims that the pilot already passes. If counts are insufficient, broaden vehicle scope or use a vehicle-level recall outcome and document the revised question before training.

## 3. Build a credible local baseline

Create trailing 30/90/365-day counts of unique complaints per group; complaint growth; crash/fire/injury/death counts and rates; time since the first observed complaint; and vehicle age. Use explicit missing-value indicators. Counts are not population failure rates: registration/exposure denominators are not yet verified. Do not call popularity-adjusted rates available until a usable denominator is audited.

Compare the following on identical cohorts, labels and temporal splits:

| Model | Purpose |
| --- | --- |
| Training prevalence and complaint-growth ranking | Establish simple reference performance |
| Regularized logistic regression and gradient boosting using structured fields | Main non-text baseline |
| Structured fields plus TF-IDF narrative features | Test whether conventional text processing suffices |
| Structured fields plus LLM-extracted facts | Measure the incremental value of extraction |
| Structured fields plus embeddings, optionally combined with extraction | Separate representation effects; later experiment |

Use equal tuning budgets and the same aggregation rules. Fit vocabularies, scaling, feature selection and any embedding reduction on training data only. Reuse one extracted narrative across component rows while keeping deduplicated component counts. Never include future recall summaries, consequences or corrective actions as predictive features.

## 4. Evaluate extraction independently

Begin with 300–500 hand-labeled complaints, with a frozen development/held-out split and a second reader for a subset where available. Sample both ordinary and uncommon severe complaints; report performance by stratum and on an unskewed sample. Label before inspecting model output.

Extract failure mode, operating context, sudden loss of function, repeat failures and evidence of repair attempts, plus explicit crash/fire/injury mentions. Separate reported facts from inferred severity. Require evidence spans and allow unknown/abstain. Evaluate per-field precision/recall/F1, valid-schema rate, unsupported-claim rate and disagreement. Predeclare acceptable unsupported-claim and critical-field error rates after the rubric pilot and before opening the held-out labels.

Crash/fire/injury extraction has value only if it adds to or clarifies the already supplied fields; report that incremental contribution. Cache by narrative hash, model ID, prompt version and schema version. Mask direct recall references and vehicle identifiers in a sensitivity experiment. A pretrained LLM can contain historical recall knowledge, so restricting its task to evidence-grounded extraction reduces but does not eliminate retrospective contamination concerns.

## 5. Test the forecast honestly

Proposed annual-horizon splits: training anchors in 2016–2018, validation anchors in 2020, and locked test anchors in 2022–2023. Training outcomes mature through 2019; validation outcomes through 2021; test outcomes through 2024. The gaps prevent training or tuning on labels that would not have been available before the next period. Acquire 2015–2019 complaint history for training lookbacks; extend history if earlier features are introduced. These splits are provisional until the label-count gates pass.

Use monthly rolling forecasts, with past data only at each origin. Never use a random row split. Tune the alert threshold and any calibration on pretest data. Any final refit must use outcomes fully observed before the test begins. Report how many test positives share a campaign with development positives; add an evaluation that removes those shared campaigns and a vehicle-family holdout if support allows.

Primary metrics are average precision (PR-AUC reported with its computation convention), precision and recall at a fixed analyst budget such as the top 20 groups per month, and campaign-level recall/lead time. Define lead time from the first qualifying alert to the report date and count each campaign once. Report class prevalence, alert volume and distinct captured campaigns alongside metrics. Use campaign/vehicle-family clustering and calendar blocks for uncertainty estimates; repeated monthly rows are correlated.

For any probability output, evaluate calibration with reliability plots and Brier score. Publish paired model differences and sensitivity to availability lags, removing recall references, excluding ambiguous mappings and changing component granularity. Label the historical study a retrospective approximation using revised records. Start a frozen prospective evaluation for a stronger claim.

The desired result is a measurable improvement from text, but a well-supported finding that structured fields or TF-IDF perform equally well is also a valid outcome. Do not prewrite an improvement percentage.

## 6. Demonstrate the validated experiment on AWS within $15 total

Budget constraint: follow [the current $15 cost plan](cost-estimate.md). Do most data preparation and tuning locally, use Nova Lite as the low-cost extraction reference subject to quality/access checks, run brief CPU training jobs, and serve saved scores. Run Step Functions manually; keep scheduling disabled. Remove temporary resources after the demonstration. Larger experiments, embeddings and continuously hosted services are outside this budget.

Proposed flow:

```mermaid
flowchart LR
  A[Public NHTSA files] --> B[S3 immutable snapshots]
  B --> C[Parsing and data quality checks]
  C --> D[Bedrock extraction with caching]
  D --> E[Point-in-time feature tables]
  E --> F[SageMaker training and evaluation]
  F --> G[Model Registry]
  G --> H[Batch scores]
  H --> I[S3 score store]
  I --> J[API Gateway and Lambda]
  L[Manual start] --> M[Step Functions orchestration]
  M -. coordinates .-> C
  M -. coordinates .-> D
  M -. coordinates .-> F
  M -. coordinates .-> H
```

Step Functions coordinates ingestion, bounded extraction, feature creation, training, evaluation and scoring. Start the demonstration manually and keep schedules disabled. EventBridge Scheduler is a possible future extension with a separate ongoing budget; see [AWS scheduling documentation](https://docs.aws.amazon.com/step-functions/latest/dg/using-eventbridge-scheduler.html). Register the selected demonstration model with its dataset hashes, feature definitions and evaluation artifacts in [SageMaker Model Registry](https://docs.aws.amazon.com/sagemaker/latest/dg/model-registry.html).

Use on-demand extraction with the low-cost reference model after verifying account access, current rates and quotas. Batch inference is optional only after checking [Bedrock batch model/Region support](https://docs.aws.amazon.com/bedrock/latest/userguide/batch-inference-supported.html); the budget assumes no discount. A small extraction pilot should measure token use and failures before increasing volume. Embeddings are outside the current budget. Keep training separate from ingestion and extraction. Use versioned S3 paths, idempotent jobs, bounded retries and explicit failed-record handling.

Start the API with precomputed scores, avoiding a continuously running inference endpoint. Return the exact cohort key, forecast date, horizon, model/data version, calibrated probability if justified, supporting aggregate features and existing-recall status. Unknown or insufficiently observed groups receive an explicit unsupported response. A question-answering layer is outside the current budget. Capture the demo and tear down temporary cloud resources afterward.

Before any cloud deployment, produce infrastructure code, an estimate based on measured pilot usage, spending limits and a teardown procedure. AWS account access, Region, model permissions, quotas and actual cost are unverified in this task. There is no cloud deployment or spending in the current repository.

## Delivery order

1. **Data evidence — completed pilot:** reproducible source download, aggregate audit and feasibility notes.
2. **Cohort/label audit — next:** older history, reviewed mappings, first-recall rules, population counts and time splits; decide whether the target survives the gates.
3. **Local baseline:** frozen feature tables, simple ranking, structured models and TF-IDF, with campaign-level error analysis.
4. **AI experiment:** labeled extraction sample, measured extraction quality, cost sample and paired forecast comparison.
5. **AWS reproduction and demo:** repeatable pipeline, registered artifacts, score API, monitoring and prospective snapshots.

The final portfolio should include the dataset manifest, exclusion counts, extraction rubric, experiment table, leakage/sensitivity results, architecture and a reproducible demo. The headline can initially be: “Evaluating whether consumer complaint narratives provide earlier warning of vehicle recall reports.” Strengthen it only when the held-out results support that claim.
