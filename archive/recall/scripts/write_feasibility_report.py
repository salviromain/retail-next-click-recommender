#!/usr/bin/env python3
"""Write the human-readable screen findings from saved aggregate results."""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports/feasibility"


def percent(value):
    return f"{value:.2%}"


def main():
    r = json.loads((REPORTS / "results.json").read_text())
    d = json.loads((REPORTS / "diagnostics.json").read_text())
    primary = r["scenarios"]["received_added_proxy"]
    strict = r["scenarios"]["exclude_mentions_and_lag90"]
    coverage = r["signal_coverage"]["received_added_proxy"]
    scope = r["input_audits"]["scope"]
    denominator = coverage["first_vehicle_component_events_2021_2024"]
    labels = {"complaint_count":"Past-year complaint count", "complaint_growth":"Recent complaint growth", "demographics_logistic":"Vehicle identity, system and age only", "structured_logistic":"Same logistic model + complaint statistics", "structured_boosting":"Boosting + complaint statistics (validation-selected)"}
    table = []
    export = []
    for name in r["config"]["models"]:
        m = primary["models"][name]["test"]
        table.append(f"| {labels[name]} | {percent(m['average_precision'])} | {percent(m['precision_at_20'])} | {m['campaigns_caught']}/{m['distinct_positive_campaigns']} |")
    for scenario, s in r["scenarios"].items():
        for model, parts in s["models"].items():
            for partition, metrics in parts.items():
                export.append({"scenario":scenario,"model":model,"partition":partition,**metrics})
    columns = list(dict.fromkeys(key for row in export for key in row))
    with (REPORTS / "model_comparison.csv").open("w") as f:
        writer = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(export)
    ablation = []
    for name, label in [("received_added_proxy","Received/added-date proxy"),("exclude_recall_mentions","Remove recall mentions"),("exclude_mentions_and_lag90","Also delay availability 90 days")]:
        s = r["scenarios"][name]
        delta = d["logistic_ablation"][name]
        ci = delta["percentile_95_interval"]
        ablation.append(f"| {label} | {percent(s['models']['demographics_logistic']['test']['average_precision'])} | {percent(s['models']['structured_logistic']['test']['average_precision'])} | {delta['difference_average_precision']*100:+.3f} pp | [{ci[0]*100:+.2f}, {ci[1]*100:+.2f}] pp |")
    text = f'''# Do complaints support recall prediction? Local feasibility findings

Completed December 17, 2026. **Additional cloud spend: $0. No Bedrock calls or AWS deployment.**

## Decision

**There is some useful early-warning information, but the current first-component-recall design is not yet strong enough to justify building the full AWS pipeline.** Complaints often precede the recorded event, and complaint-based rankings beat random selection. However, their added value over basic vehicle/system/age information is small and uncertain. The structured model chosen using the validation year performed worse than that basic reference in the screening years.

Keep NHTSA as a candidate dataset and keep AWS as the intended eventual implementation. First revise and test the prediction target locally. Do not spend the $15 trying to rescue an unproven research claim. This screen does not show that all NHTSA targets fail or that AI cannot help: it tests a specific cohort, first-recall outcome and structured feature set.

## What we actually tested

Downloaded the older complaint partition and pre-2010 recall history, then used **{scope['distinct_complaint_ids']:,} distinct complaints**, **{scope['distinct_complaint_vehicle_keys']:,} make/model/year combinations**, nine makes and 36 predefined familiar models. Eight systems have stable exact root names across both sources: airbags, electrical system, steering, power train, suspension, seat belts, structure and exterior lighting. No fuzzy matching or semantic merges were used. Engines, brakes and fuel systems are excluded from this screen because their naming needs a separate reviewed mapping.

The row is a vehicle/system at a month-end, with a 365-day forecast. Include a vehicle only after an observed complaint in the preceding year, generate all eight systems, and retire a group after its first recorded component recall. Use product type V, valid dates/years and deduplicated complaints. File availability is approximated by max(received, file-added), not incident date.

Train on 2016–2018 anchors, select between fixed model families using 2020, and screen 2022–2023 with outcomes followed through 2024. Preprocessing is fitted on training only. No model was tuned against the screening years. The conservative reruns remove complaints mentioning recalls and add a 90-day availability lag. Each rerun regenerates its eligible population and refits the same fixed model definitions.

There are **{primary['cohort']['train']['rows']:,} training rows with {primary['cohort']['train']['distinct_positive_campaigns']} distinct positive campaign IDs**, **{primary['cohort']['validation']['rows']:,} validation rows with {primary['cohort']['validation']['distinct_positive_campaigns']} campaigns**, and **{primary['cohort']['test']['rows']:,} screening rows with {primary['cohort']['test']['distinct_positive_campaigns']} campaigns**. Positive prevalence in the screen is **{percent(primary['cohort']['test']['prevalence'])}**. The 1,437 positive rows are repeated monthly opportunities across groups, not 1,437 independent recalls. Distinct campaign IDs can also represent related administrative campaigns.

The validation period has only 41 distinct positive campaigns, below the roadmap's provisional 50-campaign gate. That is an additional reason to treat model selection as unstable rather than a final benchmark.

## 1. Is there information before the recall?

Among **{denominator} first vehicle/system recall events spanning {coverage['distinct_campaigns']} distinct campaigns in 2021–2024**:

| History present before the report | Events | Share |
| --- | ---: | ---: |
| Any complaint for that vehicle in the preceding year | {coverage['events_with_vehicle_complaint_prior365']} | {coverage['events_with_vehicle_complaint_prior365']/denominator:.1%} |
| A same-system complaint in the preceding year | {coverage['events_with_component_complaint_prior365']} | {coverage['events_with_component_complaint_prior365']/denominator:.1%} |
| A same-system complaint 90–365 days before the report | {coverage['events_with_component_complaint_90_to_365_days_before']} | {coverage['events_with_component_complaint_90_to_365_days_before']/denominator:.1%} |

After removing recall-mention complaints, 150/263 events still have a same-system complaint in the preceding year. After also delaying availability by 90 days, the count is 139/263. Thus some prospective-looking histories survive the conservative rules, but complaint presence alone does not establish predictability or that a complaint describes the eventual recalled defect. Cases without same-system complaints might still be predicted from other information.

## 2. Can simple models find the later recalls?

All models below use the same primary screening cohort and 20 group alerts per month, totaling 480 alerts over 24 months. Average precision measures ranking quality across thresholds; it is **not classification accuracy**. A constant-score reference has average precision equal to prevalence, about 1.76%. Randomly selecting within each month would yield about 1.76% precision among alerts on average.

| Method | Average precision | Precision among 20 monthly alerts | Distinct campaigns caught |
| --- | ---: | ---: | ---: |
{chr(10).join(table)}

The logistic model with complaint statistics produces **51 positive group alerts out of 480** and catches **10 of 85 campaigns**; its vehicle/system/age reference produces **41 out of 480** and catches **6 of 85**. Most alerts are false positives under this outcome definition. These ten extra positive group alerts are not ten extra independent campaigns, and the larger-looking alert difference should not be mistaken for a proven generalizable improvement. Whether that alert burden is worthwhile would also require an analyst-review cost/benefit assumption that has not been established.

The predeclared selection rule chose boosting because its validation average precision was 4.31%, versus 4.01% for structured logistic. In screening it achieves only 5.05% average precision and **33/480 positive group alerts, capturing 5/85 campaigns**. The basic reference achieves 6.64% average precision. The selected model underperforms the reference in both 2022 and 2023. We report the better-looking logistic result as a tested comparison, not a newly selected final winner.

Complaint growth catches 16 campaigns despite lower group precision. This illustrates why the final objective must distinguish repeated successful alerts from coverage of distinct campaigns. A future analyst queue should explicitly address repeated alerts; this study preserves the planned monthly ranking without optimizing it after seeing results.

## 3. Do complaint statistics add a reliable signal?

Compare the same logistic model family with and without complaint features:

| Timing rule | Vehicle/system/age AP | With complaints AP | Difference | Approximate 95% interval |
| --- | ---: | ---: | ---: | --- |
{chr(10).join(ablation)}

All three intervals include zero. Under the 90-day timing rule the point estimate of the average-precision gain is essentially zero. Alert precision in that strict scenario is **{percent(strict['models']['demographics_logistic']['test']['precision_at_20'])} without complaint features versus {percent(strict['models']['structured_logistic']['test']['precision_at_20'])} with them**, capturing 5 versus 7 of 82 campaigns. That is weak evidence for incremental value, not a robust forecast claim.

The intervals resample 36 vehicle-model families with fixed predictions and 200 paired replicates, preserving repeated monthly rows within a family. Campaigns can span families, and related campaigns remain dependent, so the intervals are approximate descriptive evidence. Annual checks also share overlapping 365-day outcomes and are not independent replications. No significance claim is made.

## 4. What the matching inspection reveals

A local qualitative worksheet contains **23 training-era first-recall examples**, balanced across systems, with non-recall-mention complaints 90–365 days before the report. Agent inspection found both plausible problem alignment and clear differences hidden by broad system names. For example, a Forester passenger-occupancy airbag complaint aligns plausibly with an occupancy-system connection recall; an Outback rodent-damaged wiring complaint and a low-fuel-display software recall are both classified as electrical but describe different problems.

This is **not independent human validation or a measured matching-accuracy estimate**. Make/model/year records can also combine trims, engines, geography and build ranges with different recall eligibility. The label here is any recall report for the broad group, not proof that a particular complainant's vehicle or failure was recalled. The first-recall rule also removes later defects in a system that had an unrelated earlier recall; that may be an unnecessarily restrictive project target.

## Limitations and what this does not establish

- Current snapshots can revise old names, narratives and recall scope. A date proxy and a 90-day lag cannot recreate historical publication versions. [NHTSA documents historical changes](https://static.nhtsa.gov/odi/ffdd/cmpl/CMPL.txt).
- The roster is narrow and exact model names can miss aliases. The eight tested systems exclude major engine/brake/fuel categories. Findings do not generalize automatically to every NHTSA vehicle or component.
- The cohort requires a prior vehicle complaint, so it does not cover every vehicle on the road. Counts are not exposure-adjusted failure rates.
- First-recall labels are rare; large campaigns and repeated months contribute correlated examples. The primary screen's largest campaign accounts for {d['test_distribution']['received_added_proxy']['largest_campaign_share_of_positive_rows']:.1%} of positive rows, and the largest five account for {d['test_distribution']['received_added_proxy']['five_largest_campaigns_share_of_positive_rows']:.1%}.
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
'''
    (ROOT / "docs/recall-signal-findings.md").write_text(text)
    print(ROOT / "docs/recall-signal-findings.md")


if __name__ == "__main__":
    main()
