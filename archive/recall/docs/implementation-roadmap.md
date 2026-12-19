# Recall forecasting: implementation roadmap

December 16, 2026. Objectives, completion checks and portfolio results. Total additional project budget: $15, with AWS central to the demonstration.

## The outcome we want

Build an analyst tool that ranks vehicle groups for review using complaints available before a future recall report. Demonstrate whether AI extraction improves on ordinary complaint statistics and conventional text features. Show a small, real AWS workflow and explain the cost, evidence and limitations.

A strong portfolio story is: “I took imperfect government data, defined a forecast that could be tested over time, evaluated the AI separately, compared it with simpler models, and reproduced the workflow on AWS within a small budget.” It becomes stronger if the held-out results demonstrate useful predictive gains. The project does not depend on obtaining a particular accuracy score.

**Already completed:** private GitHub repository, reproducible pilot download, aggregate data audit, plain-language guide, price reference and $15 budget allocation. The audit covers 292,002 distinct complaint IDs from 2020–2024 and 15,490 recall campaigns across product types in the downloaded recall archive. No model, AWS deployment or predictive result exists yet.

**Scope:** passenger cars, SUVs and light pickups; a training-supported set of makes/model years and broad component groups; a 365-day horizon. Forecast a vehicle group's first recorded component recall report. Retire groups with prior recalls under that definition. Household-product recalls, individual vehicle safety judgments, chatbots and continuous hosting are outside this version.

**How to use this roadmap:** finish steps 1–8 locally except for the bounded Bedrock experiment. Then demonstrate the validated workflow in steps 9–11. Keep the evidence in step 12 throughout. All artifact names below are planned outputs unless explicitly marked complete.

## Step 1. Write the problem and decision rules

**Objective:** make the question precise enough that the result has a clear meaning.

1. Identify the user as an analyst reviewing a limited number of vehicle/system groups each month.
2. Define a group as make, model, model year and component group. Start with the top 20 eligible groups per month as the proposed review budget; freeze or revise this using development data before final testing.
3. Define the event using the recall report-received date, rather than the owner notification date. Explain that this predicts a recorded recall outcome, not the physical start of a defect.
4. Write the population rules, 365-day horizon, prior-recall exclusions and known historical-data limitations.
5. Record which choices are fixed and which depend on the next audit. Keep a short decision log when a rule changes.

**Deliverable:** a one-page problem brief and versioned study configuration. **Completion check:** another reader can identify the exact row being scored, its forecast date and what counts as a positive. **Recruiter evidence:** the ability to translate a vague safety problem into a testable analytical task. **Cost:** $0 cloud.

## Step 2. Acquire and document the full study history

**Objective:** establish trustworthy inputs and a reproducible starting point.

1. Extend the verified download script to the older complaint partitions needed for training and the pre-2010 recall archive needed for prior-recall checks.
2. Save source URL, retrieval time, schema, file hash and source modification metadata for each file. Keep raw research copies locally.
3. Parse dates and inspect invalid years, missing values, encoding anomalies and changing field layouts. Investigate the one decoding anomaly found in the pilot.
4. Deduplicate narrative processing by complaint ID. Preserve legitimate complaint–component relationships without treating each component row as a new complaint.
5. Summarize unique complaints, unique campaigns, coverage by year and exclusions. Distinguish original rows from actual analytical examples.

**Deliverable:** dataset inventory, updated quality report and exclusion table. **Completion check:** all included inputs have documented provenance; invalid records are handled explicitly; the audit can run again from the saved files. **Recruiter evidence:** practical data engineering and data-quality judgment. **Cost:** $0 cloud; small demonstration files reach S3 later.

## Step 3. Validate vehicle and component matching

**Objective:** ensure a complaint and a future recall actually refer to comparable groups.

1. Create conservative make/model aliases and a small component crosswalk. Keep unknown and ambiguous systems separate.
2. Inspect about 200 proposed matches, unmatched examples and apparent nonmatches across years and systems. Label before inspecting model scores.
3. Check prior-recall rules against the complete acquired history. Investigate campaigns that expand across many model years or vehicle groups.
4. Report accepted-match precision, coverage, uncertainty and exclusions by stratum; document the sampling scheme rather than presenting a stratified review as a population estimate.
5. If the mapping is unreliable, revise the taxonomy or switch to a vehicle-level outcome before training. Record the revised question and regenerate labels.

