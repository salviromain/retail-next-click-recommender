#!/usr/bin/env python3
"""Run the predefined local, retrospective NHTSA feasibility screen.

No AWS calls. Requires the four local archives described in the protocol.
Individual narratives and prediction rows stay in ignored data/processed/.
"""

import argparse
from collections import Counter, defaultdict
import datetime as dt
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import pickle
import platform
import re

os.environ.setdefault("MPLCONFIGDIR", str(Path(__file__).resolve().parents[1] / ".mplconfig"))
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler
from threadpoolctl import threadpool_limits

from verify_nhtsa import base_stats, download, fields, records


ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data/processed"
OUTPUT = ROOT / "reports/feasibility"
CONFIG = json.loads((ROOT / "config/feasibility.json").read_text())
FILES = ["COMPLAINTS_RECEIVED_2015-2019.zip", "COMPLAINTS_RECEIVED_2020-2024.zip", "FLAT_RCL_PRE_2010.zip", "FLAT_RCL_POST_2010.zip"]
CAT = ["make", "model", "root"]
NUM = ["age", "vehicle_n365", "n30", "n90", "n365", "previous90", "growth", "crash365", "fire365", "injury365", "fatal365", "days_since_last"]
COUNT_COLUMNS = ["vehicle_n365", "n30", "n90", "n365", "previous90", "crash365", "fire365", "injury365", "fatal365"]


@lru_cache(maxsize=20000)
def ordinal(value):
    if len(value) != 8 or not value.isdigit():
        return None
    try:
        return dt.date(int(value[:4]), int(value[4:6]), int(value[6:8])).toordinal()
    except ValueError:
        return None


def textkey(value):
    return " ".join(value.upper().split())


def vehicle(row):
    make, model, year = textkey(row["MAKETXT"]), textkey(row["MODELTXT"]), row["YEARTXT"]
    if model not in CONFIG["vehicle_models"].get(make, ()) or not year.isdigit():
        return None
    year = int(year)
    if not CONFIG["minimum_model_year"] <= year <= CONFIG["maximum_model_year"]:
        return None
    return f"{make}|{model}|{year}"


def count_positive(value):
    try:
        return int(float(value)) > 0
    except ValueError:
        return False


def load_inputs():
    CACHE.mkdir(parents=True, exist_ok=True)
    signature = hashlib.sha256((ROOT / "config/feasibility.json").read_bytes())
    signature.update(Path(__file__).read_bytes())
    sources = {}
    for name in FILES:
        path = ROOT / "data/raw" / name
        digest = hashlib.sha256()
        with path.open("rb") as f:
            while chunk := f.read(1024 * 1024):
                digest.update(chunk)
        metadata = json.loads(path.with_suffix(path.suffix + ".metadata.json").read_text())
        metadata.update(sha256=digest.hexdigest(), bytes=path.stat().st_size)
        sources[name] = metadata
        signature.update(digest.digest())
    cache_path = CACHE / f"inputs-{signature.hexdigest()[:16]}.pickle"
    if cache_path.exists():
        with cache_path.open("rb") as f:
            return (*pickle.load(f), sources)
    complaint_rows, recall_rows, audits = [], [], {}
    complaint_names = fields(ROOT / "data/raw/CMPL.txt")
    recall_names = fields(ROOT / "data/raw/RCL.txt")
    for name in FILES:
        print(f"Parsing {name}", flush=True)
        stats = base_stats()
        is_complaint = name.startswith("COMPLAINTS")
        names = complaint_names if is_complaint else recall_names
        for row in records(ROOT / "data/raw" / name, names, stats):
            if row["PROD_TYPE" if is_complaint else "RCLTYPECD"].upper() != "V":
                continue
            key = vehicle(row)
            if key is None:
                continue
            stats["in_vehicle_roster_rows"] += 1
            root = textkey(row["COMPDESC" if is_complaint else "COMPNAME"].split(":", 1)[0])
            if is_complaint:
                received, added = ordinal(row["LDATE"]), ordinal(row["DATEA"])
                if received is None or added is None or "\ufffd" in row["CDESCR"]:
                    stats["excluded_date_or_encoding_rows"] += 1
                    continue
                complaint_rows.append((key, root, row["ODINO"], max(received, added), row["CRASH"] == "Y", row["FIRE"] == "Y", count_positive(row["INJURED"]), count_positive(row["DEATHS"]), bool(re.search(r"\brecall", row["CDESCR"], re.I)), row["CDESCR"]))
            elif root in CONFIG["components"]:
                reported = ordinal(row["RCDATE"])
                added = ordinal(row["DATEA"])
                if reported is None:
                    stats["excluded_invalid_report_dates"] += 1
                    continue
                recall_rows.append((key, root, row["CAMPNO"], reported, added, row["COMPNAME"], row["DESC_DEFECT"]))
        if stats["malformed_rows"]:
            raise ValueError(f"Schema mismatch: {name}: {stats['field_counts']}")
        audits[name] = dict(stats)
    complaints = pd.DataFrame(complaint_rows, columns=["entity", "root", "odi", "available", "crash", "fire", "injury", "fatal", "mentions_recall", "narrative"])
    raw_count = len(complaints)
    # Conservative within-snapshot consolidation; do not double-count subcomponents.
    complaints = complaints.groupby(["entity", "root", "odi"], as_index=False, sort=True).agg({"available":"max", "crash":"max", "fire":"max", "injury":"max", "fatal":"max", "mentions_recall":"max", "narrative":"first"})
    events = pd.DataFrame(recall_rows, columns=["entity", "root", "campaign", "reported", "added", "full_component", "summary"])
    events = events.groupby(["entity", "root", "campaign"], as_index=False, sort=True).agg({"reported":"min", "added":"max", "full_component":"first", "summary":"first"})
    audits["scope"] = {
        "raw_complaint_rows": raw_count,
        "deduplicated_complaint_component_assignments": len(complaints),
        "distinct_complaint_ids": complaints.odi.nunique(),
        "distinct_complaint_vehicle_keys": complaints.entity.nunique(),
        "assignments_in_eight_component_roots": int(complaints.root.isin(CONFIG["components"]).sum()),
        "complaint_ids_with_recall_mentions": complaints.loc[complaints.mentions_recall, "odi"].nunique(),
        "distinct_scoped_recall_campaigns_all_dates": events.campaign.nunique(),
        "vehicle_component_campaign_events": len(events),
    }
    with cache_path.open("wb") as f:
        pickle.dump((complaints, events, audits), f)
    return complaints, events, audits, sources


