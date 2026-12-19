#!/usr/bin/env python3
"""Package/verify the exact selected model using pre-test artifacts only."""
import argparse
import ast
import datetime as dt
import hashlib
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import pickle
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
CONFIG_PATH = ROOT / 'config/local-serving.json'
CONFIG = json.loads(CONFIG_PATH.read_text())
LOCAL = ROOT / 'data/processed/recommendation' / CONFIG['run_id']
REPORT = ROOT / 'reports/recommendation' / CONFIG['run_id']
BUNDLE = LOCAL / 'bundle'


def guard_development_only(event, args):
    """Block raw/full/final-period data and network even through imported code."""
    if event.startswith(('socket.connect', 'socket.bind', 'socket.getaddrinfo')):
        raise PermissionError('This local packaging process has no network route')
    if event == 'open' and isinstance(args[0], (str, bytes, os.PathLike)):
        path = str(Path(os.fsdecode(args[0])).resolve())
        forbidden = [ROOT / 'data/raw', ROOT / 'data/processed/yoochoose',
                     ROOT / 'data/processed/recommendation/frozen-final-evaluation-v5']
        if any(path == str(p) or path.startswith(str(p) + os.sep) for p in forbidden):
            raise PermissionError('Final/raw data access is forbidden during packaging: ' + path)


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def write_json(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def validate_config(config):
    if (config['snapshot_cutoff_exclusive'] >= '2014-09-24' or
            config['replay_split'] != 'development_stress' or config['final_access_allowed'] or
            config['aws_deployment_allowed'] or config['aws_spend_usd'] != 0 or
            config['request_cache'] or config['cpu_threads'] != 2):
        raise ValueError('Packaging must stay pre-test, local, frozen and uncached')


def core_source():
    """Extract exact audited definitions, without their experiment/I/O imports.

    No hand-maintained second implementation of candidate generation or features.
    The generated file is self-contained and sealed into the bundle manifest.
    """
    imports = ('from collections import Counter\nfrom itertools import chain\n'
               'import numpy as np\nimport pandas as pd\nfrom scipy import sparse\n')
    settings = json.loads((ROOT / 'config/local-baselines.json').read_text())
    definitions = []
    specs = {
        'baselines.py': ['top_indices', 'complete_ranking', 'BehavioralModels'],
        'training.py': ['SOURCES', 'FEATURES', 'candidate_features'],
        'reranking_models.py': ['transform_features']}
    for filename, names in specs.items():
        source = (ROOT / 'src/retail_recommender' / filename).read_text()
        nodes = {}
        for node in ast.parse(source).body:
            name = getattr(node, 'name', None)
            if isinstance(node, ast.Assign) and len(node.targets) == 1:
                name = getattr(node.targets[0], 'id', None)
            if name in names:
                nodes[name] = ast.get_source_segment(source, node)
        if set(nodes) != set(names):
            raise ValueError('Frozen definition not found in ' + filename)
        definitions.extend(nodes[name] for name in names)
    return ('"""Exact extracted frozen inference definitions; generated, do not edit."""\n'
            + imports + '\nSETTINGS = ' + repr(settings) + '\n\n' + '\n\n'.join(definitions) + '\n')


def inputs():
    validate_config(CONFIG)
    selected_report = ROOT / 'reports/recommendation' / CONFIG['selected_run']
    retrieval_report = ROOT / 'reports/recommendation' / CONFIG['retrieval_run']
    selection = json.loads((selected_report / 'selection.json').read_text())
    models = json.loads((selected_report / 'models.json').read_text())
    refresh = json.loads((retrieval_report / 'fit.json').read_text())
    snapshot = next(s for s in refresh['snapshots']
                    if s['cutoff_exclusive'] == CONFIG['snapshot_cutoff_exclusive'])
    if snapshot['maximum_historical_end'] >= snapshot['cutoff_exclusive']:
        raise ValueError('Snapshot contains history after its cutoff')
    checks = {
        'src/retail_recommender/baselines.py': refresh['baseline_code_sha256'],
        'src/retail_recommender/reranking_models.py': selection['model_code_sha256']}
    export = json.loads((ROOT / 'reports/recommendation/temporal-baselines-v1/training-export.json').read_text())
    checks['src/retail_recommender/training.py'] = export['training_code_sha256']
    checks['config/local-baselines.json'] = refresh['reference_settings_sha256']
    for name, value in checks.items():
        if digest(ROOT / name) != value:
            raise ValueError('Frozen inference dependency changed: ' + name)
    if digest(selected_report / 'models.json') != selection['models_manifest_sha256']:
        raise ValueError('Selected-model manifest changed')
    model_file = ROOT / 'data/processed/recommendation' / CONFIG['selected_run'] / 'models' / (selection['selected_learner'] + '.pickle')
    snapshot_file = ROOT / 'data/processed/recommendation' / CONFIG['retrieval_run'] / 'snapshots' / (snapshot['cutoff_exclusive'] + '.pickle')
    if digest(model_file) != selection['selected_artifact_sha256'] or digest(snapshot_file) != snapshot['artifact_sha256']:
        raise ValueError('Frozen artifact hash mismatch; refusing to unpickle')
    with model_file.open('rb') as handle:
        selected = pickle.load(handle)
    with snapshot_file.open('rb') as handle:
        retriever = pickle.load(handle)
    if selected['features'] != models['feature_names']:
        raise ValueError('Selected feature order mismatch')
    return retriever, selected, snapshot, selection, checks


def export_retrieval(model, path):
    import numpy as np
    arrays = {name: getattr(model, name) for name in
              ['items', 'popularity', 'counts', 'support', 'session_ids']}
    for name in ['sessions', 'cosine', 'shrunk']:
        matrix = getattr(model, name)
        arrays.update({name + '_data': matrix.data, name + '_indices': matrix.indices,
                       name + '_indptr': matrix.indptr, name + '_shape': np.array(matrix.shape)})
    for name in ['transition', 'decayed']:
        table = getattr(model, name)
        arrays[name + '_keys'] = np.array(list(table), dtype=np.int64)
        arrays[name + '_indptr'] = np.r_[0, np.cumsum([len(v[0]) for v in table.values()])]
        arrays[name + '_indices'] = np.concatenate([v[0] for v in table.values()])
        arrays[name + '_data'] = np.concatenate([v[1] for v in table.values()])
    np.savez_compressed(path, **arrays)


def build():
    import numpy as np
    if BUNDLE.exists() or (REPORT / 'package.json').exists():
        raise FileExistsError('The package already exists; preserve its sealed bytes')
    retriever, selected, snapshot, selection, checks = inputs()
    LOCAL.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix='bundle-building-', dir=LOCAL))
    try:
        (temporary / 'core.py').write_text(core_source())
        shutil.copyfile(ROOT / 'src/retail_recommender/serving.py', temporary / 'runtime.py')
        shutil.copyfile(ROOT / 'requirements-serving.txt', temporary / 'requirements.txt')
        selected['model'].booster_.save_model(str(temporary / 'model.txt'))
        np.savez(temporary / 'scaler.npz', mean=selected['mean'], scale=selected['scale'])
        export_retrieval(retriever, temporary / 'retrieval.npz')
        manifest = {
            'schema_version': 1, 'package_id': CONFIG['package_id'], 'features': selected['features'],
            'selected_learner': selection['selected_learner'],
            'original_ranker_sha256': selection['selected_artifact_sha256'],
            'original_snapshot_sha256': snapshot['artifact_sha256'], 'snapshot': snapshot,
            'source_hashes': checks, 'packaging_config_sha256': digest(CONFIG_PATH),
            'request_contract': {'max_prefix_length': 256, 'elapsed_seconds_required': True,
                                 'top_k_max': 10, 'positive_int64_ids': True},
            'ranking_policy': 'Stable descending selected-model score; fusion order breaks score ties',
            'privacy': 'Anonymous historical relationship data remains private; no raw clicks in Git',
            'ranker_refitted': False, 'final_accessed': False, 'aws_spend_usd': 0,
            'files': {p.name: {'sha256': digest(p), 'bytes': p.stat().st_size}
                      for p in sorted(temporary.iterdir()) if p.is_file()}}
        write_json(temporary / 'manifest.json', manifest)
        temporary.rename(BUNDLE)
    except BaseException:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    record = {'package_id': CONFIG['package_id'], 'manifest_sha256': digest(BUNDLE / 'manifest.json'),
              'bundle_bytes': sum(p.stat().st_size for p in BUNDLE.iterdir()),
              'files': manifest['files'], 'config_sha256': digest(CONFIG_PATH),
              'builder_sha256': digest(__file__), 'ranker_refitted': False,
              'snapshot_cutoff_exclusive': snapshot['cutoff_exclusive'],
              'final_accessed': False, 'aws_spend_usd': 0}
    write_json(REPORT / 'package.json', record)
    print(json.dumps({k: v for k, v in record.items() if k != 'files'}, indent=2), flush=True)


