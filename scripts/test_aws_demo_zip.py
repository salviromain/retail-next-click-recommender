#!/usr/bin/env python3
"""Local Lambda runtime test; unmodified public base, offline read-only mounts."""
import json
from pathlib import Path
import zipfile

from prepare_aws_demo import ROOT, CONFIG, LOCAL, REPORT, docker, save, sha


def main():
    if (REPORT / 'local-validation.json').exists():
        raise FileExistsError('Preserve completed runtime validation')
    release = json.loads((REPORT / 'release.json').read_text())
    archive = LOCAL / 'artifacts/runtime.zip'
    if sha(archive) != release['runtime_sha256']:
        raise ValueError('Runtime ZIP changed')
    target = LOCAL / 'lambda-task'; target.mkdir()
    with zipfile.ZipFile(archive) as source:
        # This is our locally built ZIP; still disallow traversal/duplicate entries.
        names = source.namelist()
        if len(names)!=len(set(names)) or any(Path(n).is_absolute() or '..' in Path(n).parts for n in names):
            raise ValueError('Invalid ZIP layout')
        source.extractall(target)
    golden = ROOT / 'data/processed/recommendation' / CONFIG['serving_run'] / 'golden'
    worker = ROOT / 'scripts/validate_aws_zip.py'
    result = docker('run', '--rm', '--network', 'none', '--read-only', '--user', '10001:10001',
        '--memory', '1g', '--memory-swap', '1g', '--cpus', '2', '--pids-limit', '64',
        '--cap-drop=ALL', '--security-opt=no-new-privileges', '--tmpfs', '/tmp:rw,noexec,nosuid,size=512m',
        '--env', 'OPENBLAS_NUM_THREADS=2', '--env', 'OMP_NUM_THREADS=2', '--env', 'MKL_NUM_THREADS=2',
        '--env', 'NUMEXPR_NUM_THREADS=2', '--env', 'PYTHONDONTWRITEBYTECODE=1',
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
        test_runner_sha256=sha(__file__), worker_sha256=sha(worker),
        handler_sha256=sha(ROOT / 'infra/aws/lambda_function.py'),
        runtime_zip_sha256=release['runtime_sha256'])
    save(REPORT / 'local-validation.json', record)
    print(json.dumps(record, indent=2), flush=True)


if __name__ == '__main__':
    main()