def first_events(events):
    result = {}
    for key, group in events.groupby(["entity", "root"], sort=True):
        first = int(group.reported.min())
        campaigns = "|".join(sorted(group.loc[group.reported == first, "campaign"].unique()))
        result[key] = (first, campaigns)
    return result


def rolling(dates, anchors, days, weights=None):
    """Values in (anchor-days, anchor], with dates sorted ascending."""
    right = np.searchsorted(dates, anchors, side="right")
    left = np.searchsorted(dates, anchors - days, side="right")
    if weights is None:
        return right - left
    cumulative = np.r_[0, np.cumsum(weights)]
    return cumulative[right] - cumulative[left]


def build_panel(complaints, first, scenario):
    selected = complaints.loc[~complaints.mentions_recall].copy() if scenario["exclude_recall_mentions"] else complaints.copy()
    selected["available"] += scenario["availability_lag_days"]
    vehicle_complaints = selected.groupby(["entity", "odi"], as_index=False).agg(available=("available", "max"))
    years = CONFIG["train_years"] + CONFIG["validation_years"] + CONFIG["test_years"]
    anchors = np.array([date.date().toordinal() for date in pd.date_range(f"{min(years)}-01-31", f"{max(years)}-12-31", freq="ME") if date.year in years])
    anchor_years = np.array([dt.date.fromordinal(int(a)).year for a in anchors])
    horizon = CONFIG["horizon_days"]
    cutoff = dt.date.fromisoformat(CONFIG["outcome_cutoff"]).toordinal()
    grouped = {(entity, root): group.sort_values(["available", "odi"]) for (entity, root), group in selected.loc[selected.root.isin(CONFIG["components"])].groupby(["entity", "root"])}
    blocks, prior_excluded, candidates = [], Counter(), Counter()
    for entity, vehicle_rows in vehicle_complaints.groupby("entity", sort=True):
        make, model, year = entity.split("|")
        year = int(year)
        dates = np.sort(vehicle_rows.available.to_numpy())
        vehicle_counts = rolling(dates, anchors, 365)
        eligible = (vehicle_counts > 0) & (anchor_years >= year) & (anchor_years - year <= CONFIG["maximum_vehicle_age_years"]) & (anchors + horizon <= cutoff)
        if not eligible.any():
            continue
        for root in CONFIG["components"]:
            event_date, campaigns = first.get((entity, root), (10**9, ""))
            keep = eligible & (anchors < event_date)
            for y in years:
                candidates[y] += int(np.sum(eligible & (anchor_years == y)))
                prior_excluded[y] += int(np.sum(eligible & (anchor_years == y) & (anchors >= event_date)))
            if not keep.any():
                continue
            t, a_years = anchors[keep], anchor_years[keep]
            rows = grouped.get((entity, root))
            if rows is None:
                component_dates = np.array([], dtype=int)
                weights = {field: np.array([], dtype=int) for field in ["crash", "fire", "injury", "fatal"]}
            else:
                component_dates = rows.available.to_numpy()
                weights = {field: rows[field].to_numpy(dtype=int) for field in ["crash", "fire", "injury", "fatal"]}
            n90 = rolling(component_dates, t, 90)
            previous90 = rolling(component_dates, t, 180) - n90
            index = np.searchsorted(component_dates, t, side="right") - 1
            days_since = np.full(len(t), 366)
            if len(component_dates):
                valid = index >= 0
                days_since[valid] = np.minimum(t[valid] - component_dates[index[valid]], 366)
                assert np.all(component_dates[index[valid]] <= t[valid])
            block = {
                "anchor": t, "year": a_years, "entity": entity,
                "family": f"{make}|{model}", "make": make, "model": model, "root": root,
                "age": a_years - year, "vehicle_n365": vehicle_counts[keep],
                "n30": rolling(component_dates, t, 30), "n90": n90,
                "n365": rolling(component_dates, t, 365), "previous90": previous90,
                "growth": np.log1p(n90) - np.log1p(previous90),
                "days_since_last": days_since,
                "y": (t < event_date) & (event_date <= t + horizon),
                "campaign": campaigns, "recall_date": event_date,
            }
            for field in weights:
                block[field + "365"] = rolling(component_dates, t, 365, weights[field])
            blocks.append(pd.DataFrame(block))
    panel = pd.concat(blocks, ignore_index=True).sort_values(["anchor", "entity", "root"], kind="stable").reset_index(drop=True)
    for field in COUNT_COLUMNS:
        panel["raw_" + field] = panel[field]
        panel[field] = np.log1p(panel[field])
    panel["y"] = panel.y.astype(int)
    panel["tie"] = pd.util.hash_pandas_object(panel[["anchor", "entity", "root"]], index=False).to_numpy()
    assert not panel.duplicated(["anchor", "entity", "root"]).any()
    assert np.all(panel.anchor.to_numpy() + horizon <= cutoff)
    assert np.all(panel.anchor < panel.recall_date)
    return panel, {"candidate_rows_before_prior_recall_exclusions": dict(candidates), "excluded_prior_recall_rows": dict(prior_excluded)}


