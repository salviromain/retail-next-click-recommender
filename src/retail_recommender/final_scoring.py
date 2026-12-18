"""Only the committed selected learner and fusion can score the final cohort."""
from collections import OrderedDict
import hashlib
import json
import pickle
import time

import duckdb
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from . import final_release as release
from .data import ROOT, SETTINGS, sha, sql_path, write_json
from .final_metrics import comparisons, decision
from .reranking_models import transform_features, target_ranks
from .training import candidate_features, FEATURES


def features_for_prefix(model, prefix, elapsed_seconds, cache):
    """No target/label/visit-end inputs; cache only context-limited retrieval."""
    key = tuple(int(i) for i in prefix[-SETTINGS['prefix_context_limit']:])
    if key in cache:
        rankings, native = cache.pop(key); cache[key] = (rankings, native)
    else:
        rankings, native = model.rank_all(prefix); cache[key] = (rankings, native)
        if len(cache) > release.CONFIG['retrieval_cache_prefixes']:
            cache.popitem(last=False)
    feature = candidate_features(model, prefix, elapsed_seconds, rankings, native)
    assert len(feature) == 200 and feature.candidate_item.is_unique
    return feature.candidate_item.to_numpy(dtype=np.int64), transform_features(feature[FEATURES].to_numpy(dtype=np.float32))


def predict_selected(bundle, transformed):
    values = (transformed-bundle['mean'])/bundle['scale']
    with threadpool_limits(limits=release.CONFIG['cpu_threads']):
        scores = bundle['model'].booster_.predict(values, num_threads=release.CONFIG['cpu_threads'])
    assert np.isfinite(scores).all()
    return scores.reshape(-1, 200)


def evaluate_batch(rows, model, bundle, cache):
    pools, transformed, construction_times = [], [], []
    for row in rows:
        started = time.perf_counter()
        pool, feature = features_for_prefix(model, row.prefix_items.tolist(), float(row.elapsed_seconds), cache)
        pools.append(pool); transformed.append(feature)
        construction_times.append((time.perf_counter()-started)*1000)
    pool = np.stack(pools)
    started = time.perf_counter()
    scores = predict_selected(bundle, np.concatenate(transformed))
    model_seconds = time.perf_counter()-started
    # Predictions are complete before the first observed label is examined.
    labels = np.array([int(row.target_item) for row in rows], dtype=np.int64)
    match = pool == labels[:, None]
    positions = np.where(match.any(axis=1), match.argmax(axis=1)+1, 0)
    learned = target_ranks(scores, positions)
    output = []
    for index, row in enumerate(rows):
        known = model.item_index.get(int(labels[index]))
        output.append({'query_id': row.query_id, 'session_id': int(row.session_id), 'position': int(row.position),
                       'session_start': row.session_start, 'session_end': row.session_end,
                       'snapshot_cutoff': row.snapshot_cutoff, 'prediction_time': row.prediction_time,
                       'target_time': row.target_time, 'target_item': int(labels[index]),
                       'last_item': int(row.prefix_items[-1]), 'target_in_history': known is not None,
                       'target_history_clicks': int(model.counts[known]) if known is not None else 0,
                       'fusion_rank': int(positions[index]), 'learner_rank': int(learned[index]),
                       'pool_items': pool[index].tolist(), 'learned_scores': scores[index].tolist()})
    return pd.DataFrame(output), {'feature_construction_ms': construction_times, 'model_batch_seconds': model_seconds}


def catalog_coverage(con, path, catalog):
    selected = {'fusion': set(), 'learner': set()}
    cursor = con.execute('SELECT pool_items,learned_scores FROM read_parquet(?)', [str(path)])
    while True:
        chunk = cursor.fetch_df_chunk(1)
        if chunk.empty:
            break
        pools = np.stack(chunk.pool_items.to_list())
        scores = np.stack(chunk.learned_scores.to_list())
        ordered = np.argsort(-scores, axis=1, kind='stable')[:, :10]
        selected['fusion'].update(np.unique(pools[:, :10]).tolist())
        selected['learner'].update(np.unique(np.take_along_axis(pools, ordered, axis=1)).tolist())
    coverage = {}
    for name, items in selected.items():
        assert np.isin(list(items), catalog).all()
        coverage[name] = {'unique_top10_items': len(items), 'available_catalog_union': len(catalog),
                          'fraction': float(len(items)/len(catalog))}
    return coverage


