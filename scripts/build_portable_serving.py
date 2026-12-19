#!/usr/bin/env python3
"""Versioned numerical fix, immutable data export and explicit legacy comparison."""
import ast
from decimal import Decimal, localcontext
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / 'config/portable-serving.json'
CONFIG = json.loads(CONFIG_PATH.read_text())
LOCAL = ROOT / 'data/processed/recommendation' / CONFIG['run_id']
REPORT = ROOT / 'reports/recommendation' / CONFIG['run_id']
SOURCE = ROOT / 'data/processed/recommendation' / CONFIG['legacy_serving_run']
LEGACY = ROOT / 'data/processed/recommendation' / CONFIG['legacy_linux_run']


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def validate_policy():
    old = json.loads((ROOT / 'config/linux-serving.json').read_text())
    unchanged = ['score_absolute_tolerance', 'feature_absolute_tolerance', 'feature_relative_tolerance',
                 'exact_candidate_ids_and_order_required', 'exact_complete_ranking_required',
                 'memory_limit', 'memory_swap_limit', 'cpu_limit', 'pids_limit', 'container_network',
                 'container_user', 'replay_queries', 'cold_processes', 'warmup_requests', 'warm_passes']
    if any(CONFIG[key] != old[key] for key in unchanged):
        raise ValueError('Thresholds, replay scope or Linux resource boundaries changed')
    if CONFIG['final_access_allowed'] or CONFIG['aws_deployment_allowed'] or CONFIG['aws_spend_usd']:
        raise ValueError('Only local, pre-final engineering is permitted')


def patched_core(source):
    """Change precisely one call, verified structurally; copy every other node."""
    tree = ast.parse(source)
    original = ast.dump(tree, include_attributes=False)
    count = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and ast.unparse(node.func) == 'np.linalg.norm':
            if len(node.args) != 1 or ast.unparse(node.args[0]) != 'query' or node.keywords:
                raise ValueError('Unexpected norm expression in frozen core')
            node.func = ast.Name(id='deterministic_float32_norm', ctx=ast.Load()); count += 1
    if count != 1:
        raise ValueError('Expected one and only one query-norm replacement')
    # Reversing that exact replacement must restore the entire original AST.
    restored = ast.parse(ast.unparse(ast.fix_missing_locations(tree)))
    for node in ast.walk(restored):
        if isinstance(node, ast.Call) and ast.unparse(node.func) == 'deterministic_float32_norm':
            node.func = ast.parse('np.linalg.norm', mode='eval').body
    if ast.dump(restored, include_attributes=False) != original:
        raise ValueError('Unexpected change outside the numerical call')
    helper = (ROOT / 'src/retail_recommender/portable_numerics.py').read_text()
    return helper + '\n\n' + ast.unparse(ast.fix_missing_locations(tree)) + '\n'