def campaigns_in(frame):
    values = set()
    for value in frame.loc[frame.y == 1, "campaign"].unique():
        values.update(value.split("|"))
    values.discard("")
    return values


def top_alerts(frame, scores, k):
    ranked = frame.assign(score=np.asarray(scores)).sort_values(["anchor", "score", "tie"], ascending=[True, False, True], kind="stable")
    return ranked.groupby("anchor", sort=True).head(k)


def metrics(frame, scores):
    if len(frame) == 0:
        return {"rows": 0}
    scores = np.asarray(scores)
    alerts = top_alerts(frame, scores, CONFIG["alerts_per_month"])
    campaigns = campaigns_in(frame)
    caught = campaigns_in(alerts)
    lead = {}
    for row in alerts.loc[alerts.y == 1].itertuples():
        for campaign in row.campaign.split("|"):
            lead[campaign] = max(lead.get(campaign, 0), int(row.recall_date - row.anchor))
    null_hits = 0.0
    for _, group in frame.groupby("anchor"):
        null_hits += min(CONFIG["alerts_per_month"], len(group)) * group.y.mean()
    per_campaign = Counter()
    for row in frame.loc[frame.y == 1].itertuples():
        for c in row.campaign.split("|"):
            per_campaign[c] += 1
    return {
        "rows": len(frame), "positive_rows": int(frame.y.sum()), "prevalence": float(frame.y.mean()),
        "average_precision": float(average_precision_score(frame.y, scores)) if frame.y.sum() else None,
        "months": int(frame.anchor.nunique()), "alerts": len(alerts), "true_positive_group_alerts": int(alerts.y.sum()),
        "precision_at_20": float(alerts.y.mean()),
        "random_expected_precision_at_20": float(null_hits / len(alerts)),
        "distinct_positive_campaigns": len(campaigns), "campaigns_caught": len(caught),
        "campaign_recall_at_20": len(caught) / len(campaigns) if campaigns else None,
        "median_first_alert_lead_days_caught_campaigns": float(np.median(list(lead.values()))) if lead else None,
        "positive_groups_with_no_component_complaint365": int(((frame.y == 1) & (frame.raw_n365 == 0)).sum()),
        "largest_campaign_positive_row_share": max(per_campaign.values()) / int(frame.y.sum()) if per_campaign else None,
    }


