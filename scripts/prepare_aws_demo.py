#!/usr/bin/env python3
"""Local build only: Lambda ZIP and one immutable pre-test model archive."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / 'config/aws-demo.json').read_text())
LOCAL = ROOT / 'data/processed/recommendation' / CONFIG['run_id']
REPORT = ROOT / 'reports/recommendation' / CONFIG['run_id']


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for block in iter(lambda: handle.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False)+'\n')


def docker(*args, **kwargs):
    return subprocess.run(['docker', '--context', CONFIG['docker_context'], *args],
                          text=True, check=True, **kwargs)


def main():
    if CONFIG['final_access_allowed'] or CONFIG['automatic_cloud_deployment'] or CONFIG['aws_spend_usd']:
        raise ValueError('Only local preparation is authorized')
    if (REPORT / 'release.json').exists() or LOCAL.exists():
        raise FileExistsError('Preserve this prepared release; use a new version for rebuilds')
    source = ROOT / 'data/processed/recommendation' / CONFIG['serving_run'] / 'bundle'
    manifest = json.loads((source / 'manifest.json').read_text())
    if sha(source / 'manifest.json') != CONFIG['manifest_sha256']:
        raise ValueError('Verified serving manifest changed')
    if manifest['snapshot']['cutoff_exclusive'] >= '2014-09-24':
        raise ValueError('Only the pre-test snapshot may be packaged')
    for name, info in manifest['files'].items():
        if sha(source / name) != info['sha256']:
            raise ValueError('Serving payload changed: '+name)
    endpoint = docker('context', 'inspect', CONFIG['docker_context'], '--format',
                      '{{.Endpoints.docker.Host}}', capture_output=True).stdout.strip()
    if not endpoint.startswith('unix://') or CONFIG['docker_context'] != 'desktop-linux':
        raise ValueError('Remote builders are forbidden')
    context = LOCAL / 'build-context'; context.mkdir(parents=True)
    for name in ['Dockerfile.build', 'requirements.lock', 'pack_runtime.py']:
        shutil.copyfile(ROOT / 'infra/aws' / name, context / name)
    with (LOCAL / 'image-build.log').open('w') as log:
        docker('buildx', 'build', '--builder', 'desktop-linux', '--platform', 'linux/arm64',
               '--load', '--provenance=false', '--progress', 'plain', '-t', CONFIG['build_image'],
               '-f', str(context / 'Dockerfile.build'), str(context), stdout=log, stderr=subprocess.STDOUT, timeout=600)
    code = LOCAL / 'code'; code.mkdir()
    shutil.copyfile(ROOT / 'infra/aws/lambda_function.py', code / 'lambda_function.py')
    shutil.copyfile(source / 'runtime.py', code / 'runtime.py')
    out = LOCAL / 'artifacts'; out.mkdir()
    docker('run', '--rm', '--network', 'none', '--read-only', '--user', '10001:10001',
           '--tmpfs', '/tmp:rw,noexec,nosuid,size=64m', '--cap-drop=ALL', '--security-opt=no-new-privileges',
           '--mount', f'type=bind,src={code},dst=/code,readonly',
           '--mount', f'type=bind,src={out},dst=/out', CONFIG['build_image'],
           '--code', '/code', '--output', '/out', timeout=180)
    model = out / 'bundle.zip'
    with zipfile.ZipFile(model, 'w', compression=zipfile.ZIP_STORED) as target:
        for name in sorted(set(manifest['files']) | {'manifest.json'}):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o100644 << 16
            with (source / name).open('rb') as reader, target.open(info, 'w') as writer:
                shutil.copyfileobj(reader, writer, length=1024*1024)
    runtime = json.loads((out / 'runtime-build.json').read_text())
    image = json.loads(docker('image', 'inspect', CONFIG['build_image'], capture_output=True).stdout)[0]
    release = dict(runtime, model_zip_bytes=model.stat().st_size, model_sha256=sha(model),
        manifest_sha256=CONFIG['manifest_sha256'], source_manifest_sha256=sha(source / 'manifest.json'),
        original_ranker_sha256=manifest['original_ranker_sha256'],
        runtime_key='runtime/'+runtime['runtime_sha256']+'/runtime.zip',
        model_key='models/'+sha(model)+'/bundle.zip', base_image=CONFIG['lambda_base_image'],
        builder_image_id=image['Id'], config_sha256=sha(ROOT / 'config/aws-demo.json'),
        builder_sha256=sha(__file__), handler_sha256=sha(code / 'lambda_function.py'),
        lock_sha256=sha(ROOT / 'infra/aws/requirements.lock'),
        packaging_sha256=sha(ROOT / 'infra/aws/pack_runtime.py'),
        final_accessed=False, model_weights_changed=False, cloud_deployed=False, aws_spend_usd=0)
    save(REPORT / 'release.json', release)
    print(json.dumps({k: release[k] for k in ['runtime_zip_bytes', 'runtime_unzipped_bytes',
        'model_zip_bytes', 'ecr_required', 'cloud_deployed', 'aws_spend_usd']}, indent=2), flush=True)


if __name__ == '__main__':
    main()
