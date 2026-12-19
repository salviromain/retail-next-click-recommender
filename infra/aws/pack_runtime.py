"""Build a small deterministic ZIP from runtime wheels; omit only test/cache data."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--code', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    files = {}
    excluded_bytes = 0
    for path in Path('/opt/python').rglob('*'):
        if not path.is_file():
            continue
        name = path.relative_to('/opt/python')
        if 'tests' in name.parts or '__pycache__' in name.parts or path.suffix in ['.pyc', '.pyo']:
            excluded_bytes += path.stat().st_size
            continue
        files[str(name)] = path
    for name in ['lambda_function.py', 'runtime.py']:
        files[name] = args.code / name
    for name in ['libgomp.so.1', 'libstdc++.so.6', 'libgcc_s.so.1']:
        path = Path('/usr/lib64') / name
        if not path.exists():
            raise FileNotFoundError('Native dependency missing: ' + name)
        files['lib/' + name] = path.resolve()
    for directory in ['libgomp', 'libstdc++', 'libgcc']:
        for path in (Path('/usr/share/licenses') / directory).rglob('*'):
            if path.is_file():
                files['licenses/' + directory + '/' + str(path.relative_to('/usr/share/licenses/' + directory))] = path
    unzipped = sum(p.stat().st_size for p in files.values())
    if unzipped > 240000000:
        raise ValueError(f'Runtime exceeds the conservative ZIP size ceiling: {unzipped} bytes')
    args.output.mkdir(parents=True, exist_ok=True)
    archive = args.output / 'runtime.zip'
    if archive.exists():
        raise FileExistsError('Preserve the existing runtime artifact')
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as out:
        for name, path in sorted(files.items()):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            with path.open('rb') as source, out.open(info, 'w') as target:
                while block := source.read(1024*1024):
                    target.write(block)
    h = hashlib.sha256()
    with archive.open('rb') as handle:
        for block in iter(lambda: handle.read(1024*1024), b''):
            h.update(block)
    record = {'runtime_zip_bytes': archive.stat().st_size, 'runtime_unzipped_bytes': unzipped,
              'runtime_sha256': h.hexdigest(), 'excluded_test_cache_bytes': excluded_bytes,
              'files': len(files), 'max_unzipped_bytes': 240000000,
              'sdk_bundled': True, 'ecr_required': False, 'aws_spend_usd': 0}
    (args.output / 'runtime-build.json').write_text(json.dumps(record, indent=2)+'\n')
    print(json.dumps(record), flush=True)


if __name__ == '__main__':
    main()