**Deliverable:** versioned crosswalk, review worksheet and label-quality report. **Proposed gate:** at least 90% reviewed precision for accepted matches, with the sample size and uncertainty shown. Count at least 50 distinct positive campaigns in both validation and test for the intended primary study; this is a design gate, not a finding. If the cohort fails, revise scope before opening final scores or label the outcome exploratory. **Recruiter evidence:** avoiding impressive results built on incorrect labels. **Cost:** $0 cloud.

## Step 4. Build the monthly forecasting table

**Objective:** create examples that use only information plausibly available before the forecast.

1. At each month-end, include eligible vehicles observed in the preceding year's complaints. Generate every in-scope system for those vehicles, including systems with zero complaints.
2. Use the later of complaint-received and file-added dates as an availability proxy; exclude invalid dates. This cannot recover historical wording or prove public-release timing.
3. Create the yes/no outcome from a recall in the following 365 days. Require complete follow-up and an ingestion-delay buffer before assigning no. Keep recent examples censored.
4. Build 30/90/365-day complaint counts, growth, vehicle age and structured crash/fire/injury features. Do not call complaint proportions population failure rates; exposure denominators are unverified.
5. Freeze chronological splits: proposed training anchors 2016–2018, validation 2020, final test 2022–2023. Outcomes mature through 2019, 2021 and 2024 respectively. Confirm sufficient lookback history and keep the test sealed.

**Deliverable:** frozen feature/label tables, data dictionary and split manifest. **Completion check:** meaningful tests prove feature dates do not cross forecast dates, negatives have full follow-up, duplicate components do not inflate counts and future outcomes never enter predictors. **Recruiter evidence:** temporal validation and leakage prevention. **Cost:** $0 cloud.

## Step 5. Establish strong, inexpensive baselines

**Objective:** determine whether ordinary methods already solve much of the problem.

1. Evaluate training-prevalence predictions and a complaint-growth ranking as simple references.
2. Train regularized logistic regression and a gradient-boosted model using structured features. Include the existing crash/fire/injury fields.
3. Add TF-IDF word features as the conventional text comparison. Fit vocabulary and transformations only on training data.
4. Use comparable tuning effort, the same cohort and the same evaluation periods. Choose settings and alert thresholds on pretest data.
5. Inspect false alarms and missed campaigns using development examples. Record whether the model mostly ranks popular vehicles or already publicized problems.

**Deliverable:** reproducible training commands, model artifacts and development comparison table. **Completion check:** the results can be rerun and every model is compared on identical eligible rows; lack of improvement is reported honestly. **Recruiter evidence:** modeling discipline and knowing when simpler methods suffice. **Cost:** $0 cloud; train locally during experimentation.

## Step 6. Create a human-labeled extraction evaluation

**Objective:** test whether the AI correctly reads complaints before using its output as evidence.

1. Write a short rubric for failure mode, driving context, sudden loss of function, repair history and explicit safety-event mentions. Include unknown/abstain rules and evidence spans.
2. Label 300–500 unique complaints. A starting design is 100 for rubric/prompt development and 200–400 held out; finalize the split before tuning prompts.
3. Include ordinary and severe cases, preserve a representative subset and record selection probabilities or report strata separately. Avoid inflating results by selecting only clear examples.
4. Have a second human review a subset if freely available. If there is only one annotator, disclose that limitation; another LLM is not an independent human reference.
5. Freeze the held-out labels. Measure per-field precision/recall/F1, schema-valid output and unsupported claims; show support counts for rare fields.

**Deliverable:** labeling rubric, reference labels, sampling notes and annotation limitations. **Proposed quality targets:** at least 99% schema-valid outputs; no more than 2% of held-out outputs containing unsupported claims; F1 around 0.80 or better on sufficiently supported core fields. These are targets to ratify after the rubric pilot and before held-out evaluation, not achieved results or universal requirements. **Recruiter evidence:** rigorous LLM evaluation. **Cost:** no paid labeling service.

## Step 7. Run bounded extraction in Bedrock

**Objective:** obtain useful narrative features without exhausting the budget.

1. Verify AWS identity, Region, Nova Lite availability and current price without launching compute. Check the actual input count and remaining project allowance.
2. Read 100–500 development complaints first. Measure input/output tokens, quality, failures and cost. Do not use hidden held-out labels to adjust instructions.
3. Enforce output-token limits, bounded retries and a pre-submission cost estimate. Validate returned JSON and evidence spans; quarantine failures rather than inventing missing facts.
4. Cache by narrative hash, model version, prompt version and schema. Grow to a coherent study cohort, provisionally up to 10,000 complaints and two passes, only if actual usage fits the $4 allocation.
5. Evaluate once on the held-out extraction sample. Freeze outputs used for prediction and document the model's potential historical knowledge. Compare masking vehicle names and recall references where affordable using cached/local variants first.

