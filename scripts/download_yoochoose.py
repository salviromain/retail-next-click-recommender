#!/usr/bin/env python3
"""Download the public clicks mirror with checksum verification; no AWS."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data/raw/yoochoose'
URL = 'https://zenodo.org/api/records/7412233'


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(URL, timeout=60) as response:
        record = json.load(response)
    (RAW / 'record.json').write_text(json.dumps(record, indent=2) + '\n')
    info = next(f for f in record['files'] if f['key'] == 'yoochoose-clicks.dat.zip')
    path = RAW / info['key']
    if not path.exists():
        partial = path.with_suffix('.partial')
        with urllib.request.urlopen(info['links']['self'], timeout=60) as response, partial.open('wb') as out:
            headers = dict(response.headers)
            while block := response.read(1024 * 1024):
                out.write(block)
        partial.rename(path)
    else:
        headers = {}
    md5, sha = hashlib.md5(), hashlib.sha256()
    with path.open('rb') as source:
        while block := source.read(1024 * 1024):
            md5.update(block)
            sha.update(block)
    assert path.stat().st_size == info['size']
    assert 'md5:' + md5.hexdigest() == info['checksum']
    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None
        members = [{'name': x.filename, 'bytes': x.file_size} for x in archive.infolist()]
    manifest = dict(source_record=URL, download_url=info['links']['self'],
                    checked_at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                    bytes=path.stat().st_size, md5=md5.hexdigest(), sha256=sha.hexdigest(),
                    zip_crc_passed=True, members=members, http_headers=headers,
                    mirror_metadata=record['metadata'],
                    provenance_note='Third-party educational mirror; its license metadata is not independent confirmation of original publisher rights.')
    (RAW / 'download.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps(manifest, indent=2), flush=True)


if __name__ == '__main__':
    main()
