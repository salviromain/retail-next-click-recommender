#!/usr/bin/env python3
"""Use the unchanged minimal Linux verifier/image with the portable package."""
import json
from pathlib import Path
import subprocess
import sys
import time

from build_portable_serving import ROOT, CONFIG_PATH, CONFIG, LOCAL, REPORT, sha, save, validate_policy
from run_linux_serving import summary
from verify_linux_package import compare_response


def docker(*args, **kwargs):
    try:
        return subprocess.run(['docker', '--context', CONFIG['docker_context'], *args],
                              text=True, check=True, **kwargs)
    except subprocess.CalledProcessError as error:
        if error.stderr:
            print(error.stderr[-4000:], file=sys.stderr)
        raise


def options(golden=False):
    result = ['run', '--rm', '--pull=never', '--platform', CONFIG['platform'], '--network', 'none',
              '--read-only', '--user', CONFIG['container_user'], '--cap-drop=ALL',
              '--security-opt=no-new-privileges', '--memory', CONFIG['memory_limit'],
              '--memory-swap', CONFIG['memory_swap_limit'], '--cpus', str(CONFIG['cpu_limit']),
              '--pids-limit', str(CONFIG['pids_limit']), '--tmpfs', '/tmp:rw,noexec,nosuid,size=64m',
              '--mount', f'type=bind,src={LOCAL / "bundle"},dst=/bundle,readonly',
              '--mount', f'type=bind,src={LOCAL / "golden/requests.json"},dst=/replay/requests.json,readonly']
    if golden:
        result += ['--mount', f'type=bind,src={LOCAL / "golden"},dst=/golden,readonly',
                   '--mount', f'type=bind,src={LOCAL / "linux-protocol.json"},dst=/protocol/linux-serving.json,readonly',
                   '--mount', f'type=bind,src={REPORT / "inputs.json"},dst=/protocol/inputs.json,readonly']
    return result


