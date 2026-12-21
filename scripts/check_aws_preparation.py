#!/usr/bin/env python3
"""Read-only preparation evidence checks; no predictions, credentials or network."""
import json
from pathlib import Path
import zipfile

import aws_demo as demo


def main():
    release = json.loads((demo.REPORT/'release.json').read_text())
    validation = json.loads((demo.REPORT/demo.BOOTSTRAP_VALIDATION).read_text())
    quote = json.loads((demo.REPORT/'cost-estimate.json').read_text())
    for name, path in {
        'template': demo.TEMPLATE, 'dockerfile': demo.ROOT/'infra/aws/Dockerfile.build', 'cli': Path(demo.__file__),
        'release': demo.REPORT/'release.json', 'local_validation': demo.REPORT/demo.BOOTSTRAP_VALIDATION,
        'estimator': demo.ROOT/'scripts/estimate_aws_demo.py', 'checker': Path(__file__),
        'fixture_tests': demo.ROOT/'tests/test_aws_demo.py'}.items():
        assert quote[name+'_sha256'] == demo.sha(path), name
    for field, relative in {
        'config_sha256': 'config/aws-demo.json', 'builder_sha256': 'scripts/prepare_aws_demo.py',
        'handler_sha256': 'infra/aws/lambda_function.py', 'lock_sha256': 'infra/aws/requirements.lock',
        'packaging_sha256': 'infra/aws/pack_runtime.py'}.items():
        assert release[field] == demo.sha(demo.ROOT/relative), field
    assert validation['release_sha256'] == quote['release_sha256']
    assert validation['template_sha256'] == quote['template_sha256']
    assert validation['test_runner_sha256'] == demo.sha(demo.ROOT/'scripts/test_aws_demo_zip.py')
    assert validation['worker_sha256'] == demo.sha(demo.ROOT/'scripts/validate_aws_zip.py')
    assert validation['handler_sha256'] == release['handler_sha256']
    assert validation['runtime_zip_sha256'] == release['runtime_sha256']
    assert validation['passed'] and validation['queries'] == 1000 and validation['runtime_bootstrap_imported']
    assert validation['single_stubbed_s3_download'] and validation['all_network_blocked']
    assert validation['expiry_and_invalid_request_checks_passed']
    assert validation['actual_aws_api_calls'] == 0 and validation['peak_rss_mib'] < 1024
    portable_report = demo.ROOT/'reports/recommendation'/demo.CONFIG['serving_run']
    portable = json.loads((portable_report/'package.json').read_text())
    assert release['manifest_sha256'] == demo.CONFIG['manifest_sha256'] == validation['model_manifest_sha256']
    assert release['original_ranker_sha256'] == 'c0eced95f926898a0a250906ad47c03a4371cdde4f8d3aaa1e764261746e1bcc'
    assert release['source_manifest_sha256'] == release['manifest_sha256']
    assert release['base_image'] == demo.CONFIG['lambda_base_image']
    assert release['runtime_unzipped_bytes'] <= demo.CONFIG['max_runtime_unzipped_bytes'] < 250*1024**2
    assert release['sdk_bundled'] and not release['ecr_required']
    assert not release['model_weights_changed']
    assert portable['manifest_sha256'] == release['manifest_sha256']
    assert validation['exact_canonical_response_sha256'] == 'cecaf465b80789db509a1e65d97a6c3f2f965659306ebc0d6cbb2108afeb8484'
    for value in [release, validation]:
        assert not value['final_accessed'] and not value['cloud_deployed'] and value['aws_spend_usd'] == 0
    for field, args in [('normal_scenario', {}), ('all_100_attempts_billed_60_seconds', {'billed_seconds':60}),
                         ('sensitivity_1000_attempts_billed_60_seconds', {'calls':1000,'billed_seconds':60,'logs_gb':.1})]:
        assert quote[field] == demo.estimate(release, **args)
        assert quote[field]['total_usd'] < demo.CONFIG['budget_usd'] <= 5
        assert not quote[field]['free_tier_or_credits_assumed'] and not quote[field]['hard_billing_cap']
    assert quote['normal_scenario']['total_usd'] < demo.CONFIG['working_allowance_usd']
    assert quote['account_api_calls'] == 0 and not quote['cloud_deployed'] and quote['aws_spend_usd'] == 0
    assert quote['pricing_checked_at_utc'] == demo.CONFIG['pricing_checked_at_utc']
    assert quote['lambda_concurrency'] == {'mode': 'unreserved', 'minimum_account_pool': 1}
    assert quote['limits']['max_invocations'] == demo.CONFIG['max_invocations'] == 100
    resources = json.loads(demo.TEMPLATE.read_text())['Resources']
    assert {v['Type'] for v in resources.values()} == {
        'AWS::S3::Bucket','AWS::S3::BucketPolicy','AWS::IAM::Role','AWS::Logs::LogGroup','AWS::Lambda::Function'}
    fn = resources['Inference']['Properties']
    assert (fn['MemorySize'], fn['Timeout']) == (2048, 30)
    assert (quote['limits']['memory_mb'], quote['limits']['timeout_seconds']) == (fn['MemorySize'], fn['Timeout'])
    assert validation['compiler_libraries'] == sorted(fn['Environment']['Variables']['LD_PRELOAD'].split(':'))
    assert 'ReservedConcurrentExecutions' not in fn
    runtime_role = resources['ExecutionRole']['Properties']
    assert runtime_role['RoleName'] == {'Fn::Sub': '${AWS::StackName}-runtime'}
    assert runtime_role['PermissionsBoundary'] == {'Ref': 'RuntimeBoundaryArn'}
    assert fn['Architectures'] == ['arm64'] and fn['Runtime'] == 'python3.12' and fn['PackageType'] == 'Zip'
    assert resources['DemoLogs']['Properties']['RetentionInDays'] == 1
    assert all(resources['ArtifactBucket']['Properties']['PublicAccessBlockConfiguration'].values())
    artifacts = demo.LOCAL/'artifacts'
    if artifacts.exists():
        demo.load_release()  # Only file hashes; never load or score a model.
        with zipfile.ZipFile(artifacts/'runtime.zip') as source:
            assert sum(v.file_size for v in source.infolist()) == release['runtime_unzipped_bytes']
            assert source.namelist().count('lambda_function.py') == 1
            assert 'boto3/__init__.py' in source.namelist()
        with zipfile.ZipFile(artifacts/'bundle.zip') as source:
            assert len(source.namelist()) == 7
            assert demo.hashlib.sha256(source.read('manifest.json')).hexdigest() == release['manifest_sha256']
    print('AWS preparation verified: immutable ZIPs, 1,000 local Lambda-runtime parity checks, '
          'bounded quote and cleanup. No prediction, final-test, credential or network access.')


if __name__ == '__main__':
    main()
