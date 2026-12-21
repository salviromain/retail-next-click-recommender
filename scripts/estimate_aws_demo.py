#!/usr/bin/env python3
"""Generate the offline, artifact-sized quote. Never reads cloud credentials."""
import argparse
import json
from pathlib import Path

import aws_demo as demo


def quote():
    value = demo.plan()
    files = {'template': demo.TEMPLATE, 'dockerfile': demo.ROOT/'infra/aws/Dockerfile.build', 'cli': Path(demo.__file__),
             'release': demo.REPORT/'release.json', 'local_validation': demo.REPORT/demo.BOOTSTRAP_VALIDATION,
             'estimator': Path(__file__), 'checker': demo.ROOT/'scripts/check_aws_preparation.py',
             'fixture_tests': demo.ROOT/'tests/test_aws_demo.py'}
    value.update({name+'_sha256': demo.sha(path) for name, path in files.items()})
    value['assumptions'] = {
        'storage_hours': 24, 'month_hours': 720, 's3_storage_unit_bytes': 1000000000,
        'notes': ['Storage uses decimal GB, conservatively larger than binary GB.',
                  'Normal scenario bills all 100 calls for 10 seconds, including cold-start allowance.',
                  '60-second sensitivity is a billed-duration allowance, not the 30-second handler timeout.',
                  'Every request is assumed cold for S3 GET estimates; two attempts plus ten control GETs.',
                  'Twenty charged S3 write/list operations include setup and cleanup allowance.',
                  'Logs assume 0.01 GB for 100 calls; sensitivity assumes 0.1 GB for 1000 calls.',
                  'An extra $0.01 covers small response transfer and miscellaneous usage.',
                  'Standard AWS CloudFormation resources have no separate orchestration fee.'],
        'exclusions': ['Taxes', 'Other account resources or existing charges',
                       'Out-of-band manual invocations and changed resource limits',
                       'Optional SageMaker work', 'Changed public prices']}
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true', help='Save a new quote; never overwrite reviewed evidence')
    args = parser.parse_args(); value = quote()
    if args.write:
        with (demo.REPORT/'cost-estimate.json').open('x') as output:
            json.dump(value, output, indent=2, allow_nan=False); output.write('\n')
    print(json.dumps(value, indent=2))


if __name__ == '__main__':
    main()
