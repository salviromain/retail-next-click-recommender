"""Cloud lifecycle and request guards using synthetic data and an in-memory cloud."""
import contextlib
import copy
import datetime as dt
import importlib.util
import io
import json
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch
import warnings
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import aws_demo as demo
from prepare_aws_deployer import permissions

spec = importlib.util.spec_from_file_location('demo_handler', ROOT / 'infra/aws/lambda_function.py')
handler = importlib.util.module_from_spec(spec)
spec.loader.exec_module(handler)
RELEASE = {'runtime_key': 'runtime/'+'a'*64+'/runtime.zip',
           'model_key': 'models/'+'b'*64+'/bundle.zip', 'model_sha256': 'b'*64,
           'manifest_sha256': 'c'*64, 'model_zip_bytes': 84177531, 'runtime_zip_bytes': 75032845}


class FakeCloud:
    """No SDK, sockets, credentials, subprocesses or real account identifiers."""
    def __init__(self):
        self.calls = []; self.objects = set(); self.stack = None
        self.account = '123456789012'; self.quota = 1000; self.versioning = {}
        self.fail_update = False; self.fail_delete = False; self.fail_invoke = False

    def api(self, service, operation, payload):
        self.calls.append((service, operation, copy.deepcopy(payload)))
        if (service, operation) == ('sts', 'get-caller-identity'):
            return {'Account': self.account}
        if (service, operation) == ('lambda', 'get-account-settings'):
            return {'AccountLimit': {'UnreservedConcurrentExecutions': self.quota}}
        if service == 'cloudformation':
            if operation == 'create-stack':
                self.stack = {'StackId': 'arn:aws:cloudformation:us-east-1:'+self.account+':stack/'+payload['StackName']+'/fake',
                              'StackStatus': 'CREATE_COMPLETE', 'Tags': payload['Tags']}
                return {'StackId': self.stack['StackId']}
            if operation == 'describe-stacks':
                return {'Stacks': [copy.deepcopy(self.stack)]}
            if operation == 'update-stack':
                if self.fail_update:
                    raise RuntimeError('simulated update failure')
                params = {v['ParameterKey']: v['ParameterValue'] for v in payload['Parameters']}
                name = self.stack['StackId'].split('/')[1]
                self.stack.update(StackStatus='UPDATE_COMPLETE', Outputs=[
                    {'OutputKey': 'BucketName', 'OutputValue': params['ArtifactBucketName']},
                    {'OutputKey': 'FunctionArn', 'OutputValue': 'arn:aws:lambda:us-east-1:'+self.account+':function:'+name}])
                return {}
            if operation == 'delete-stack':
                if self.fail_delete:
                    raise RuntimeError('simulated delete failure')
                self.stack['StackStatus'] = 'DELETE_COMPLETE'; return {}
        if service == 's3api':
            if operation == 'get-bucket-tagging':
                return {'TagSet': self.stack['Tags'] + [{'Key': 'aws:cloudformation:stack-id', 'Value': self.stack['StackId']}]}
            if operation == 'get-bucket-versioning':
                return self.versioning
            if operation == 'list-objects-v2':
                return {'Contents': [{'Key': key} for key in sorted(self.objects)]}
            if operation == 'delete-objects':
                self.objects.difference_update(v['Key'] for v in payload['Delete']['Objects']); return {}
        raise AssertionError((service, operation))

    def upload(self, bucket, key, path, owner):
        self.calls.append(('upload', key, owner)); self.objects.add(key)

    def wait(self, phase, stack_id):
        self.calls.append(('wait', phase, stack_id))

    def invoke(self, function, request):
        self.calls.append(('invoke', function, request))
        if self.fail_invoke:
            raise RuntimeError('simulated network failure')
        return {}, {'items': [2], 'inference_ms': .1}


