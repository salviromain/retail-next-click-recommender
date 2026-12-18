#!/usr/bin/env python3
"""Render verified final aggregates; no event/model reads or second scoring run."""
import csv
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / 'config/final-evaluation.json').read_text())
REPORT = ROOT / 'reports/recommendation' / CONFIG['run_id']


def load(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pct(value):
    return 'undefined' if value is None else f'{100*value:.2f}%'


def main():
    result = load(REPORT / 'result.json')
    checked = load(REPORT / 'verification.json')
    dataset = load(REPORT / 'dataset.json')
    frozen = load(REPORT / 'freeze.json')
    assert checked['result_sha256'] == digest(REPORT / 'result.json')
    assert checked['freeze_sha256'] == digest(REPORT / 'freeze.json')
    assert checked['independent_sql_metrics_and_bootstrap_passed']
    old_path = ROOT / 'reports/recommendation/causal-learned-reranking-v3'
    development = load(old_path / 'development_stress.json')
    validation = load(old_path / 'validation.json')
    winner = CONFIG['selected_learner']
    periods = [('Validation', validation['learners'][winner]['overall'], validation['references']['fusion']['overall'],
                validation['paired_comparisons']['same_pool_fusion']['paired_hit10']['percentile_95_interval']),
               ('Development stress', development['learner']['overall'], development['references']['fusion']['overall'],
                development['paired_comparisons']['same_pool_fusion']['paired_hit10']['percentile_95_interval']),
               ('Final test', result['learner']['overall'], result['fusion']['overall'],
                result['paired']['mean_session_hit10_difference']['percentile_95_interval'])]
    rows = []
    for label, learner, baseline, interval in periods:
        for kind, score in [('learner', learner), ('fusion', baseline)]:
            rows.append({'period': label, 'method': kind, **score,
                         'mean_session_hit10_gain': learner['mean_session_hit_at_10']-baseline['mean_session_hit_at_10'],
                         'gain_ci_low': interval[0], 'gain_ci_high': interval[1]})
    with (REPORT / 'comparison.csv').open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader(); writer.writerows(rows)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.8), gridspec_kw={'width_ratios': [1, 1.3]})
    values = [result['fusion']['overall']['mean_session_hit_at_10'], result['learner']['overall']['mean_session_hit_at_10']]
    bars = axes[0].bar(['Fusion', 'Selected learner'], np.array(values)*100, color=['#687788','#087f8c'], width=.58)
    axes[0].bar_label(bars, labels=[pct(v) for v in values], padding=4)
    axes[0].set_ylim(0,100); axes[0].set_ylabel('Mean-session Hit@10 (%)')
    axes[0].set_title(f"Final: {result['sessions']:,} sampled visits")
    gains = np.array([100*(a['mean_session_hit_at_10']-b['mean_session_hit_at_10']) for _,a,b,_ in periods])
    bands = np.array([interval for *_,interval in periods])*100
    error = np.maximum(np.vstack([gains-bands[:,0],bands[:,1]-gains]),0)
    axes[1].errorbar(gains,np.arange(3),xerr=error,fmt='o',capsize=4,color='#087f8c')
    axes[1].set_yticks(np.arange(3),[p[0] for p in periods]);axes[1].invert_yaxis()
    axes[1].axvline(0,color='#687788',linewidth=1)
    axes[1].axvline(2,color='#c86b29',linestyle='--')
    axes[1].annotate('2-point strong-result target',xy=(2,.5),xycoords=('data','axes fraction'),
                     xytext=(-5,0),textcoords='offset points',rotation=90,ha='right',va='center',fontsize=8,color='#a7531b')
    axes[1].set_xlabel('Learner minus fusion Hit@10 (percentage points)')
    axes[1].set_title('Gain across separate temporal cohorts')
    for ax in axes:
        ax.grid(axis='y' if ax is axes[0] else 'x',alpha=.18);ax.set_axisbelow(True)
    fig.suptitle('Frozen selected model: final temporal evaluation',fontsize=13)
    fig.text(.5,.012,'Same 200-candidate pools · paired descriptive 95% intervals · sequential daily retrieval refresh · $0 AWS',ha='center',fontsize=8)
    fig.tight_layout(rect=(0,.045,1,1));fig.savefig(REPORT/'final-comparison.png',dpi=180);plt.close(fig)
    paired = result['paired']; decision = result['decision']
    gain = paired['mean_session_hit10_difference']['difference']
    interval = paired['mean_session_hit10_difference']['percentile_95_interval']
    mrr = paired['mean_session_mrr_relative_change']['difference']
    different = paired['different_item_click_hit10_difference']['difference']
    if decision['gain_holds_directionally']:
        conclusion = '**The reranking gain holds up directionally on the reserved final period under the frozen policy.**'
    elif decision['positive_primary_gain_and_interval']:
        conclusion = '**The final Hit@10 gain is positive with a positive paired interval, but secondary guardrails fail. The full directional-replication rule is not met.**'
    else:
        conclusion = '**The final test does not confirm the reranking gain under the predeclared directional-replication rule.**'
    counts = dataset['counts']
    lines = ['# Frozen final evaluation: does the gain hold up?', '', conclusion, '',
             f"The selected learner reaches **{pct(result['learner']['overall']['mean_session_hit_at_10'])}** mean-session Hit@10 versus **{pct(result['fusion']['overall']['mean_session_hit_at_10'])}** fusion: **{100*gain:+.2f} percentage points**, with a descriptive paired 95% interval of **[{100*interval[0]:+.2f}, {100*interval[1]:+.2f}] points**. Relative mean-session MRR changes **{pct(mrr)}** and different-item click Hit@10 changes **{100*different:+.2f} points**." if different is not None else 'A secondary contrast is undefined; see the saved result and guardrail decision.', '',
             f"The two-point strong-result target is **{'met' if decision['passes_strong_result_rule'] else 'not met'}**. The selected artifact, all 23 features and scaler were frozen before final access and were not refitted. No alternative learner or ablation variant was evaluated on final data. **AWS spending: $0.**", '',
             'A hit means the actual next product appears in the ten recommendations. Mean-session Hit@10 gives every visit equal weight. MRR rewards placing that product nearer the top. These are offline next-click results, not live CTR or sales effects.', '',
             '## Development and final results', '',
             '| Period | Sessions | Queries | Fusion mean-session Hit@10 | Learner | Gain | Paired 95% interval, gain |',
             '| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for name,a,b,ci in periods:
        lines.append(f"| {name} | {a['sessions']:,} | {a['queries']:,} | {pct(b['mean_session_hit_at_10'])} | {pct(a['mean_session_hit_at_10'])} | {100*(a['mean_session_hit_at_10']-b['mean_session_hit_at_10']):+.2f} pp | [{100*ci[0]:+.2f}, {100*ci[1]:+.2f}] pp |")
    lines += ['', '![Frozen final comparison](../reports/recommendation/frozen-final-evaluation-v5/final-comparison.png)', '',
              'The cohorts differ by time and sample size. Their gains describe stability across those periods; this is not a formal test that the gain magnitudes are equal. Fusion is both the validation-selected strongest behavioral reference and the original ordering of the exact same candidate pool, so the two named comparisons are one distinct comparison.', '',
              '## What was frozen and opened', '',
              f"The prospective [release freeze](../reports/recommendation/frozen-final-evaluation-v5/freeze.json) was committed before [final access](../reports/recommendation/frozen-final-evaluation-v5/access.json). Tested code revision: `{frozen['code_revision']}`. It identifies the source database/archive, all code/config/protocol/preflight hashes, dependencies, selected model/scaler and every prior control/report. The selected model SHA256 is `{frozen['selected_artifact_sha256']}`.", '',
              'The learner is the original v3 15-leaf, 200-tree LambdaRank model trained only on September 1–9; no validation/stress refit or feature change occurred. The preflight reproduced all 59,551 development-stress queries, a September 23 retrieval artifact exactly, 100 selected-model predictions and the original paired interval. Synthetic and independent metric checks ran before final access.', '',
              f"The reserved interval is September 24–30, 2014 UTC, with October 1 exclusive. The predetermined hash sampler selected **{result['sessions']:,} complete sessions / {result['queries']:,} eligible prefixes** from {counts['eligible_sessions']:,} evaluable sessions / {counts['eligible_queries']:,} eligible queries. This is a sampled final test. The source contributes {counts['sessions_with_no_eligible_pair']:,} complete visits with no eligible pair, excludes {counts['pairs_excluded_for_ambiguity']:,} pairs for timestamp ambiguity, and has {counts['final_start_boundary_crossing_sessions']:,} sessions crossing the starting boundary. Retain all repeats, unfamiliar targets and retrieval misses in this cohort.", '',
              'The raw clicks were already checksum-verified and exactly deduplicated by the earlier audit. New final materialization uses the identical sealed audited source. The existing development database remains byte-identical. Original configurations/reports with final_scored=false are preserved historical controls; the active current status is this v5 final release.', '',
              '## Sequential retrieval policy', '',
              'Retrieval refreshes at each visit’s start-day midnight, using only sessions starting on/after July 19 and completed strictly before that cutoff. The chosen snapshot stays fixed for the whole visit. **Earlier completed final-week visits may enter later retrieval snapshots.** This was declared before access and applies identically to fusion and the learner. It evaluates a sequentially refreshed recommender; ranker weights/scaling never learn from final labels. No evaluated visit or future visit enters its own retrieval model.', '',
              'The source/cohort was sealed first; seven retrieval artifact hashes were then committed before scoring. Candidates and all features were computed before labels were read. Every candidate ID and selected-model score was saved locally, permitting independent rank verification without another experimental scoring run.', '',
              '## Full-period secondary metrics', '',
              '| Metric | Fusion | Selected learner |', '| --- | ---: | ---: |']
    for name,label,is_percent in [('mean_session_mrr_at_10','Mean-session MRR@10',False),
        ('click_hit_at_10','Click Hit@10',True),('click_mrr_at_10','Click MRR@10',False),
        ('click_ndcg_at_10','Click NDCG@10',False),('candidate_recall_at_200','Fixed-pool recall@200',True)]:
        a,b=result['fusion']['overall'][name],result['learner']['overall'][name]
        lines.append(f"| {label} | {pct(a) if is_percent else f'{a:.4f}'} | {pct(b) if is_percent else f'{b:.4f}'} |")
    for label,method in [('Different-item click Hit@10','different_next_item'),('Repeat-item click Hit@10','repeat_current_item')]:
        lines.append(f"| {label} | {pct(result['fusion']['slices'][method].get('click_hit_at_10'))} | {pct(result['learner']['slices'][method].get('click_hit_at_10'))} |")
    for name in ['fusion','learner']:
        c=result['recommendation_catalog_coverage'][name]
        lines += ['', f"{name.title()} recommends {c['unique_top10_items']:,} distinct top-ten items from the {c['available_catalog_union']:,}-item union of historical snapshot catalogs plus observed prefix IDs ({pct(c['fraction'])}). This is descriptive recommendation diversity, not randomized exposure or business reach."]
    lines += ['', '## Partial-date sensitivity and daily stability', '',
              f"The latest observed event is **{dataset['maximum_observed_event']} UTC**. September 30 is partial. The primary decision uses the full predeclared interval; the following rows reuse the same frozen predictions and never determine model choice.", '',
              '| Fixed prediction subset | Sessions | Queries | Fusion Hit@10 | Learner Hit@10 | Gain |',
              '| --- | ---: | ---: | ---: | ---: | ---: |']
    for name,label in [('complete_visits_before_partial_date','Complete visits ending before September 30'),
                       ('partial_prediction_date','Predictions on September 30')]:
        subset=result['sensitivity'][name];a=subset['learner']['overall'];b=subset['fusion']['overall']
        if a['queries']:
            lines.append(f"| {label} | {a['sessions']:,} | {a['queries']:,} | {pct(b['mean_session_hit_at_10'])} | {pct(a['mean_session_hit_at_10'])} | {100*(a['mean_session_hit_at_10']-b['mean_session_hit_at_10']):+.2f} pp |")
        else:
            lines.append(f'| {label} | 0 | 0 | — | — | — |')
    partial=result['sensitivity']['partial_prediction_date']
    if partial['learner']['overall']['queries']:
        p=partial['paired']['mean_session_hit10_difference'];ci=p['percentile_95_interval']
        interpretation='includes zero' if ci[0]<=0<=ci[1] else 'does not include zero'
        lines += ['',f"The partial date has only **{partial['learner']['overall']['sessions']:,} visits / {partial['learner']['overall']['queries']:,} queries**. Its Hit@10 change is **{100*p['difference']:+.2f} points**, with a wide descriptive 95% interval **[{100*ci[0]:+.2f}, {100*ci[1]:+.2f}] points** that {interpretation}. Keep this small, uncertain slice visible; the complete-day sensitivity leaves the overall gain essentially unchanged."]
    lines += ['', '| Prediction date, UTC | Queries | Fusion mean-session Hit@10 | Learner | Gain |',
              '| --- | ---: | ---: | ---: | ---: |']
    for day,a in result['learner']['daily'].items():
        b=result['fusion']['daily'][day]
        lines.append(f"| {day} | {a['queries']:,} | {pct(b['mean_session_hit_at_10'])} | {pct(a['mean_session_hit_at_10'])} | {100*(a['mean_session_hit_at_10']-b['mean_session_hit_at_10']):+.2f} pp |")
    lines += ['', 'A visit can contribute to more than one prediction date; daily macro scores are not weights to average into the overall visit metric. The complete-day sensitivity keeps entire sampled visits ending before September 30, while the partial-date row groups prediction timestamps and can include visits started earlier.', '',
              '## Slices, verification and limits', '',
              '| Slice | Queries | Fusion click Hit@10 | Learner click Hit@10 |',
              '| --- | ---: | ---: | ---: |']
    for label,a in result['learner']['slices'].items():
        b=result['fusion']['slices'][label]
        if a['queries']:
            lines.append(f"| {label} | {a['queries']:,} | {pct(b['click_hit_at_10'])} | {pct(a['click_hit_at_10'])} |")
    lines += ['', 'The verifier independently derives the hash-selected cohort and checks every observed prefix/adjacent target, all saved candidate pools/scores/target ranks, SQL metrics, paired bootstrap intervals, all seven snapshot history memberships/catalog/support, catalog coverage and fixed real-query score reproductions. It verifies every prior report/artifact identity and the unchanged selected model. No alternate model is tested after these results.', '',
              'Intervals use 2,000 paired whole-session resamples with models fixed. Shared products, temporal dependence, training-fit uncertainty and selection uncertainty remain; this is one short historical holdout from one anonymous 2014 dataset. Rare/unseen-item slices can be small. Source IDs have no descriptive product content or persistent customer identity. Results support this offline next-click task, not live CTR, sales or calibrated probabilities.', '',
              'The first-100 coverage field describes each method’s first 100 outputs; recall@200 is the unchanged full candidate pool. Runtime is offline evidence: component feature/prediction timers exclude snapshot loading, while wall_seconds_this_invocation includes loading and aggregation. The saved runtime note’s loading exclusion applies to component timers, not that wall timer. Production warm/cold serving latency remains unmeasured. AWS delivery and teardown are still pending.', '',
              '## Audit trail and safe reproduction', '',
              'The ordinary preflight/freeze/open/fit/score commands refuse to replace their completed stages. The final result exists once, with an exclusive scoring ledger. Explicit technical resume is restricted to an unfinished stage under identical committed code/data/model/config and matching checkpoints. Verification and report regeneration inspect frozen outputs; they do not reopen model selection.', '',
              '```bash', '# With the original full-history release checkout and retained ignored local artifacts:',
              'make verify-final', 'make final-report', 'make check', 'make test', '```', '',
              'A clean clone contains aggregate reports and hashes only. Verification requires the retained source/snapshots/predictions/model and the original Git history; report regeneration uses aggregate files and requirements-reporting.txt. No command creates AWS resources. Do not rerun earlier report-writing verifiers in this sealed checkout: prior report bytes are part of the release identity.', '',
              'The executed stage order was preflight → commit → freeze → commit → one final opening/cohort → commit → seven snapshots → commit → one scoring run → independent verification. See [prospective protocol](final-evaluation-protocol.md), [configuration](../config/final-evaluation.json), [release freeze](../reports/recommendation/frozen-final-evaluation-v5/freeze.json), [result](../reports/recommendation/frozen-final-evaluation-v5/result.json), [verification](../reports/recommendation/frozen-final-evaluation-v5/verification.json) and [aggregate comparison](../reports/recommendation/frozen-final-evaluation-v5/comparison.csv).', '']
    (ROOT/'docs/final-evaluation-findings.md').write_text('\n'.join(lines))
    print('Wrote final findings, comparison and figure from verified aggregates only.')


if __name__=='__main__':
    main()