def load_runtime():
    spec = importlib.util.spec_from_file_location('standalone_runtime', BUNDLE / 'runtime.py')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    info = json.loads((REPORT / 'package.json').read_text())
    return module.Recommender(BUNDLE, info['manifest_sha256'])


def replay_cohort():
    import duckdb
    # This physically separate database contains only development events.
    database = ROOT / 'data/processed/recommendation/temporal-baselines-v1/development.duckdb'
    con = duckdb.connect(str(database), read_only=True)
    con.execute('SET threads=2')
    frame = con.execute('''SELECT q.query_id,q.session_id,q.position,q.prefix_items,q.elapsed_seconds,
        q.prediction_time,s.start_ts AS session_start FROM evaluation_queries q JOIN sessions s USING(session_id)
        WHERE q.split=? AND cast(s.start_ts AS DATE)=cast(? AS DATE) AND len(q.prefix_items)<=256
        ORDER BY md5(q.query_id || ':serving-v1'),q.query_id LIMIT ?''',
        [CONFIG['replay_split'], CONFIG['snapshot_cutoff_exclusive'], CONFIG['replay_queries']]).fetchdf()
    con.close()
    if len(frame) != CONFIG['replay_queries'] or str(frame.prediction_time.max()) >= '2014-09-24':
        raise ValueError('Replay cohort is incomplete or reaches final period')
    return frame


