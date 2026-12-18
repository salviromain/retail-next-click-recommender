#!/usr/bin/env python3
"""Publish the completed development benchmark; never selects models anew."""
import csv
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from retail_recommender.data import ROOT, LOCAL, REPORT, SETTINGS, write_json

LABELS={'popularity':'Popularity','last_item':'Last item + popularity','transition':'Transitions','time_decay_transition':'Time-decayed transitions','cooccurrence_cosine':'Co-occurrence cosine','cooccurrence_shrunk':'Shrunk co-occurrence','session_knn':'Session neighbors','fusion':'Fixed source fusion'}


def main():
    dataset=json.loads((REPORT/'dataset.json').read_text())
    fit=json.loads((REPORT/'fit.json').read_text())
    train=json.loads((REPORT/'training-export.json').read_text())
    selection=json.loads((REPORT/'baseline-selection.json').read_text())
    verification=json.loads((REPORT/'verification.json').read_text())
    blocks={s:json.loads((REPORT/(s+'.json')).read_text()) for s in SETTINGS['evaluation_splits']}
    winner=selection['selected_model']
    validation=blocks['validation'];stress=blocks['development_stress']
    rows=[];summary=[]
    for method in SETTINGS['models']:
        a=validation['models'][method]['overall'];b=stress['models'][method]['overall']
        summary.append(f"| {LABELS[method]} | {a['mean_session_hit_at_10']:.2%} | {b['mean_session_hit_at_10']:.2%} | {a['click_hit_at_10']:.2%} | {b['click_hit_at_10']:.2%} | {a['candidate_recall_at_200']:.2%} | {b['candidate_recall_at_200']:.2%} |")
        for split,result in blocks.items():
            rows.append({'split':split,'model':method,**result['models'][method]['overall']})
    with (REPORT/'comparison.csv').open('w') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');writer.writeheader();writer.writerows(rows)
    boundaries=[]
    for name,counts in dataset['splits'].items():
        boundaries.append(f"| {name} | {counts['sessions']:,} | {counts['events']:,} | {counts['unambiguous_pairs']:,} | {counts['pairs_excluded_for_ties']:,} |")
    sliced=[]
    for split,result in blocks.items():
        for category in ['different_next_item','repeated_current_item','target_unseen_in_training','prefix_length_1','prefix_length_over_5']:
            m=result['models'][winner]['slices'][category]
            if m['queries']:
                sliced.append(f"| {split} | {category} | {m['queries']:,} | {m['click_hit_at_10']:.2%} | {m['candidate_recall_at_200']:.2%} |")
    ci=[]
    for split,result in blocks.items():
        ref='time_decay_transition'
        diff=result['paired_selected_vs_references'][ref]
        lo,hi=diff['percentile_95_interval']
        ci.append(f"- {split}: {LABELS[winner]} minus {LABELS[ref]} mean-session Hit@10: **{diff['mean_session_hit10_difference']*100:+.2f} points**, descriptive 95% interval **[{lo*100:+.2f}, {hi*100:+.2f}]**.")
    daily=[]
    for split,result in blocks.items():
        for date,m in result['models'][winner]['daily'].items():
            daily.append(f"| {date} | {m['sessions']:,} | {m['mean_session_hit_at_10']:.2%} | {m['candidate_recall_at_200']:.2%} |")
    cold={}
    import duckdb
    con=duckdb.connect()
    for split,result in blocks.items():
        path=LOCAL/(split+'-predictions.parquet')
        # Aggregate only existing development predictions; no reserved data.
        q=con.execute('SELECT avg(cast(target_in_training OR target_in_prefix AS DOUBLE)) FROM read_parquet(?)',[str(path)]).fetchone()[0]
        cold[split]={'target_servable_from_frozen_catalog_or_observed_prefix':q,'target_outside_both':1-q}
    con.close()
    write_json(REPORT/'catalog-diagnostics.json',cold)
    latency='\n'.join(f"| {s} | {r['joint_uncached_warm_latency_ms']['p50']:.2f} | {r['joint_uncached_warm_latency_ms']['p95']:.2f} | {r['benchmark_seconds_including_metrics']:.1f} |" for s,r in blocks.items())
    report=f'''# Temporal dataset and explainable baseline findings

**Local development milestone complete. AWS calls: none. AWS spending: $0. Final-test events/queries materialized: 0. Final test scored: no.**

## What is now built

A physically separate development database, complete temporal prefix/next-click tables, a whole-session training sample, eight fitted behavioral references, validation/stress scorecards, actual candidate-feature files for reranking, and a local explanation command. No learned ranker or cloud endpoint was trained/deployed by this step.

Validation selected **{LABELS[winner]}** under the predeclared mean-session Hit@10 rule. It achieved **{validation['models'][winner]['overall']['mean_session_hit_at_10']:.2%}** on validation and **{stress['models'][winner]['overall']['mean_session_hit_at_10']:.2%}** on development stress. The stress block did not select or tune the models. These are sampled development results, not a final held-out claim or live CTR improvement.

## Dataset and temporal boundaries

The read-only source was the previously audited YOOCHOOSE database. Its source archive SHA-256 matches the fixed protocol. Only events from sessions completed before September 24 were copied; the source's previously audited session-boundary metadata supplied containment. The original database hash is unchanged. No reserved event content or target entered the new snapshot. Downstream model code opens only this development snapshot and rejects final-test split requests before database access.

| Block | Complete sessions | Events | Unambiguous adjacent pairs | Pairs excluded for time ambiguity |
| --- | ---: | ---: | ---: | ---: |
{chr(10).join(boundaries)}

Internal-boundary sessions excluded: {dataset['internal_boundary_sessions_excluded']:,}. Exact duplicates were removed in the audited source; the import asserts uniqueness. Adjacent pairs are excluded when either endpoint belongs to a tied timestamp block. It does not bridge over excluded events. Repeats remain eligible. Input lists contain the complete observed prefix, never the next item or final session length. Session-prefix counts are used only for offline weighting/eligibility.

Retrieval uses all **{fit['historical_sessions']:,} July 19–August 31 sessions**, **{fit['training_items']:,} items** and **{fit['unique_session_item_memberships']:,} binary session/item memberships**. Generators and static statistics are frozen before September 1. Later periods are ranker training September 1–9, validation September 10–16 and development stress September 17–23. September 24–30 stays outside this pipeline.

The complete development query table contains 3,194,066 eligible examples. The sampled ranking table has **{train['queries']:,} prefixes from {train['sessions']:,} complete sessions** and **{train['candidate_rows']:,} candidate rows**. Evaluation uses **20,000 fixed hashed sessions per block**, retaining all their eligible prefixes: {validation['queries']:,} validation and {stress['queries']:,} stress examples. This is not the full later-period cohort. Sampling used only session IDs, the fixed seed and eligibility, with the same rows for every method.

## Fair baseline comparison

| Method | Validation session Hit@10 | Stress session Hit@10 | Validation click Hit@10 | Stress click Hit@10 | Validation recall@200 | Stress recall@200 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(summary)}

Mean-session Hit@10 averages query hits inside each session, then sessions equally. Click-weighted Hit@10 averages all prefixes. Missing targets and unfamiliar items stay in both denominators. MRR, NDCG, recall@100, catalog coverage and additional slices are in the JSON/CSV evidence. No sampled negative-item shortcut is used for scoring: lists are generated from historical sources across the available catalog.

The prior pilot's 55.58% click Hit@10 used retrieval fit through September 16. This run stops fitting before September 1 and uses a new cohort/tie policy. Its figures cannot establish a regression or improvement relative to that pilot; compare methods within the table above.

## How the recommendations are explained

- **Popularity:** earlier click count, with item ID breaking count ties.
- **Transitions:** count of historical immediate current-item → candidate clicks. The time-decayed variant gives historical sessions a seven-day half-life before the fitting cutoff.
- **Co-occurrence:** distinct historical session overlap normalized by the square root of the two items' session supports. The shrunk variant multiplies by overlap/(overlap+10). Repeated occurrences inside a historical session do not inflate co-occurrence.
- **Session neighbors:** overlap between the last 20 observed clicks, weighted by inverse distance from the current click, and binary historical sessions. Take the 1,000 most recent relevant historical sessions, score cosine similarity, and vote with the best 100. No evaluated sessions update the index. This independently implemented bounded method is informed by [session-KNN research](https://github.com/rn5l/session-rec), not claimed as an exact VSKNN reproduction or the strongest method in the literature.
- **Fusion:** fixed weighted reciprocal-rank combination, sum(source weight/(60+source rank)), across transition, decayed-transition, cosine, neighbor, observed-prefix and popularity sources. Native lists are combined before fallback; popularity-filled lists do not get counted as multiple independent sources. Weights and method choices were committed before validation scores.

`python scripts/explain_recommendation.py --items <observed IDs>` returns each recommended candidate's source ranks/scores, earlier click/session support and shared-item historical neighbor contributions. An actual example from ranker training is saved locally in data/processed/recommendation/temporal-baselines-v1/explanation-example.json. Individual sequences and neighbor IDs are not committed. Scores are ranking evidence, not calibrated click probabilities or semantic product descriptions.

## Stability, uncertainty and failure cases

{chr(10).join(ci)}

Intervals resample sessions, not products or time. Shared products, one-week windows and validation selection make them descriptive. The stress block is development evidence too; neither interval is a final-test claim.

| Selected reference slice | Condition | Queries | Click Hit@10 | Recall@200 |
| --- | --- | ---: | ---: | ---: |
{chr(10).join(sliced)}

Unfamiliar products are a material limitation of freezing the catalog early. **{1-validation['target_seen_in_training_fraction']:.1%} of validation targets and {1-stress['target_seen_in_training_fraction']:.1%} of stress targets were absent from retrieval fitting.** Prefix reminders can recover some such repeat views, but **{cold['validation']['target_outside_both']:.1%} / {cold['development_stress']['target_outside_both']:.1%}** of targets are outside both the frozen fitting catalog and the observed prefix. They cannot be emitted under this run's information policy. This is a consequence of the deliberately frozen retrieval setup; it is not a proof that an updated production catalog could not contain them.

The selected reference's recall@200 is **{validation['models'][winner]['overall']['candidate_recall_at_200']:.1%} / {stress['models'][winner]['overall']['candidate_recall_at_200']:.1%}**. That is a ceiling on click Hit@10 for any reranker restricted to these pools. Do not advertise a learned-reranking gain yet. Before optimizing many ranker configurations, prioritize candidate coverage and consider a separately declared rolling retrieval/catalog refresh using only earlier completed sessions. That would be a new development protocol/version, not a silent change to these results.

| Selected reference day | Sessions | Mean-session Hit@10 | Recall@200 |
| --- | ---: | ---: | ---: |
{chr(10).join(daily)}

## Real training features, ready for the next step

The export contains {len(train['input_features'])} allowed inputs: fusion/source ranks and scores, static candidate click/session support, prefix membership/repeat/recency, observed length and elapsed time. Candidate/query/session IDs are metadata. Labels and sample weights are supervision, not features. Candidate construction and all feature computation have no target argument; labels are attached afterward.

Targets were retrieved for **{train['queries_with_retrieved_target']:,} training queries ({train['candidate_recall_at_200']:.2%})**. The **{train['queries_with_no_retrieved_target']:,}** misses are retained as all-zero groups in the export and in diagnostic counts. They may be omitted from future ranking optimization, but never from end-to-end evaluation. No positive target was injected. Query weights sum to one per sampled session; pointwise row weights divide the query weight across its candidate rows.

## Runtime and verification

Fit time: {fit['fit_seconds']:.1f} seconds. Fitted artifact: {fit['artifact_bytes']/1e6:.1f} MB. Inference was measured on {validation['hardware']['machine']} / {validation['hardware']['system']} with loaded artifacts, no network and result caching bypassed on 1,000 fixed queries per block. Timings below cover **all eight lists jointly**, not a single model, API endpoint, initialization or AWS latency.

| Block | Joint warm p50, ms | Joint warm p95, ms | Total benchmark including metrics, seconds |
| --- | ---: | ---: | ---: |
{latency}

The full benchmark caches at most 256 identical prefix results; uncached latency bypasses that cache. Two unfinished jobs were stopped for a documented implementation-only correction: lazy fallback iteration replaced full-catalog copies. A property test confirms identical ranking order. Artifacts and scientific parameters were unchanged; correction metadata was committed before completed validation results.

Verification recomputed every saved aggregate/daily score, checked source and development database hashes, temporal exclusion, disjoint sampled sessions, unique candidates, positive-label correctness, session weights and actual prefix feature recomputation. **{verification['candidate_rows_verified']:,} candidate rows were checked.** The reserved period remains unscored and no AWS services were used.

## Evidence and reproduction

Protocol: [local-baselines-protocol.md](local-baselines-protocol.md). Aggregate manifests and scores: [report directory](../reports/recommendation/temporal-baselines-v1). Inputs, full query tables, samples, candidates, model artifacts and per-query predictions remain ignored under data/processed/recommendation/temporal-baselines-v1/.

Commands: `python scripts/build_temporal_dataset.py`, `python scripts/run_local_baselines.py fit`, `python scripts/run_local_baselines.py evaluate`, `python scripts/run_local_baselines.py export`, `python scripts/verify_temporal_baselines.py`, then `python scripts/report_local_baselines.py`. Dataset/fitting/scoring/export refuse silent overwrite; preserve manifests and declare a new run for changes. Rebuilding requires the original source snapshot and its audited boundary metadata. Tests run without source data. The report regeneration uses only development evidence and cannot access final data.
'''
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    methods=SETTINGS['models']
    positions=np.arange(len(methods))
    fig,axes=plt.subplots(1,2,figsize=(12.5,6),constrained_layout=True)
    for ax,metric,title in [(axes[0],'mean_session_hit_at_10','Ranking: mean-session Hit@10'),(axes[1],'candidate_recall_at_200','Retrieval: click recall@200')]:
        for offset,(split,result) in zip([-.18,.18],blocks.items()):
            values=[result['models'][m]['overall'][metric] for m in methods]
            bars=ax.barh(positions+offset,values,height=.34,label=split.replace('_',' '))
            for bar,value in zip(bars,values):
                ax.text(value+.006,bar.get_y()+bar.get_height()/2,f'{value:.1%}',va='center',fontsize=8)
        ax.set_yticks(positions,[LABELS[m] for m in methods],fontsize=9)
        ax.invert_yaxis();ax.set_xlim(0,.7)
        ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1))
        ax.set_title(title,fontsize=11)
        ax.spines[['top','right']].set_visible(False)
    axes[0].legend(loc='upper right',fontsize=8)
    fig.suptitle('Temporal development benchmark: 20,000 sampled sessions per week',fontsize=13)
    fig.supxlabel('Retrieval frozen before September 1. All misses retained. Final period unscored. AWS spend $0.',fontsize=9)
    fig.savefig(REPORT/'baseline-comparison.png',dpi=170)
    plt.close(fig)
    report=report.replace('## How the recommendations are explained','![Baseline comparison](../reports/recommendation/temporal-baselines-v1/baseline-comparison.png)\n\n## How the recommendations are explained')
    (ROOT/'docs/temporal-baseline-findings.md').write_text(report)
    print(ROOT/'docs/temporal-baseline-findings.md')


if __name__=='__main__':
    main()