def main():
    validate_policy()
    if LOCAL.exists() or REPORT.exists():
        raise FileExistsError('Preserve this engineering version; use a new run for revisions')
    def guard(event, args):
        if event.startswith(('socket.connect', 'socket.bind', 'socket.getaddrinfo')):
            raise PermissionError('No networking during numerical fix/reference creation')
        if event == 'open' and isinstance(args[0], (str, bytes, os.PathLike)):
            path = Path(os.fsdecode(args[0])).resolve()
            if path.is_relative_to(ROOT / 'data') and not any(path.is_relative_to(p) for p in [SOURCE, LEGACY, LOCAL]):
                raise PermissionError('No database/raw/final data access during serving work')
    sys.addaudithook(guard)
    import numpy as np
    manifest = json.loads((SOURCE / 'bundle/manifest.json').read_text())
    if sha(SOURCE / 'bundle/manifest.json') != CONFIG['legacy_manifest_sha256']:
        raise ValueError('Original package identity changed')
    if manifest['snapshot']['cutoff_exclusive'] >= '2014-09-24':
        raise ValueError('Only the pre-test snapshot may be used')
    bundle = LOCAL / 'bundle'; bundle.mkdir(parents=True)
    for name, record in manifest['files'].items():
        if sha(SOURCE / 'bundle' / name) != record['sha256']:
            raise ValueError('Original payload changed: ' + name)
        shutil.copyfile(SOURCE / 'bundle' / name, bundle / name)
    (bundle / 'core.py').write_text(patched_core((SOURCE / 'bundle/core.py').read_text()))
    manifest.update(package_id=CONFIG['package_id'], packaging_config_sha256=sha(CONFIG_PATH),
                    arithmetic_policy=CONFIG['arithmetic_policy'],
                    parent_manifest_sha256=CONFIG['legacy_manifest_sha256'])
    manifest['files'] = {p.name: {'sha256': sha(p), 'bytes': p.stat().st_size} for p in sorted(bundle.iterdir())}
    save(bundle / 'manifest.json', manifest)
    pin = sha(bundle / 'manifest.json')
    sys.path.insert(0, str(bundle))
    import runtime
    model = runtime.Recommender(bundle, pin)
    legacy_inputs = json.loads((ROOT / 'reports/recommendation' / CONFIG['legacy_linux_run'] / 'inputs.json').read_text())
    for name, record in legacy_inputs['files'].items():
        if sha(LEGACY / 'golden' / name) != record['sha256']:
            raise ValueError('Original macOS reference changed: ' + name)
    requests = json.loads((LEGACY / 'golden/requests.json').read_text())
    old_responses = json.loads((LEGACY / 'golden/responses.json').read_text())
    if len(requests) != CONFIG['replay_queries']:
        raise ValueError('Replay cohort changed')
    counts = dict(candidate_membership=0, fusion_order=0, complete_ranking=0,
                  top10_ids=0, top10_scores=0, aligned_scores=0)
    max_score_change = 0.; max_oracle_error = 0.
    pools = []; raw = []; transformed = []; scores = []; responses = []
    with np.load(LEGACY / 'golden/expected.npz', allow_pickle=False) as old:
        old_pools = old['pools']; old_scores = old['scores']
        for i, request in enumerate(requests):
            items, elapsed, _ = runtime.validate_request(request)
            frame, r, t, s, _ = model._compute(items, elapsed)
            pool = frame.candidate_item.to_numpy(dtype=np.int64)
            pools.append(pool); raw.append(r); transformed.append(t); scores.append(s)
            response = model.recommend(request); response.pop('inference_ms'); responses.append(response)
            old_order = old_pools[i][np.argsort(-old_scores[i], kind='stable')]
            new_order = pool[np.argsort(-s, kind='stable')]
            counts['candidate_membership'] += int(set(pool) != set(old_pools[i]))
            counts['fusion_order'] += int(not np.array_equal(pool, old_pools[i]))
            counts['complete_ranking'] += int(not np.array_equal(new_order, old_order))
            counts['top10_ids'] += int(not np.array_equal(new_order[:10], old_order[:10]))
            counts['top10_scores'] += int([v['score'] for v in response['recommendations']] !=
                                          [v['score'] for v in old_responses[i]['recommendations']])
            lookup = dict(zip(old_pools[i].tolist(), old_scores[i].tolist()))
            delta = max([abs(score-lookup[item]) for item, score in zip(pool.tolist(), s.tolist()) if item in lookup] or [0.])
            counts['aligned_scores'] += int(delta > CONFIG['score_absolute_tolerance'])
            max_score_change = max(max_score_change, delta)
            # Independent 80-digit Decimal arithmetic for the defined norm graph.
            q = np.array(list(model.retriever.prefix_weights(items).values()), dtype=np.float32)
            with localcontext() as context:
                context.prec = 80
                total = sum((Decimal.from_float(float(v)) ** 2 for v in q), Decimal(0))
                rounded_sum = model.core.round_binary32(float(total))
                expected_norm = model.core.round_binary32(float(Decimal.from_float(rounded_sum).sqrt()))
            actual_norm = model.core.deterministic_float32_norm(q)
            if actual_norm != expected_norm:
                raise ValueError('Defined norm disagrees with independent Decimal reference')
            max_oracle_error = max(max_oracle_error, abs(actual_norm-expected_norm))
    golden = LOCAL / 'golden'; golden.mkdir()
    shutil.copyfile(LEGACY / 'golden/requests.json', golden / 'requests.json')
    np.savez_compressed(golden / 'expected.npz', pools=np.stack(pools), raw=np.stack(raw),
                        transformed=np.stack(transformed), scores=np.stack(scores))
    (golden / 'responses.json').write_text(canonical(responses))
    protocol = dict(CONFIG, package_manifest_sha256=pin)
    save(LOCAL / 'linux-protocol.json', protocol)
    immutable = ['model.txt', 'scaler.npz', 'retrieval.npz', 'runtime.py', 'requirements.txt']
    if not all(sha(bundle / n) == sha(SOURCE / 'bundle' / n) for n in immutable):
        raise ValueError('A model/scaler/retrieval/runtime/dependency payload was changed')
    save(REPORT / 'package.json', {
        'package_id': CONFIG['package_id'], 'manifest_sha256': pin,
        'parent_manifest_sha256': CONFIG['legacy_manifest_sha256'],
        'files': manifest['files'], 'bundle_bytes': sum(p.stat().st_size for p in bundle.iterdir() if p.is_file()),
        'unchanged_payloads': immutable, 'only_core_call_changed': True,
        'original_ranker_sha256': manifest['original_ranker_sha256'],
        'config_sha256': sha(CONFIG_PATH), 'builder_sha256': sha(__file__),
        'numerics_sha256': sha(ROOT / 'src/retail_recommender/portable_numerics.py'),
        'ranker_refitted': False, 'final_accessed': False, 'aws_spend_usd': 0})
    save(REPORT / 'legacy-comparison.json', {
        'queries': len(requests), 'different_queries_by_field': counts,
        'max_aligned_model_score_difference': max_score_change,
        'legacy_reference_files': legacy_inputs['files'],
        'legacy_references_preserved': True, 'targets_or_labels_used': False,
        'norm_oracle': 'Independent 80-digit Decimal sum-of-squares and square root',
        'norm_oracle_queries': len(requests), 'max_norm_oracle_error': max_oracle_error,
        'meaning': 'Numerical serving revision; original final-quality metrics remain attached to the original implementation.',
        'final_accessed': False, 'aws_spend_usd': 0})
    save(REPORT / 'inputs.json', {
        'package_manifest_sha256': pin, 'config_sha256': sha(CONFIG_PATH),
        'protocol_sha256': sha(LOCAL / 'linux-protocol.json'),
        'queries': len(requests), 'candidate_rows': len(requests)*200,
        'canonical_response_sha256': sha(golden / 'responses.json'),
        'legacy_input_manifest_sha256': sha(ROOT / 'reports/recommendation' / CONFIG['legacy_linux_run'] / 'inputs.json'),
        'files': {p.name: {'sha256': sha(p), 'bytes': p.stat().st_size} for p in sorted(golden.iterdir())},
        'labels_used': False, 'final_accessed': False, 'aws_spend_usd': 0})
    print(json.dumps({'manifest_sha256': pin, 'legacy_different_queries': counts,
                      'max_aligned_score_difference': max_score_change, 'oracle_max_error': max_oracle_error}, indent=2), flush=True)


if __name__ == '__main__':
    main()
