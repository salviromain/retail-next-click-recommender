#!/usr/bin/env python3
"""Build/test only on the user's local Docker Desktop engine; never AWS."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / 'config/linux-serving.json'
CONFIG = json.loads(CONFIG_PATH.read_text())
LOCAL = ROOT / 'data/processed/recommendation' / CONFIG['run_id']
REPORT = ROOT / 'reports/recommendation' / CONFIG['run_id']
SOURCE = ROOT / 'data/processed/recommendation' / CONFIG['source_serving_run']


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def summary(values):
    values = sorted(values)
    def q(p):
        offset = p * (len(values) - 1); low = int(offset); high = min(low + 1, len(values) - 1)
        return values[low] + (values[high] - values[low]) * (offset - low)
    return {'count': len(values), 'min': values[0], 'p50': q(.5), 'p95': q(.95),
            'p99': q(.99), 'max': values[-1], 'mean': sum(values) / len(values)}


def docker(*args, **kwargs):
    try:
        return subprocess.run(['docker', '--context', CONFIG['docker_context'], *args],
                              text=True, check=True, **kwargs)
    except subprocess.CalledProcessError as error:
        if error.stderr:
            print(error.stderr[-4000:], file=sys.stderr)
        raise


def validate():
    if (CONFIG['docker_context'] != 'desktop-linux' or CONFIG['platform'] != 'linux/arm64' or
            CONFIG['container_network'] != 'none' or CONFIG['container_user'] != '10001:10001' or
            CONFIG['final_access_allowed'] or CONFIG['aws_deployment_allowed'] or CONFIG['aws_spend_usd'] or
            CONFIG['source_serving_run'] != 'local-serving-v2' or '@sha256:' not in CONFIG['base_image']):
        raise ValueError('Only the declared pre-test, local Linux test is permitted')
    endpoint = docker('context', 'inspect', CONFIG['docker_context'], '--format',
                      '{{.Endpoints.docker.Host}}', capture_output=True).stdout.strip()
    if not endpoint.startswith('unix://'):
        raise ValueError('Refusing a remote Docker engine')
    info = json.loads(docker('info', '--format', '{{json .}}', capture_output=True).stdout)
    if info['OSType'] != 'linux' or 'Docker Desktop' not in info['OperatingSystem']:
        raise ValueError('Expected the local Docker Desktop Linux engine')
    package = json.loads((ROOT / 'reports/recommendation' / CONFIG['source_serving_run'] / 'package.json').read_text())
    if (package['manifest_sha256'] != CONFIG['package_manifest_sha256'] or
            package['snapshot_cutoff_exclusive'] >= '2014-09-24' or package['ranker_refitted']):
        raise ValueError('Wrong frozen/pre-test package')
    if sha(SOURCE / 'bundle/manifest.json') != package['manifest_sha256']:
        raise ValueError('Source bundle identity changed')
    inputs = json.loads((REPORT / 'inputs.json').read_text())
    if inputs['config_sha256'] != sha(CONFIG_PATH):
        raise ValueError('Protocol changed after creating references')
    for name, record in inputs['files'].items():
        if sha(LOCAL / 'golden' / name) != record['sha256']:
            raise ValueError('Private reference checksum changed')
    return package, inputs, {'engine_endpoint': endpoint, 'os': info['OSType'],
                            'architecture': info['Architecture'], 'operating_system': info['OperatingSystem'],
                            'engine_version': info['ServerVersion']}


def build():
    package, _, engine = validate()
    if (REPORT / 'build.json').exists():
        raise FileExistsError('Preserve the completed Linux image build')
    context = LOCAL / 'build-context'; context.mkdir(parents=True, exist_ok=False)
    paths = {'Dockerfile': ROOT / 'infra/local-linux/Dockerfile',
             'requirements.lock': ROOT / 'infra/local-linux/requirements.lock',
             'verify_linux_package.py': ROOT / 'scripts/verify_linux_package.py',
             'benchmark_serving_worker.py': ROOT / 'scripts/benchmark_serving_worker.py'}
    for name, path in paths.items():
        shutil.copyfile(path, context / name)
    if CONFIG['base_image'] not in (context / 'Dockerfile').read_text():
        raise ValueError('Dockerfile base differs from protocol')
    started = time.perf_counter()
    with (LOCAL / 'image-build.log').open('w') as log:
        docker('buildx', 'build', '--builder', 'desktop-linux', '--load', '--provenance=false',
               '--platform', CONFIG['platform'], '--progress', 'plain', '-t', CONFIG['image_tag'],
               str(context), stdout=log, stderr=subprocess.STDOUT, timeout=600)
    image = json.loads(docker('image', 'inspect', CONFIG['image_tag'], capture_output=True).stdout)[0]
    if image['Os'] != 'linux' or image['Architecture'] != 'arm64':
        raise ValueError('Wrong built image architecture')
    staged = LOCAL / 'bundle'; staged.mkdir()
    for name, record in package['files'].items():
        if sha(SOURCE / 'bundle' / name) != record['sha256']:
            raise ValueError('Changed package payload')
        shutil.copyfile(SOURCE / 'bundle' / name, staged / name)
    shutil.copyfile(SOURCE / 'bundle/manifest.json', staged / 'manifest.json')
    # Copy no bytecode, source repository, model labels or final-period artifacts.
    record = {'created_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
              'image_id': image['Id'], 'image_size_bytes': image['Size'], 'platform': CONFIG['platform'],
              'base_image': CONFIG['base_image'], 'engine': engine,
              'config_sha256': sha(CONFIG_PATH), 'inputs_sha256': sha(REPORT / 'inputs.json'),
              'orchestrator_sha256': sha(__file__), 'source_package_manifest_sha256': package['manifest_sha256'],
              'build_context_files': {name: sha(path) for name, path in paths.items()},
              'build_seconds': time.perf_counter() - started,
              'model_or_replay_in_image': False, 'image_pushed': False,
              'final_accessed': False, 'aws_spend_usd': 0}
    save(REPORT / 'build.json', record)
    print(f'Built local Linux image {image["Id"]}; {image["Size"]/1024**2:.1f} MiB. No image pushed.', flush=True)


def run_options(image_id, include_golden=False):
    options = ['run', '--rm', '--pull=never', '--platform', CONFIG['platform'], '--network', 'none',
               '--read-only', '--user', CONFIG['container_user'], '--cap-drop=ALL',
               '--security-opt=no-new-privileges', '--memory', CONFIG['memory_limit'],
               '--memory-swap', CONFIG['memory_swap_limit'], '--cpus', str(CONFIG['cpu_limit']),
               '--pids-limit', str(CONFIG['pids_limit']), '--tmpfs', '/tmp:rw,noexec,nosuid,size=64m',
               '--mount', f'type=bind,src={LOCAL / "bundle"},dst=/bundle,readonly',
               '--mount', f'type=bind,src={LOCAL / "golden/requests.json"},dst=/replay/requests.json,readonly']
    if include_golden:
        options += ['--mount', f'type=bind,src={LOCAL / "golden"},dst=/golden,readonly',
                    '--mount', f'type=bind,src={CONFIG_PATH},dst=/protocol/linux-serving.json,readonly',
                    '--mount', f'type=bind,src={REPORT / "inputs.json"},dst=/protocol/inputs.json,readonly']
    return options


def test():
    _, inputs, _ = validate()
    if (REPORT / 'result.json').exists():
        raise FileExistsError('Preserve completed Linux compatibility results')
    build = json.loads((REPORT / 'build.json').read_text())
    if build['orchestrator_sha256'] != sha(__file__):
        raise ValueError('Build/test orchestration code changed')
    for name, expected in build['build_context_files'].items():
        original = ROOT / ('infra/local-linux/' + name if name in ['Dockerfile', 'requirements.lock'] else 'scripts/' + name)
        if sha(original) != expected:
            raise ValueError('Build input changed: ' + name)
    image_id = build['image_id']
    # Invoke by content ID rather than a mutable tag. Only exact allowlisted mounts.
    result = docker(*run_options(image_id, True), image_id,
                    '--manifest-sha256', CONFIG['package_manifest_sha256'],
                    capture_output=True, timeout=180)
    parity = json.loads(result.stdout)
    save(LOCAL / 'linux-parity.json', parity)
    print(f'Linux parity completed for {parity["queries"]:,} requests. Strict pass: {parity["passed"]}; '
          f'candidate-order mismatches: {parity["candidate_order_mismatch_queries"]}; '
          f'top-ten prediction mismatches: {parity["top10_prediction_mismatch_queries"]}.', flush=True)
    benchmark_options = run_options(image_id)
    requests = json.loads((LOCAL / 'golden/requests.json').read_text())
    cli_result = docker(*benchmark_options, '--entrypoint', 'python', image_id, '-I', '/bundle/runtime.py',
        '--manifest-sha256', CONFIG['package_manifest_sha256'], '--request', json.dumps(requests[0]),
        capture_output=True, timeout=30)
    from verify_linux_package import compare_response
    cli = json.loads(cli_result.stdout); cli.pop('inference_ms')
    expected_cli = json.loads((LOCAL / 'golden/responses.json').read_text())[0]
    compare_response(expected_cli, cli, CONFIG['score_absolute_tolerance'])

    def benchmark(mode, index=0):
        args = ['--bundle', '/bundle', '--requests', '/replay/requests.json',
                '--manifest-sha256', CONFIG['package_manifest_sha256'], '--mode', mode,
                '--index', str(index), '--warmup', str(CONFIG['warmup_requests']), '--passes', str(CONFIG['warm_passes'])]
        started = time.perf_counter()
        output = docker(*benchmark_options, '--entrypoint', 'python', image_id, '-I',
                        '/opt/check/benchmark_serving_worker.py', *args, capture_output=True, timeout=180)
        value = json.loads(output.stdout)
        value['container_launch_to_exit_seconds'] = time.perf_counter() - started
        if value['repository_modules_imported']:
            raise ValueError('Repository modules entered the minimal runtime')
        return value

    cold = []
    for i in range(CONFIG['cold_processes']):
        cold.append(benchmark('cold', i))
        print(f'Linux cold {i+1}/{CONFIG["cold_processes"]}: '
              f'{cold[-1]["first_response_seconds_from_worker_start"]:.3f}s; '
              f'{cold[-1]["after_inference_peak_rss_mib"]:.1f} MiB peak', flush=True)
    warm = benchmark('warm')
    raw = LOCAL / 'linux-benchmark-raw.json'; save(raw, {'cold': cold, 'warm': warm})
    cold_fields = ['imports_seconds', 'initialization_seconds', 'first_response_seconds_from_worker_start',
                   'startup_peak_rss_mib', 'after_inference_peak_rss_mib', 'container_launch_to_exit_seconds']
    record = {'completed_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
              'parity': parity, 'build_sha256': sha(REPORT / 'build.json'),
              'inputs_sha256': sha(REPORT / 'inputs.json'), 'config_sha256': sha(CONFIG_PATH),
              'cold_summary': {key: summary([c[key] for c in cold]) for key in cold_fields},
              'warm_json_request_ms': summary(warm['warm_json_request_ms']),
              'warm_inference_ms': summary(warm['warm_inference_ms']),
              'warm_peak_rss_mib': warm['after_inference_peak_rss_mib'],
              'cold_processes': len(cold), 'warmup_requests': CONFIG['warmup_requests'],
              'warm_passes': CONFIG['warm_passes'], 'raw_benchmark_sha256': sha(raw),
              'runtime_limits': {k: CONFIG[k] for k in ['memory_limit', 'memory_swap_limit', 'cpu_limit', 'pids_limit', 'container_user', 'container_network']},
              'request_cache': False, 'read_only_bundle_and_filesystem': True,
              'public_linux_cli_passed': True, 'deployment_ready_under_strict_protocol': parity['passed'],
              'limits': ['Local native Linux arm64 under Docker Desktop, not Lambda/Amazon Linux',
                         'Five fresh containers; OS/filesystem caches not flushed',
                         'Worker cold timing excludes container launch, Python startup, image pulls and artifact download',
                         'Sequential requests at concurrency one; three repeated passes, not independent traffic samples',
                         'RSS excludes page-cache/cgroup overhead; 1 GiB limit passing is not a Lambda memory guarantee'],
              'final_accessed': False, 'aws_spend_usd': 0, 'image_pushed': False}
    save(REPORT / 'result.json', record)
    print(json.dumps({'warm_json_request_ms': record['warm_json_request_ms'],
                      'warm_peak_rss_mib': record['warm_peak_rss_mib']}, indent=2), flush=True)
    if not parity['passed']:
        raise SystemExit('Linux check completed with a strict parity failure. Do not deploy this package yet.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['build', 'test'])
    args = parser.parse_args()
    {'build': build, 'test': test}[args.stage]()


if __name__ == '__main__':
    main()
