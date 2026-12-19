#!/usr/bin/env python3
"""Benchmark pinned local bundle in fresh isolated processes; no final data or AWS."""
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import tempfile
import time

from package_local_model import CONFIG, CONFIG_PATH, ROOT, LOCAL, REPORT, BUNDLE, digest, write_json, validate_config


def summary(values):
    values = sorted(values)
    def quantile(p):
        index = (len(values) - 1) * p
        low = int(index); high = min(low + 1, len(values) - 1)
        return values[low] + (values[high] - values[low]) * (index - low)
    return {'count': len(values), 'min': values[0], 'p50': quantile(.5), 'p95': quantile(.95),
            'p99': quantile(.99), 'max': values[-1], 'mean': statistics.fmean(values)}


def main():
    validate_config(CONFIG)
    if (REPORT / 'benchmark.json').exists():
        raise FileExistsError('Benchmark already recorded; use a new run rather than replacing evidence')
    parity = json.loads((REPORT / 'parity.json').read_text())
    if digest(BUNDLE / 'manifest.json') != parity['manifest_sha256']:
        raise ValueError('Parity belongs to a different package')
    requests = LOCAL / 'development-requests.json'
    if digest(requests) != parity['replay_requests_sha256']:
        raise ValueError('Replay input has changed')
    worker = ROOT / 'scripts/benchmark_serving_worker.py'
    environment = dict(os.environ, OPENBLAS_NUM_THREADS='2', OMP_NUM_THREADS='2',
                       MKL_NUM_THREADS='2', VECLIB_MAXIMUM_THREADS='2',
                       NUMEXPR_NUM_THREADS='2', PYTHONDONTWRITEBYTECODE='1')

    def run(mode, index=0):
        command = [sys.executable, '-I', str(worker), '--bundle', str(BUNDLE),
                   '--requests', str(requests), '--manifest-sha256', parity['manifest_sha256'],
                   '--mode', mode, '--index', str(index), '--warmup', str(CONFIG['warmup_requests']),
                   '--passes', str(CONFIG['warm_passes'])]
        with tempfile.TemporaryDirectory(prefix='retail-serving-isolated-') as empty_cwd:
            started = time.perf_counter()
            result = subprocess.run(command, cwd=empty_cwd, env=environment, text=True,
                                    capture_output=True, timeout=180, check=True)
            elapsed = time.perf_counter() - started
        try:
            value = json.loads(result.stdout)
        except json.JSONDecodeError as error:
            raise ValueError('Worker did not return clean JSON: ' + result.stdout[-2000:] + result.stderr[-2000:]) from error
        if value['repository_modules_imported']:
            raise ValueError('Worker imported experiment code')
        value['parent_process_wall_seconds_including_exit'] = elapsed
        return value

    cold = []
    for index in range(CONFIG['cold_processes']):
        cold.append(run('cold', index))
        print(f'Fresh process {index+1}/{CONFIG["cold_processes"]}: '
              f'{cold[-1]["first_response_seconds_from_worker_start"]:.3f}s first response; '
              f'{cold[-1]["after_inference_peak_rss_mib"]:.1f} MiB peak', flush=True)
    print('Measuring warmed uncached requests in a separate process...', flush=True)
    warm = run('warm')
    stages = {}
    for lower, upper, name in [(1, 1, 'one_item'), (2, 5, 'two_to_five'),
                               (6, 20, 'six_to_twenty'), (21, 256, 'over_twenty')]:
        values = [t for t, n in zip(warm['warm_json_request_ms'], warm['prefix_lengths']) if lower <= n <= upper]
        if values:
            stages[name] = summary(values)
    summary_fields = ['imports_seconds', 'initialization_seconds', 'hash_verification_seconds',
                      'ready_seconds_from_worker_start', 'first_response_seconds_from_worker_start',
                      'first_request_ms', 'startup_peak_rss_mib', 'after_inference_peak_rss_mib']
    record = {
        'package_manifest_sha256': parity['manifest_sha256'], 'config_sha256': digest(CONFIG_PATH),
        'parity_sha256': digest(REPORT / 'parity.json'), 'benchmark_sha256': digest(__file__),
        'worker_sha256': digest(worker), 'platform': platform.platform(), 'machine': platform.machine(),
        'python': platform.python_version(), 'cpu_threads': CONFIG['cpu_threads'],
        'packages': {n: importlib.metadata.version(n) for n in ['numpy', 'scipy', 'pandas', 'lightgbm']},
        'cold_processes': cold, 'cold_summary': {key: summary([r[key] for r in cold]) for key in summary_fields},
        'warm_json_request_ms': summary(warm['warm_json_request_ms']),
        'warm_inference_ms': summary(warm['warm_inference_ms']), 'warm_by_prefix_length_ms': stages,
        'warm_peak_rss_mib': warm['after_inference_peak_rss_mib'],
        'warm_startup_peak_rss_mib': warm['startup_peak_rss_mib'],
        'response_bytes': summary(warm['response_bytes']), 'unique_development_requests': parity['queries'],
        'warmup_requests': CONFIG['warmup_requests'], 'warm_passes': CONFIG['warm_passes'],
        'request_cache_enabled': False, 'network_blocked_in_workers': True,
        'repository_modules_imported_in_workers': [],
        'limitations': ['Local macOS process, not Linux/Lambda or an isolated minimal-dependency installation',
                        'Five fresh processes; filesystem/OS caches were not flushed; no download, container or network time',
                        'Sequential concurrency=1, no request cache; repeated passes reuse 1000 development inputs',
                        'Peak RSS is process high-water memory, not Python-only allocations or a cloud memory guarantee',
                        'Cold worker timing excludes interpreter startup; parent wall includes startup and process exit'],
        'final_accessed': False, 'ranker_refitted': False, 'aws_spend_usd': 0}
    raw = LOCAL / 'benchmark-raw.json'
    write_json(raw, warm)
    record['raw_warm_measurements_sha256'] = digest(raw)
    write_json(REPORT / 'benchmark.json', record)
    print(json.dumps({k: record[k] for k in ['warm_json_request_ms', 'warm_peak_rss_mib', 'cold_summary']}, indent=2), flush=True)


if __name__ == '__main__':
    main()