def verify():
    import duckdb
    import numpy as np
    from retail_recommender.training import candidate_features, FEATURES
    from retail_recommender.reranking_models import transform_features
    if (REPORT / 'parity.json').exists():
        raise FileExistsError('Parity already recorded; preserve the original evidence')
    retriever, selected, snapshot, _, _ = inputs()
    serving = load_runtime()
    queries = replay_cohort()
    if set(queries.session_id) & set(retriever.session_ids.tolist()):
        raise ValueError('Replay visits overlap the historical snapshot')
    np.testing.assert_array_equal(selected['mean'], serving.mean)
    np.testing.assert_array_equal(selected['scale'], serving.scale)
    if selected['model'].booster_.model_to_string() != serving.booster.model_to_string():
        raise ValueError('Text export changed the fitted booster')
    con = duckdb.connect(); con.execute('SET threads=2')
    con.register('selected_queries', queries[['query_id']])
    base = ROOT / 'data/processed/recommendation' / CONFIG['selected_run']
    # Match original exported candidate/features, not merely two implementations.
    source = base / 'features/development_stress/*.parquet'
    originals = con.execute('''SELECT f.query_id,f.candidate_item,''' + ','.join('f.' + n for n in FEATURES) + '''
        FROM read_parquet(?) f JOIN selected_queries q USING(query_id)
        ORDER BY f.query_id,f.fusion_rank''', [str(source)]).fetchdf()
    original_groups = {name: group for name, group in originals.groupby('query_id', sort=False)}
    diagnostics = con.execute('''SELECT p.query_id,p.target_item,p.selected_learner_rank
        FROM read_parquet(?) p JOIN selected_queries q USING(query_id)''',
        [str(base / 'development_stress-predictions.parquet')]).fetchdf().set_index('query_id')
    con.close()
    requests = []; max_score_error = 0.; candidate_count = 0
    for i, row in enumerate(queries.itertuples(index=False)):
        prefix = [int(item) for item in row.prefix_items]
        rankings, native = retriever.rank_all(prefix)
        reference = candidate_features(retriever, prefix, float(row.elapsed_seconds), rankings, native)
        raw = reference[FEATURES].to_numpy(dtype=np.float32)
        pool = reference.candidate_item.to_numpy()
        stored = original_groups[row.query_id]
        np.testing.assert_array_equal(pool, stored.candidate_item.to_numpy())
        np.testing.assert_array_equal(raw, stored[FEATURES].to_numpy(dtype=np.float32))
        feature, actual_raw, transformed, scores, _ = serving._compute(prefix, float(row.elapsed_seconds))
        np.testing.assert_array_equal(pool, feature.candidate_item.to_numpy())
        np.testing.assert_array_equal(raw, actual_raw)
        expected_transformed = transform_features(raw)
        np.testing.assert_array_equal(expected_transformed, transformed)
        expected_scores = selected['model'].booster_.predict(
            (expected_transformed - selected['mean']) / selected['scale'], num_threads=2)
        np.testing.assert_allclose(scores, expected_scores, rtol=0, atol=1e-12)
        error = float(np.max(np.abs(scores - expected_scores)))
        max_score_error = max(max_score_error, error)
        expected_order = np.argsort(-expected_scores, kind='stable')
        np.testing.assert_array_equal(expected_order, np.argsort(-scores, kind='stable'))
        request = {'items': prefix, 'elapsed_seconds': float(row.elapsed_seconds)}
        response = serving.recommend(request)
        np.testing.assert_array_equal([x['item_id'] for x in response['recommendations']], pool[expected_order[:10]])
        # Read only historical development labels, after inference, to check saved ranks.
        original = diagnostics.loc[row.query_id]
        ordered = pool[expected_order].tolist()
        target = int(original.target_item)
        rank = ordered.index(target) + 1 if target in ordered else 0
        if rank != int(original.selected_learner_rank):
            raise ValueError('Packaged output differs from previously saved development rank')
        requests.append(request); candidate_count += len(pool)
        if (i + 1) % 250 == 0:
            print(f'Exact development replay parity: {i+1:,}/{len(queries):,}', flush=True)
    # Additional contract scenarios are serving checks, never model selection.
    known = int(serving.retriever.items[0])
    unknown = int(serving.retriever.items.max()) + 1000000
    for prefix in [[known], [unknown], [known, unknown, known], [known] * 256]:
        request = {'items': prefix, 'elapsed_seconds': 0 if len(prefix) == 1 else 123.5}
        a = serving.recommend(request); b = serving.recommend(request)
        a.pop('inference_ms'); b.pop('inference_ms')
        if a != b or len({r['item_id'] for r in a['recommendations']}) != 10:
            raise ValueError('Serving edge-case determinism/uniqueness failed')
    replay_file = LOCAL / 'development-requests.json'
    write_json(replay_file, requests)
    evidence = {'queries': len(queries), 'candidate_rows': candidate_count,
                'development_date': CONFIG['snapshot_cutoff_exclusive'],
                'manifest_sha256': serving.manifest_sha256, 'scaler_exact': True, 'booster_text_exact': True,
                'all_candidates_and_23_raw_features_match_original_exports': True,
                'all_transformed_features_exact': True, 'all_200_scores_match': True,
                'max_absolute_score_error': max_score_error, 'score_tolerance': 1e-12,
                'all_orderings_and_top10_exact': True, 'all_saved_development_target_ranks_exact': True,
                'deterministic_edge_cases': ['known', 'unknown', 'mixed', '256 repeated items'],
                'source_feature_manifest_sha256': digest(ROOT / 'reports/recommendation' / CONFIG['selected_run'] / 'development_stress-features.json'),
                'replay_requests_sha256': digest(replay_file),
                'query_ids_sha256': hashlib.sha256(json.dumps(queries.query_id.tolist()).encode()).hexdigest(),
                'prefix_lengths': {str(k): int(v) for k, v in queries.position.value_counts().sort_index().items()},
                'verifier_sha256': digest(__file__), 'final_accessed': False, 'aws_spend_usd': 0}
    write_json(REPORT / 'parity.json', evidence)
    print(json.dumps(evidence, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['build', 'verify'])
    args = parser.parse_args()
    validate_config(CONFIG)
    sys.addaudithook(guard_development_only)
    {'build': build, 'verify': verify}[args.stage]()


if __name__ == '__main__':
    main()