def model_for(name):
    if name == "demographics_logistic":
        transform = ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore"), CAT), ("num", StandardScaler(), ["age"])])
        return make_pipeline(transform, LogisticRegression(C=1.0, max_iter=1000))
    if name == "structured_logistic":
        transform = ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore"), CAT), ("num", StandardScaler(), NUM)])
        return make_pipeline(transform, LogisticRegression(C=1.0, max_iter=1000))
    if name == "structured_boosting":
        transform = ColumnTransformer([("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=np.nan), CAT), ("num", "passthrough", NUM)])
        return make_pipeline(transform, HistGradientBoostingClassifier(max_iter=100, max_leaf_nodes=7, learning_rate=0.08, min_samples_leaf=50, l2_regularization=10, categorical_features=[0, 1, 2], early_stopping=False, random_state=CONFIG["seed"]))
    raise ValueError(name)


def paired_bootstrap(test, selected, baseline, samples=200):
    # Approximate uncertainty: model-family clusters preserve repeated monthly rows.
    codes, families = pd.factorize(test.family, sort=True)
    rng = np.random.default_rng(CONFIG["seed"])
    differences = []
    for _ in range(samples):
        counts = np.bincount(rng.integers(0, len(families), len(families)), minlength=len(families))
        weights = counts[codes]
        if np.sum(weights * test.y.to_numpy()) == 0:
            continue
        differences.append(average_precision_score(test.y, selected, sample_weight=weights) - average_precision_score(test.y, baseline, sample_weight=weights))
    return {
        "method": "Paired vehicle-model-family cluster bootstrap, fixed predictions, 200 replicates; campaigns spanning families remain dependent and intervals are approximate.",
        "difference_average_precision": float(average_precision_score(test.y, selected) - average_precision_score(test.y, baseline)),
        "percentile_95_interval": [float(x) for x in np.quantile(differences, [0.025, 0.975])],
    }


def signal_coverage(complaints, first):
    output = {}
    for scenario in CONFIG["scenarios"]:
        data = complaints.loc[~complaints.mentions_recall].copy() if scenario["exclude_recall_mentions"] else complaints.copy()
        data["available"] += scenario["availability_lag_days"]
        vdates = {e: np.sort(g.available.unique()) for e, g in data.groupby("entity")}
        cdates = {key: np.sort(g.available.unique()) for key, g in data.groupby(["entity", "root"])}
        events = []
        for (entity, root), (date, campaigns) in first.items():
            year = dt.date.fromordinal(date).year
            age = year - int(entity.rsplit("|", 1)[1])
            if not (2021 <= year <= 2024 and 0 <= age <= CONFIG["maximum_vehicle_age_years"]):
                continue
            v = vdates.get(entity, np.array([], dtype=int))
            c = cdates.get((entity, root), np.array([], dtype=int))
            vehicle_prior = bool(np.any((date - 365 <= v) & (v < date)))
            component_prior = bool(np.any((date - 365 <= c) & (c < date)))
            component_prior90 = bool(np.any((date - 365 <= c) & (c <= date - 90)))
            events.append({"entity": entity, "root": root, "reported": date, "campaign": campaigns, "vehicle_prior365": vehicle_prior, "component_prior365": component_prior, "component_prior_90_to_365": component_prior90})
        events = pd.DataFrame(events)
        all_campaigns, observed_campaigns = set(), set()
        for row in events.itertuples():
            all_campaigns.update(row.campaign.split("|"))
            if row.component_prior365:
                observed_campaigns.update(row.campaign.split("|"))
        output[scenario["name"]] = {
            "first_vehicle_component_events_2021_2024": len(events),
            "distinct_campaigns": len(all_campaigns),
            "events_with_vehicle_complaint_prior365": int(events.vehicle_prior365.sum()),
            "events_with_component_complaint_prior365": int(events.component_prior365.sum()),
            "events_with_component_complaint_90_to_365_days_before": int(events.component_prior_90_to_365.sum()),
            "distinct_campaigns_with_some_component_complaint_prior365": len(observed_campaigns),
        }
        events.to_csv(CACHE / f"coverage-{scenario['name']}.csv", index=False)
    return output


def run_models(panel, scenario, chosen=None):
    partitions = {"train": CONFIG["train_years"], "validation": CONFIG["validation_years"], "test": CONFIG["test_years"]}
    frames = {name: panel.loc[panel.year.isin(years)].copy() for name, years in partitions.items()}
    result = {"cohort": {name: metrics(f, np.zeros(len(f))) for name, f in frames.items()}, "models": {}}
    scores = {}
    for name in CONFIG["models"]:
        print(f"{scenario}: {name}", flush=True)
        if name == "complaint_count":
            predicted = {part: frame.raw_n365.to_numpy() for part, frame in frames.items()}
        elif name == "complaint_growth":
            predicted = {part: (frame.raw_n90.to_numpy() / (1 + frame.raw_previous90.to_numpy())) * np.log1p(frame.raw_n90.to_numpy()) for part, frame in frames.items()}
        else:
            model = model_for(name)
            model.fit(frames["train"], frames["train"].y)
            predicted = {part: model.predict_proba(frame)[:, 1] for part, frame in frames.items()}
        scores[name] = predicted
        result["models"][name] = {part: metrics(frame, predicted[part]) for part, frame in frames.items() if part != "train"}
        if name.endswith("logistic") or name.endswith("boosting"):
            result["models"][name]["test"]["brier_score"] = float(brier_score_loss(frames["test"].y, predicted["test"]))
    if chosen is None:
        chosen = max(["structured_logistic", "structured_boosting"], key=lambda n: result["models"][n]["validation"]["average_precision"])
    reference = max(["complaint_count", "complaint_growth", "demographics_logistic"], key=lambda n: result["models"][n]["validation"]["average_precision"])
    result["selected_structured_model"] = chosen
    result["best_reference_by_scenario_validation"] = reference
    test = frames["test"]
    result["paired_ap_uncertainty_vs_reference"] = paired_bootstrap(test, scores[chosen]["test"], scores[reference]["test"])
    result["selected_by_test_year"] = {}
    for year in CONFIG["test_years"]:
        mask = (test.year == year).to_numpy()
        result["selected_by_test_year"][year] = {
            "selected": metrics(test.loc[mask], scores[chosen]["test"][mask]),
            "reference": metrics(test.loc[mask], scores[reference]["test"][mask]),
        }
    train_val_campaigns = campaigns_in(frames["train"]) | campaigns_in(frames["validation"])
    result["test_campaigns_shared_with_development"] = sorted(campaigns_in(test) & train_val_campaigns)
    predictions = test[["anchor", "entity", "family", "root", "y", "campaign", "recall_date", "raw_n365"]].copy()
    for name in scores:
        predictions[name] = scores[name]["test"]
    predictions.to_csv(CACHE / f"predictions-{scenario}.csv", index=False)
    top_alerts(test, scores[chosen]["test"], CONFIG["alerts_per_month"]).to_csv(CACHE / f"alerts-{scenario}.csv", index=False)
    return result, chosen


def make_plot(results):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    fig, axes = plt.subplots(1, 3, figsize=(14, 4.9), constrained_layout=True)
    primary = results["scenarios"][CONFIG["scenarios"][0]["name"]]
    names = CONFIG["models"]
    labels = ["Complaint\ncount", "Complaint\ngrowth", "Vehicle/system\n+ age", "Structured\nlogistic", "Structured\nboosting"]
    for ax, metric, title in [(axes[0], "average_precision", "Ranking quality: average precision"), (axes[1], "precision_at_20", "Precision among 20 monthly alerts")]:
        values = [primary["models"][n]["test"][metric] for n in names]
        bars = ax.bar(np.arange(len(names)), values, color=["#93A4B0", "#93A4B0", "#657C90", "#268479", "#22608A"])
        for bar, value in zip(bars, values):
            ax.annotate(f"{value:.1%}", (bar.get_x() + bar.get_width()/2, bar.get_height()), ha="center", xytext=(0,4), textcoords="offset points", fontsize=9)
        ax.set_xticks(np.arange(len(names)), labels, fontsize=8)
        ax.set_ylim(0, min(1, max(values)*1.25 + 0.02))
        ax.set_title(title, fontsize=11)
        ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1))
        reference = primary["cohort"]["test"]["prevalence"] if metric == "average_precision" else primary["cohort"]["test"]["random_expected_precision_at_20"]
        ax.axhline(reference, color="#555555", ls="--", lw=1, label="Random reference")
        ax.legend(frameon=False, fontsize=8)
    ax = axes[2]
    scenario_names = [s["name"] for s in CONFIG["scenarios"]]
    values = []
    for offset, model, color, label in [(-0.18, "demographics_logistic", "#657C90", "Vehicle/system + age"), (0.18, "structured_logistic", "#268479", "+ complaint features")]:
        series = [results["scenarios"][s]["models"][model]["test"]["average_precision"] for s in scenario_names]
        values.extend(series)
        bars=ax.bar(np.arange(3) + offset, series, width=0.36, color=color, label=label)
        for bar,value in zip(bars,series):
            ax.annotate(f"{value:.2%}",(bar.get_x()+bar.get_width()/2,value),ha="center",xytext=(0,4),textcoords="offset points",fontsize=8)
    ax.set_xticks(range(3),["Date proxy", "No recall\nmentions", "No mentions\n+ 90-day lag"],fontsize=8)
    ax.set_ylim(0,min(1,max(values)*1.25 + 0.02))
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1))
    ax.set_title("Matched logistic models, timing checks",fontsize=11)
    ax.legend(frameon=False, fontsize=8)
    fig.suptitle("Local NHTSA feasibility screen — first component-recall reports", fontsize=14)
    fig.supxlabel("Average precision is a ranking metric, not accuracy. Current revised snapshots; timing checks can change the cohort.",fontsize=9)
    fig.savefig(OUTPUT / "signal-summary.png",dpi=180)
    plt.close(fig)


