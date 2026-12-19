#!/usr/bin/env python3
"""Read-only Linux evidence integrity check; strict acceptance is a separate flag."""
import argparse
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            value.update(block)
    return value.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--require-pass', action='store_true')
    args = parser.parse_args()
    config_file = ROOT / 'config/linux-serving.json'
    config = json.loads(config_file.read_text())
    folder = ROOT / 'reports/recommendation' / config['run_id']
    source = ROOT / 'reports/recommendation' / config['source_serving_run']
    inputs = json.loads((folder / 'inputs.json').read_text())
    build = json.loads((folder / 'build.json').read_text())
    result = json.loads((folder / 'result.json').read_text())
    parity = result['parity']
    package = json.loads((source / 'package.json').read_text())
    assert inputs['config_sha256'] == build['config_sha256'] == result['config_sha256'] == sha(config_file)
    assert inputs['source_parity_sha256'] == sha(source / 'parity.json')
    assert inputs['host_generator_sha256'] == sha(ROOT / 'scripts/prepare_linux_replay.py')
    assert inputs['queries'] == parity['queries'] == config['replay_queries']
    assert parity['candidate_rows'] == parity['queries'] * 200
    assert inputs['snapshot_cutoff_exclusive'] < '2014-09-24'
    assert result['inputs_sha256'] == build['inputs_sha256'] == sha(folder / 'inputs.json')
    assert result['build_sha256'] == sha(folder / 'build.json')
    assert build['orchestrator_sha256'] == sha(ROOT / 'scripts/run_linux_serving.py')
    assert build['base_image'] == config['base_image']
    for name, expected in build['build_context_files'].items():
        path = ROOT / ('infra/local-linux/' + name if name in ['Dockerfile', 'requirements.lock'] else 'scripts/' + name)
        assert sha(path) == expected
    for value in [inputs['package_manifest_sha256'], build['source_package_manifest_sha256'],
                  parity['package_manifest_sha256'], package['manifest_sha256']]:
        assert value == config['package_manifest_sha256']
    assert build['engine']['engine_endpoint'].startswith('unix://')
    assert parity['system'] == 'Linux' and parity['machine'] == 'aarch64' and parity['uid'] != 0
    assert parity['training_aws_project_packages_absent'] and parity['dependency_versions_match_lock']
    lock = (ROOT / 'infra/local-linux/requirements.lock').read_text()
    expected_versions = dict(re.findall(r'^([A-Za-z0-9_-]+)==([^\s\\]+)', lock, flags=re.M))
    for name, version in expected_versions.items():
        assert parity['installed_packages'][name.lower().replace('_', '-')] == version
    assert parity['native_openmp_library'] == 'libgomp.so.1'
    mismatch_fields = ['candidate_order_mismatch_queries', 'candidate_membership_mismatch_queries',
                       'complete_ranking_mismatch_queries', 'feature_mismatch_queries_in_fusion_order',
                       'score_mismatch_queries_in_fusion_order', 'public_response_mismatch_queries']
    assert parity['passed'] == (not any(parity[name] for name in mismatch_fields))
    assert result['deployment_ready_under_strict_protocol'] == parity['passed']
    assert parity['all_complete_rankings_exact'] == (parity['complete_ranking_mismatch_queries'] == 0)
    assert parity['all_top10_ids_ranks_and_scores_exact'] == (parity['top10_prediction_mismatch_queries'] == 0)
    assert result['public_linux_cli_passed'] and parity['deterministic_edge_cases_passed']
    assert result['cold_processes'] == config['cold_processes']
    assert result['warm_json_request_ms']['count'] == config['replay_queries'] * config['warm_passes']
    assert not result['request_cache'] and result['read_only_bundle_and_filesystem']
    for record in [inputs, build, parity, result]:
        assert not record['final_accessed'] and record['aws_spend_usd'] == 0
    assert not build['image_pushed'] and not result['image_pushed']
    local = ROOT / 'data/processed/recommendation' / config['run_id']
    if local.exists():
        for name, record in inputs['files'].items():
            assert sha(local / 'golden' / name) == record['sha256']
        assert sha(local / 'linux-benchmark-raw.json') == result['raw_benchmark_sha256']
        assert sha(local / 'bundle/manifest.json') == package['manifest_sha256']
        for name, record in package['files'].items():
            assert sha(local / 'bundle' / name) == record['sha256']
    status = 'PASS' if parity['passed'] else 'FAIL (deployment blocked; inspect the recorded mismatch counts)'
    print('Linux evidence integrity passed. Strict acceptance: ' + status + '. No prediction, Docker, final-test or AWS access.')
    if args.require_pass and not parity['passed']:
        raise SystemExit(2)


if __name__ == '__main__':
    main()
