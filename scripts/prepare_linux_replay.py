#!/usr/bin/env python3
"""Create private, label-free host references from the already verified package."""
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            value.update(block)
    return value.hexdigest()


def main():
    config = json.loads((ROOT / 'config/linux-serving.json').read_text())
    if config['final_access_allowed'] or config['aws_deployment_allowed'] or config['aws_spend_usd']:
        raise ValueError('Linux checks must stay local and exclude final data')
    source = ROOT / 'data/processed/recommendation' / config['source_serving_run']
    target = ROOT / 'data/processed/recommendation' / config['run_id']
    report = ROOT / 'reports/recommendation' / config['run_id']
    golden = target / 'golden'
    if golden.exists() or (report / 'inputs.json').exists():
        raise FileExistsError('Preserve the existing compatibility inputs; use a new run for changes')

    def guard(event, args):
        if event.startswith(('socket.connect', 'socket.bind', 'socket.getaddrinfo')):
            raise PermissionError('Networking is forbidden while making development references')
        if event == 'open' and isinstance(args[0], (str, bytes, os.PathLike)):
            path = Path(os.fsdecode(args[0])).resolve()
            data_root = ROOT / 'data'
            if path.is_relative_to(data_root) and not any(path.is_relative_to(p) for p in [source, target]):
                raise PermissionError('Only the frozen serving bundle/replay may be read, never final data')

    sys.addaudithook(guard)
    import numpy as np
    sys.path.insert(0, str(source / 'bundle'))
    import runtime
    parity = json.loads((ROOT / 'reports/recommendation' / config['source_serving_run'] / 'parity.json').read_text())
    requests_path = source / 'development-requests.json'
    if sha(requests_path) != parity['replay_requests_sha256']:
        raise ValueError('The previously verified development replay changed')
    if parity['manifest_sha256'] != config['package_manifest_sha256']:
        raise ValueError('The package identity changed')
    requests = json.loads(requests_path.read_text())
    if len(requests) != config['replay_queries']:
        raise ValueError('Wrong development replay size')
    model = runtime.Recommender(source / 'bundle', config['package_manifest_sha256'])
    pools = []; raw = []; transformed = []; scores = []; responses = []
    for request in requests:
        items, elapsed, _ = runtime.validate_request(request)
        frame, r, t, s, _ = model._compute(items, elapsed)
        pools.append(frame.candidate_item.to_numpy(dtype=np.int64))
        raw.append(r); transformed.append(t); scores.append(s)
        response = model.recommend(request); response.pop('inference_ms')
        responses.append(response)
    golden.mkdir(parents=True)
    (golden / 'requests.json').write_bytes(requests_path.read_bytes())
    np.savez_compressed(golden / 'expected.npz', pools=np.stack(pools), raw=np.stack(raw),
                        transformed=np.stack(transformed), scores=np.stack(scores))
    (golden / 'responses.json').write_text(json.dumps(responses, allow_nan=False) + '\n')
    record = {
        'package_manifest_sha256': config['package_manifest_sha256'],
        'config_sha256': sha(ROOT / 'config/linux-serving.json'),
        'host_generator_sha256': sha(__file__), 'source_parity_sha256': sha(
            ROOT / 'reports/recommendation' / config['source_serving_run'] / 'parity.json'),
        'queries': len(requests), 'candidate_rows': len(requests) * 200,
        'development_only': True, 'labels_used': False,
        'snapshot_cutoff_exclusive': model.manifest['snapshot']['cutoff_exclusive'],
        'files': {p.name: {'sha256': sha(p), 'bytes': p.stat().st_size} for p in sorted(golden.iterdir())},
        'source_runtime_and_model_unchanged': True, 'final_accessed': False, 'aws_spend_usd': 0}
    report.mkdir(parents=True, exist_ok=True)
    (report / 'inputs.json').write_text(json.dumps(record, indent=2) + '\n')
    print(f'Prepared {len(requests):,} label-free development references / {len(requests)*200:,} candidate scores. '
          'No database, final-period or AWS access.', flush=True)


if __name__ == '__main__':
    main()