def json_default(value):
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(type(value).__name__)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--download-inputs", action="store_true", help="Retrieve missing public archives and dictionaries; reuse existing snapshots")
    args = parser.parse_args()
    if args.download_inputs:
        for name in FILES:
            folder = "cmpl" if name.startswith("COMPLAINTS") else "rcl"
            download(name, f"https://static.nhtsa.gov/odi/ffdd/{folder}/{name}", False)
        for folder, name in [("cmpl", "CMPL.txt"), ("rcl", "RCL.txt")]:
            download(name, f"https://static.nhtsa.gov/odi/ffdd/{folder}/{name}", False)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    complaints, events, audits, sources = load_inputs()
    print(json.dumps(audits["scope"], default=json_default), flush=True)
    first = first_events(events)
    coverage = signal_coverage(complaints, first)
    result = {"study_date": dt.datetime.now(dt.timezone.utc).isoformat(), "config": CONFIG, "sources": sources, "input_audits": audits, "signal_coverage": coverage, "scenarios": {}, "aws_spend_usd": 0.0, "runtime": {"python": platform.python_version()}}
    import sklearn, scipy, matplotlib
    result["runtime"].update({m.__name__: m.__version__ for m in [np,pd,sklearn,scipy,matplotlib]})
    chosen = None
    for scenario in CONFIG["scenarios"]:
        print(f"Building panel: {scenario['name']}", flush=True)
        panel, counts = build_panel(complaints, first, scenario)
        print(f"Panel rows: {len(panel)}; positives: {panel.y.sum()}", flush=True)
        if args.prepare_only:
            continue
        with threadpool_limits(limits=2):
            study, chosen = run_models(panel, scenario["name"], chosen)
        study["exclusions"] = counts
        result["scenarios"][scenario["name"]] = study
        result["selected_model"] = chosen
        (OUTPUT / "results.json").write_text(json.dumps(result, default=json_default, indent=2) + "\n")
    if not args.prepare_only:
        make_plot(result)
    (OUTPUT / "results.json").write_text(json.dumps(result, default=json_default, indent=2) + "\n")
    # Preserve a small local qualitative-review set; it is NOT human validation.
    joined = complaints.merge(events, on=["entity", "root"], suffixes=("", "_recall"))
    joined = joined.loc[(joined.reported.between(dt.date(2016,1,1).toordinal(), dt.date(2019,12,31).toordinal())) & (joined.available <= joined.reported - 90) & (joined.available >= joined.reported - 365)]
    sample = joined.sample(min(24, len(joined)), random_state=CONFIG["seed"])
    sample.to_csv(CACHE / "qualitative_match_examples_unreviewed.csv", index=False)
    print(f"Saved {OUTPUT / 'results.json'}", flush=True)


if __name__ == "__main__":
    main()