class LifecycleChecks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name); self.state = self.root/'state.json'
        self.report = self.root/'reports'; self.report.mkdir()
        (self.report/'release.json').write_text('{}')
        (self.report/'cost-estimate.json').write_text(json.dumps({
            'template_sha256': demo.sha(demo.TEMPLATE), 'cli_sha256': demo.sha(demo.__file__)}))
        for item in [patch.object(demo, 'REPORT', self.report), patch.object(demo, 'ROOT', self.root),
                     patch.object(demo, 'load_release', return_value=RELEASE),
                     patch.dict(demo.CONFIG, {'pricing_checked_at_utc': dt.datetime.now(dt.timezone.utc).date().isoformat()})]:
            item.start(); self.addCleanup(item.stop)
        self.cloud = FakeCloud()

    def deploy(self):
        return demo.deploy(self.cloud, self.state, '1234567890abcdef')

    def setup_replay(self):
        data = self.root/'data/processed/recommendation'/demo.CONFIG['serving_run']/'golden'
        data.mkdir(parents=True)
        for name, value in [('requests.json', [{'items': [1], 'elapsed_seconds': 0}]*3),
                            ('responses.json', [{'items': [2]}]*3)]:
            (data/name).write_text(json.dumps(value))
        report = self.root/'reports/recommendation'/demo.CONFIG['serving_run']; report.mkdir(parents=True)
        (report/'inputs.json').write_text(json.dumps({'files': {
            name: {'sha256': demo.sha(data/name)} for name in ['requests.json', 'responses.json']}}))

    def test_lifecycle_and_idempotent_teardown(self):
        self.cloud.quota = 10
        self.deploy(); self.assertEqual(len(self.cloud.objects), 2)
        operator, boundary = permissions(self.cloud.account, '1234567890abcdef', RELEASE)
        role_creation = next(rule for rule in operator['Statement'] if 'iam:CreateRole' in rule['Action'])
        expected_boundary = role_creation['Condition']['StringEquals']['iam:PermissionsBoundary']
        for service, operation, request in self.cloud.calls:
            if service == 'cloudformation' and operation in {'create-stack', 'update-stack'}:
                params = {item['ParameterKey']: item['ParameterValue'] for item in request['Parameters']}
                self.assertEqual(params['RuntimeBoundaryArn'], expected_boundary)
                self.assertEqual(request['Capabilities'], ['CAPABILITY_NAMED_IAM'])
                self.assertEqual(request['TemplateBody'], demo.TEMPLATE.read_text())
        self.assertEqual(
            {action for rule in boundary['Statement'] for action in rule['Action']},
            {'s3:GetObject', 'logs:CreateLogStream', 'logs:PutLogEvents'},
        )
        self.setup_replay()
        with patch('verify_linux_package.compare_response') as compare:
            result = demo.invoke(self.cloud, self.state, count=2)
        self.assertEqual(result['invocation_attempts_used'], 2); self.assertEqual(compare.call_count, 2)
        demo.teardown(self.cloud, self.state); self.assertFalse(self.cloud.objects)
        before = len(self.cloud.calls)
        self.assertTrue(demo.teardown(self.cloud, self.state)['already_complete'])
        self.assertEqual(len(self.cloud.calls), before)

    def test_quota_failure_precedes_resource_creation(self):
        self.cloud.quota = 0
        with self.assertRaisesRegex(RuntimeError, 'no resources'):
            self.deploy()
        self.assertFalse(self.state.exists()); self.assertIsNone(self.cloud.stack)

    def test_existing_journal_not_overwritten(self):
        self.state.write_text('preserve')
        with self.assertRaises(FileExistsError):
            self.deploy()
        self.assertEqual(self.state.read_text(), 'preserve'); self.assertFalse(self.cloud.calls)

    def test_partial_update_can_be_cleaned_up(self):
        self.cloud.fail_update = True
        with self.assertRaises(RuntimeError):
            self.deploy()
        self.assertEqual(json.loads(self.state.read_text())['phase'], 'runtime-update-intent')
        demo.teardown(self.cloud, self.state); self.assertFalse(self.cloud.objects)

    def test_deletion_retry_does_not_need_a_surviving_bucket(self):
        self.deploy(); self.cloud.fail_delete = True
        with self.assertRaises(RuntimeError):
            demo.teardown(self.cloud, self.state)
        self.assertTrue(json.loads(self.state.read_text())['artifacts_removed'])
        self.cloud.fail_delete = False; self.cloud.calls.clear()
        demo.teardown(self.cloud, self.state)
        self.assertFalse(any(call[0]=='s3api' for call in self.cloud.calls))

    def test_delete_in_progress_only_waits(self):
        self.deploy(); self.cloud.stack['StackStatus'] = 'DELETE_IN_PROGRESS'; self.cloud.calls.clear()
        demo.teardown(self.cloud, self.state)
        self.assertFalse(any(call[:2]==('cloudformation', 'delete-stack') for call in self.cloud.calls))
        self.assertFalse(any(call[0]=='s3api' for call in self.cloud.calls))

    def test_unexpected_objects_or_versioning_prevent_any_delete(self):
        for mode in ['foreign-object', 'versioned']:
            with self.subTest(mode=mode):
                if not self.state.exists(): self.deploy()
                if mode=='foreign-object': self.cloud.objects.add('other-project.txt')
                else: self.cloud.versioning = {'Status': 'Enabled'}
                self.cloud.calls.clear()
                with self.assertRaises(ValueError): demo.teardown(self.cloud, self.state)
                self.assertFalse(any('delete' in call[1] for call in self.cloud.calls))
                self.cloud.objects.discard('other-project.txt')

    def test_ownership_failure_prevents_mutation(self):
        self.deploy(); original = copy.deepcopy(self.cloud.stack)
        for mode in ['account', 'tag']:
            self.cloud.account = '999999999999' if mode=='account' else '123456789012'
            self.cloud.stack = copy.deepcopy(original)
            if mode=='tag': self.cloud.stack['Tags'] = []
            self.cloud.calls.clear()
            with self.assertRaises(ValueError): demo.teardown(self.cloud, self.state)
            self.assertFalse(any('delete' in call[1] for call in self.cloud.calls))

    def test_attempt_limit_and_expiry_before_any_api(self):
        self.deploy(); state = json.loads(self.state.read_text())
        for changes, count in [({'invocation_attempts': 100}, 1), ({'expires_at': 0}, 1), ({}, True)]:
            demo.save_state(self.state, dict(state, **changes)); self.cloud.calls.clear()
            with self.assertRaises(ValueError): demo.invoke(self.cloud, self.state, count=count)
            self.assertFalse(self.cloud.calls)

    def test_failed_request_counts_before_call_without_retry(self):
        self.deploy(); self.setup_replay(); self.cloud.fail_invoke = True
        with patch('verify_linux_package.compare_response'), self.assertRaises(RuntimeError):
            demo.invoke(self.cloud, self.state, count=2)
        self.assertEqual(json.loads(self.state.read_text())['invocation_attempts'], 1)
        self.assertEqual(sum(call[0]=='invoke' for call in self.cloud.calls), 1)

    def test_state_cannot_target_other_function_or_artifact(self):
        self.deploy(); state = json.loads(self.state.read_text())
        for change in [{'function_arn': 'arn:aws:lambda:us-east-1:123456789012:function:other'},
                       {'model_key': 'another-project/model.zip'}, {'stack_name': 'production'}]:
            with self.assertRaises(ValueError): demo.validate_state(dict(state, **change))


