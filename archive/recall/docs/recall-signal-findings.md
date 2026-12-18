# Do complaints support recall prediction? Local feasibility findings

Completed December 17, 2026. **Additional cloud spend: $0. No Bedrock calls or AWS deployment.**

## Decision

**There is some useful early-warning information, but the current first-component-recall design is not yet strong enough to justify building the full AWS pipeline.** Complaints often precede the recorded event, and complaint-based rankings beat random selection. However, their added value over basic vehicle/system/age information is small and uncertain. The structured model chosen using the validation year performed worse than that basic reference in the screening years.

Keep NHTSA as a candidate dataset and keep AWS as the intended eventual implementation. First revise and test the prediction target locally. Do not spend the $15 trying to rescue an unproven research claim. This screen does not show that all NHTSA targets fail or that AI cannot help: it tests a specific cohort, first-recall outcome and structured feature set.

## What we actually tested

Downloaded the older complaint partition and pre-2010 recall history, then used **255,658 distinct complaints**, **816 make/model/year combinations**, nine makes and 36 predefined familiar models. Eight systems have stable exact root names across both sources: airbags, electrical system, steering, power train, suspension, seat belts, structure and exterior lighting. No fuzzy matching or semantic merges were used. Engines, brakes and fuel systems are excluded from this screen because their naming needs a separate reviewed mapping.

The row is a vehicle/system at a month-end, with a 365-day forecast. Include a vehicle only after an observed complaint in the preceding year, generate all eight systems, and retire a group after its first recorded component recall. Use product type V, valid dates/years and deduplicated complaints. File availability is approximated by max(received, file-added), not incident date.

Train on 2016–2018 anchors, select between fixed model families using 2020, and screen 2022–2023 with outcomes followed through 2024. Preprocessing is fitted on training only. No model was tuned against the screening years. The conservative reruns remove complaints mentioning recalls and add a 90-day availability lag. Each rerun regenerates its eligible population and refits the same fixed model definitions.

There are **122,486 training rows with 100 distinct positive campaign IDs**, **41,761 validation rows with 41 campaigns**, and **81,433 screening rows with 85 campaigns**. Positive prevalence in the screen is **1.76%**. The 1,437 positive rows are repeated monthly opportunities across groups, not 1,437 independent recalls. Distinct campaign IDs can also represent related administrative campaigns.

The validation period has only 41 distinct positive campaigns, below the roadmap's provisional 50-campaign gate. That is an additional reason to treat model selection as unstable rather than a final benchmark.

## 1. Is there information before the recall?

Among **263 first vehicle/system recall events spanning 139 distinct campaigns in 2021–2024**:

| History present before the report | Events | Share |
| --- | ---: | ---: |
| Any complaint for that vehicle in the preceding year | 250 | 95.1% |
| A same-system complaint in the preceding year | 158 | 60.1% |
| A same-system complaint 90–365 days before the report | 138 | 52.5% |

After removing recall-mention complaints, 150/263 events still have a same-system complaint in the preceding year. After also delaying availability by 90 days, the count is 139/263. Thus some prospective-looking histories survive the conservative rules, but complaint presence alone does not establish predictability or that a complaint describes the eventual recalled defect. Cases without same-system complaints might still be predicted from other information.

## 2. Can simple models find the later recalls?

All models below use the same primary screening cohort and 20 group alerts per month, totaling 480 alerts over 24 months. Average precision measures ranking quality across thresholds; it is **not classification accuracy**. A constant-score reference has average precision equal to prevalence, about 1.76%. Randomly selecting within each month would yield about 1.76% precision among alerts on average.

| Method | Average precision | Precision among 20 monthly alerts | Distinct campaigns caught |
| --- | ---: | ---: | ---: |
| Past-year complaint count | 3.58% | 7.50% | 6/85 |
| Recent complaint growth | 3.67% | 7.92% | 16/85 |
| Vehicle identity, system and age only | 6.64% | 8.54% | 6/85 |
| Same logistic model + complaint statistics | 6.79% | 10.62% | 10/85 |
| Boosting + complaint statistics (validation-selected) | 5.05% | 6.88% | 5/85 |

The logistic model with complaint statistics produces **51 positive group alerts out of 480** and catches **10 of 85 campaigns**; its vehicle/system/age reference produces **41 out of 480** and catches **6 of 85**. Most alerts are false positives under this outcome definition. These ten extra positive group alerts are not ten extra independent campaigns, and the larger-looking alert difference should not be mistaken for a proven generalizable improvement. Whether that alert burden is worthwhile would also require an analyst-review cost/benefit assumption that has not been established.

The predeclared selection rule chose boosting because its validation average precision was 4.31%, versus 4.01% for structured logistic. In screening it achieves only 5.05% average precision and **33/480 positive group alerts, capturing 5/85 campaigns**. The basic reference achieves 6.64% average precision. The selected model underperforms the reference in both 2022 and 2023. We report the better-looking logistic result as a tested comparison, not a newly selected final winner.

Complaint growth catches 16 campaigns despite lower group precision. This illustrates why the final objective must distinguish repeated successful alerts from coverage of distinct campaigns. A future analyst queue should explicitly address repeated alerts; this study preserves the planned monthly ranking without optimizing it after seeing results.

