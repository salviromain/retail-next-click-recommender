#!/usr/bin/env python3
"""Independent saved-prediction checks and real-query replay for all ablations."""
import argparse
import datetime as dt
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

import duckdb
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from retail_recommender import ablation as experiment
from retail_recommender.data import ROOT, connect_snapshot, sha, write_json


def independent_intervals(frame, result):
    """Recompute intervals from grouped saved hits, without scorer/statistics helpers."""
    names = list(result['variants'])
    fields = ['fusion_rank'] + [name + '_rank' for name in names]
    hit = frame[fields].gt(0) & frame[fields].le(10)
    hit['session_id'] = frame.session_id
    session = hit.groupby('session_id', sort=True).mean().to_numpy(dtype=np.float64)
    means = session.mean(axis=0)
    full = names.index('full_reproduction') + 1
    removal = result['paired_comparisons']['simultaneous_contrasts']
    columns = [names.index(name) + 1 for name in removal]
    rng = np.random.default_rng(experiment.CONFIG['bootstrap']['seed'])
    repeated = []
    for _ in range(experiment.CONFIG['bootstrap']['replicates'] // 20):
        indices = rng.integers(0, len(session), size=(20, len(session)))
        repeated.append(np.mean(session[indices], axis=1))
    repeated = np.concatenate(repeated)
    sampled = repeated[:, [full]] - repeated[:, columns]
    differences = means[full] - means[columns]
    sd = np.std(sampled, axis=0, ddof=1)
    active = sd > 1e-12
    normalized = np.zeros_like(sampled)
    normalized[:, active] = np.abs(sampled[:, active] - differences[active]) / sd[active]
    critical = np.quantile(np.max(normalized, axis=1), .95)
    np.testing.assert_allclose(critical, result['paired_comparisons']['simultaneous_critical_value'], atol=1e-11)
    for i, name in enumerate(names, 1):
        saved = result['paired_comparisons']['variants'][name]
        np.testing.assert_allclose(saved['hit10_gain_vs_fusion'], means[i] - means[0], atol=1e-11)
        np.testing.assert_allclose(saved['hit10_loss_vs_full'], means[full] - means[i], atol=1e-11)
        np.testing.assert_allclose(saved['gain_pointwise_95_interval'],
                                   np.quantile(repeated[:, i] - repeated[:, 0], [.025, .975]), atol=1e-11)
        np.testing.assert_allclose(saved['loss_pointwise_95_interval'],
                                   np.quantile(repeated[:, full] - repeated[:, i], [.025, .975]), atol=1e-11)
        if name in removal:
            j = removal.index(name)
            spread = sd[j] if active[j] else 0
            expected = differences[j] + np.array([-1, 1]) * critical * spread
            np.testing.assert_allclose(saved['loss_simultaneous_95_band'], expected, atol=1e-11)


def sql_scores(con, field, where='TRUE'):
    quoted = '"' + field.replace('"', '""') + '"'
    click = con.execute(f'''SELECT count(*),
        avg(cast({quoted} BETWEEN 1 AND 10 AS DOUBLE)),
        avg(CASE WHEN {quoted} BETWEEN 1 AND 10 THEN 1.0/{quoted} ELSE 0 END),
        avg(cast({quoted}>0 AS DOUBLE)) FROM predictions WHERE {where}''').fetchall()[0]
    session = con.execute(f'''SELECT avg(h),avg(m) FROM (SELECT session_id,
        avg(cast({quoted} BETWEEN 1 AND 10 AS DOUBLE)) h,
        avg(CASE WHEN {quoted} BETWEEN 1 AND 10 THEN 1.0/{quoted} ELSE 0 END) m
        FROM predictions WHERE {where} GROUP BY session_id)''').fetchall()[0]
    return {'queries': click[0], 'click_hit_at_10': click[1], 'click_mrr_at_10': click[2],
            'candidate_recall_at_200': click[3], 'mean_session_hit_at_10': session[0],
            'mean_session_mrr_at_10': session[1]}


def verify():
    inputs = experiment.verified_inputs()
    fitted = json.loads((experiment.REPORT / 'models.json').read_text())
    assert fitted['inputs_sha256'] == sha(experiment.REPORT / 'inputs.json')
    assert fitted['config_sha256'] == sha(experiment.CONFIG_PATH)
    assert fitted['fit_code_sha256'] == sha(ROOT / 'src/retail_recommender/ablation.py')
    assert [r['variant'] for r in fitted['models']] == experiment.CONFIG['variants']
    assert fitted['models'][0]['booster_text_sha256'] == inputs['control_booster_text_sha256']
    _, original_bundle = experiment.control_bundle()
    # Hash all retained matrices, including the training labels and weights.
    for split in experiment.SPLITS:
        experiment.verify_matrix(split, inputs)
    importance = []
    bundles = {}
    for record in fitted['models']:
        name = record['variant']['name']
        bundle = experiment.load_model(record)
        assert bundle['parameters'] == record['parameters']
        assert record == json.loads((experiment.REPORT / 'fits' / (name + '.json')).read_text())
        expected_parameters = dict(experiment.source_data.CONFIG['lightgbm'], n_jobs=2,
                                   random_state=experiment.CONFIG['seed'], num_leaves=15, n_estimators=200)
        assert record['parameters'] == expected_parameters
        actual_parameters = bundle['model'].get_params(deep=False)
        for parameter, value in expected_parameters.items():
            assert actual_parameters[parameter] == value, (name, parameter)
        assert record['fit_code_sha256'] == fitted['fit_code_sha256']
        assert record['config_sha256'] == sha(experiment.CONFIG_PATH)
        assert record['inputs_sha256'] == sha(experiment.REPORT / 'inputs.json')
        indices = bundle['feature_indexes']
        np.testing.assert_array_equal(bundle['mean'], original_bundle['mean'][indices])
        np.testing.assert_array_equal(bundle['scale'], original_bundle['scale'][indices])
        assert bundle['model'].n_features_in_ == len(record['features'])
        for feature, gain in zip(bundle['features'], bundle['model'].booster_.feature_importance(importance_type='gain')):
            importance.append({'variant': name, 'feature': feature, 'split_gain': float(gain)})
        bundles[name] = bundle
    result_hashes = {}
    for split in experiment.CONFIG['evaluation_splits']:
        experiment.require_split(split, evaluation=True)
        result = json.loads((experiment.REPORT / (split + '.json')).read_text())
        assert result['models_manifest_sha256'] == sha(experiment.REPORT / 'models.json')
        assert result['config_sha256'] == sha(experiment.CONFIG_PATH)
        assert result['inputs_sha256'] == sha(experiment.REPORT / 'inputs.json')
        assert result['evaluation_code_sha256'] == sha(ROOT / 'src/retail_recommender/ablation_evaluation.py')
        assert result['statistics_code_sha256'] == sha(ROOT / 'src/retail_recommender/ablation_statistics.py')
        assert list(result['variants']) == [v['name'] for v in experiment.CONFIG['variants']]
        expected_removals = [v['name'] for v in experiment.CONFIG['variants']
                             if v['kind'] in ['leave_one_family_out', 'joint_removal']]
        assert result['paired_comparisons']['simultaneous_contrasts'] == expected_removals
        assert result['paired_comparisons']['replicates'] == experiment.CONFIG['bootstrap']['replicates']
        assert result['paired_comparisons']['seed'] == experiment.CONFIG['bootstrap']['seed']
        prior = json.loads((experiment.source_data.REPORT / (split + '.json')).read_text())
        np.testing.assert_allclose(
            result['paired_comparisons']['variants']['full_reproduction']['gain_pointwise_95_interval'],
            prior['paired_comparisons']['same_pool_fusion']['paired_hit10']['percentile_95_interval'], atol=1e-11)
        path = experiment.LOCAL / (split + '-predictions.parquet')
        assert result['predictions_sha256'] == sha(path)
        con = duckdb.connect()
        frame = con.execute('SELECT * FROM read_parquet(?) ORDER BY query_id', [str(path)]).fetchdf()
        base = con.execute('SELECT * FROM read_parquet(?) ORDER BY query_id',
                           [str(experiment.source_data.LOCAL / (split + '-predictions.parquet'))]).fetchdf()
        for field in ['query_id', 'session_id', 'target_item', 'fusion_rank']:
            np.testing.assert_array_equal(frame[field].to_numpy(), base[field].to_numpy())
        expected = 'lambdarank_leaves15_trees200_rank' if split == 'validation' else 'selected_learner_rank'
        np.testing.assert_array_equal(frame.full_reproduction_rank.to_numpy(), base[expected].to_numpy())
        assert frame.target_time.max().isoformat() < '2014-09-24'
        assert frame.query_id.is_unique and len(frame) == result['queries']
        con.register('predictions', frame)
        folder = experiment.source_data.LOCAL / 'matrices' / split
        raw = np.load(folder / 'features.npy', mmap_mode='r')
        # One target-present real query from every variant, independently sorted.
        row_index = int(np.flatnonzero(frame.fusion_rank.to_numpy() > 0)[0])
        target_position = int(frame.fusion_rank.iloc[row_index])
        for record in fitted['models']:
            name = record['variant']['name']
            field = name + '_rank'
            assert np.array_equal(frame[field].to_numpy() > 0, frame.fusion_rank.to_numpy() > 0)
            for metric, value in sql_scores(con, field).items():
                np.testing.assert_allclose(result['variants'][name]['overall'][metric], value, atol=1e-11)
            different = sql_scores(con, field, 'target_item<>last_item')
            for metric, value in different.items():
                np.testing.assert_allclose(result['variants'][name]['slices']['different_next_item'][metric], value, atol=1e-11)
            best, worst = frame[name + '_optimistic_rank'].to_numpy(), frame[name + '_pessimistic_rank'].to_numpy()
            actual = frame[field].to_numpy()
            assert np.all(best <= actual) and np.all(actual <= worst)
            boundary = (best > 0) & (best <= 10) & (worst > 10)
            tied = result['tie_diagnostics'][name]
            assert int(boundary.sum()) == tied['top10_boundary_tie_queries']
            assert int(frame[name + '_target_tied'].sum()) == tied['target_score_tied_queries']
            assert int(((actual > 0) & (actual <= 10) & boundary).sum()) == tied['fixed_tie_hits_that_could_miss']
            for suffix, label in [('optimistic', 'optimistic'), ('pessimistic', 'pessimistic')]:
                score = sql_scores(con, name + '_' + suffix + '_rank')
                for metric in ['click_hit_at_10', 'mean_session_hit_at_10']:
                    np.testing.assert_allclose(tied[label + '_' + metric], score[metric], atol=1e-11)
            bundle = bundles[name]
            values = np.asarray(raw[row_index*200:(row_index+1)*200])[:, bundle['feature_indexes']]
            values = (values - bundle['mean']) / bundle['scale']
            with threadpool_limits(limits=2):
                scores = bundle['model'].booster_.predict(values, num_threads=2)
            ordered = np.lexsort((np.arange(200), -scores))
            reproduced = int(np.flatnonzero(ordered == target_position-1)[0]) + 1
            target_score = scores[target_position-1]
            assert reproduced == actual[row_index]
            assert int(np.sum(scores > target_score)) + 1 == best[row_index]
            assert int(np.sum(scores >= target_score)) == worst[row_index]
        independent_intervals(frame, result)
        con.close()
        result_hashes[split] = sha(experiment.REPORT / (split + '.json'))
        print(f'Independent {split}: all ten metrics, tie bounds, paired bands and real-query ranks passed', flush=True)
    con = connect_snapshot('validation')
    assert con.execute("SELECT count(*) FROM events WHERE ts>='2014-09-24'").fetchall()[0][0] == 0
    assert con.execute("SELECT count(*) FROM queries WHERE target_time>='2014-09-24'").fetchall()[0][0] == 0
    con.close()
    assert inputs['reference_report_and_code_hashes'] == experiment.reference_seals()
    pd.DataFrame(importance).to_csv(experiment.REPORT / 'substitution-importances.csv', index=False)
    write_json(experiment.REPORT / 'verification.json', {
        'verified_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(), 'verifier_code_sha256': sha(__file__),
        'config_sha256': sha(experiment.CONFIG_PATH), 'inputs_sha256': sha(experiment.REPORT / 'inputs.json'),
        'models_sha256': sha(experiment.REPORT / 'models.json'), 'result_hashes': result_hashes,
        'importance_sha256': sha(experiment.REPORT / 'substitution-importances.csv'),
        'models_verified': len(fitted['models']), 'source_matrix_hashes_rechecked': True,
        'full_booster_and_all_reference_ranks_exactly_reproduced': True,
        'removed_columns_absent_from_every_fitted_model': True, 'same_fixed_hyperparameters': True,
        'sql_metrics_and_independent_bootstrap_bands_passed': True,
        'real_query_replays': len(fitted['models']) * 2, 'tie_bounds_verified': True,
        'v3_selected_model_and_all_prior_reports_unchanged': True,
        'final_event_rows': 0, 'final_target_rows': 0, 'final_accessed': False, 'aws_spend_usd': 0.0})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--split')
    args = parser.parse_args()
    if args.split is not None:
        experiment.require_split(args.split, evaluation=True)
        parser.error('Verification checks both declared periods; omit --split')
    verify()