**Deliverable:** extraction job manifest, validated outputs, quality report and token/cost ledger. **Completion check:** measured quality is acceptable, outputs are reproducible and cohort coverage supports the downstream comparison. If too few campaigns remain, report a limited AI pilot rather than an established forecasting gain. **Recruiter evidence:** a real Bedrock integration with measured quality and cost. **Budget:** $4 allocated; the existing Nova Lite reference estimates $1.92 for two 10,000-complaint passes, or $2.40 with 25% contingency, before measured adjustments. See the current cost plan and saved pricing evidence.

## Step 8. Measure AI's incremental forecasting value

**Objective:** answer whether the extra text processing improves the same prediction task.

1. Aggregate extracted facts using only complaints available at each anchor. Compare structured-only, conventional text and LLM-feature models on the exact same covered cohort. Report any exclusions and coverage differences.
2. Select one primary operating point before the final test, such as the top 20 groups per month. Report average precision as a ranking metric alongside this operational measure; do not use accuracy as the headline for rare outcomes.
3. Open the final test once settings are fixed. Report precision/recall at the alert budget, distinct campaigns captured, first-alert lead time and the positive fraction. Count a campaign once for campaign-level results.
4. Estimate uncertainty while respecting shared campaigns, related vehicles and repeated months. Prefer clustered/calendar-block resampling with the method explained; do not pretend monthly rows are independent.
5. Run predeclared checks for availability lags, recall-reference removal, ambiguous mappings and campaigns shared with development. Assess calibration before presenting a probability.

**Deliverable:** a frozen final-results table, comparison plot, sensitivity report and error analysis. **Completion check:** both positive and null results are supported by consistent cohorts, uncertainty and campaign counts. No repeated test-set tuning. **Recruiter evidence:** statistical judgment and a defensible answer to “Did the AI actually help?” **Cost:** local compute; any new paid extraction must fit the same allocation.

## Step 9. Reproduce training and save artifacts on AWS

**Objective:** demonstrate real AWS model training with bounded cloud usage.

1. Package the frozen small feature table and reproducible training code. Upload only the demonstration inputs to S3, with a manifest linking them to local research snapshots.
2. Use a least-privilege project role and private bucket. Keep credentials out of GitHub. Choose a small CPU training instance after checking its current rate and supported container.
3. Set job maximum runtime and a fixed number of attempts. Submit one representative SageMaker training run; include startup and associated storage in the estimate.
4. Save the model, evaluation JSON, training job ID and source revision. Register the chosen version in Model Registry with its data and evaluation references if supported within the same setup.
5. Compare the cloud run with the local result using a documented tolerance. Investigate material differences before demonstrating it.

**Deliverable:** deployable training configuration, S3 manifest, SageMaker job evidence and versioned model record. **Completion check:** a real job produces the expected artifacts, with actual usage recorded and no notebook or prediction endpoint left running. **Recruiter evidence:** cloud reproducibility beyond a notebook. **Budget:** $3 allocated for brief training/processing; $1 for S3 storage/requests. If the needed job exceeds the allowance, shrink the demonstration dataset or omit repeated cloud runs while retaining a real SageMaker run.

## Step 10. Orchestrate a real run with Step Functions

**Objective:** connect the pieces into a repeatable workflow rather than isolated screenshots.

1. Create infrastructure code for the project resources and a manually started Step Functions workflow. Keep schedules disabled.
2. Coordinate input validation, checking the extraction cache, bounded Bedrock work when needed, feature preparation, SageMaker training/evaluation and writing scores. Pass S3 references rather than large data inside workflow payloads.
3. Use a small extraction demonstration batch or reuse the main cached cohort. Do not reread all complaints simply to prove the workflow runs.
4. Bound retries and polling; fail clearly when inputs or outputs are invalid. Require a budget preflight before paid submissions.
5. Capture one successful run and one inexpensive failure case such as a missing manifest. Rerun to confirm caching/idempotence prevents duplicate extraction.

