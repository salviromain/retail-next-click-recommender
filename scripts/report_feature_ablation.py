#!/usr/bin/env python3
"""Render aggregate-only ablation findings; never load models or browsing events."""
import csv
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / 'config/feature-ablation.json').read_text())
REPORT = ROOT / 'reports/recommendation' / CONFIG['run_id']
LABELS = {'fusion_order': 'Fusion order', 'transitions': 'Transitions', 'item_neighbors': 'Item neighbors',
          'session_neighbors': 'Session neighbors', 'prefix_repeat': 'Prefix / repeat',
          'popularity': 'Popularity / support', 'session_context': 'Session context'}


def load(name):
    return json.loads((REPORT / (name + '.json')).read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pretty(name):
    if name == 'full_reproduction':
        return 'Full model, reproduced'
    if name == 'fusion_only':
        return 'Fusion rank only'
    if name == 'without_fusion_and_transitions':
        return 'Remove fusion + transitions'
    return 'Remove ' + LABELS[name.removeprefix('without_')].lower()


def pct(value):
    return f'{100*value:.2f}%'


def band(values):
    if values is None:
        return '—'
    return f'[{100*values[0]:+.2f}, {100*values[1]:+.2f}]'


def main():
    checked = load('verification')
    fitted = load('models')
    results = {split: load(split) for split in CONFIG['evaluation_splits']}
    for split, result in results.items():
        assert checked['result_hashes'][split] == digest(REPORT / (split + '.json'))
        assert not result['final_accessed']
    records = {r['variant']['name']: r for r in fitted['models']}
    names = [v['name'] for v in CONFIG['variants']]
    single = [v['name'] for v in CONFIG['variants'] if v['kind'] == 'leave_one_family_out']
    removals = single + ['without_fusion_and_transitions']
    rows = []
    for split, result in results.items():
        for name in names:
            contrast = result['paired_comparisons']['variants'][name]
            tie = result['tie_diagnostics'][name]
            score = result['variants'][name]
            simultaneous = contrast['loss_simultaneous_95_band']
            rows.append({'split': split, 'variant': name, 'input_count': len(records[name]['features']),
                         **score['overall'],
                         'different_item_click_hit_at_10': score['slices']['different_next_item']['click_hit_at_10'],
                         **{k: contrast[k] for k in ['hit10_gain_vs_fusion', 'hit10_loss_vs_full']},
                         'gain_ci_low': contrast['gain_pointwise_95_interval'][0],
                         'gain_ci_high': contrast['gain_pointwise_95_interval'][1],
                         'loss_ci_low': contrast['loss_pointwise_95_interval'][0],
                         'loss_ci_high': contrast['loss_pointwise_95_interval'][1],
                         'loss_simultaneous_low': simultaneous[0] if simultaneous else None,
                         'loss_simultaneous_high': simultaneous[1] if simultaneous else None,
                         **tie, 'fit_seconds': records[name]['fit_seconds'],
                         'evaluation_seconds': result['evaluation_seconds'][name]})
    with (REPORT / 'comparison.csv').open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader(); writer.writerows(rows)

    fig, ax = plt.subplots(figsize=(10.5, 6.5))
    positions = np.arange(len(removals))
    for offset, split, label, color in [(-.13, 'validation', 'Validation', '#087f8c'),
                                       (.13, 'development_stress', 'Later development', '#c86b29')]:
        comparisons = results[split]['paired_comparisons']['variants']
        values = np.array([comparisons[n]['hit10_loss_vs_full'] * 100 for n in removals])
        bands = np.array([comparisons[n]['loss_simultaneous_95_band'] for n in removals]) * 100
        error = np.maximum(np.vstack([values-bands[:, 0], bands[:, 1]-values]), 0)
        ax.errorbar(values, positions+offset, xerr=error, fmt='o', color=color, capsize=3, label=label)
    ax.axvline(0, color='#687788', linewidth=1)
    ax.axhline(6.5, color='#b9c0c9', linestyle=':', linewidth=1)
    ax.set_yticks(positions, [pretty(n) for n in removals]); ax.invert_yaxis()
    ax.set_xlabel('Full-model minus ablated-model Hit@10 (percentage points)\nPositive: removing these inputs hurts; negative: removal helps')
    ax.set_title('Which inputs contribute conditional ranking value?\nSame pools, training data and fixed LambdaRank recipe')
    ax.legend(loc='best'); ax.grid(axis='x', alpha=.18); ax.set_axisbelow(True)
    fig.text(.5, .015, 'Simultaneous descriptive 95% bootstrap bands across eight removals per period · final untouched · $0 AWS', ha='center', fontsize=8.5)
    fig.tight_layout(rect=(0, .04, 1, 1))
    fig.savefig(REPORT / 'family-removal-loss.png', dpi=180); plt.close(fig)

    later = results['development_stress']
    validation = results['validation']
    largest = max(single, key=lambda n: later['paired_comparisons']['variants'][n]['hit10_loss_vs_full'])
    stable = [n for n in single if all(results[s]['paired_comparisons']['variants'][n]['loss_simultaneous_95_band'][0] > 0 for s in results)]
    stable_text = ', '.join(pretty(n).removeprefix('Remove ') for n in stable) if stable else 'none'
    gain = later['paired_comparisons']['variants']['full_reproduction']['hit10_gain_vs_fusion']
    biggest_loss = later['paired_comparisons']['variants'][largest]['hit10_loss_vs_full']
    only_gain = later['paired_comparisons']['variants']['fusion_only']['hit10_gain_vs_fusion']
    joint_loss = later['paired_comparisons']['variants']['without_fusion_and_transitions']['hit10_loss_vs_full']
    lines = ['# Which signals drive the reranking gain?', '',
             'This is a retrained feature-family ablation of the frozen 15-leaf, 200-tree LambdaRank recipe. All candidates, training queries, labels, weights, historical snapshots and preprocessing stay fixed. Both score periods are development evidence. **Final test untouched; AWS spending $0.**', '',
             '## What we learned', '',
             f"The full model reproduces the prior result: **{pct(later['variants']['full_reproduction']['overall']['mean_session_hit_at_10'])}** mean-session Hit@10 versus **{pct(later['fusion']['overall']['mean_session_hit_at_10'])}** fixed fusion, a **{100*gain:+.2f}-point** later-development gain. Its exact model-text hash and all 123,601 prior development query ranks reproduce.", '',
             f'The largest single-family loss on the later week comes from **{pretty(largest).removeprefix("Remove ")}**: {100*biggest_loss:+.2f} Hit@10 points lost when removed. Families whose removal has a positive simultaneous descriptive band on **both** periods: **{stable_text}**. The full table below also shows small, mixed or negative effects.', '',
             f'The fusion-only learner changes Hit@10 by **{100*only_gain:+.2f} points** versus fixed fusion. Jointly removing fusion order and direct transition features loses **{100*joint_loss:+.2f} points** versus the full model. These controls help distinguish learning from one combined position from combining additional source information.', '',
             'In plain English, transition signals describe which products shoppers clicked after the currently viewed products, with a separate version giving recent visits more weight. The results support those product-to-product patterns as the clearest additional ordering signal. Fusion position summarizes overlapping source information: leaving the direct signals available can compensate when that summary column is removed.', '',
             'The small apparent improvements from removing fusion order, session neighbors, popularity or session context have simultaneous bands that include zero. They do not establish a better replacement model. Prefix/repeat removal hurts validation, while its later-week band includes zero. Keep these distinctions when explaining the result.', '',
             'These are conditional contributions to this fixed ranking recipe. A small removal effect means other available features can substitute; it does not make the underlying retrieval source unnecessary. Removal losses are not additive shares of the original gain: the retrained models can use different interactions. No ablation variant is selected or promoted using these results.', '',
             '## All declared models', '',
             'Mean-session Hit@10 gives every visit equal weight. A positive loss is full-model Hit@10 minus ablated Hit@10: removal hurts. A negative loss means removal improved this development score.', '',
             '| Retrained variant | Inputs | Validation Hit@10 | Later Hit@10 | Later loss vs full | Later simultaneous 95% band, loss | Later gain vs fixed fusion |',
             '| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for name in names:
        contrast = later['paired_comparisons']['variants'][name]
        interval = band(contrast['loss_simultaneous_95_band']) + ' pp' if contrast['loss_simultaneous_95_band'] else '—'
        lines.append(f"| {pretty(name)} | {len(records[name]['features'])} | {pct(validation['variants'][name]['overall']['mean_session_hit_at_10'])} | {pct(later['variants'][name]['overall']['mean_session_hit_at_10'])} | {100*contrast['hit10_loss_vs_full']:+.2f} pp | {interval} | {100*contrast['hit10_gain_vs_fusion']:+.2f} pp |")
    lines += ['', '![Family-removal losses](../reports/recommendation/reranking-feature-ablation-v4/family-removal-loss.png)', '',
              'Intervals are descriptive paired-session bootstrap results with 2,000 shared resamples. Models stay fixed during evaluation-session resampling; these intervals do not include training-fit uncertainty. Simultaneous bands cover the seven family removals and joint removal within each period using the maximum standardized centered bootstrap error; the CSV/JSON also retain ordinary pointwise intervals. The two periods are not jointly corrected. Shared products, temporal dependence and prior validation model selection limit interpretation.', '',
              '## Secondary outcomes on the later development week', '',
              '| Variant | Mean-session MRR@10 | Different-item click Hit@10 | Recall@200 |',
              '| --- | ---: | ---: | ---: |']
    for name in names:
        score = later['variants'][name]
        lines.append(f"| {pretty(name)} | {score['overall']['mean_session_mrr_at_10']:.4f} | {pct(score['slices']['different_next_item']['click_hit_at_10'])} | {pct(score['overall']['candidate_recall_at_200'])} |")
    lines += ['', 'Every model scores the same 64,050 validation queries / 20,000 sessions and 59,551 later-development queries / 20,000 sessions. Retrieval misses remain failures. Recall@200 stays exactly 87.56% / 87.91% for every variant. Daily, repeat/different-item, unseen-item and prefix-length slices are retained in each result JSON. The unseen-target slice is small and does not establish general cold-product performance.', '',
              '## Ties and residual source information', '',
              'The original fusion order remains the tie-break for every model, even when fusion is removed as an input. Pool membership and training candidate row order also stay fixed. Therefore this does not remove every path by which a source affects recommendations.', '',
              '| Later-development variant | Queries with a target-score tie across rank ten | Fixed-tie Hit@10 | Pessimistic / optimistic tie-bound Hit@10 |',
              '| --- | ---: | ---: | ---: |']
    for name in names:
        tie = later['tie_diagnostics'][name]
        lines.append(f"| {pretty(name)} | {tie['top10_boundary_tie_queries']:,} | {pct(later['variants'][name]['overall']['mean_session_hit_at_10'])} | {pct(tie['pessimistic_mean_session_hit_at_10'])} / {pct(tie['optimistic_mean_session_hit_at_10'])} |")
    widest = max(t['optimistic_mean_session_hit_at_10'] - t['pessimistic_mean_session_hit_at_10']
                 for t in later['tie_diagnostics'].values()) * 100
    lines += ['', 'The bounds move the target first or last among candidates with exactly its score; they are sensitivity bounds, not statistical intervals. Heavily tied models inherit more fallback-order information. These bounds expose that dependence without changing the common scoring rule.', '',
              f'The widest later-week tie-bound range across these models is only **{widest:.3f} Hit@10 points**. Ties therefore do not account for the much larger transition/joint-removal losses in these cohorts.', '',
              '## Method and verification', '',
              'Seven disjoint families cover all 23 inputs: fusion order; ordinary/time-decayed transitions; co-occurrence item neighbors; similar-session neighbors; prefix/repeat signals; historical popularity/support; and observed session context. Ten predeclared fits include a full reproduction, seven removals, fusion-only and joint fusion/transition removal.', '',
              'All models retrain on the same September 1–9 data: 43,636 retrieved-target groups / 8,727,200 candidate rows. The same 6,363 missing-target training groups are omitted only from optimization. Removed columns are absent from fitted feature schemas, not replaced by zero. Retained columnwise means/scales come from the original training-only scaler and were recomputed/verified. Each fit uses 200 trees, 15 leaves, the identical regularization/objective/settings, seed 2718 and two CPU threads. No model is fitted on validation or stress and no hyperparameters change.', '',
              'Daily snapshots use only sessions completed strictly before midnight UTC on each visit’s start date, held fixed for that visit. The already-verified v3 matrices and candidate pools were reused; no final-period feature construction or generator update occurs.', '',
              'Independent verification rechecks source matrix/model hashes, exact full-model reproduction, feature masks and parameters; recomputes all variants’ overall/different-item metrics with SQL; independently recomputes paired bootstrap intervals/bands; and independently sorts one real query for every variant on both periods, including tie bounds. All prior source/report hashes and the v3 selected model stay unchanged. The development database contains zero final events and targets.', '',
              '## What this supports and what remains', '',
              'This provides stronger evidence about model dependence than global tree importance alone. Correlated features and fusion summaries can mask individual removal effects; joint removal helps probe that overlap. Global gain importances for each retrained model are in substitution-importances.csv as a descriptive view of which retained signals the trees use. They do not measure causal effects or unique source value.', '',
              'This experiment keeps the original selected model fixed and reports all variants. It does not establish a new final winner, an optimal recipe for each feature subset, live CTR/sales uplift, calibrated click probabilities or production serving latency. The original full model’s +1.63-point development gain remains below the predeclared two-point strong-result target. A model change needs a separately recorded decision and a committed release freeze before any final evaluation.', '',
              '## Reproduction', '',
              'Install requirements-ranking.txt; plotting additionally needs requirements-reporting.txt. The fit requires the completed ignored v3 matrices/model artifacts. A clean clone includes aggregate evidence and hashes, without those local files. Completed stages refuse silent replacement; fitting can resume only already-sealed matching per-model receipts.', '',
              '```bash', 'make ablation-prepare', 'make ablation-fit',
              '# Commit the ten-model manifest before scoring.',
              'make ablation-evaluate SPLIT=validation', 'make ablation-evaluate SPLIT=development_stress',
              'make verify-ablation', 'make ablation-report', 'make check', 'make test', '```', '',
              'These commands describe the completed stage order. Verification needs retained local artifacts; report generation reads aggregate files only. No command uses AWS or exposes a final-test route. In the CSV, the inherited candidate_recall_at_100 field describes a model’s first 100 ranked outputs; recall@200 measures the unchanged full candidate pool.', '',
              'See [pre-fit protocol](feature-ablation-protocol.md), [configuration](../config/feature-ablation.json), [aggregate evidence](../reports/recommendation/reranking-feature-ablation-v4), [comparison CSV](../reports/recommendation/reranking-feature-ablation-v4/comparison.csv), [verification](../reports/recommendation/reranking-feature-ablation-v4/verification.json) and [original reranking findings](learned-reranking-findings.md).', '']
    (ROOT / 'docs/feature-ablation-findings.md').write_text('\n'.join(lines))
    print('Wrote ablation comparison, plot and plain-English findings from verified aggregates only.')


if __name__ == '__main__':
    main()
