# Exploratory follow-up: predict the next component recall campaign

December 17, 2026. **$0 additional cloud spend.** This follow-up was defined after inspecting the weaker first-recall results. It is exploratory development evidence, not a fresh confirmation test. Preserve and read docs/recall-signal-findings.md alongside it.

## Decision

**Predicting the next campaign looks more promising than restricting the task to the first ever component recall, especially for incremental value from complaint statistics.** It supports continuing with a small local research prototype. It does not yet justify a confident AI-recall prediction claim or building the complete AWS pipeline.

The logistic model with complaints was selected using the 2020 validation period under this new outcome; no new hyperparameter search was performed. In 2022–2023 screening, it generated **77/480 positive group alerts (16.0%)**, compared with **39/480 (8.1%)** for the same model using vehicle/system/age and past-recall history without complaint statistics. This is roughly 3.2 versus 1.6 positive group alerts among 20 monthly reviews. The random within-month expectation is about 2.2%, or 0.43 out of 20.

However, the complaint model catches only **9 of 110 distinct campaign IDs**, versus 5 for the reference. Repeated alerts and multiple vehicle groups can refer to the same campaign. The gain is not 38 additional independent recalls.

**The operational result is unstable across years.** This selected model had **0/240 correct top-20 group alerts in the 2020 validation year**. Its alert precision was 5.0% in 2022 and 27.1% in 2023. The combined 16.0% therefore does not establish reliable performance each year. Model selection used average precision across thresholds, not success specifically in the top 20; the operational objective needs to be fixed before any new final evaluation.

## What changed and what stayed fixed

Use the same nine makes, 36 model names, eight exact broad component roots, age limit, complaint-observed population, 365-day horizon, fixed model families and calendar splits. Keep groups after an earlier recall. At each anchor, the target is the earliest subsequent newly reported campaign for that vehicle/system, within 365 days. Simultaneous reports retain all campaign IDs; later campaigns in the same horizon are not automatically counted as the next event.

Consolidate each campaign to its earliest report date in the acquired scoped records. Add the number of past reporting occasions, past-year reporting occasions and time since the latest report to both the identity/age reference and structured models. Simultaneous campaign IDs count as one occasion for these history proxies. All history features use dates at or before the forecast. This provides a stronger reference than omitting existing recall history.

There are 150,736 training examples spanning 155 positive campaign IDs, 51,928 validation examples spanning 58 campaign IDs, and **102,448 screening examples spanning 110 positive campaign IDs**. Screening prevalence is 2.16%. Those are overlapping monthly examples, not independent recall events. No campaign IDs are shared between positive development and screening outcomes in this implementation, although related defects can cross campaigns.

## Results on the same next-campaign screening cohort

Average precision is a ranking metric, not classification accuracy. All methods use 20 group alerts per month. The history-only reference includes the vehicle make, model, component group and age as well as past-recall proxies.

| Method | Average precision | Precision at 20 per month | Distinct campaigns caught |
| --- | ---: | ---: | ---: |
| Past-year complaint count | 5.07% | 5.83% | 4/110 |
| Recent complaint growth | 5.22% | 13.96% | 16/110 |
| Vehicle/system/age + past-recall history | 5.48% | 8.12% | 5/110 |
| Same logistic model + complaint statistics | 6.41% | 16.04% | 9/110 |
| Boosting + complaint statistics/history | 5.16% | 7.08% | 5/110 |

The selected logistic model gains about 17.0% relative average precision over its matched reference in this primary follow-up. This is an exploratory point estimate. The growth ranking catches more distinct campaigns than the selected model, so a recommendation depends on whether the analyst values repeat group-level hits or wider campaign coverage. Do not present the selected model as uniformly superior.

## Timing checks and uncertainty

| Complaint rule | Reference alert precision | With complaints | Reference AP → with complaints AP | Approximate 95% interval for AP gain |
| --- | ---: | ---: | --- | --- |
| Received/added proxy | 8.12% | 16.04% | 5.48% → 6.41% | [-0.02, +2.66] pp |
| Exclude recall mentions | 8.12% | 13.12% | 5.44% → 6.03% | [-0.03, +1.87] pp |
| Also delay availability 90 days | 5.83% | 11.04% | 5.12% → 5.55% | [-0.07, +1.48] pp |

There is still a positive point estimate after removing recall mentions and adding a 90-day delay, but it is smaller. **Every matched AP-gain interval includes zero.** The intervals use 200 paired vehicle-model-family cluster replicates with fixed predictions; shared or related campaigns across families remain dependent. These are approximate descriptive intervals, not proof of significance. The altered timing rules also change cohort membership, so cross-scenario differences are not a paired causal estimate.

The selected model's primary median first-alert lead time is 206 days among only 9 caught campaigns. That small, selected subset is not evidence that most recalls can be warned about that early. Predicted probabilities have not been calibrated; treat outputs as experimental rankings.

## What we can responsibly say

The data contains advance histories and some ability to rank future campaign reports above random selection. The original first-ever component outcome has weak incremental complaint value. The more practical next-campaign outcome has a more encouraging incremental point estimate, even after adding past-recall history to the reference, but its alert performance varies sharply across years. That is enough to justify another bounded local experiment, not enough to promise a reliable deployed recall-risk model.

No text model or Bedrock extraction was tested. We cannot claim that AI improves prediction, nor that an individual complainant's failure caused or matched the eventual recalled defect. Broad group labels can combine different parts, trims, regions and build ranges. Current snapshots can revise historical narratives and recall scope, so all results remain approximate retrospective reconstructions.

## Next action before AWS spending

Freeze a revised next-campaign objective, including whether campaign coverage or group-alert precision is primary. Review a small outcome/variant sample, then try conventional text features locally on a coherent development cohort. This tests whether failure descriptions add information before spending on an LLM. Reserve new, chronologically separated 2025 anchors with complete follow-up and a delay buffer; do not retune on the already inspected 2022–2023 periods or their overlapping 2024 outcomes.

If the new text experiment and fresh evaluation support the target, proceed to the budgeted Bedrock comparison and small AWS demonstration. If not, revise the outcome or describe the project as exploratory risk prioritization. AWS remains the destination; the $15 allowance is untouched.

## Reproduction

After the main screen has acquired its public inputs, run `.venv/bin/python scripts/assess_next_campaign.py` and `.venv/bin/python scripts/write_next_campaign_report.py`. The follow-up uses the same pinned local dependencies. Its protocol is docs/next-campaign-protocol.md. Detailed rows remain in ignored data/processed/next_campaign/. Aggregate results, comparison CSV and the target-comparison chart are under reports/feasibility/next_campaign/.

Eight unit checks cover temporal windows, follow-up censoring, prior-recall exclusions, next-event ordering, past-only history and distinct-campaign counting. No paid cloud services were used.