**Deliverable:** infrastructure code, workflow definition, run IDs and a readable architecture diagram. **Completion check:** the workflow completes the real path and identifies failures without uncontrolled retries. **Recruiter evidence:** orchestration, failure handling and operating-cost awareness. **Budget:** share the $1 Step Functions/API/Lambda/logging allocation; keep total paid usage within all service allocations, with $1 separate testing/retry allowance.

## Step 11. Demonstrate a useful prediction API

**Objective:** let a reviewer see what the system returns and why it is useful.

1. Store precomputed predictions in S3. Use API Gateway and Lambda to look up an exact supported group; a continuously running SageMaker endpoint is unnecessary.
2. Return forecast date, horizon, score/rank, model/data version, coverage status and a few aggregate supporting features. Show probability only when calibration supports it.
3. Return explicit unavailable or invalid-input responses. Label existing-recall status separately from future forecast output; examples do not make individual vehicle-safety claims.
4. Restrict access and throttle requests during testing. Validate response schema, supported/unsupported groups and model-version consistency with a small meaningful integration check.
5. Record a two-minute demo showing a lookup, explanation, limitation and AWS run evidence. Preserve sample responses for reviewers after teardown; no paid public hosting is needed.

**Deliverable:** API implementation, request/response examples, test evidence and demo recording. **Completion check:** a real API call returns the expected frozen result, including unavailable behavior, within the remaining budget. **Recruiter evidence:** turning analysis into a usable service. **Cost:** use the existing shared API/workflow allocation and restrict test volume; no new monthly allowance.

## Step 12. Package evidence, verify cost and tear down

**Objective:** make the project easy to review and leave no planned recurring infrastructure.

1. Rewrite the README around the final actual result, with a brief problem statement, one architecture image, one results chart, exact reproduction commands and prominent limitations.
2. Include a model card, data/extraction evaluation notes, fixed configuration and source hashes. Put large/raw narrative data outside GitHub and explain how it is acquired.
3. Provide the workflow/job identifiers, API example, model version, failed-run example and final cost ledger. Clearly distinguish local experiments from cloud executions.
4. Run the teardown procedure. Check API resources, S3 versions/uploads, log retention and remaining billable resources; retain local snapshots and screenshots needed for reproduction.
5. Reconcile delayed charges and tax before reporting the final total. Write a short “what I would improve with more data/budget” section instead of adding expensive features now.

**Deliverable:** reviewable repository, concise case study, two-minute recording, verified cost/teardown evidence and resume-ready facts. **Completion check:** a reader can understand the project in one minute, inspect the evidence in five and find the code to reproduce it. Actual additional project spending stays within the $15 constraint; budget alerts alone are not a hard provider cap. **Recruiter evidence:** communication, reproducibility and responsible ownership.

## What counts as a good result?

**A solid completed project:** verified data and labels; chronological evaluation; strong structured and conventional-text baselines; separately measured extraction quality; one real AWS training/orchestration/API demonstration; and recorded costs/teardown. The AI can tie or underperform and the project can still demonstrate sound judgment. If campaign support is too small, call the forecasting evidence exploratory.

**A stronger research result:** the LLM model improves the predeclared operational metric against the strongest simpler model on the locked test, captures more distinct campaigns at the same alert budget, and retains useful gains under the sensitivity checks. Report the size and uncertainty of the difference. A positive difference with a wide interval is suggestive, not a confirmed gain.

**An attractive aspirational result:** for example, roughly 10–20% relative improvement in average precision, or a meaningful increase in campaigns caught at the same review budget, with positive evidence across time blocks and useful first-alert lead time. These are candidate ambitions to judge against prevalence and sample size, not commitments, achieved results or reasons to tune against the final test. Absolute accuracy is not an appropriate universal target.

**How to explain the numbers:** if precision among 20 monthly alerts rises from 20% to 30%, that means about four versus six true-positive group alerts: +10 percentage points, or +50% relative. This is a fictional illustration. It does not necessarily mean two additional independent campaigns; calculate that separately. Lead time is measured against the recorded report date, not proof that nobody already knew of a defect.

**If AI adds no value:** show that result, its uncertainty and the extraction quality. Explain whether conventional text already captured the signal, structured fields were sufficient, the outcome is difficult or sample size limited the comparison. Recommend the simpler model when the evidence supports it. A cost-aware conclusion is more credible than an unsupported “AI improved accuracy” headline.

## Evidence that will make the portfolio compelling

