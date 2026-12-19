#!/usr/bin/env python3
"""Runs inside the minimal Linux image; receives only private read-only mounts."""
import argparse
import ctypes.util
import hashlib
import importlib.metadata
import importlib.util
import json
import math
import os
from pathlib import Path
import platform
import re
import resource
import socket
import subprocess
import sys
import time

STARTED = time.perf_counter()


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def compare_response(expected, actual, tolerance, path='response'):
    """Exact structure/IDs/types; explicit absolute tolerance on float signals."""
    if type(expected) is not type(actual):
        raise ValueError('Response type mismatch: ' + path)
    if isinstance(expected, dict):
        if set(expected) != set(actual):
            raise ValueError('Response keys mismatch: ' + path)
        for key in expected:
            compare_response(expected[key], actual[key], tolerance, path + '.' + key)
    elif isinstance(expected, list):
        if len(expected) != len(actual):
            raise ValueError('Response length mismatch: ' + path)
        for index, (left, right) in enumerate(zip(expected, actual)):
            compare_response(left, right, tolerance, path + '[' + str(index) + ']')
    elif isinstance(expected, float):
        if not math.isclose(expected, actual, rel_tol=0, abs_tol=tolerance):
            raise ValueError('Response float mismatch: ' + path)
    elif expected != actual:
        raise ValueError('Response value mismatch: ' + path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--manifest-sha256', required=True)
    args = parser.parse_args()
    if platform.system() != 'Linux' or os.getuid() == 0:
        raise ValueError('This check requires non-root Linux')
    bundle = Path('/bundle'); golden = Path('/golden')
    config = json.loads(Path('/protocol/linux-serving.json').read_text())
    inputs = json.loads(Path('/protocol/inputs.json').read_text())
    if config['final_access_allowed'] or config['aws_deployment_allowed'] or config['aws_spend_usd']:
        raise ValueError('Forbidden compatibility policy')
    if config['package_manifest_sha256'] != inputs['package_manifest_sha256'] or args.manifest_sha256 != config['package_manifest_sha256']:
        raise ValueError('Wrong bundle pin')
    for name, info in inputs['files'].items():
        if sha(golden / name) != info['sha256']:
            raise ValueError('Development reference checksum changed: ' + name)
    for module in ['sklearn', 'duckdb', 'boto3', 'botocore', 'retail_recommender']:
        if importlib.util.find_spec(module) is not None:
            raise ValueError('Unexpected training/project/AWS package installed: ' + module)
    def network_guard(event, params):
        if event.startswith(('socket.connect', 'socket.bind', 'socket.getaddrinfo')):
            raise PermissionError('Networking is forbidden for prediction parity')
    sys.addaudithook(network_guard)
    network_guard_tested = False
    try:
        socket.getaddrinfo('example.invalid', 443)
    except PermissionError:
        network_guard_tested = True
    if not network_guard_tested:
        raise ValueError('Network audit hook failed')
    sys.path.insert(0, str(bundle))
    import runtime
    import numpy as np
    model = runtime.Recommender(bundle, args.manifest_sha256)
    requests = json.loads((golden / 'requests.json').read_text())
    responses = json.loads((golden / 'responses.json').read_text())
    if len(requests) != config['replay_queries'] or len(responses) != len(requests):
        raise ValueError('Wrong replay size')
    max_score = 0.; max_raw = 0.; max_transformed = 0.; max_aligned_score = 0.
    exact_score_rows = 0; pool_order_mismatches = 0; pool_membership_mismatches = 0
    ranking_mismatches = 0; feature_mismatches = 0; score_mismatches = 0
    response_mismatches = 0; top10_prediction_mismatches = 0; mismatch_indexes = []
    response_failure_paths = set()
    with np.load(golden / 'expected.npz', allow_pickle=False) as reference:
        if reference['scores'].shape != (len(requests), 200):
            raise ValueError('Wrong reference shape')
        pools = reference['pools']; raw = reference['raw']
        transformed = reference['transformed']; scores = reference['scores']
        for i, request in enumerate(requests):
            items, elapsed, _ = runtime.validate_request(request)
            frame, r, t, s, _ = model._compute(items, elapsed)
            pool = frame.candidate_item.to_numpy(dtype=np.int64)
            same_pool = np.array_equal(pool, pools[i])
            pool_order_mismatches += int(not same_pool)
            pool_membership_mismatches += int(set(pool) != set(pools[i]))
            same_features = (np.allclose(r, raw[i], rtol=config['feature_relative_tolerance'],
                                        atol=config['feature_absolute_tolerance']) and
                             np.allclose(t, transformed[i], rtol=config['feature_relative_tolerance'],
                                         atol=config['feature_absolute_tolerance']))
            feature_mismatches += int(not same_features)
            score_mismatches += int(not np.allclose(s, scores[i], rtol=0, atol=config['score_absolute_tolerance']))
            actual_order = pool[np.argsort(-s, kind='stable')]
            expected_order = pools[i][np.argsort(-scores[i], kind='stable')]
            same_ranking = np.array_equal(actual_order, expected_order)
            ranking_mismatches += int(not same_ranking)
            if not same_pool or not same_ranking:
                mismatch_indexes.append(i)
            expected_scores_by_id = dict(zip(pools[i].tolist(), scores[i].tolist()))
            for item, score in zip(pool.tolist(), s.tolist()):
                if item in expected_scores_by_id:
                    max_aligned_score = max(max_aligned_score, abs(score-expected_scores_by_id[item]))
            response = model.recommend(request); response.pop('inference_ms')
            try:
                compare_response(responses[i], response, config['score_absolute_tolerance'])
            except ValueError as error:
                response_mismatches += 1
                # Aggregate field names only, never shopper prefixes or item IDs.
                response_failure_paths.add(re.sub(r'\[\d+\]', '[]', str(error)))
            top10_prediction_mismatches += int(
                [(v['item_id'], v['rank'], v['score']) for v in response['recommendations']] !=
                [(v['item_id'], v['rank'], v['score']) for v in responses[i]['recommendations']])
            max_score = max(max_score, float(np.max(np.abs(s - scores[i]))))
            max_raw = max(max_raw, float(np.max(np.abs(r - raw[i]))))
            max_transformed = max(max_transformed, float(np.max(np.abs(t - transformed[i]))))
            exact_score_rows += int(np.array_equal(s, scores[i]))
    # The public CLI is tested in a separate container by the orchestrator, so
    # verification's golden arrays do not artificially double the memory budget.
    known = int(model.retriever.items[0]); unknown = int(model.retriever.items.max()) + 1000000
    for prefix in [[known], [unknown], [known, unknown, known], [known] * 256]:
        request = {'items': prefix, 'elapsed_seconds': 0 if len(prefix) == 1 else 123.5}
        left = model.recommend(request); right = model.recommend(request)
        left.pop('inference_ms'); right.pop('inference_ms')
        compare_response(left, right, 0)
        if len({r['item_id'] for r in left['recommendations']}) != 10:
            raise ValueError('Edge-case output is not unique')
    locked = {}
    for line in Path('/opt/check/requirements.lock').read_text().splitlines():
        match = re.match(r'^([a-zA-Z0-9_-]+)==([^\s\\]+)', line)
        if match:
            locked[match[1].lower().replace('_', '-')] = match[2]
    installed = {p.metadata['Name'].lower().replace('_', '-'): p.version for p in importlib.metadata.distributions()}
    if any(installed.get(name) != version for name, version in locked.items()):
        raise ValueError('Installed dependency versions differ from the Linux lock')
    if set(installed) - set(locked) - {'pip', 'setuptools', 'wheel'}:
        raise ValueError('Unexpected extra runtime dependencies')
    omp = ctypes.util.find_library('gomp')
    if not omp:
        raise ValueError('Native OpenMP runtime was not found')
    native = subprocess.run(['dpkg-query', '-W', '-f=${Version}', 'libgomp1'],
                            text=True, capture_output=True, check=True).stdout
    record = {
        'passed': not any([pool_order_mismatches, pool_membership_mismatches, ranking_mismatches,
                           feature_mismatches, score_mismatches, response_mismatches]),
        'completed_all_development_queries': True,
        'system': platform.system(), 'platform': platform.platform(),
        'machine': platform.machine(), 'python': platform.python_version(), 'uid': os.getuid(),
        'os_release': platform.freedesktop_os_release(), 'installed_packages': installed,
        'native_openmp_library': omp, 'libgomp1_version': native,
        'training_aws_project_packages_absent': True, 'dependency_versions_match_lock': True,
        'package_manifest_sha256': model.manifest_sha256, 'queries': len(requests),
        'candidate_rows': len(requests) * 200,
        'all_candidate_memberships_exact': pool_membership_mismatches == 0,
        'all_candidate_ids_and_order_exact': pool_order_mismatches == 0,
        'all_complete_rankings_exact': ranking_mismatches == 0,
        'all_public_responses_match': response_mismatches == 0,
        'all_top10_ids_ranks_and_scores_exact': top10_prediction_mismatches == 0,
        'all_scores_within_tolerance': score_mismatches == 0,
        'queries_with_bitwise_equal_scores': exact_score_rows,
        'candidate_order_mismatch_queries': pool_order_mismatches,
        'candidate_membership_mismatch_queries': pool_membership_mismatches,
        'complete_ranking_mismatch_queries': ranking_mismatches,
        'feature_mismatch_queries_in_fusion_order': feature_mismatches,
        'score_mismatch_queries_in_fusion_order': score_mismatches,
        'public_response_mismatch_queries': response_mismatches,
        'top10_prediction_mismatch_queries': top10_prediction_mismatches,
        'response_failure_fields': sorted(response_failure_paths),
        'mismatch_replay_indices': mismatch_indexes,
        'max_aligned_model_score_difference': max_aligned_score,
        'max_absolute_score_difference': max_score, 'max_absolute_raw_feature_difference': max_raw,
        'max_absolute_transformed_feature_difference': max_transformed,
        'score_absolute_tolerance': config['score_absolute_tolerance'],
        'positional_differences_note': 'Fusion-order feature/score maxima include different items at swapped positions; aligned score maximum compares matching item IDs.',
        'deterministic_edge_cases_passed': True,
        'network_audit_guard_tested': True, 'repository_modules_imported': [
            n for n in sys.modules if n.startswith('retail_recommender')],
        'parity_process_peak_rss_mib_including_references': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
        'wall_seconds': time.perf_counter() - STARTED,
        'final_accessed': False, 'ranker_refitted': False, 'aws_spend_usd': 0}
    print(json.dumps(record, allow_nan=False))


if __name__ == '__main__':
    main()
