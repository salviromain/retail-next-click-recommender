#!/usr/bin/env python3
"""Isolated bundle benchmark worker, with network and experiment-data access blocked."""
import argparse
import json
import os
from pathlib import Path
import resource
import sys
import time

STARTED = time.perf_counter()


def peak_mib():
    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return value / (1024 ** 2 if sys.platform == 'darwin' else 1024)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--bundle', required=True, type=Path)
    parser.add_argument('--requests', required=True, type=Path)
    parser.add_argument('--manifest-sha256', required=True)
    parser.add_argument('--mode', choices=['cold', 'warm'], required=True)
    parser.add_argument('--index', type=int, default=0)
    parser.add_argument('--warmup', type=int, default=20)
    parser.add_argument('--passes', type=int, default=3)
    args = parser.parse_args()

    def guard(event, params):
        if event.startswith(('socket.connect', 'socket.bind', 'socket.getaddrinfo')):
            raise PermissionError('Network is forbidden in this benchmark')
        if event == 'open' and isinstance(params[0], (str, bytes, os.PathLike)):
            path = str(Path(os.fsdecode(params[0])).resolve())
            # The worker may only read the bundle and request replay, never any experiment data.
            if '/data/' in path and 'site-packages' not in path:
                if not (path.startswith(str(args.bundle.resolve()) + os.sep) or path == str(args.requests.resolve())):
                    raise PermissionError('Experiment data is forbidden in isolated inference: ' + path)

    sys.addaudithook(guard)
    sys.path.insert(0, str(args.bundle.resolve()))
    import runtime
    imported = time.perf_counter()
    model = runtime.Recommender(args.bundle, args.manifest_sha256)
    loaded = time.perf_counter()
    startup_peak = peak_mib()
    requests = json.loads(args.requests.read_text())
    # Include request JSON decoding and response serialization in measured call time.
    wires = [json.dumps(request) for request in requests]

    def invoke(wire):
        tick = time.perf_counter()
        response = model.recommend(json.loads(wire))
        encoded = json.dumps(response, allow_nan=False)
        return (time.perf_counter() - tick) * 1000, response['inference_ms'], len(encoded)

    first_ms, _, _ = invoke(wires[args.index % len(wires)])
    first_response = time.perf_counter()
    record = {'imports_seconds': imported - STARTED, 'initialization_seconds': loaded - imported,
              'hash_verification_seconds': model.hash_verification_seconds,
              'ready_seconds_from_worker_start': loaded - STARTED,
              'first_response_seconds_from_worker_start': first_response - STARTED,
              'first_request_ms': first_ms, 'startup_peak_rss_mib': startup_peak}
    if args.mode == 'warm':
        for wire in wires[:args.warmup]:
            invoke(wire)
        timings = []; infer = []; sizes = []; lengths = []
        for _ in range(args.passes):
            for wire, request in zip(wires, requests):
                ms, model_ms, size = invoke(wire)
                timings.append(ms); infer.append(model_ms); sizes.append(size)
                lengths.append(len(request['items']))
        record.update({'warm_json_request_ms': timings, 'warm_inference_ms': infer,
                       'response_bytes': sizes, 'prefix_lengths': lengths,
                       'warmup_requests': args.warmup, 'passes': args.passes})
    record['after_inference_peak_rss_mib'] = peak_mib()
    # No training or project modules should even be importable from the bundle.
    record['repository_modules_imported'] = [n for n in sys.modules if n.startswith('retail_recommender')]
    print(json.dumps(record, allow_nan=False))


if __name__ == '__main__':
    main()
