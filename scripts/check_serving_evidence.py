#!/usr/bin/env python3
"""Read-only serving evidence checks, including on clones without private data."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            value.update(block)
    return value.hexdigest()


def main():
    config_file = ROOT / 'config/local-serving.json'
    config = json.loads(config_file.read_text())
    folder = ROOT / 'reports/recommendation' / config['run_id']
    package = json.loads((folder / 'package.json').read_text())
    parity = json.loads((folder / 'parity.json').read_text())
    bench = json.loads((folder / 'benchmark.json').read_text())
    assert package['manifest_sha256'] == parity['manifest_sha256'] == bench['package_manifest_sha256']
    assert package['config_sha256'] == bench['config_sha256'] == sha(config_file)
    assert package['builder_sha256'] == parity['verifier_sha256'] == sha(ROOT / 'scripts/package_local_model.py')
    assert bench['benchmark_sha256'] == sha(ROOT / 'scripts/benchmark_local_serving.py')
    assert bench['worker_sha256'] == sha(ROOT / 'scripts/benchmark_serving_worker.py')
    assert bench['parity_sha256'] == sha(folder / 'parity.json')
    assert package['files']['runtime.py']['sha256'] == sha(ROOT / 'src/retail_recommender/serving.py')
    assert package['files']['requirements.txt']['sha256'] == sha(ROOT / 'requirements-serving.txt')
    assert package['snapshot_cutoff_exclusive'] == config['snapshot_cutoff_exclusive'] < '2014-09-24'
    assert parity['queries'] == bench['unique_development_requests'] == config['replay_queries']
    assert parity['candidate_rows'] == parity['queries'] * 200
    for field in ['scaler_exact', 'booster_text_exact', 'all_200_scores_match',
                  'all_candidates_and_23_raw_features_match_original_exports',
                  'all_transformed_features_exact', 'all_orderings_and_top10_exact',
                  'all_saved_development_target_ranks_exact']:
        assert parity[field]
    assert parity['max_absolute_score_error'] <= parity['score_tolerance']
    assert len(bench['cold_processes']) == config['cold_processes']
    assert bench['warm_json_request_ms']['count'] == config['replay_queries'] * config['warm_passes']
    assert not bench['request_cache_enabled'] and bench['network_blocked_in_workers']
    assert not bench['repository_modules_imported_in_workers']
    for result in [package, parity, bench]:
        assert not result['final_accessed'] and result['aws_spend_usd'] == 0
    assert not package['ranker_refitted'] and not bench['ranker_refitted']
    local = ROOT / 'data/processed/recommendation' / config['run_id']
    bundle = local / 'bundle'
    if bundle.exists():
        assert sha(bundle / 'manifest.json') == package['manifest_sha256']
        for name, record in package['files'].items():
            assert (bundle / name).stat().st_size == record['bytes']
            assert sha(bundle / name) == record['sha256']
        assert sha(local / 'development-requests.json') == parity['replay_requests_sha256']
        assert sha(local / 'benchmark-raw.json') == bench['raw_warm_measurements_sha256']
    print('Serving package/parity/benchmark evidence checked; private artifacts checked when present. '
          'No prediction, final-test, network or AWS access.')


if __name__ == '__main__':
    main()
