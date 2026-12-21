#!/usr/bin/env python3
"""Local Lambda runtime test; unmodified public base, offline read-only mounts."""
import json
from pathlib import Path
import tempfile
import zipfile

import aws_demo as demo
from prepare_aws_demo import ROOT, CONFIG, LOCAL, REPORT, docker, sha


def main():
    output = REPORT / demo.BOOTSTRAP_VALIDATION
    if output.exists():
        raise FileExistsError('Preserve completed runtime validation')
    release = json.loads((REPORT / 'release.json').read_text())
    archive = LOCAL / 'artifacts/runtime.zip'
    if sha(archive) != release['runtime_sha256']:
        raise ValueError('Runtime ZIP changed')
    golden = ROOT / 'data/processed/recommendation' / CONFIG['serving_run'] / 'golden'
    worker = ROOT / 'scripts/validate_aws_zip.py'
    template_sha = sha(demo.TEMPLATE)
    properties = demo.lambda_properties()
    memory = f"{properties['MemorySize']}m"
    environment = [arg for key, value in properties['Environment']['Variables'].items()
                   if isinstance(value, str) for arg in ('--env', f'{key}={value}')]
    with tempfile.TemporaryDirectory(prefix='lambda-task-', dir=LOCAL) as folder:
        target = Path(folder)
        target.chmod(0o755)  # The read-only mount must be accessible to the non-root worker.
        with zipfile.ZipFile(archive) as source:
            names = source.namelist()
            if len(names) != len(set(names)) or any(Path(n).is_absolute() or '..' in Path(n).parts for n in names):
                raise ValueError('Invalid ZIP layout')
            source.extractall(target)
        result = docker('run', '--rm', '--pull', 'never', '--network', 'none', '--read-only', '--user', '10001:10001',
            '--memory', memory, '--memory-swap', memory, '--cpus', '2', '--pids-limit', '64',
            '--cap-drop=ALL', '--security-opt=no-new-privileges', '--tmpfs', '/tmp:rw,noexec,nosuid,size=512m',
            *environment,
            '--mount', f'type=bind,src={target},dst=/var/task,readonly',
            '--mount', f'type=bind,src={LOCAL / "artifacts"},dst=/assets,readonly',
            '--mount', f'type=bind,src={REPORT / "release.json"},dst=/validation/release.json,readonly',
            '--mount', f'type=bind,src={golden},dst=/golden,readonly',
            '--mount', f'type=bind,src={worker},dst=/check.py,readonly',
            '--entrypoint', '/var/lang/bin/python', CONFIG['lambda_base_image'], '-I', '/check.py',
            capture_output=True, timeout=180)
    try:
        record = json.loads(result.stdout)
    except json.JSONDecodeError:
        raise ValueError(result.stderr[-4000:]+result.stdout[-1000:])
    record.update(release_sha256=sha(REPORT / 'release.json'),
        template_sha256=template_sha,
        test_runner_sha256=sha(__file__), worker_sha256=sha(worker),
        handler_sha256=sha(ROOT / 'infra/aws/lambda_function.py'),
        runtime_zip_sha256=release['runtime_sha256'])
    with output.open('x') as writer:
        json.dump(record, writer, indent=2, allow_nan=False)
        writer.write('\n')
    print(json.dumps(record, indent=2), flush=True)


if __name__ == '__main__':
    main()
