#!/usr/bin/env python3
"""Summarize the completed feasibility screen without refitting models."""

import datetime as dt
import json

import numpy as np
import pandas as pd

import assess_recall_signal as study


def main():
    result = json.loads((study.OUTPUT / "results.json").read_text())
    diagnostics = {"logistic_ablation": {}, "test_distribution": {}}
    for scenario in study.CONFIG["scenarios"]:
        name = scenario["name"]
        frame = pd.read_csv(study.CACHE / f"predictions-{name}.csv", keep_default_na=False)
        diagnostics["logistic_ablation"][name] = study.paired_bootstrap(frame, frame.structured_logistic, frame.demographics_logistic)
        expected = result["scenarios"][name]["cohort"]["test"]
        assert len(frame) == expected["rows"]
        assert int(frame.y.sum()) == expected["positive_rows"]
        assert len(study.campaigns_in(frame)) == expected["distinct_positive_campaigns"]
        assert (frame.anchor < frame.recall_date).all()
        positives = frame.loc[frame.y == 1]
        counts = positives.groupby("campaign").size().sort_values(ascending=False)
        by_root = []
        for root, group in frame.groupby("root"):
            by_root.append({"component": root, "rows": len(group), "positive_rows": int(group.y.sum()), "prevalence": float(group.y.mean()), "distinct_positive_campaigns": len(study.campaigns_in(group))})
        diagnostics["test_distribution"][name] = {
            "vehicle_model_families": frame.family.nunique(),
            "distinct_positive_vehicle_component_groups": len(positives[["entity", "root"]].drop_duplicates()),
            "largest_campaign_share_of_positive_rows": float(counts.iloc[0] / len(positives)),
            "five_largest_campaigns_share_of_positive_rows": float(counts.head(5).sum() / len(positives)),
            "median_component_complaint365_positive": float(positives.raw_n365.median()),
            "median_component_complaint365_negative": float(frame.loc[frame.y == 0].raw_n365.median()),
            "component_breakdown": by_root,
        }
    # A balanced, local set for qualitative inspection. Broad group matching is
    # not independent defect-level or human gold-standard validation.
    complaints, events, _, _ = study.load_inputs()
    first = study.first_events(events)
    examples = []
    for root in study.CONFIG["components"]:
        candidates = []
        for (entity, component), (reported, campaigns) in first.items():
            if component != root or not dt.date(2016,1,1).toordinal() <= reported <= dt.date(2019,12,31).toordinal():
                continue
            available = complaints.loc[(complaints.entity == entity) & (complaints.root == root) & (~complaints.mentions_recall) & (complaints.available >= reported - 365) & (complaints.available <= reported - 90)]
            if available.empty:
                continue
            complaint = available.sort_values("available").iloc[-1]
            event = events.loc[(events.entity == entity) & (events.root == root) & (events.reported == reported)].iloc[0]
            candidates.append({"entity": entity, "root": root, "campaign": campaigns, "odi": complaint.odi, "available": int(complaint.available), "reported": reported, "lead_days": reported - int(complaint.available), "complaint": complaint.narrative, "recall_summary": event.summary, "review_status": "Requires independent human review"})
        if candidates:
            rows = pd.DataFrame(candidates).sample(min(3,len(candidates)), random_state=study.CONFIG["seed"])
            examples.extend(rows.to_dict("records"))
    pd.DataFrame(examples).to_csv(study.CACHE / "first_recall_qualitative_review.csv", index=False)
    diagnostics["qualitative_review_examples"] = len(examples)
    diagnostics["qualitative_review_limitation"] = "Broad exact component-root matching; no independently labeled defect-level match accuracy has been established."
    (study.OUTPUT / "diagnostics.json").write_text(json.dumps(diagnostics, indent=2, default=study.json_default) + "\n")
    print(json.dumps({"logistic_ablation": diagnostics["logistic_ablation"], "qualitative_review_examples": len(examples)}, indent=2))


if __name__ == "__main__":
    main()