def score(resume=False):
    if (release.REPORT / 'result.json').exists():
        raise FileExistsError('Final result already exists; never score it again')
    for path in ['freeze.json', 'access.json', 'dataset.json', 'snapshots.json', 'snapshot-fitting-started.json']:
        release.committed(release.REPORT / path)
    release.stage_start('scoring-started', resume)
    _, bundle = release.selected_bundle()
    data_info = json.loads((release.REPORT / 'dataset.json').read_text())
    snapshots = json.loads((release.REPORT / 'snapshots.json').read_text())
    assert snapshots['freeze_sha256'] == data_info['freeze_sha256'] == sha(release.REPORT / 'freeze.json')
    assert snapshots['dataset_sha256'] == sha(release.REPORT / 'dataset.json')
    query_file = release.LOCAL / 'selected-queries.parquet'
    assert sha(query_file) == data_info['query_file_sha256']
    con = duckdb.connect()
    frame = con.execute('SELECT * FROM read_parquet(?) ORDER BY session_id,position', [str(query_file)]).fetchdf()
    con.close()
    folder = release.LOCAL / 'prediction-parts'; folder.mkdir(exist_ok=True)
    receipts = release.LOCAL / 'prediction-receipts'; receipts.mkdir(exist_ok=True)
    part_records = []; elapsed_parts = []; started = time.perf_counter(); done = 0
    for snapshot in snapshots['snapshots']:
        cutoff = snapshot['cutoff_exclusive']
        artifact = release.LOCAL / 'snapshots' / (cutoff + '.pickle')
        assert sha(artifact) == snapshot['artifact_sha256']
        with artifact.open('rb') as handle:
            model = pickle.load(handle)
        active = frame.loc[frame.snapshot_cutoff.eq(cutoff)]
        assert not set(active.session_id) & set(model.session_ids.tolist())
        cache = OrderedDict(); rows = list(active.itertuples(index=False))
        for begin in range(0, len(rows), release.CONFIG['query_batch_size']):
            batch = rows[begin:begin+release.CONFIG['query_batch_size']]
            name = cutoff + f'-{begin:07d}'
            output = folder / (name + '.parquet'); receipt = receipts / (name + '.json')
            identity = {'freeze_sha256': sha(release.REPORT / 'freeze.json'), 'snapshot_sha256': snapshot['artifact_sha256'],
                        'selected_artifact_sha256': release.CONFIG['selected_artifact_sha256'],
                        'queries_sha256': hashlib.sha256(json.dumps([r.query_id for r in batch]).encode()).hexdigest()}
            if receipt.exists():
                if not resume:
                    raise FileExistsError('Existing prediction part requires explicit technical resume')
                info = json.loads(receipt.read_text())
                assert all(info[k] == v for k, v in identity.items()) and sha(output) == info['sha256']
            else:
                if output.exists():
                    raise FileExistsError('Unsealed prediction part exists')
                predicted, timing = evaluate_batch(batch, model, bundle, cache)
                con = duckdb.connect(); con.register('batch', predicted)
                con.execute(f'COPY batch TO {sql_path(output)} (FORMAT PARQUET, COMPRESSION ZSTD)'); con.close()
                info = {**identity, 'name': output.name, 'sha256': sha(output), 'queries': len(predicted), 'timing': timing}
                write_json(receipt, info)
            part_records.append({k: v for k, v in info.items() if k != 'timing'})
            elapsed_parts.append(info['timing']); done += len(batch)
            if done % 5000 < len(batch):
                print(f'Final selected-model scoring: {done:,}/{len(frame):,} queries', flush=True)
        del model
        print(f'Final snapshot {cutoff}: {len(active):,} queries complete', flush=True)
    assert done == len(frame)
    con = duckdb.connect()
    target = release.LOCAL / 'predictions.parquet'
    con.execute(f'''COPY (SELECT * FROM read_parquet({sql_path(folder / '*.parquet')}) ORDER BY session_id,position)
        TO {sql_path(target)} (FORMAT PARQUET, COMPRESSION ZSTD)''')
    scored = con.execute('SELECT * EXCLUDE(pool_items,learned_scores) FROM read_parquet(?) ORDER BY session_id,position', [str(target)]).fetchdf()
    assert len(scored) == len(frame) and scored.query_id.is_unique
    np.testing.assert_array_equal(scored.query_id.to_numpy(), frame.query_id.to_numpy())
    assert np.array_equal(scored.learner_rank.to_numpy()>0, scored.fusion_rank.to_numpy()>0)
    result = comparisons(scored)
    complete = scored.loc[scored.session_end < pd.Timestamp(release.CONFIG['partial_date'])]
    partial = scored.loc[scored.prediction_time >= pd.Timestamp(release.CONFIG['partial_date'])]
    sensitivity = {'complete_visits_before_partial_date': comparisons(complete),
                   'partial_prediction_date': comparisons(partial)}
    catalog_path = release.LOCAL / 'available-catalog.npy'
    assert sha(catalog_path) == snapshots['catalog_sha256']
    catalog = np.load(catalog_path)
    coverage = catalog_coverage(con, target, catalog)
    con.close()
    ms = np.concatenate([t['feature_construction_ms'] for t in elapsed_parts])
    result.update({'completed_at_utc': release.now(), 'queries': len(scored), 'sessions': int(scored.session_id.nunique()),
                   'decision': decision(result['paired']), 'sensitivity': sensitivity,
                   'recommendation_catalog_coverage': coverage,
                   'selected_learner': release.CONFIG['selected_learner'], 'reference': 'fusion',
                   'reference_comparisons_coincide': True, 'ranker_refitted': False,
                   'runtime': {'wall_seconds_this_invocation': time.perf_counter()-started,
                               'cached_feature_construction_ms_p50': float(np.quantile(ms,.5)),
                               'cached_feature_construction_ms_p95': float(np.quantile(ms,.95)),
                               'model_batch_seconds': float(sum(t['model_batch_seconds'] for t in elapsed_parts)),
                               'note': 'Offline cached generation/batched scoring; excludes snapshot fit/load, not production request latency.'},
                   'prediction_parts': part_records, 'predictions_sha256': sha(target),
                   'freeze_sha256': sha(release.REPORT / 'freeze.json'),
                   'dataset_sha256': sha(release.REPORT / 'dataset.json'),
                   'snapshots_sha256': sha(release.REPORT / 'snapshots.json'),
                   'scoring_ledger_sha256': sha(release.REPORT / 'scoring-started.json'),
                   'final_accessed': True, 'final_scored_once': True, 'aws_spend_usd': 0.0})
    release.claim_once(release.REPORT / 'result.json', result)
    print(json.dumps({'final_decision': result['decision'], 'learner': result['learner']['overall'],
                      'fusion': result['fusion']['overall']}, indent=2), flush=True)
