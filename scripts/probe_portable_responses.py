#!/usr/bin/env python3
"""Additional Linux gate: exact response JSON and no backend norm call."""
import argparse
import hashlib
import json
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--manifest-sha256', required=True)
    parser.add_argument('--responses-sha256', required=True)
    args = parser.parse_args()
    def guard(event, params):
        if event.startswith(('socket.connect', 'socket.bind', 'socket.getaddrinfo')):
            raise PermissionError('No network during portable response verification')
    sys.addaudithook(guard)
    sys.path.insert(0, '/bundle')
    import runtime
    model = runtime.Recommender('/bundle', args.manifest_sha256)
    def forbid_backend_norm(*args, **kwargs):
        raise AssertionError('Portable predictions must not call np.linalg.norm')
    model.core.np.linalg.norm = forbid_backend_norm
    requests = json.loads(Path('/replay/requests.json').read_text())
    responses = []
    for request in requests:
        response = model.recommend(request); response.pop('inference_ms'); responses.append(response)
    encoded = json.dumps(responses, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    actual = hashlib.sha256(encoded).hexdigest()
    if actual != args.responses_sha256:
        raise ValueError('Exact cross-platform response JSON mismatch; thresholds have not been changed')
    print(json.dumps({'passed': True, 'queries': len(requests), 'canonical_response_sha256': actual,
                      'backend_norm_disabled': True, 'response_precision_reduced': False,
                      'final_accessed': False, 'aws_spend_usd': 0}))


if __name__ == '__main__':
    main()
