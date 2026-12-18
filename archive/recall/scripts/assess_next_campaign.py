#!/usr/bin/env python3
"""Exploratory follow-up: next component campaign, with history-only controls."""

import datetime as dt
import json

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from threadpoolctl import threadpool_limits

import assess_recall_signal as study

HISTORY = ["past_campaign_count", "past_campaign365", "days_since_past_campaign"]


def label_next_campaign(panel, events):
    # Campaign scope can be revised; these are current-record report dates.
    campaign_start = events.groupby("campaign").reported.min()
    normalized = events.copy()
    normalized["reported"] = normalized.campaign.map(campaign_start)
    groups = {}
    for key, group in normalized.groupby(["entity", "root"]):
        dates, campaigns = [], []
        for date, rows in group.groupby("reported", sort=True):
            dates.append(int(date))
            campaigns.append("|".join(sorted(rows.campaign.unique())))
        groups[key] = (np.array(dates, dtype=int), campaigns)
    dates_next = np.full(len(panel), 10**9)
    campaign_next = np.full(len(panel), "", dtype=object)
    past_count = np.zeros(len(panel))
    past365 = np.zeros(len(panel))
    since = np.full(len(panel), 5000.0)
    for key, indexes in panel.groupby(["entity", "root"], sort=True).indices.items():
        dates, campaigns = groups.get(key, (np.array([],dtype=int), []))
        anchors = panel.anchor.to_numpy()[indexes]
        right = np.searchsorted(dates, anchors, side="right")
        past_count[indexes] = right
        past365[indexes] = right - np.searchsorted(dates, anchors - 365, side="right")
        has_future = right < len(dates)
        if has_future.any():
            dates_next[indexes[has_future]] = dates[right[has_future]]
            campaign_next[indexes[has_future]] = [campaigns[i] for i in right[has_future]]
        has_past = right > 0
        if has_past.any():
            since[indexes[has_past]] = np.minimum(anchors[has_past] - dates[right[has_past] - 1], 5000)
            assert np.all(dates[right[has_past] - 1] <= anchors[has_past])
    panel = panel.copy()
    panel["recall_date"] = dates_next
    panel["campaign"] = campaign_next
    panel["y"] = ((dates_next > panel.anchor.to_numpy()) & (dates_next <= panel.anchor.to_numpy() + study.CONFIG["horizon_days"])).astype(int)
    panel["past_campaign_count"] = np.log1p(past_count)
    panel["past_campaign365"] = np.log1p(past365)
    panel["days_since_past_campaign"] = np.log1p(since)
    assert np.all(panel.anchor < panel.recall_date)
    return panel


def main():
    complaints, events, audits, sources = study.load_inputs()
    study.CACHE = study.CACHE / "next_campaign"
    study.OUTPUT = study.OUTPUT / "next_campaign"
    study.CACHE.mkdir(exist_ok=True)
    study.OUTPUT.mkdir(exist_ok=True)
    study.NUM = study.NUM + HISTORY
    original_model_for = study.model_for

    def model_for(name):
        if name == "demographics_logistic":
            transform = ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore"), study.CAT), ("num", StandardScaler(), ["age"] + HISTORY)])
            return make_pipeline(transform, LogisticRegression(C=1.0, max_iter=1000))
        return original_model_for(name)

    study.model_for = model_for
    result = {
        "study_date":dt.datetime.now(dt.timezone.utc).isoformat(),
        "purpose":"Post-screen exploratory next-campaign analysis; primary first-recall results already inspected.",
        "target":"Next newly reported component campaign within 365 days, including previously recalled groups",
        "reference_features":study.CAT + ["age"] + HISTORY,
        "history_caution":"Past campaign count uses distinct report dates; simultaneous campaign IDs are bundled as one reporting occasion.",
        "config":study.CONFIG, "sources":sources, "input_audits":audits,
        "scenarios":{}, "aws_spend_usd":0.0,
    }
    chosen=None
    for scenario in study.CONFIG["scenarios"]:
        print(f"Next-campaign panel: {scenario['name']}",flush=True)
        panel, counts = study.build_panel(complaints, {}, scenario)
        panel = label_next_campaign(panel, events)
        print(f"Rows {len(panel)}; positives {panel.y.sum()}",flush=True)
        with threadpool_limits(limits=2):
            s,chosen = study.run_models(panel, scenario["name"],chosen)
            test=panel.loc[panel.year.isin(study.CONFIG["test_years"])]
            predictions=pd.read_csv(study.CACHE / f"predictions-{scenario['name']}.csv",keep_default_na=False)
            s["matched_logistic_ablation"] = study.paired_bootstrap(test,predictions.structured_logistic,predictions.demographics_logistic)
        s["exclusions"]=counts
        result["scenarios"][scenario["name"]]=s
        result["selected_model"]=chosen
        (study.OUTPUT / "results.json").write_text(json.dumps(result,indent=2,default=study.json_default)+"\n")
    print(f"Saved {study.OUTPUT / 'results.json'}",flush=True)


if __name__ == "__main__":
    main()
