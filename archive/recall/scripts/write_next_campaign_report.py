#!/usr/bin/env python3
"""Report the exploratory follow-up separately from the predefined first screen."""

import csv
import json
from pathlib import Path

import numpy as np

import assess_recall_signal as study

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "reports/feasibility/next_campaign"


def main():
    result = json.loads((OUTPUT / "results.json").read_text())
    first = json.loads((ROOT / "reports/feasibility/results.json").read_text())
    primary = result["scenarios"]["received_added_proxy"]
    base = primary["models"]["demographics_logistic"]["test"]
    full = primary["models"]["structured_logistic"]["test"]
    validation = primary["models"]["structured_logistic"]["validation"]
    all_rows, comparison, timing = [], [], []
    names = {"complaint_count":"Past-year complaint count", "complaint_growth":"Recent complaint growth", "demographics_logistic":"Vehicle/system/age + past-recall history", "structured_logistic":"Same logistic model + complaint statistics", "structured_boosting":"Boosting + complaint statistics/history"}
    for name in result["config"]["models"]:
        m = primary["models"][name]["test"]
        comparison.append(f"| {names[name]} | {m['average_precision']:.2%} | {m['precision_at_20']:.2%} | {m['campaigns_caught']}/{m['distinct_positive_campaigns']} |")
    for scenario,s in result["scenarios"].items():
        for name,parts in s["models"].items():
            for partition,m in parts.items():
                all_rows.append({"scenario":scenario,"model":name,"partition":partition,**m})
        b=s["models"]["demographics_logistic"]["test"]
        f=s["models"]["structured_logistic"]["test"]
        delta=s["matched_logistic_ablation"]
        ci=delta["percentile_95_interval"]
        label={"received_added_proxy":"Received/added proxy","exclude_recall_mentions":"Exclude recall mentions","exclude_mentions_and_lag90":"Also delay availability 90 days"}[scenario]
        timing.append(f"| {label} | {b['precision_at_20']:.2%} | {f['precision_at_20']:.2%} | {b['average_precision']:.2%} → {f['average_precision']:.2%} | [{ci[0]*100:+.2f}, {ci[1]*100:+.2f}] pp |")
    columns=list(dict.fromkeys(key for row in all_rows for key in row))
    with (OUTPUT / "model_comparison.csv").open("w") as f:
        writer=csv.DictWriter(f,fieldnames=columns,lineterminator="\n")
        writer.writeheader()
        writer.writerows(all_rows)
    text=f'''# Exploratory follow-up: predict the next component recall campaign

December 17, 2026. **$0 additional cloud spend.** This follow-up was defined after inspecting the weaker first-recall results. It is exploratory development evidence, not a fresh confirmation test. Preserve and read docs/recall-signal-findings.md alongside it.

## Decision

**Predicting the next campaign looks more promising than restricting the task to the first ever component recall, especially for incremental value from complaint statistics.** It supports continuing with a small local research prototype. It does not yet justify a confident AI-recall prediction claim or building the complete AWS pipeline.

The logistic model with complaints was selected using the 2020 validation period under this new outcome; no new hyperparameter search was performed. In 2022–2023 screening, it generated **{full['true_positive_group_alerts']}/{full['alerts']} positive group alerts ({full['precision_at_20']:.1%})**, compared with **{base['true_positive_group_alerts']}/{base['alerts']} ({base['precision_at_20']:.1%})** for the same model using vehicle/system/age and past-recall history without complaint statistics. This is roughly 3.2 versus 1.6 positive group alerts among 20 monthly reviews. The random within-month expectation is about {full['random_expected_precision_at_20']:.1%}, or 0.43 out of 20.

However, the complaint model catches only **{full['campaigns_caught']} of {full['distinct_positive_campaigns']} distinct campaign IDs**, versus {base['campaigns_caught']} for the reference. Repeated alerts and multiple vehicle groups can refer to the same campaign. The gain is not 38 additional independent recalls.

**The operational result is unstable across years.** This selected model had **{validation['true_positive_group_alerts']}/{validation['alerts']} correct top-20 group alerts in the 2020 validation year**. Its alert precision was {primary['selected_by_test_year']['2022']['selected']['precision_at_20']:.1%} in 2022 and {primary['selected_by_test_year']['2023']['selected']['precision_at_20']:.1%} in 2023. The combined 16.0% therefore does not establish reliable performance each year. Model selection used average precision across thresholds, not success specifically in the top 20; the operational objective needs to be fixed before any new final evaluation.

## What changed and what stayed fixed

Use the same nine makes, 36 model names, eight exact broad component roots, age limit, complaint-observed population, 365-day horizon, fixed model families and calendar splits. Keep groups after an earlier recall. At each anchor, the target is the earliest subsequent newly reported campaign for that vehicle/system, within 365 days. Simultaneous reports retain all campaign IDs; later campaigns in the same horizon are not automatically counted as the next event.

Consolidate each campaign to its earliest report date in the acquired scoped records. Add the number of past reporting occasions, past-year reporting occasions and time since the latest report to both the identity/age reference and structured models. Simultaneous campaign IDs count as one occasion for these history proxies. All history features use dates at or before the forecast. This provides a stronger reference than omitting existing recall history.

There are {primary['cohort']['train']['rows']:,} training examples spanning {primary['cohort']['train']['distinct_positive_campaigns']} positive campaign IDs, {primary['cohort']['validation']['rows']:,} validation examples spanning {primary['cohort']['validation']['distinct_positive_campaigns']} campaign IDs, and **{full['rows']:,} screening examples spanning {full['distinct_positive_campaigns']} positive campaign IDs**. Screening prevalence is {full['prevalence']:.2%}. Those are overlapping monthly examples, not independent recall events. No campaign IDs are shared between positive development and screening outcomes in this implementation, although related defects can cross campaigns.

## Results on the same next-campaign screening cohort

Average precision is a ranking metric, not classification accuracy. All methods use 20 group alerts per month. The history-only reference includes the vehicle make, model, component group and age as well as past-recall proxies.

| Method | Average precision | Precision at 20 per month | Distinct campaigns caught |
| --- | ---: | ---: | ---: |
{chr(10).join(comparison)}

The selected logistic model gains about {(full['average_precision']/base['average_precision']-1):.1%} relative average precision over its matched reference in this primary follow-up. This is an exploratory point estimate. The growth ranking catches more distinct campaigns than the selected model, so a recommendation depends on whether the analyst values repeat group-level hits or wider campaign coverage. Do not present the selected model as uniformly superior.

## Timing checks and uncertainty

| Complaint rule | Reference alert precision | With complaints | Reference AP → with complaints AP | Approximate 95% interval for AP gain |
| --- | ---: | ---: | --- | --- |
{chr(10).join(timing)}

There is still a positive point estimate after removing recall mentions and adding a 90-day delay, but it is smaller. **Every matched AP-gain interval includes zero.** The intervals use 200 paired vehicle-model-family cluster replicates with fixed predictions; shared or related campaigns across families remain dependent. These are approximate descriptive intervals, not proof of significance. The altered timing rules also change cohort membership, so cross-scenario differences are not a paired causal estimate.

The selected model's primary median first-alert lead time is {full['median_first_alert_lead_days_caught_campaigns']:.0f} days among only {full['campaigns_caught']} caught campaigns. That small, selected subset is not evidence that most recalls can be warned about that early. Predicted probabilities have not been calibrated; treat outputs as experimental rankings.

## What we can responsibly say

The data contains advance histories and some ability to rank future campaign reports above random selection. The original first-ever component outcome has weak incremental complaint value. The more practical next-campaign outcome has a more encouraging incremental point estimate, even after adding past-recall history to the reference, but its alert performance varies sharply across years. That is enough to justify another bounded local experiment, not enough to promise a reliable deployed recall-risk model.

No text model or Bedrock extraction was tested. We cannot claim that AI improves prediction, nor that an individual complainant's failure caused or matched the eventual recalled defect. Broad group labels can combine different parts, trims, regions and build ranges. Current snapshots can revise historical narratives and recall scope, so all results remain approximate retrospective reconstructions.

## Next action before AWS spending

Freeze a revised next-campaign objective, including whether campaign coverage or group-alert precision is primary. Review a small outcome/variant sample, then try conventional text features locally on a coherent development cohort. This tests whether failure descriptions add information before spending on an LLM. Reserve new, chronologically separated 2025 anchors with complete follow-up and a delay buffer; do not retune on the already inspected 2022–2023 periods or their overlapping 2024 outcomes.

If the new text experiment and fresh evaluation support the target, proceed to the budgeted Bedrock comparison and small AWS demonstration. If not, revise the outcome or describe the project as exploratory risk prioritization. AWS remains the destination; the $15 allowance is untouched.

## Reproduction

After the main screen has acquired its public inputs, run `.venv/bin/python scripts/assess_next_campaign.py` and `.venv/bin/python scripts/write_next_campaign_report.py`. The follow-up uses the same pinned local dependencies. Its protocol is docs/next-campaign-protocol.md. Detailed rows remain in ignored data/processed/next_campaign/. Aggregate results, comparison CSV and the target-comparison chart are under reports/feasibility/next_campaign/.

Eight unit checks cover temporal windows, follow-up censoring, prior-recall exclusions, next-event ordering, past-only history and distinct-campaign counting. No paid cloud services were used.
'''
    (ROOT / "docs/next-campaign-findings.md").write_text(text)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size":10,"axes.spines.top":False,"axes.spines.right":False})
    fig,axes=plt.subplots(1,2,figsize=(11,4.9),constrained_layout=True)
    x=np.arange(3)
    scenario_names=[s["name"] for s in result["config"]["scenarios"]]
    for offset,model,label,color in [(-0.18,"demographics_logistic","Vehicle/system/age + recall history","#657C90"),(0.18,"structured_logistic","Also add complaint statistics","#268479")]:
        values=[result["scenarios"][n]["models"][model]["test"]["precision_at_20"] for n in scenario_names]
        bars=axes[0].bar(x+offset,values,width=.36,label=label,color=color)
        for bar,value in zip(bars,values):
            axes[0].annotate(f"{value:.1%}",(bar.get_x()+bar.get_width()/2,value),ha="center",xytext=(0,4),textcoords="offset points",fontsize=9)
    axes[0].set_xticks(x,["Date proxy","No recall\nmentions","No mentions\n+ 90-day lag"])
    axes[0].set_ylim(0,.23)
    axes[0].yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1))
    axes[0].set_title("Next campaign: precision at 20 monthly alerts")
    axes[0].legend(frameon=False,fontsize=8,loc="upper right")
    model_names=["complaint_growth","demographics_logistic","structured_logistic"]
    counts=[primary["models"][n]["test"]["campaigns_caught"] for n in model_names]
    bars=axes[1].bar(range(3),counts,color=["#93A4B0","#657C90","#268479"])
    for bar,value in zip(bars,counts):
        axes[1].annotate(f"{value}/110",(bar.get_x()+bar.get_width()/2,value),ha="center",xytext=(0,4),textcoords="offset points")
    axes[1].set_xticks(range(3),["Complaint\ngrowth","Vehicle/history\nreference","+ Complaint\nstatistics"])
    axes[1].set_ylim(0,max(counts)*1.3)
    axes[1].set_title("Distinct campaigns caught in primary follow-up")
    fig.suptitle("Exploratory next-campaign screen — higher alert precision, limited coverage",fontsize=13)
    fig.supxlabel("2022–2023 screening. Follow-up defined after first-recall results; repeated group alerts are not independent campaigns.",fontsize=8)
    fig.savefig(OUTPUT / "target-comparison.png",dpi=180)
    plt.close(fig)
    print(ROOT / "docs/next-campaign-findings.md")


if __name__ == "__main__":
    main()
