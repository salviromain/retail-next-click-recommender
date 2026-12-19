#!/usr/bin/env python3
"""Render aggregate-only learned-reranking evidence; no events or model loading."""
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / 'config/learned-reranking.json').read_text())
REPORT = ROOT / 'reports/recommendation' / CONFIG['run_id']


def load(name):
    return json.loads((REPORT / (name + '.json')).read_text())


def pct(value):
    return f'{100 * value:.2f}%'


def main():
    validation, stress, fitted, verified = [load(n) for n in ('validation', 'development_stress', 'models', 'verification')]
    assert verified['independent_sql_metrics_recomputed'] and not verified['final_accessed']
    winner = validation['selected_learner']
    reference = validation['selected_reference']
    rows = []
    for split, result in [('validation', validation), ('development_stress', stress)]:
        entries = [('reference', n, s) for n, s in result['references'].items()]
        entries += [('learner', n, s) for n, s in result.get('learners', {winner: result.get('learner')}).items()]
        for kind, name, score in entries:
            rows.append({'split': split, 'kind': kind, 'method': name, **score['overall'],
                         'different_item_click_hit_at_10': score['slices']['different_next_item']['click_hit_at_10']})
    with (REPORT / 'comparison.csv').open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader(); writer.writerows(rows)

    fig, axes = plt.subplots(1, 2, figsize=(10, 4.6), sharey=True)
    colors = ['#687788', '#087f8c']
    for ax, split, result in zip(axes, ['Validation: Sep 10–16', 'Development stress: Sep 17–23'], [validation, stress]):
        learner = result.get('learners', {winner: result.get('learner')})[winner]
        values = [result['references']['fusion']['overall']['mean_session_hit_at_10'], learner['overall']['mean_session_hit_at_10']]
        bars = ax.bar(['Daily fusion', 'Selected learner'], [100*v for v in values], color=colors, width=.58)
        ax.bar_label(bars, labels=[pct(v) for v in values], padding=5, fontsize=11)
        ax.set_title(split); ax.set_ylim(0, 100); ax.grid(axis='y', alpha=.18); ax.set_axisbelow(True)
    axes[0].set_ylabel('Mean-session Hit@10 (%)')
    fig.suptitle(f'Learned ordering of the same 200 candidates\n{winner}', fontsize=13)
    fig.text(.5, .015, 'Fixed development cohorts · misses retained · final test untouched · $0 AWS', ha='center', fontsize=9)
    fig.tight_layout(rect=(0, .035, 1, 1))
    fig.savefig(REPORT / 'reranking-comparison.png', dpi=180); plt.close(fig)

    train = load('ranker_train-features')
    lines = ['# Does learned reranking add value?', '',
             'This is a local development experiment with daily historical retrieval snapshots. The learner changes the order of exactly the same 200 candidates. September 24–30 remains excluded; additional AWS spending is **$0**.', '',
             '## Result', '',
             'A Hit@10 means the actual next product is in the ten recommendations. Mean-session Hit@10 gives every visit equal weight. MRR rewards putting the actual next product nearer the top. Recall@200 measures whether retrieval supplied the product at all; reranking cannot fix a missing candidate.', '',
             f'Validation selected **{winner}**, then its unchanged fitted artifact was scored on the later development week. The strongest validation-selected refreshed reference is **{reference}**.', '',
             '| Period | Daily fusion mean-session Hit@10 | Selected learner | Gain | Fusion / learner mean-session MRR@10 | Recall@200, both |',
             '| --- | ---: | ---: | ---: | ---: | ---: |']
    for label, result in [('Validation', validation), ('Development stress', stress)]:
        a = result['references']['fusion']['overall']
        b = result.get('learners', {winner: result.get('learner')})[winner]['overall']
        lines.append(f"| {label} | {pct(a['mean_session_hit_at_10'])} | {pct(b['mean_session_hit_at_10'])} | {100*(b['mean_session_hit_at_10']-a['mean_session_hit_at_10']):+.2f} pp | {a['mean_session_mrr_at_10']:.4f} / {b['mean_session_mrr_at_10']:.4f} | {pct(b['candidate_recall_at_200'])} |")
    if reference == 'fusion':
        lines += ['', 'Fusion is also the strongest validation-selected behavioral reference. The two named comparisons therefore use the same baseline and provide one distinct comparison.']
    lines += ['', '![Same-pool comparison](../reports/recommendation/causal-learned-reranking-v3/reranking-comparison.png)', '',
              '## Predeclared decision rule', '',
              'A strong result requires at least +2 absolute mean-session Hit@10 points against both same-pool fusion and the strongest validation-selected reference, no more than 1% relative mean-session MRR loss, no more than 2 points of different-item click Hit@10 loss, and a positive paired session-bootstrap interval.', '',
              '| Stress comparison | Hit@10 gain | Relative MRR change | Different-item click Hit@10 gain | Paired 95% interval, Hit@10 gain | Passes all criteria |',
              '| --- | ---: | ---: | ---: | ---: | --- |']
    for label, decision in stress['decision'].items():
        interval = stress['paired_comparisons'][label]['paired_hit10']['percentile_95_interval']
        lines.append(f"| {label} | {100*decision['mean_session_hit10_gain']:+.2f} pp | {100*decision['mean_session_mrr_relative_change']:+.2f}% | {100*decision['different_item_click_hit10_gain']:+.2f} pp | [{100*interval[0]:+.2f}, {100*interval[1]:+.2f}] pp | {'Yes' if decision['passes_strong_rule'] else 'No'} |")
    if stress['passes_strong_rule_against_both']:
        lines += ['', '**The selected learner meets the predeclared strong-result rule on development stress.** It is a candidate for a separately frozen final evaluation, with no final result established yet.']
    else:
        gain = stress['decision']['same_pool_fusion']['mean_session_hit10_gain']
        interval = stress['paired_comparisons']['same_pool_fusion']['paired_hit10']['percentile_95_interval']
        if gain > 0 and interval[0] > 0:
            lines += ['', f'**Learned ordering adds a modest measured development gain: {100*gain:.2f} Hit@10 points over refreshed fusion.** The selected learner does not meet the full predeclared strong-result rule; assess the individual thresholds above. Keep the refreshed reference available and retain this frozen selection for any separately declared final evaluation.']
        else:
            lines += ['', '**The selected learner does not meet the full predeclared strong-result rule.** Interpret individual gains and tradeoffs above; keep the refreshed behavioral reference available. Do not claim final superiority or silently select a different learner using stress scores.']
    lines += ['', 'Intervals use 2,000 paired session-bootstrap replicates. They describe these sampled development sessions; shared items, temporal dependence and model selection limit broader inference.', '',
              '## Every declared validation model', '',
              '| Model | Mean-session Hit@10 | Mean-session MRR@10 | Click Hit@10 | Different-item click Hit@10 | Fit seconds |',
              '| --- | ---: | ---: | ---: | ---: | ---: |']
    for record in fitted['models']:
        name = record['spec']['name']; score = validation['learners'][name]; overall = score['overall']
        lines.append(f"| {name} | {pct(overall['mean_session_hit_at_10'])} | {overall['mean_session_mrr_at_10']:.4f} | {pct(overall['click_hit_at_10'])} | {pct(score['slices']['different_next_item']['click_hit_at_10'])} | {record['fit_seconds']:.1f} |")
    runners = [n for n in validation['learners'] if n != winner]
    runner = max(runners, key=lambda n: validation['learners'][n]['overall']['mean_session_hit_at_10'])
    gap = validation['learners'][winner]['overall']['mean_session_hit_at_10'] - validation['learners'][runner]['overall']['mean_session_hit_at_10']
    if gap < .001:
        lines += ['', f'The validation Hit@10 difference between {winner} and {runner} is only {100*gap:.4f} percentage points. This does not establish a robust advantage over the neighboring configuration. We retain the frozen selection for stress; smaller-model serving tradeoffs remain to be measured.']
    lines += ['', 'Selection used mean-session Hit@10, then mean-session MRR@10, then predeclared configuration order. Only the winner was scored on stress. No validation refit or stress retuning occurred.', '',
              '## Later-period diagnostics', '',
              '| Stress slice | Queries | Fusion click Hit@10 | Learner click Hit@10 |',
              '| --- | ---: | ---: | ---: |']
    for name, score in stress['learner']['slices'].items():
        baseline = stress['references']['fusion']['slices'][name]
        if score['queries']:
            lines.append(f"| {name} | {score['queries']:,} | {pct(baseline['click_hit_at_10'])} | {pct(score['click_hit_at_10'])} |")
    lines += ['', '| Prediction date, UTC | Queries | Fusion mean-session Hit@10 | Learner mean-session Hit@10 |',
              '| --- | ---: | ---: | ---: |']
    for day, score in stress['learner']['daily'].items():
        baseline = stress['references']['fusion']['daily'][day]
        lines.append(f"| {day} | {score['queries']:,} | {pct(baseline['mean_session_hit_at_10'])} | {pct(score['mean_session_hit_at_10'])} |")
    lines += ['', 'Slice scores are descriptive and do not replace the predeclared overall decision. A session can contribute queries to more than one prediction date; daily macro scores are not components to average into the overall session metric.', '',
              '## What the dataset and checks establish', '',
              f"Training uses the original **{train['queries']:,} prefixes / {train['sessions']:,} complete sessions**, regenerated into **{train['candidate_rows']:,} candidate rows** from nine September 1–9 snapshots. The target is retrieved for {train['queries_with_target']:,} groups ({pct(train['candidate_recall_at_200'])}); {train['queries_without_target']:,} missing-target groups are omitted only from optimization. Fitting uses {fitted['optimization_rows']:,} rows, 23 features and two CPU threads per model.", '',
              'Each snapshot includes sessions completed strictly before midnight UTC on the evaluated visit’s start date and stays fixed for that entire visit. No evaluated session enters its own snapshot. The same causal feature function and candidate policy serve training, validation and stress. Earlier completed development visits may enter subsequent snapshots; ranker weights and preprocessing remain training-only.', '',
              'Validation uses 64,050 queries from 20,000 complete sessions; stress uses 59,551 from 20,000. These are the original deterministic evaluation cohorts. All retrieval misses remain zero-hit examples. Candidate IDs, query/session IDs, dates, targets, labels and weights are excluded from model input. Candidate construction occurs before labels are attached.', '',
              'Reciprocal source ranks and log-transformed counts/scores are standardized using optimization-eligible training rows only. Pairwise learning repeats inverse-session-prefix query weights across each 200-row group; pointwise fitting divides query weight among rows and balances training classes. Scores are ranking preferences, not calibrated click probabilities.', '',
              'Independent verification scans all candidate rows for unique pools, correct labels/weights and no positive injection; recomputes real features and snapshot boundaries; reproduces all eight refreshed baseline ranks on every evaluation query; recomputes learned metrics with separate SQL; and reproduces one real selected-model query and its additive explanation. Source development data contain zero final-period events. V1/v2 code and report hashes are unchanged.', '',
              '## Explaining the model', '',
              'The following global importances describe which available signals the selected model uses. Tree split gain and standardized linear coefficients have different units. Correlated signals can share or substitute importance; this is neither a causal explanation nor evidence of product quality.', '',
              'In plain English, `fusion_rank` is the original position after combining the retrieval sources. `time_decay_transition_rank` is the position suggested by recent product-to-product click patterns. Co-occurrence signals describe products viewed in the same earlier visits, while session-neighbor signals come from earlier visits similar to the observed prefix. Global importance describes use of a signal; the local contribution example explains how those signals move an individual score.', '',
              '| Signal | Importance | Kind |', '| --- | ---: | --- |']
    with (REPORT / 'feature-importance.csv').open() as handle:
        for row in list(csv.DictReader(handle))[:10]:
            lines.append(f"| {row['feature']} | {float(row['importance']):.4g} | {row['type']} |")
    lines += ['', 'A local real-query example records the three highest-scoring candidate IDs, their original fusion ranks and five largest additive contributions. Contributions plus the intercept/base value reproduce model scores numerically. It stays under ignored `data/processed/recommendation/causal-learned-reranking-v3/learned-explanation-example.json`; individual browsing sequences are not committed.', '',
              '## Limits and next deliverables', '',
              'This isolates ranking value from retrieval value, with a linear model as a simpler comparison. A retrained feature-family removal ablation is not part of these six configurations. Daily and repeat/different-item, unseen-item and prefix-length slices are retained in the aggregate JSON. Training and batch evaluation timings are not a production latency benchmark; local serving parity, initialization/memory measurements and AWS packaging remain to be built.', '',
              'Both evaluation periods were already development evidence. The 2014 dataset supplies anonymous item IDs and observed clicks, without randomized exposure, stable customer identity or product descriptions. These results do not establish live CTR, sales gains or general retail performance. Before final access, define the daily refresh policy for the reserved dates, any refit schedule and the exact selected artifacts in a new committed freeze. The current experiment does not create a final-test reader.', '',
              '## Evidence and reproduction', '',
              'Install Python 3.12 dependencies from `requirements-ranking.txt`; plotting additionally uses `requirements-reporting.txt`. A clean clone contains aggregate reports and hashes, without raw events, matrices or model artifacts. The completed generation, fit, validation and stress stages refuse silent overwrites.', '',
              '```bash',
              'python -m pip install -r requirements-ranking.txt -r requirements-reporting.txt',
              'make rerank-snapshots',
              'make rerank-features SPLIT=ranker_train',
              'make verify-rerank-features SPLIT=ranker_train',
              'make rerank-features SPLIT=validation',
              'make verify-rerank-features SPLIT=validation',
              'make rerank-features SPLIT=development_stress',
              'make verify-rerank-features SPLIT=development_stress',
              'make rerank-fit', 'make rerank-validate',
              '# Commit models.json, validation.json and selection.json before stress scoring.',
              'make rerank-stress', 'make verify-rerank', 'make rerank-report', 'make check', 'make test', '```', '',
              'The commands assume the completed v1 development database and v2 retrieval artifacts already exist. They describe the stage order, not an instruction to overwrite this completed run. Use the verification/report targets to check retained artifacts; a new experiment needs its own declared run. The independent verifier needs retained ignored local artifacts. The chart/report generator reads aggregate files only; offline project checks need neither events nor cloud access. In the CSV, the inherited `candidate_recall_at_100` field means the target is in that method’s first 100 outputs; only recall@200 describes coverage of the fixed full reranking pool.', '',
              'See [the protocol](learned-reranking-protocol.md), [fixed six-model configuration](../config/learned-reranking.json), [all run evidence](../reports/recommendation/causal-learned-reranking-v3), [comparison CSV](../reports/recommendation/causal-learned-reranking-v3/comparison.csv), [selection](../reports/recommendation/causal-learned-reranking-v3/selection.json) and [verification](../reports/recommendation/causal-learned-reranking-v3/verification.json).', '']
    (ROOT / 'docs/learned-reranking-findings.md').write_text('\n'.join(lines))
    print(f'Wrote aggregate comparison, chart and findings for {winner}. No raw data or model loading.')


if __name__ == '__main__':
    main()