## 3. Do complaint statistics add a reliable signal?

Compare the same logistic model family with and without complaint features:

| Timing rule | Vehicle/system/age AP | With complaints AP | Difference | Approximate 95% interval |
| --- | ---: | ---: | ---: | --- |
| Received/added-date proxy | 6.64% | 6.79% | +0.145 pp | [-1.61, +2.67] pp |
| Remove recall mentions | 6.55% | 6.62% | +0.065 pp | [-1.61, +2.51] pp |
| Also delay availability 90 days | 5.92% | 5.91% | -0.008 pp | [-1.50, +2.47] pp |

All three intervals include zero. Under the 90-day timing rule the point estimate of the average-precision gain is essentially zero. Alert precision in that strict scenario is **8.33% without complaint features versus 8.96% with them**, capturing 5 versus 7 of 82 campaigns. That is weak evidence for incremental value, not a robust forecast claim.

The intervals resample 36 vehicle-model families with fixed predictions and 200 paired replicates, preserving repeated monthly rows within a family. Campaigns can span families, and related campaigns remain dependent, so the intervals are approximate descriptive evidence. Annual checks also share overlapping 365-day outcomes and are not independent replications. No significance claim is made.

## 4. What the matching inspection reveals

A local qualitative worksheet contains **23 training-era first-recall examples**, balanced across systems, with non-recall-mention complaints 90–365 days before the report. Agent inspection found both plausible problem alignment and clear differences hidden by broad system names. For example, a Forester passenger-occupancy airbag complaint aligns plausibly with an occupancy-system connection recall; an Outback rodent-damaged wiring complaint and a low-fuel-display software recall are both classified as electrical but describe different problems.

This is **not independent human validation or a measured matching-accuracy estimate**. Make/model/year records can also combine trims, engines, geography and build ranges with different recall eligibility. The label here is any recall report for the broad group, not proof that a particular complainant's vehicle or failure was recalled. The first-recall rule also removes later defects in a system that had an unrelated earlier recall; that may be an unnecessarily restrictive project target.

## Limitations and what this does not establish

- Current snapshots can revise old names, narratives and recall scope. A date proxy and a 90-day lag cannot recreate historical publication versions. [NHTSA documents historical changes](https://static.nhtsa.gov/odi/ffdd/cmpl/CMPL.txt).
- The roster is narrow and exact model names can miss aliases. The eight tested systems exclude major engine/brake/fuel categories. Findings do not generalize automatically to every NHTSA vehicle or component.
- The cohort requires a prior vehicle complaint, so it does not cover every vehicle on the road. Counts are not exposure-adjusted failure rates.
- First-recall labels are rare; large campaigns and repeated months contribute correlated examples. The primary screen's largest campaign accounts for 10.7% of positive rows, and the largest five account for 31.5%.
- Neither free-text word models nor LLM-extracted failure facts were tested. Weak structured increments do not prove that text has no value.
- Screening 2022–2023 has now exposed those results, with outcome windows extending through 2024. Those years cannot later be advertised as an untouched final test after further development. Reserve eligible 2025 anchors with complete follow-up plus an ingestion-delay buffer, or a future prospective evaluation; avoid overlapping outcome information and check shared campaigns. Do not simply reuse 2024 anchors whose outcomes overlap this development evidence.

## Recommended next decision

**Pause cloud construction and large extraction jobs. Continue only with another bounded, free local design check.** Keep the same AWS destination and the untouched $15 allowance.

The separate [next-campaign follow-up](next-campaign-findings.md), defined after this screen, tests the **next new component-recall campaign** with explicit past-recall-history controls. That includes groups whose system had an unrelated prior recall. Its point estimates are more encouraging, but it is a new exploratory target and must not be mixed with or substituted for the first-recall results above.

For a revised target, review the outcome and a manageable component mapping sample before fitting. Then test conventional text features locally on a coherent development cohort; do not pay an LLM before checking whether inexpensive text processing helps. Fix the study rules and reserve new final-test data. If no reliable incremental signal appears, reconsider the recall-prediction claim before investing in the AWS portfolio implementation. The current data remains usable for an honest exploratory study, but has not yet earned a strong recall-forecasting headline.

## Reproduction and evidence

Use Python 3.12 with requirements-feasibility.txt. Raw files remain ignored under data/raw/; detailed predictions, narratives and review worksheets remain ignored under data/processed/. Four source URLs, retrieval metadata and exact hashes are recorded in the aggregate results file. No paid cloud account or credentials are needed for this analysis.

Commands: `.venv/bin/python scripts/assess_recall_signal.py --download-inputs` retrieves missing public inputs and runs the study, then `.venv/bin/python scripts/diagnose_recall_signal.py`, then `.venv/bin/python scripts/write_feasibility_report.py`. Existing snapshots are reused. Run `.venv/bin/python -m unittest discover -s tests -v` for eight temporal/campaign checks covering the primary and follow-up studies. Inputs and fixed configuration are described in docs/feasibility-protocol.md and config/feasibility.json.

Saved evidence: reports/feasibility/results.json, diagnostics.json, model_comparison.csv and signal-summary.png. Package/runtime versions are recorded with the results. The analysis uses free local libraries and downloads; additional AWS spending is $0.
