#!/usr/bin/env python3
"""Offline Lambda-base-image smoke/parity check with a real SDK Stubber."""
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import resource
import sys
import time


def main():
    def guard(event, args):
        if event.startswith(('socket.connect', 'socket.bind', 'socket.getaddrinfo')):
            raise PermissionError('All networking is forbidden in local Lambda validation')
    sys.addaudithook(guard)
    # Import the managed bootstrap before the handler, as Lambda does. The bootstrap
    # loads compiler libraries before LightGBM can initialize its bundled copies.
    import awslambdaric.bootstrap
    sys.path.insert(0, '/var/task')
    started = time.perf_counter()
    import boto3
    from botocore.response import StreamingBody
    from botocore.stub import Stubber
    import lambda_function
    release = json.loads(Path('/validation/release.json').read_text())
    os.environ.update(AWS_REGION='us-east-1', MODEL_BUCKET='retail-click-demo-local',
        MODEL_BUCKET_OWNER='123456789012', MODEL_KEY=release['model_key'],
        MODEL_ARCHIVE_BYTES=str(release['model_zip_bytes']), MODEL_ARCHIVE_SHA256=release['model_sha256'],
        MODEL_MANIFEST_SHA256=release['manifest_sha256'], DEMO_EXPIRES_AT=str(int(time.time())+3600))
    # Explicit fake credentials avoid every credential-provider/network lookup.
    client = boto3.client('s3', region_name='us-east-1', aws_access_key_id='local-test',
                          aws_secret_access_key='local-test', aws_session_token='local-test')
    stub = Stubber(client)
    reader = Path('/assets/bundle.zip').open('rb')
    stub.add_response('get_object', {'Body': StreamingBody(reader, release['model_zip_bytes']),
        'ContentLength': release['model_zip_bytes']},
        {'Bucket': 'retail-click-demo-local', 'Key': release['model_key'], 'ExpectedBucketOwner': '123456789012'})
    lambda_function.s3_client = lambda: client
    requests = json.loads(Path('/golden/requests.json').read_text())
    expected = json.loads(Path('/golden/responses.json').read_text())
    actual = []; timings = []
    with stub:
        for i, request in enumerate(requests):
            tick = time.perf_counter()
            response = lambda_function.handler(request, None)
            elapsed = (time.perf_counter()-tick)*1000
            if i == 0:
                cold = time.perf_counter()-started
            else:
                timings.append(elapsed)
            response.pop('inference_ms'); actual.append(response)
        stub.assert_no_pending_responses()
    canonical = lambda value: json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    if canonical(actual) != canonical(expected):
        raise ValueError('Lambda ZIP output differs from the verified serving package')
    bundled = {Path(path) for path in os.environ['LD_PRELOAD'].split(':')}
    prefixes = ('libgcc_s', 'libstdc++', 'libgomp')
    mapped = {Path(line.split(maxsplit=5)[-1]) for line in Path('/proc/self/maps').read_text().splitlines()}
    compiler_libraries = {path for path in mapped if path.name.startswith(prefixes)}
    if len(bundled) != len(prefixes) or compiler_libraries != bundled:
        raise ValueError('Lambda bootstrap and LightGBM must share the bundled compiler libraries')
    os.environ['DEMO_EXPIRES_AT']='0'
    assert lambda_function.handler(requests[0], None) == {'error': {'code': 'DEMO_EXPIRED'}}
    os.environ['DEMO_EXPIRES_AT']=str(int(time.time())+3600)
    assert lambda_function.handler({'items': [], 'elapsed_seconds': 0}, None) == {'error': {'code': 'INVALID_REQUEST'}}
    timings.sort()
    record = {'passed': True, 'queries': len(requests), 'single_stubbed_s3_download': True,
        'runtime_bootstrap_imported': True, 'compiler_libraries': sorted(str(path) for path in compiler_libraries),
        'exact_canonical_response_sha256': hashlib.sha256(canonical(actual)).hexdigest(),
        'model_manifest_sha256': release['manifest_sha256'], 'cold_first_response_seconds': cold,
        'warm_request_ms_p50': timings[len(timings)//2],
        'warm_request_ms_p95': timings[int((len(timings)-1)*.95)],
        'peak_rss_mib': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,
        'packages': {name: importlib.metadata.version(name) for name in ['boto3','botocore','numpy','scipy','pandas','lightgbm']},
        'expiry_and_invalid_request_checks_passed': True, 'all_network_blocked': True,
        'actual_aws_api_calls': 0, 'cloud_deployed': False, 'final_accessed': False, 'aws_spend_usd': 0}
    print(json.dumps(record, allow_nan=False))


if __name__ == '__main__':
    main()