class OfflineAndPackageChecks(unittest.TestCase):
    def test_every_command_is_offline_by_default(self):
        with patch.object(demo, 'AwsCli', side_effect=AssertionError('AWS must not initialize')), \
                patch.object(demo, 'plan', return_value={'account_api_calls': 0}):
            for command in ['plan', 'deploy', 'invoke', 'teardown']:
                output = io.StringIO()
                with patch.object(sys, 'argv', ['aws_demo.py', command]), contextlib.redirect_stdout(output):
                    demo.main()
                result = json.loads(output.getvalue())
                self.assertFalse(result['execution_enabled']); self.assertEqual(result['account_api_calls'], 0)
        with self.assertRaises(PermissionError): demo.AwsCli()

    def test_estimates_do_not_assume_free_tier_and_stay_below_budget(self):
        normal = demo.estimate(RELEASE)
        self.assertAlmostEqual(normal['total_usd'], .04200286128826667)
        stress = demo.estimate(RELEASE, calls=1000, billed_seconds=60, logs_gb=.1)
        self.assertLess(stress['total_usd'], 2)
        self.assertFalse(stress['free_tier_or_credits_assumed']); self.assertFalse(stress['hard_billing_cap'])
        for change in [{'calls': True}, {'calls': -1}, {'billed_seconds': float('nan')}, {'logs_gb': -1}]:
            with self.assertRaises(ValueError): demo.estimate(RELEASE, **change)

    def test_template_resources_and_narrow_role(self):
        resources = json.loads(demo.TEMPLATE.read_text())['Resources']
        self.assertEqual({v['Type'] for v in resources.values()}, {
            'AWS::S3::Bucket', 'AWS::S3::BucketPolicy', 'AWS::Logs::LogGroup', 'AWS::IAM::Role', 'AWS::Lambda::Function'})
        properties = resources['Inference']['Properties']
        self.assertEqual((properties['MemorySize'], properties['Timeout']), (2048, 30))
        self.assertEqual(properties['Environment']['Variables']['LD_PRELOAD'].split(':'),
                         ['/var/task/lib/libgcc_s.so.1', '/var/task/lib/libstdc++.so.6', '/var/task/lib/libgomp.so.1'])
        self.assertNotIn('ReservedConcurrentExecutions', properties)
        self.assertNotIn('VpcConfig', properties); self.assertNotIn('ProvisionedConcurrencyConfig', properties)
        self.assertTrue(all(resources['ArtifactBucket']['Properties']['PublicAccessBlockConfiguration'].values()))
        self.assertEqual(resources['DemoLogs']['Properties']['RetentionInDays'], 1)
        policy = resources['ExecutionRole']['Properties']['Policies'][0]['PolicyDocument']['Statement']
        self.assertEqual(policy[0]['Action'], ['s3:GetObject'])
        self.assertEqual(policy[0]['Resource']['Fn::Sub'], '${ArtifactBucket.Arn}/${ModelKey}')

    def test_handler_rejects_bad_requests_before_download(self):
        with patch.dict(handler.os.environ, {'DEMO_EXPIRES_AT': '9999999999'}), \
                patch.object(handler, 'load_model', side_effect=AssertionError('No model access')):
            for event in [None, {}, {'items': [True], 'elapsed_seconds': 0},
                          {'items': [1], 'elapsed_seconds': float('nan')},
                          {'items': [1], 'elapsed_seconds': 1},
                          {'items': [1], 'elapsed_seconds': 0, 'top_k': True},
                          {'items': [2**63], 'elapsed_seconds': 0}]:
                self.assertEqual(handler.handler(event, None)['error']['code'], 'INVALID_REQUEST')
        with patch.dict(handler.os.environ, {'DEMO_EXPIRES_AT': '0'}), \
                patch.object(handler, 'load_model', side_effect=AssertionError('Expired')):
            self.assertEqual(handler.handler({}, None)['error']['code'], 'DEMO_EXPIRED')

    def test_archive_layout_rejects_duplicates_traversal_and_symlinks(self):
        with tempfile.TemporaryDirectory() as folder:
            for mode in ['duplicate', 'traversal', 'symlink']:
                archive = Path(folder)/'bad.zip'
                with warnings.catch_warnings(), zipfile.ZipFile(archive, 'w') as writer:
                    warnings.simplefilter('ignore', UserWarning)
                    for name in handler.FILES:
                        entry = zipfile.ZipInfo('../runtime.py' if mode=='traversal' and name=='runtime.py' else name)
                        if mode=='symlink' and name=='runtime.py': entry.external_attr = (stat.S_IFLNK|0o777)<<16
                        writer.writestr(entry, b'fixture')
                    if mode=='duplicate': writer.writestr('runtime.py', b'duplicate')
                with self.assertRaises(ValueError): handler.unpack(archive, Path(folder))


if __name__ == '__main__':
    unittest.main()