def main():
    validate_policy()
    if (REPORT / 'result.json').exists():
        raise FileExistsError('Preserve completed portable Linux evidence')
    if CONFIG['docker_context'] != 'desktop-linux' or CONFIG['container_network'] != 'none':
        raise ValueError('Only the local network-disabled Linux check is permitted')
    endpoint = docker('context', 'inspect', 'desktop-linux', '--format', '{{.Endpoints.docker.Host}}', capture_output=True).stdout.strip()
    if not endpoint.startswith('unix://'):
        raise ValueError('Remote Docker engine forbidden')
    image = json.loads(docker('image', 'inspect', CONFIG['image_id'], capture_output=True).stdout)[0]
    if image['Id'] != CONFIG['image_id'] or image['Os'] != 'linux' or image['Architecture'] != 'arm64':
        raise ValueError('Unexpected Linux test image')
    old_build_file = ROOT / 'reports/recommendation' / CONFIG['legacy_linux_run'] / 'build.json'
    old_build = json.loads(old_build_file.read_text())
    if old_build['image_id'] != CONFIG['image_id']:
        raise ValueError('Must reuse the original image, dependencies and verifier')
    for name, expected in old_build['build_context_files'].items():
        path = ROOT / ('infra/local-linux/' + name if name in ['Dockerfile', 'requirements.lock'] else 'scripts/' + name)
        if sha(path) != expected:
            raise ValueError('Original Linux verification/image source changed: ' + name)
    inputs = json.loads((REPORT / 'inputs.json').read_text())
    package = json.loads((REPORT / 'package.json').read_text())
    pin = package['manifest_sha256']
    if sha(LOCAL / 'bundle/manifest.json') != pin or inputs['config_sha256'] != sha(CONFIG_PATH):
        raise ValueError('New package or protocol changed')
    if sha(LOCAL / 'linux-protocol.json') != inputs['protocol_sha256']:
        raise ValueError('Linux protocol changed after reference generation')
    for name, record in inputs['files'].items():
        if sha(LOCAL / 'golden' / name) != record['sha256']:
            raise ValueError('Canonical reference changed')
    result = docker(*options(True), CONFIG['image_id'], '--manifest-sha256', pin,
                    capture_output=True, timeout=180)
    parity = json.loads(result.stdout)
    save(LOCAL / 'strict-linux-parity.json', parity)
    if not parity['passed']:
        save(REPORT / 'failed-strict-parity.json', parity)
        raise ValueError('Unchanged strict Linux verifier failed; no threshold relaxation allowed')
    print(f'Unchanged strict Linux gate passed: {parity["queries"]:,} requests / {parity["candidate_rows"]:,} candidates.', flush=True)
    probe_file = ROOT / 'scripts/probe_portable_responses.py'
    probe_options = options() + ['--mount', f'type=bind,src={probe_file},dst=/probe.py,readonly', '--entrypoint', 'python']
    probe = json.loads(docker(*probe_options, CONFIG['image_id'], '-I', '/probe.py',
        '--manifest-sha256', pin, '--responses-sha256', inputs['canonical_response_sha256'],
        capture_output=True, timeout=120).stdout)
    print('Complete public response JSON is byte-identical; np.linalg.norm disabled in probe.', flush=True)
    requests = json.loads((LOCAL / 'golden/requests.json').read_text())
    expected = json.loads((LOCAL / 'golden/responses.json').read_text())
    cli = json.loads(docker(*options(), '--entrypoint', 'python', CONFIG['image_id'], '-I', '/bundle/runtime.py',
        '--manifest-sha256', pin, '--request', json.dumps(requests[0]), capture_output=True, timeout=30).stdout)
    cli.pop('inference_ms'); compare_response(expected[0], cli, CONFIG['score_absolute_tolerance'])

    def benchmark(mode, index=0):
        started = time.perf_counter()
        value = json.loads(docker(*options(), '--entrypoint', 'python', CONFIG['image_id'], '-I',
            '/opt/check/benchmark_serving_worker.py', '--bundle', '/bundle', '--requests', '/replay/requests.json',
            '--manifest-sha256', pin, '--mode', mode, '--index', str(index),
            '--warmup', str(CONFIG['warmup_requests']), '--passes', str(CONFIG['warm_passes']),
            capture_output=True, timeout=180).stdout)
        value['container_launch_to_exit_seconds'] = time.perf_counter()-started
        if value['repository_modules_imported']:
            raise ValueError('Repository modules leaked into the isolated runtime')
        return value

    cold = []
    for i in range(CONFIG['cold_processes']):
        cold.append(benchmark('cold', i))
        print(f'Portable Linux cold {i+1}/{CONFIG["cold_processes"]}: '
              f'{cold[-1]["first_response_seconds_from_worker_start"]:.3f}s', flush=True)
    warm = benchmark('warm')
    save(LOCAL / 'benchmark-raw.json', {'cold': cold, 'warm': warm})
    fields = ['first_response_seconds_from_worker_start', 'initialization_seconds',
              'after_inference_peak_rss_mib', 'container_launch_to_exit_seconds']
    record = {
        'passed': True, 'parity': parity, 'exact_response_probe': probe, 'public_linux_cli_passed': True,
        'package_manifest_sha256': pin, 'config_sha256': sha(CONFIG_PATH),
        'inputs_sha256': sha(REPORT / 'inputs.json'), 'package_sha256': sha(REPORT / 'package.json'),
        'runner_sha256': sha(__file__), 'probe_sha256': sha(probe_file),
        'reused_image_id': CONFIG['image_id'], 'legacy_image_build_sha256': sha(old_build_file),
        'unchanged_verifier_sha256': sha(ROOT / 'scripts/verify_linux_package.py'),
        'cold_summary': {name: summary([c[name] for c in cold]) for name in fields},
        'warm_json_request_ms': summary(warm['warm_json_request_ms']),
        'warm_peak_rss_mib': warm['after_inference_peak_rss_mib'],
        'raw_benchmark_sha256': sha(LOCAL / 'benchmark-raw.json'),
        'thresholds_relaxed': False, 'model_weights_changed': False, 'old_package_overwritten': False,
        'deployment_performed': False, 'ranker_refitted': False, 'final_accessed': False, 'aws_spend_usd': 0,
        'limits': ['Native local Linux arm64/Debian, not Lambda or other architectures',
                   'Worker cold timing excludes interpreter/container startup, image pulls and downloads',
                   'Five cold containers; filesystem caches not flushed',
                   '3000 sequential warm calls reuse 1000 development inputs; no request cache or concurrency test',
                   'Strict cross-platform equivalence compares the revised implementation with itself; legacy drift is recorded separately']}
    save(REPORT / 'result.json', record)
    print(json.dumps({'strict_passed': True, 'warm_json_request_ms': record['warm_json_request_ms'],
                      'warm_peak_rss_mib': record['warm_peak_rss_mib']}, indent=2), flush=True)


if __name__ == '__main__':
    main()
