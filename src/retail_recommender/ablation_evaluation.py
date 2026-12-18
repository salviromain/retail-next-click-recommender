"""Score every predeclared ablation; no winner selection or test-period route."""
import datetime as dt
import json
import time

import duckdb
import numpy as np
from threadpoolctl import threadpool_limits

from . import ablation as experiment
from .ablation_statistics import paired_contrasts, ranks_and_tie_bounds
from .data import ROOT, sha, sql_path, write_json
from .evaluation import metrics
from .reranking_models import summarize


def score_model(bundle, x, positions):
    """All 200 candidates per query, with the original deterministic tie rule."""
    output = [[], [], [], []]
    indexes = bundle['feature_indexes']
    width = 200
    for begin in range(0, len(positions), 500):
        end = min(begin + 500, len(positions))
        part = np.asarray(x[begin*width:end*width])[:, indexes]
        part = (part - bundle['mean']) / bundle['scale']
        with threadpool_limits(limits=experiment.CONFIG['cpu_threads_per_fit']):
            scores = bundle['model'].booster_.predict(part, num_threads=experiment.CONFIG['cpu_threads_per_fit'])
        for target, values in zip(output, ranks_and_tie_bounds(scores, positions[begin:end])):
            target.append(values)
    return tuple(np.concatenate(parts) for parts in output)


def checkpointed_scores(split, record, x, positions):
    """Resume only hash-matching development predictions, without rewriting results."""
    folder = experiment.LOCAL / 'evaluation-checkpoints' / split
    folder.mkdir(parents=True, exist_ok=True)
    name = record['variant']['name']
    path, receipt = folder / (name + '.npz'), folder / (name + '.json')
    identity = {'config_sha256': sha(experiment.CONFIG_PATH), 'evaluation_code_sha256': sha(__file__),
                'statistics_code_sha256': sha(ROOT / 'src/retail_recommender/ablation_statistics.py'),
                'inputs_sha256': sha(experiment.REPORT / 'inputs.json'),
                'artifact_sha256': record['artifact_sha256'], 'queries': len(positions)}
    if receipt.exists():
        saved = json.loads(receipt.read_text())
        assert all(saved[key] == value for key, value in identity.items())
        assert saved['predictions_sha256'] == sha(path)
        with np.load(path) as arrays:
            result = tuple(arrays[field] for field in ['rank', 'optimistic', 'pessimistic', 'tied'])
        print(f'{split}: resume sealed predictions for {name}', flush=True)
        return result, saved['score_seconds']
    if path.exists():
        raise FileExistsError('Unsealed prediction checkpoint exists; do not silently overwrite it')
    started = time.perf_counter()
    bundle = experiment.load_model(record)
    result = score_model(bundle, x, positions)
    seconds = time.perf_counter() - started
    np.savez(path, **dict(zip(['rank', 'optimistic', 'pessimistic', 'tied'], result)))
    write_json(receipt, {**identity, 'predictions_sha256': sha(path), 'score_seconds': seconds})
    return result, seconds


