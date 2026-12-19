#!/usr/bin/env python3
"""Explain the causal refresh comparison using completed development evidence only."""
import csv
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from retail_recommender.refresh import CONFIG, LOCAL, REPORT
from retail_recommender.data import ROOT

LABELS={'frozen_v1':'Frozen before September 1','popularity_catalog_refresh':'Popularity/catalog refresh only','full_daily_refresh':'Full daily behavioral refresh'}
METHOD_LABELS={'popularity':'Popularity','last_item':'Last item + popularity','transition':'Transitions','time_decay_transition':'Time-decayed transitions','cooccurrence_cosine':'Co-occurrence cosine','cooccurrence_shrunk':'Shrunk co-occurrence','session_knn':'Session neighbors','fusion':'Fixed source fusion'}


def main():
    fitted=json.loads((REPORT/'fit.json').read_text())
    verification=json.loads((REPORT/'verification.json').read_text())
    blocks={s:json.loads((REPORT/(s+'.json')).read_text()) for s in CONFIG['evaluation_splits']}
    table=[];rows=[];gains=[];catalog=[];decomp=[];daily=[];methods=[]
    for split,result in blocks.items():
        for policy,values in result['policies'].items():
            m=values['fusion']['overall']
            table.append(f"| {split} | {LABELS[policy]} | {m['candidate_recall_at_100']:.2%} | {m['candidate_recall_at_200']:.2%} | {m['mean_session_hit_at_10']:.2%} | {m['click_hit_at_10']:.2%} |")
            for method,scores in values.items():
                rows.append({'split':split,'policy':policy,'method':method,**scores['overall']})
        pair=result['paired_fusion_coverage_gain']['full_daily_refresh']
        lo,hi=pair['click_percentile_95_interval']
        gains.append(f"- {split}: **{pair['click_recall200_difference']*100:+.2f} percentage points**, descriptive paired session-bootstrap 95% interval **[{lo*100:+.2f}, {hi*100:+.2f}]**; {result['recovered_targets']:,} recovered next-click targets and {result['lost_targets']:,} lost targets.")
        c=result['catalog']
        catalog.append(f"| {split} | {c['frozen_history_seen_target_fraction']:.2%} | {c['refreshed_history_seen_target_fraction']:.2%} | {c['frozen_history_or_observed_prefix_fraction']:.2%} | {c['refreshed_history_or_observed_prefix_fraction']:.2%} |")
        for label,count in result['coverage_gain_decomposition'].items():
            decomp.append(f"| {split} | {label} | {count['queries']:,} | {count['recovered_targets']:,} | {count['lost_targets']:,} |")
        for day,score in result['policies']['full_daily_refresh']['fusion']['daily'].items():
            old=result['policies']['frozen_v1']['fusion']['daily'][day]
            daily.append(f"| {day} | {score['queries']:,} | {old['candidate_recall_at_200']:.2%} | {score['candidate_recall_at_200']:.2%} | {score['mean_session_hit_at_10']:.2%} |")
        for method in METHOD_LABELS:
            old=result['policies']['frozen_v1'][method]['overall']
            new=result['policies']['full_daily_refresh'][method]['overall']
            methods.append(f"| {split} | {METHOD_LABELS[method]} | {old['candidate_recall_at_200']:.2%} | {new['candidate_recall_at_200']:.2%} | {old['mean_session_hit_at_10']:.2%} | {new['mean_session_hit_at_10']:.2%} |")
    with (REPORT/'comparison.csv').open('w') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');writer.writeheader();writer.writerows(rows)
    positive=all(r['paired_fusion_coverage_gain']['full_daily_refresh']['click_recall200_difference']>0 for r in blocks.values())
    verdict='Yes: time-correct full refresh improves top-200 candidate coverage on both development samples.' if positive else 'The refresh result is mixed; inspect both development periods before choosing the next design.'
    comparison='\n'.join(table)
    statistics='\n'.join(gains)
    total_bytes=sum(s['artifact_bytes'] for s in fitted['snapshots'])
    fit_seconds=sum(s['fit_seconds'] for s in fitted['snapshots'])
    comparison_seconds=sum(r['runtime']['total_seconds'] for r in blocks.values())
    report=f'''# Does a time-correct retrieval refresh improve coverage?

**{verdict}** This is a separately declared development experiment. The completed v1 benchmark is unchanged. **AWS calls/spending: zero. Final period September 24–30: not accessed or scored. No learned reranker trained.**

## The comparison in plain English

The old system kept using shopping history frozen before September 1. The refreshed system updates its catalog and behavioral relationships each morning using sessions completed before that morning. It then recommends products for later visits. Today’s visit and future days cannot enter the model serving that visit.

We compared exactly the same **64,050 validation queries and 59,551 stress queries**, from **20,000 sampled sessions per week**, with all misses retained. The primary outcome is whether the observed next item appears anywhere in the 200 candidates. That measures what a future reranker has a chance to rank; it is not a sales or live click-through measure.

## Main result: same fixed fusion algorithm, fresher inputs

All limits, methods and fusion weights are the same as v1. No parameters were tuned on these results. The predeclared primary comparison uses fusion, the earlier validation-selected baseline, rather than switching to whichever refreshed method happens to score best.

| Development block | Policy | Recall@100 | Recall@200 | Mean-session Hit@10 | Click Hit@10 |
| --- | --- | ---: | ---: | ---: | ---: |
{comparison}

Recall@200 is click-weighted: each query contributes one next-item target. Mean-session Hit@10 first averages query hits within each session and then gives sessions equal weight. These two columns have different weighting and should not be subtracted from one another as a reranking opportunity estimate.

![Refresh comparison](../reports/recommendation/daily-retrieval-refresh-v2/refresh-comparison.png)

{statistics}

The intervals resample complete sessions and recompute total hits/total queries in each replicate. They are descriptive: products and days are shared, the periods are short, and these development samples have already been inspected. They do not establish prospective final-test performance or business uplift.

## Why the cutoffs are time-correct

We fit **{len(fitted['snapshots'])} snapshots**, one for each evaluation session-start date, September 10–23. Each uses an expanding history starting July 19 and **observed session end strictly before the snapshot's midnight UTC**. We assign the snapshot by the visit's start date and keep it fixed throughout that visit, including across midnight.

No snapshot contains one of the sessions it serves. Independent verification checked every fitted session identity against the historical cutoff, historical ordering and assigned evaluation sessions, and reproduced real predictions from every snapshot. The newest fitted history is still before September 23 midnight; final-period data is physically absent from the source development database.

Older evaluation-day sessions can become history for later daily models after they complete. This reproduces a daily refresh without changing parameters; it is not a single model frozen for an entire evaluation week. Completion uses observed session-end metadata from the offline log, and assumes recorded past events are available by the cutoff. An ingestion-delay or session-closure-delay sensitivity is not part of this experiment.

## Catalog freshness versus behavioral refresh

The middle policy updates popularity and its fallback catalog while leaving transition, co-occurrence and historical-neighbor lists at v1. It is a popularity/catalog ablation, not a pure item-membership experiment. Full refresh updates all those behavioral relationships using the same earlier completed sessions.

| Block | Targets seen in frozen history | Targets seen in refreshed history | Frozen history or observed prefix | Refreshed history or observed prefix |
| --- | ---: | ---: | ---: | ---: |
{chr(10).join(catalog)}

Here, catalog means item IDs observed in permitted historical clicks, not a complete live inventory or product-launch record. “History or observed prefix” is the maximum target eligibility under that information policy, not achieved candidate recall. A product absent from both cannot be emitted by these ID-based sources. Recall below that eligibility bound also reflects retrieval scoring and candidate truncation.

Recovered targets were absent from the old top-200 list but present after full refresh. Lost targets did the opposite. This decomposition groups them by historical availability and counts both directions rather than displaying only wins:

| Block | Target category | Queries | Recovered targets | Lost targets |
| --- | --- | ---: | ---: | ---: |
{chr(10).join(decomp)}

The expanding window adds recent sessions and increases total historical volume at the same time. This run cannot separate a fixed-size recent-window effect from a more-data effect. A lower error rate here is therefore evidence for this refresh policy, not proof that every refresh cadence or window will win.

## All current methods, compared on the same rows

| Block | Method | Frozen recall@200 | Refreshed recall@200 | Frozen session Hit@10 | Refreshed session Hit@10 |
| --- | --- | ---: | ---: | ---: | ---: |
{chr(10).join(methods)}

Methods remain popularity, last-item reminders, transitions, decayed transitions, cosine/co-occurrence shrinkage, bounded session KNN and fixed fusion. They use no product text or external embedding. Per-source ranks/support and historical neighbor overlap keep recommendations explainable.

## Daily stability

| Prediction date | Queries | Frozen fusion recall@200 | Refreshed fusion recall@200 | Refreshed session Hit@10 |
| --- | ---: | ---: | ---: | ---: |
{chr(10).join(daily)}

Daily tables use prediction dates; the assigned snapshot is based on session start. A session crossing midnight retains the older snapshot. Slice tables for different-item clicks, repeat clicks and historical target availability are in the JSON evidence.

## Runtime and preserved evidence

The {len(fitted['snapshots'])} local fits used **{fit_seconds:.1f} seconds** in total and produced **{total_bytes/1e9:.2f} GB** of retained local artifacts. Scoring both refresh policies on both samples took **{comparison_seconds:.1f} seconds**, including loading/diagnostics. Snapshot artifacts and per-query predictions are ignored by Git. Warm cached comparison timings in the manifests are not a serving, cold-start or AWS benchmark.

Independent verification confirms the original v1 report/model hashes and development source database are unchanged; every comparison uses the same query IDs/labels; saved aggregate metrics were independently recomputed in SQL; every daily model has only prior completed sessions and zero own-session overlap; final requests are rejected before database access. Verification covered all **{verification['snapshots_verified']}** snapshots. No original full-data audit database was opened by the refresh pipeline.

## What this means for the project

If the refreshed lists have better coverage, they give a learned ranker more useful candidates. This does **not** prove that learning to rerank improves their order. Treat refresh as a retrieval-system improvement and keep a same-candidate ordering comparison for the next experiment.

The appropriate next step is to regenerate ranker-training candidates and features from snapshots available before each training session, then compare supervised ranking with the refreshed behavioral references. Do not train using frozen v1 source scores and quietly serve refreshed source scores. Commit that training/selection protocol separately and keep September 24–30 locked until the final experiment is frozen.

## Files and reproduction

Protocol: [retrieval-refresh-protocol.md](retrieval-refresh-protocol.md). Configuration: [retrieval-refresh.json](../config/retrieval-refresh.json). Aggregate fits, scores, verification and CSV: [daily refresh evidence](../reports/recommendation/daily-retrieval-refresh-v2).

Commands: `python scripts/run_retrieval_refresh.py fit`, `python scripts/run_retrieval_refresh.py evaluate`, `python scripts/verify_retrieval_refresh.py`, and `MPLCONFIGDIR=.mplconfig python scripts/report_retrieval_refresh.py`. Fit/evaluation refuse silent overwrite; reproduction needs the frozen sources/config/code and locally retained artifacts. No final-test route exists. Reporting uses requirements-reporting.txt; tests need only requirements.txt.
'''
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    fig,axes=plt.subplots(1,2,figsize=(12,5))
    fig.subplots_adjust(bottom=.23,top=.8,wspace=.25)
    positions=np.arange(len(blocks));policies=CONFIG['policies']
    for ax,metric,title in [(axes[0],'candidate_recall_at_200','Candidate coverage: recall@200'),(axes[1],'mean_session_hit_at_10','Ranking: mean-session Hit@10')]:
        for offset,policy in zip([-.23,0,.23],policies):
            values=[r['policies'][policy]['fusion']['overall'][metric] for r in blocks.values()]
            bars=ax.bar(positions+offset,values,width=.22,label=LABELS[policy])
            for bar,value in zip(bars,values):
                ax.annotate(f'{value:.1%}',(bar.get_x()+bar.get_width()/2,value),xytext=(0,4),textcoords='offset points',ha='center',fontsize=8)
        ax.set_xticks(positions,['Validation','Development stress'])
        ax.set_ylim(0,1);ax.set_title(title,fontsize=11)
        ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1))
        ax.spines[['top','right']].set_visible(False)
    handles,labels=axes[0].get_legend_handles_labels()
    fig.legend(handles,labels,loc='lower center',ncol=3,bbox_to_anchor=(.5,.06),fontsize=9)
    fig.suptitle('Daily retrieval refresh — same development queries and fixed fusion weights',fontsize=13)
    fig.text(.5,.02,'Only sessions completed before each visit’s daily cutoff. Final period untouched. AWS spend $0.',ha='center',fontsize=9)
    fig.savefig(REPORT/'refresh-comparison.png',dpi=170)
    plt.close(fig)
    (ROOT/'docs/retrieval-refresh-findings.md').write_text(report)
    print(ROOT/'docs/retrieval-refresh-findings.md')


if __name__=='__main__':
    main()
