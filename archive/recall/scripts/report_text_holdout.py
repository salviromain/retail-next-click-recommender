#!/usr/bin/env python3
"""Summarize the locked text-feature test, without selecting new models."""

import csv
import datetime as dt
import json
from pathlib import Path

import numpy as np

import test_local_text as experiment

ROOT=experiment.ROOT
OUT=experiment.OUT


def main():
    selection=json.loads((OUT/"selection.json").read_text())
    result=json.loads((OUT/"holdout-results.json").read_text())
    names={selection["selected_baseline"]:"Selected strongest non-text reference",selection["selected_structured_logistic"]:"Selected structured logistic reference",selection["selected_text"]:"Selected structured + TF-IDF text"}
    # If the best overall reference is logistic, it is the same saved model.
    names[selection["selected_baseline"]]="Selected strongest non-text reference"
    table=[]
    rows=[]
    for name,m in result["models"].items():
        table.append(f"| {names[name]} ({name}) | {m['true_positive_group_alerts']}/{m['alerts']} ({m['precision_at_20']:.1%}) | {m['campaigns_caught']}/{m['distinct_positive_campaigns']} | {m['average_precision']:.2%} |")
        rows.append({"model":name,**m})
    columns=list(dict.fromkeys(key for row in rows for key in row))
    with (OUT/"holdout-comparison.csv").open("w") as f:
        writer=csv.DictWriter(f,fieldnames=columns,lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    development=[]
    for name,spec in selection["candidates"].items():
        m=spec["validation"]
        development.append(f"| {name} | {m['campaigns_caught']} | {m['precision_at_20']:.1%} | {m['average_precision']:.2%} |")
    blocks=[]
    for period,models in result["blocks"].items():
        for name,m in models.items():
            blocks.append(f"| {period} | {name} | {m['true_positive_group_alerts']}/{m['alerts']} | {m['campaigns_caught']}/{m['distinct_positive_campaigns']} | {m['average_precision']:.2%} |")
    base=result["models"][selection["selected_baseline"]]
    text=result["models"][selection["selected_text"]]
    promising=result["decision"]["meets_promising_candidate_rule"]
    stronger=result["decision"]["meets_stronger_interval_rule"]
    if stronger:
        verdict="The selected text model meets the frozen promising-candidate criteria and the descriptive campaign-interval criterion. This supports a small next research step, with the narrow-cohort and historical-snapshot caveats below."
        recommendation="Proceed cautiously to an independently evaluated extraction pilot or another reserved temporal evaluation. A small Bedrock pilot could be considered within the existing $15 allocation only after reviewing these results and actual costs. No AWS resources have been launched by this test."
    elif promising:
        verdict="The selected text model meets the frozen promising-candidate criteria, but uncertainty does not meet the stronger evidence criterion. Text is a candidate for further study; a reliable incremental benefit has not been established."
        recommendation="Keep the work local until further validation addresses uncertainty and campaign support. Do not build the full AWS pipeline or claim that an LLM improves recall forecasting based on this one short test."
    else:
        verdict="The selected text model does not meet the frozen promising-candidate criteria. This fresh test does not establish that adding conventional text features makes the recall-forecasting project worth further paid development."
        recommendation="Keep the AWS budget untouched. I would pause this version of the recall-prediction project and reconsider its outcome, cohort or intended use before more modeling. A descriptive complaint-trend tool could still be useful, but it is a different claim. This test does not prove that every possible text method or LLM must fail."
    cap=result["paired_campaign_recall_difference"]
    ap=result["paired_ap_difference"]
    relative=result["decision"]["relative_average_precision_gain"]
    interval=cap["interval"]
    ci=f"[{interval[0]*100:+.1f}, {interval[1]*100:+.1f}] percentage points" if interval else "unavailable"
    report=f'''# Does complaint text help on a fresh holdout?

Local TF-IDF experiment completed after freezing the protocol and selected artifacts. **AWS calls: none. Additional AWS spend: $0.**

## Decision

**{verdict}**

At the fixed 20-group-per-month review budget, the selected non-text reference caught **{base['campaigns_caught']} distinct campaigns**, and the selected text model caught **{text['campaigns_caught']}**. Group-alert precision was **{base['precision_at_20']:.1%} versus {text['precision_at_20']:.1%}**, respectively. The relative average-precision difference was **{relative:+.1%}**. These are rankings and alert outcomes, not individual-vehicle failure probabilities.

## What made this a fresh comparison

The previous screening inspected 2022–2023 forecasts and outcomes through 2024. This experiment uses **January–August 2025 forecast anchors**, which had not been scored or used to choose the models. Each has a full 365-day outcome window plus a 90-day ingestion buffer in the saved December 16, 2026 recall snapshot.

Train on January 2016–September 2021, choose models on January–September 2023, then refit selected models using January 2016–September 2023. Training labels plus the delay buffer mature before validation; refit labels plus that buffer mature before the holdout begins. The model-selection artifacts were frozen at {selection['frozen_at_utc']}; holdout evaluation ran at {result['evaluated_at_utc']}.

Protocol configuration hash: {selection['config_sha256']}. The saved selection manifest and locally retained artifact hashes are checked by the evaluate command. The holdout was not used to choose a new model or revise the grid. Further development would consume this holdout as development evidence; it cannot be reused as an untouched final test.

This is fresh **prediction performance**, not a prospective trial. Current complaint/recall snapshots may contain revisions, and some future recall records were already present in the previously acquired database. Earlier aggregate access to those records was not an inspection of this period's forecast metrics.

## Data and features

The predefined scope remains nine makes, 36 familiar models, eight exact component roots, model years 2000–2024 and vehicle age at most 15. The outcome is the next newly reported component campaign in 365 days, including groups with prior recalls. The cohort requires a prior vehicle complaint and generates all eligible systems, including zero-complaint systems.

Exclude complaints whose narrative mentions the word prefix recall. Use max(received, file-added) plus 90 days as the availability proxy. The same trailing 365-day membership supplies numeric counts and text; tests assert matching counts and forbid future complaints. 2026 narratives are excluded from the 2025 predictors.

The non-text statistical models use vehicle/system/age, complaint trends, structured safety-event fields and known past-recall reporting history. Count/growth rankings are also eligible reference methods. Text adds TF-IDF word unigrams/bigrams, fitted on unique contributing training complaints and refitted only on eligible pre-holdout complaints. There are {selection['vocabulary']['vocabulary_terms']:,} refit terms from {selection['vocabulary']['fit_unique_complaints']:,} unique complaints. The latest vocabulary-fit availability date is {dt.date.fromordinal(selection['vocabulary']['fit_available_date_max']).isoformat()}.

Fixed rules mask predefined make/model names, campaign IDs, URLs, long identifiers and standalone numbers while preserving failure language and negation. Text vectors are summed over the exact same-system window and L2-normalized. Missing same-system text produces a zero vector. No pretrained model, embeddings, external corpus or LLM is used.

## Frozen selection and final results

Select within text and non-text classes by distinct campaigns caught at 20 alerts per month on validation, breaking ties by average precision then alert precision. Six non-text candidates and six text candidates were allowed. The held-out comparison contains only the selected best non-text model, selected structured logistic reference and selected text model; duplicate references are shown once.

The holdout contains **{result['holdout_rows']:,} vehicle/system/month rows**, **{result['holdout_months']} months**, and positive prevalence **{result['positive_prevalence']:.2%}**. All compared models score the same rows. Average precision (AP) is a ranking metric, not classification accuracy. Distinct campaign counts are administrative IDs; related campaigns are not necessarily independent defects.

| Frozen model | Positive group alerts | Distinct campaigns caught | AP |
| --- | ---: | ---: | ---: |
{chr(10).join(table)}

Repeated successful alerts can represent the same campaign. Precision and campaign coverage answer different questions. The selected model cannot be replaced after seeing these numbers by whichever unselected candidate would score better. Existing prior-period results are not this holdout's benchmark.

![Frozen non-text and text comparison](../reports/text_holdout/holdout-comparison.png)

## Stability and uncertainty

| Holdout block | Model | Positive group alerts | Campaigns caught | AP |
| --- | --- | ---: | ---: | ---: |
{chr(10).join(blocks)}

The paired descriptive campaign-recall difference interval is **{ci}**. It resamples administrative campaigns conditional on the frozen alert sets; related campaigns can violate independence. The approximate vehicle-family bootstrap AP-difference interval is [{ap['percentile_95_interval'][0]*100:+.2f}, {ap['percentile_95_interval'][1]*100:+.2f}] percentage points. It preserves repeated rows within a family but does not eliminate cross-family campaign dependence. These intervals and half-period checks are descriptive; the two time blocks have overlapping future outcome windows and are not independent replications.

The frozen promising-candidate rule required at least two extra campaigns, at least 10% relative AP gain and no more than two percentage points of alert-precision loss versus the selected best non-text reference. It {'passed' if promising else 'did not pass'}. The stronger interval rule {'passed' if stronger else 'did not pass'}. These are project decision rules, not universal statistical thresholds or business-value estimates.

## Leakage checks and limits

- Vocabulary, inverse document frequencies, category encodings and scalers are fitted using pre-holdout data only. The 90-day text availability and full outcome maturity were checked explicitly.
- Positive outcome campaign IDs shared between refit and holdout: {len(result['campaigns_shared_with_refit'])}. Identical normalized narrative hashes shared between contributing refit and holdout corpora: {result['identical_normalized_text_hashes_shared_with_refit']} out of {result['unique_holdout_normalized_texts']} unique normalized holdout texts. Common templates can match after masking; this diagnostic alone is not evidence of leakage.
- Report-date coverage was checked before evaluation. The saved archive has populated recent years/months and extends past the required delay buffer. That is not proof that every eligible recall is present.
- Current snapshots can revise historical narratives, names, dates and recall scope. A reporting lag cannot restore the original historical versions. Broad make/model/year/system groups also combine trims, build ranges and different failure mechanisms.
- Only eight forecast months and a narrow roster were evaluated. Missing model aliases, excluded engines/brakes/fuel categories and unverified vehicle-exposure denominators limit generalization.
- Predicted probabilities were not calibrated. No claim is made that an individual car will fail, a specific complaint caused a recall, or safety incidents would be prevented.

## Recommendation

{recommendation}

The original AWS goal remains possible as a technical demonstration, but predictive claims must follow these results. No paid infrastructure is necessary to preserve this experiment, its code or its findings. Your $15 additional AWS allowance remains untouched.

## Development results, shown for audit

These older validation results chose the frozen candidates. They are not fresh-test evidence.

| Candidate | Distinct campaigns caught | Alert precision | AP |
| --- | ---: | ---: | ---: |
{chr(10).join(development)}

## Files and reproduction

Protocol: docs/text-holdout-protocol.md. Fixed settings: config/text-holdout.json. Development selection, source metadata, code/config/artifact hashes and validation results: reports/text_holdout/selection.json. New-source metadata and held-out metrics: reports/text_holdout/holdout-results.json. Recent-source consistency check: reports/text_holdout/source-coverage.json. Comparison CSV and chart are in the same directory.

Scripts: test_local_text.py develop, check_holdout_sources.py, test_local_text.py evaluate, report_text_holdout.py. Local model artifacts and individual text/predictions remain ignored under data/processed/text_holdout/. The evaluate stage checks the frozen hashes and refuses a second unmarked opening; --reproduce scores the same locked artifacts without selecting another model. A clean rerun requires the local raw sources and saved fitted artifacts. The original protocol is already in Git history before holdout evaluation.
'''
    (ROOT/"docs/text-holdout-findings.md").write_text(report)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size":10,"axes.spines.top":False,"axes.spines.right":False})
    model_names=list(result["models"])
    labels=[("Non-text\nreference" if n==selection["selected_baseline"] else "With TF-IDF\ntext" if n==selection["selected_text"] else "Structured\nlogistic") for n in model_names]
    colors=["#268479" if n==selection["selected_text"] else "#657C90" for n in model_names]
    fig,axes=plt.subplots(1,3,figsize=(12,4.3),constrained_layout=True)
    for ax,metric,title in [(axes[0],"campaigns_caught","Distinct campaigns caught"),(axes[1],"precision_at_20","Precision at 20 monthly alerts"),(axes[2],"average_precision","Ranking quality: average precision")]:
        values=[result["models"][n][metric] for n in model_names]
        bars=ax.bar(range(len(values)),values,color=colors)
        for bar,value in zip(bars,values):
            label=f"{value:d}" if metric=="campaigns_caught" else f"{value:.1%}"
            ax.annotate(label,(bar.get_x()+bar.get_width()/2,value),ha="center",xytext=(0,4),textcoords="offset points")
        ax.set_xticks(range(len(values)),labels,fontsize=8)
        ax.set_ylim(0,max(max(values)*1.3,1 if metric=="campaigns_caught" else .01))
        ax.set_title(title,fontsize=10)
        if metric!="campaigns_caught":
            ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1))
    fig.suptitle("Locked January–August 2025 holdout — local text test, $0 AWS",fontsize=13)
    fig.supxlabel("Recall-mention complaints excluded; 90-day availability lag. AP is not accuracy. Frozen development selections.",fontsize=8)
    fig.savefig(OUT/"holdout-comparison.png",dpi=180)
    plt.close(fig)
    print(ROOT/"docs/text-holdout-findings.md")


if __name__=="__main__":
    main()