Current retail data-science descriptions emphasize data sourcing/quality, model validation, communicating results and deployment; see [Walmart's data-science role description](https://careers.walmart.com/us/en/jobs/R-2716244). Its [fraud/risk role description](https://careers.walmart.com/us/en/jobs/R-2690212) also connects LLM methods with evaluation, cloud deployment and stakeholder communication. These senior listings illustrate relevant technical themes; they are not evidence that this project qualifies someone for those senior roles or represents every recruiter's priorities.

1. **For a recruiter:** a clear one-sentence problem, understandable results chart and short video. Make the repository accessible by a deliberate sharing/publication decision when it is ready; an unshared private repository cannot serve as an open portfolio link.
2. **For a hiring manager:** a model comparison with cohort size, positive fraction, distinct campaigns, average precision, precision at the alert budget, campaign capture, lead time and uncertainty. Explain which alerts an analyst would review.
3. **For a technical interviewer:** the mapping audit, time-based split, leakage checks, independent extraction evaluation, failed-run behavior and reproducibility commands.
4. **For an AWS/ML role:** real Bedrock and SageMaker job evidence, a Step Functions run, API responses, infrastructure code and teardown. Describe the system accurately as a bounded cloud demonstration, not a continuously operating production platform.
5. **For retail/consumer roles:** connect your Schnucks background to prioritizing quality issues and making tools understandable to operators. Present this as a transferable problem-solving perspective; the NHTSA study does not establish benefits for Schnucks or retail returns.

## Final portfolio package and interview story

The repository should contain a brief README, architecture diagram, data dictionary/manifest, matching audit, annotation rubric, evaluation reports, reproducible code, deployment/teardown instructions and measured cost ledger. The presentation should contain three charts: model comparison, campaign capture/lead time and sensitivity/error breakdown. Add one extraction-quality table. Avoid filling the presentation with cloud logos or screenshots without explaining what the workflow actually did.

Suggested two-minute walkthrough: 20 seconds on the analyst's problem; 25 seconds on the data and date challenge; 30 seconds on baseline versus AI and actual test results; 30 seconds on the real AWS/API path; 15 seconds on cost, limitations and the next improvement. Explain at least one false alarm and one missed campaign during a longer interview.

**Resume wording before predictive gains exist:** “Built a reproducible AWS prototype that extracts vehicle-complaint facts with Bedrock, trains a recall-report forecasting model in SageMaker and serves versioned scores through an API; evaluated temporal leakage and extraction quality.” Use this only once those components actually run, and add verified sample size and actual spend afterward.

**Resume wording if supported by the final test:** “Improved [predeclared metric] from [baseline] to [result] on [test period], capturing [campaign count] independent campaigns at [alert budget]; reproduced the pipeline with S3, Bedrock, SageMaker, Step Functions and Lambda/API Gateway for [actual cost].” Bracketed values are placeholders, not results. Do not claim safety incidents prevented, revenue saved or hiring outcomes without evidence.

## Milestones, effort and stopping rules

**Milestone A — trustworthy study:** steps 1–4, ending with reviewed labels and sufficient campaign support. **Milestone B — credible experiment:** steps 5–8, ending with frozen baseline/AI comparisons. **Milestone C — real AWS demonstration:** steps 9–11, ending with workflow and API evidence. **Milestone D — portfolio ready:** step 12, ending with documentation, recording and teardown.

Plan initially for roughly 45–75 focused hours, including manual annotation, with cloud queue time separate. At 6–10 hours a week, that is approximately 5–13 weeks, not a deadline. Re-estimate after the mapping audit; difficult matching or unavailable AWS access may change the scope. Skip optional embeddings, a chatbot and continuous hosting before sacrificing honest evaluation or the AWS demonstration.

The standing allocation is $4 Bedrock, $3 SageMaker, $1 S3, $1 workflow/API/logging, $1 additional testing and $5 reserve. The target remains $5–$10 actual spend with $15 total additional spending available. Record estimates and actuals before each paid stage, and account for taxes/other account use. The detailed price assumptions and delayed-alert limitation are in docs/cost-estimate.md. No paid infrastructure is authorized or deployed merely by writing this roadmap.

If data quality fails, revise the target before training. If extraction fails, refine on development examples within the same allowance or report the limitation. If a gain disappears under leakage checks, retract it. If remaining budget is insufficient, reduce repeated jobs and demo volume while preserving the real AWS path; do not quietly exceed the limit. Those decisions are part of the project's evidence of judgment.