def evaluate(split):
    experiment.require_split(split, evaluation=True)
    path = experiment.REPORT / (split + '.json')
    if path.exists():
        raise FileExistsError('Ablation period already evaluated; do not overwrite or retune')
    inputs = experiment.verified_inputs()
    fitted = json.loads((experiment.REPORT / 'models.json').read_text())
    assert fitted['inputs_sha256'] == sha(experiment.REPORT / 'inputs.json')
    assert fitted['fit_code_sha256'] == sha(ROOT / 'src/retail_recommender/ablation.py')
    assert fitted['config_sha256'] == sha(experiment.CONFIG_PATH)
    assert [r['variant'] for r in fitted['models']] == experiment.CONFIG['variants']
    folder = experiment.verify_matrix(split, inputs)
    con = duckdb.connect()
    frame = con.execute('SELECT * FROM read_parquet(?) ORDER BY query_id', [str(folder / 'queries.parquet')]).fetchdf()
    original = con.execute('SELECT * FROM read_parquet(?) ORDER BY query_id',
                           [str(experiment.source_data.LOCAL / (split + '-predictions.parquet'))]).fetchdf()
    con.close()
    np.testing.assert_array_equal(frame.query_id.to_numpy(), original.query_id.to_numpy())
    expected_field = 'lambdarank_leaves15_trees200_rank' if split == 'validation' else 'selected_learner_rank'
    x = np.load(folder / 'features.npy', mmap_mode='r')
    positions = frame.fusion_rank.to_numpy(dtype=int)
    ranks = {'fusion': positions}
    saved = frame.copy()
    scores = {}
    timings = {}
    tie_diagnostics = {}
    for record in fitted['models']:
        name = record['variant']['name']
        print(f'{split}: score {name}', flush=True)
        (rank, optimistic, pessimistic, tied), score_seconds = checkpointed_scores(split, record, x, positions)
        analysis_started = time.perf_counter()
        assert np.array_equal(rank > 0, positions > 0)
        assert np.all(optimistic <= rank) and np.all(rank <= pessimistic)
        if name == 'full_reproduction':
            np.testing.assert_array_equal(rank, original[expected_field].to_numpy())
        ranks[name] = rank
        saved[name + '_rank'] = rank
        saved[name + '_optimistic_rank'] = optimistic
        saved[name + '_pessimistic_rank'] = pessimistic
        saved[name + '_target_tied'] = tied
        scores[name] = summarize(frame, rank)
        best = metrics(frame, optimistic)
        worst = metrics(frame, pessimistic)
        boundary = (optimistic > 0) & (optimistic <= 10) & (pessimistic > 10)
        tie_diagnostics[name] = {'target_score_tied_queries': int(tied.sum()),
                                 'top10_boundary_tie_queries': int(boundary.sum()),
                                 'fixed_tie_hits_that_could_miss': int(((rank > 0) & (rank <= 10) & boundary).sum()),
                                 'optimistic_mean_session_hit_at_10': best['mean_session_hit_at_10'],
                                 'pessimistic_mean_session_hit_at_10': worst['mean_session_hit_at_10'],
                                 'optimistic_click_hit_at_10': best['click_hit_at_10'],
                                 'pessimistic_click_hit_at_10': worst['click_hit_at_10']}
        timings[name] = score_seconds + time.perf_counter() - analysis_started
        print(json.dumps({'model': name, 'hit10': scores[name]['overall']['mean_session_hit_at_10'],
                          'mrr10': scores[name]['overall']['mean_session_mrr_at_10'], 'seconds': timings[name]}), flush=True)
    removal_names = [v['name'] for v in experiment.CONFIG['variants']
                     if v['kind'] in ['leave_one_family_out', 'joint_removal']]
    intervals = paired_contrasts(frame, ranks, removal_names,
                                experiment.CONFIG['bootstrap']['replicates'], experiment.CONFIG['bootstrap']['seed'])
    con = duckdb.connect()
    con.register('predictions', saved)
    prediction_path = experiment.LOCAL / (split + '-predictions.parquet')
    con.execute(f'COPY predictions TO {sql_path(prediction_path)} (FORMAT PARQUET, COMPRESSION ZSTD)')
    con.close()
    assert experiment.reference_seals() == inputs['reference_report_and_code_hashes']
    write_json(path, {'evaluated_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(), 'split': split,
               'queries': len(frame), 'sessions': int(frame.session_id.nunique()), 'variants': scores,
               'fusion': summarize(frame, positions), 'paired_comparisons': intervals,
               'tie_diagnostics': tie_diagnostics, 'evaluation_seconds': timings,
               'predictions_sha256': sha(prediction_path), 'config_sha256': sha(experiment.CONFIG_PATH),
               'inputs_sha256': sha(experiment.REPORT / 'inputs.json'),
               'models_manifest_sha256': sha(experiment.REPORT / 'models.json'),
               'evaluation_code_sha256': sha(__file__),
               'statistics_code_sha256': sha(ROOT / 'src/retail_recommender/ablation_statistics.py'),
               'full_control_ranks_match_every_v3_query': True, 'candidate_coverage_unchanged': True,
               'all_variants_reported_without_selection': True, 'final_accessed': False, 'aws_spend_usd': 0.0})
