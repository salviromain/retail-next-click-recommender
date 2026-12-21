#!/usr/bin/env python3
"""Offline by default. Future cloud mutations require the explicit --execute flag."""
import argparse
import datetime as dt
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / 'config/aws-demo.json'
CONFIG = json.loads(CONFIG_PATH.read_text())
LOCAL = ROOT / 'data/processed/recommendation' / CONFIG['run_id']
REPORT = ROOT / 'reports/recommendation' / CONFIG['run_id']
TEMPLATE = ROOT / 'infra/aws/template.json'
BOOTSTRAP_VALIDATION = 'bootstrap-validation.json'
MIN_UNRESERVED_CONCURRENCY = 1


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for block in iter(lambda: handle.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def save_state(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(prefix='.state-', dir=path.parent)
    try:
        with os.fdopen(handle, 'w') as writer:
            json.dump(value, writer, indent=2, allow_nan=False); writer.write('\n')
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def lambda_properties():
    return json.loads(TEMPLATE.read_text())['Resources']['Inference']['Properties']


def estimate(release, calls=100, billed_seconds=10, logs_gb=.01):
    rates = CONFIG['rates_usd']; month_fraction = CONFIG['max_demo_hours']/720
    if (type(calls) is not int or calls<1 or not math.isfinite(billed_seconds) or billed_seconds<0 or
            not math.isfinite(logs_gb) or logs_gb<0 or
            any(not math.isfinite(value) or value<0 for value in rates.values())):
        raise ValueError('Cost assumptions must be finite and nonnegative')
    storage = (release['runtime_zip_bytes']+release['model_zip_bytes'])/1e9
    line_items = {
        'lambda_compute': calls*(lambda_properties()['MemorySize']/1024)*billed_seconds*rates['lambda_arm_gb_second'],
        'lambda_requests': calls*rates['lambda_request'],
        's3_storage': storage*month_fraction*rates['s3_standard_gb_month'],
        's3_put_list_allowance': 20*rates['s3_put'],
        's3_get_with_retry_allowance': (calls*2+10)*rates['s3_get'],
        'log_ingestion': logs_gb*rates['logs_ingest_gb'],
        'log_storage': logs_gb*month_fraction*rates['logs_storage_gb_month'],
        'response_transfer_and_misc_allowance': .01}
    return {'calls': calls, 'assumed_billed_seconds_per_call': billed_seconds,
            'assumed_logs_gb': logs_gb, 'usd': line_items, 'total_usd': sum(line_items.values()),
            'free_tier_or_credits_assumed': False, 'hard_billing_cap': False}


def load_release():
    release = json.loads((REPORT / 'release.json').read_text())
    validation = json.loads((REPORT / BOOTSTRAP_VALIDATION).read_text())
    if not validation['passed'] or validation['actual_aws_api_calls'] != 0:
        raise ValueError('Successful offline Lambda-runtime validation is required')
    if validation['release_sha256'] != sha(REPORT / 'release.json'):
        raise ValueError('Validation belongs to a different release')
    if validation['template_sha256'] != sha(TEMPLATE) or not validation['runtime_bootstrap_imported']:
        raise ValueError('Deploy only the configuration tested with the Lambda bootstrap')
    if release['config_sha256'] != sha(CONFIG_PATH) or release['handler_sha256'] != sha(ROOT / 'infra/aws/lambda_function.py'):
        raise ValueError('Prepared config/handler changed')
    for name, field in [('runtime.zip', 'runtime_sha256'), ('bundle.zip', 'model_sha256')]:
        if sha(LOCAL / 'artifacts' / name) != release[field]:
            raise ValueError('Prepared artifact changed: '+name)
    if release['manifest_sha256'] != CONFIG['manifest_sha256'] or release['model_weights_changed']:
        raise ValueError('Frozen serving identity changed')
    if release['runtime_unzipped_bytes'] > CONFIG['max_runtime_unzipped_bytes']:
        raise ValueError('Runtime ZIP exceeds the conservative limit')
    properties = lambda_properties()
    if (CONFIG['region'] != 'us-east-1' or properties['MemorySize'] != 2048 or
            properties['Timeout'] != 30 or CONFIG['max_invocations'] != 100 or
            CONFIG['max_demo_hours'] != 24 or not 0 < CONFIG['budget_usd'] <= 5 or
            CONFIG['automatic_cloud_deployment'] or CONFIG['final_access_allowed']):
        raise ValueError('The reviewed cost/resource boundaries changed')
    if estimate(release, calls=1000, billed_seconds=60, logs_gb=.1)['total_usd'] >= CONFIG['budget_usd']:
        raise ValueError('Conservative cost sensitivity exceeds the budget')
    return release


def plan():
    release = load_release()
    properties = lambda_properties()
    return {'mode': 'offline-plan', 'region': CONFIG['region'], 'budget_usd': CONFIG['budget_usd'],
        'working_allowance_usd': CONFIG['working_allowance_usd'],
        'resources': ['private S3 Standard bucket', 'on-demand Arm ZIP Lambda', 'least-privilege IAM role', 'one-day log group'],
        'excluded_resources': ['ECR', 'API Gateway', 'Function URL', 'VPC/NAT', 'SageMaker', 'provisioned concurrency', 'schedules'],
        'lambda_concurrency': {'mode': 'unreserved', 'minimum_account_pool': MIN_UNRESERVED_CONCURRENCY},
        'limits': {'memory_mb': properties['MemorySize'], 'timeout_seconds': properties['Timeout'],
                   'max_invocations': CONFIG['max_invocations'], 'max_demo_hours': CONFIG['max_demo_hours']},
        'normal_scenario': estimate(release),
        'all_100_attempts_billed_60_seconds': estimate(release, calls=100, billed_seconds=60),
        'sensitivity_1000_attempts_billed_60_seconds': estimate(release, calls=1000, billed_seconds=60, logs_gb=.1),
        'pricing_checked_at_utc': CONFIG['pricing_checked_at_utc'], 'pricing_sources': CONFIG['pricing_sources'],
        'account_api_calls': 0, 'cloud_deployed': False, 'aws_spend_usd': 0}


class AwsCli:
    """No object of this class is constructed in a dry run or at module import."""
    def __init__(self, execute=False, profile=None):
        if not execute:
            raise PermissionError('Cloud execution requires --execute')
        if not shutil.which('aws'):
            raise RuntimeError('AWS CLI v2 is required for future execution; the offline plan needs no CLI')
        self.profile = profile

    def run(self, args, timeout=120):
        command = ['aws', '--region', CONFIG['region'], '--no-cli-pager', '--output', 'json']
        if self.profile:
            command += ['--profile', self.profile]
        environment = dict(os.environ, AWS_MAX_ATTEMPTS='1', AWS_PAGER='')
        result = subprocess.run(command+args, check=True, text=True, capture_output=True,
                                env=environment, timeout=timeout)
        return json.loads(result.stdout) if result.stdout.strip() else {}

    def api(self, service, operation, payload):
        with tempfile.TemporaryDirectory(prefix='retail-aws-request-') as folder:
            path = Path(folder) / 'request.json'
            path.write_text(json.dumps(payload, allow_nan=False))
            return self.run([service, operation, '--cli-input-json', 'file://'+str(path)])

    def wait(self, phase, stack_id):
        self.run(['cloudformation','wait','stack-'+phase+'-complete','--stack-name',stack_id], timeout=900)

    def upload(self, bucket, key, path, owner):
        return self.run(['s3api','put-object','--bucket',bucket,'--key',key,'--body',str(path),
                         '--server-side-encryption','AES256','--expected-bucket-owner',owner,
                         '--content-type','application/zip'])

    def invoke(self, function, request):
        with tempfile.TemporaryDirectory(prefix='retail-aws-invoke-') as folder:
            payload = Path(folder) / 'request.json'; response = Path(folder) / 'response.json'
            payload.write_text(json.dumps(request, allow_nan=False))
            metadata = self.run(['lambda','invoke','--function-name',function,'--invocation-type','RequestResponse',
                '--cli-binary-format','raw-in-base64-out','--payload','fileb://'+str(payload),str(response)])
            return metadata, json.loads(response.read_text())


def identity(cloud):
    account = str(cloud.api('sts','get-caller-identity',{})['Account'])
    if not re.fullmatch(r'\d{12}', account):
        raise ValueError('Invalid caller account')
    return account


def validate_state(state):
    token = state.get('deployment_id',''); account = state.get('account_id','')
    if not re.fullmatch(r'[a-f0-9]{16}',token) or not re.fullmatch(r'\d{12}',account):
        raise ValueError('Invalid deployment state')
    if state.get('region') != CONFIG['region'] or state.get('stack_name') != 'retail-click-demo-'+token:
        raise ValueError('State is outside the dedicated demo namespace')
    if state.get('bucket') != 'retail-click-demo-'+account+'-'+token:
        raise ValueError('Invalid dedicated bucket')
    expected = 'arn:aws:cloudformation:'+CONFIG['region']+':'+account+':stack/'+state['stack_name']+'/'
    if state.get('stack_id') and not state['stack_id'].startswith(expected):
        raise ValueError('Stack ARN does not match deployment/account')
    expected_function='arn:aws:lambda:'+state['region']+':'+account+':function:'+state['stack_name']
    if state.get('function_arn') and state['function_arn']!=expected_function:
        raise ValueError('Function ARN is outside the owned stack')
    for field,pattern in [('runtime_key',r'runtime/[a-f0-9]{64}/runtime\.zip'),
                          ('model_key',r'models/[a-f0-9]{64}/bundle\.zip')]:
        if not re.fullmatch(pattern,state.get(field,'')):
            raise ValueError('Artifact key is outside the prepared release namespace')


def owned_stack(cloud, state):
    validate_state(state)
    if identity(cloud) != state['account_id']:
        raise ValueError('Caller account differs from the recorded deployment')
    stacks = cloud.api('cloudformation','describe-stacks',{'StackName':state['stack_id']})['Stacks']
    if len(stacks)!=1 or stacks[0]['StackId'] != state['stack_id']:
        raise ValueError('Stack identity changed')
    tags = {v['Key']:v['Value'] for v in stacks[0].get('Tags',[])}
    if tags.get('DeploymentId') != state['deployment_id'] or tags.get('Project') != 'retail-next-click':
        raise ValueError('Stack ownership tag mismatch; no cleanup/invocation permitted')
    return stacks[0]


def deploy(cloud, path, deployment_id):
    if not deployment_id or not re.fullmatch(r'[a-f0-9]{16}', deployment_id):
        raise ValueError('Pass the --deployment-id used to scope the deployer policy')
    release = load_release()
    prepared = json.loads((REPORT / 'cost-estimate.json').read_text())
    if prepared['template_sha256'] != sha(TEMPLATE) or prepared['cli_sha256'] != sha(__file__):
        raise ValueError('The reviewed deployment plan changed')
    age = (dt.datetime.now(dt.timezone.utc).date()-dt.date.fromisoformat(CONFIG['pricing_checked_at_utc'])).days
    if not 0 <= age <= 14:
        raise ValueError('Recheck public prices and regenerate the offline estimate before deployment')
    path = Path(path)
    if path.exists():
        raise FileExistsError('Preserve the existing deployment journal; teardown or choose a new state file')
    account = identity(cloud)
    limits = cloud.api('lambda', 'get-account-settings', {})['AccountLimit']
    if limits.get('UnreservedConcurrentExecutions', 0) < MIN_UNRESERVED_CONCURRENCY:
        raise RuntimeError('The account has no unreserved Lambda capacity; no resources created')
    token = deployment_id
    started = int(time.time())
    state = {'deployment_id':token,'account_id':account,'region':CONFIG['region'],
        'stack_name':'retail-click-demo-'+token,'bucket':'retail-click-demo-'+account+'-'+token,
        'phase':'create-intent','expires_at':started+CONFIG['max_demo_hours']*3600,
        'runtime_key':release['runtime_key'],'model_key':release['model_key'],
        'invocation_attempts':0,'release_sha256':sha(REPORT / 'release.json')}
    save_state(path,state)  # Persist ownership/intention before any mutating API.
    params = [{'ParameterKey':'ArtifactBucketName','ParameterValue':state['bucket']},
              {'ParameterKey':'DeploymentId','ParameterValue':token},
              {'ParameterKey':'EnableRuntime','ParameterValue':'false'},
              {'ParameterKey':'RuntimeBoundaryArn',
               'ParameterValue':f'arn:aws:iam::{account}:policy/{state["stack_name"]}-runtime-boundary'}]
    response = cloud.api('cloudformation','create-stack',{'StackName':state['stack_name'],
        'TemplateBody':TEMPLATE.read_text(),'Parameters':params,'Capabilities':['CAPABILITY_NAMED_IAM'],
        'Tags':[{'Key':'Project','Value':'retail-next-click'},{'Key':'DeploymentId','Value':token}],
        'ClientRequestToken':token})
    state.update(stack_id=response['StackId'],phase='bootstrap-pending');save_state(path,state)
    cloud.wait('create',state['stack_id'])
    owned_stack(cloud,state)
    state['phase']='upload-started';save_state(path,state)
    for name,key in [('runtime.zip',release['runtime_key']),('bundle.zip',release['model_key'])]:
        cloud.upload(state['bucket'],key,LOCAL/'artifacts'/name,account)
    params[2]['ParameterValue']='true'
    for key,value in {'RuntimeKey':release['runtime_key'],'ModelKey':release['model_key'],
        'ModelArchiveSha256':release['model_sha256'],'ModelManifestSha256':release['manifest_sha256'],
        'ModelArchiveBytes':release['model_zip_bytes'],'ExpiresAt':state['expires_at']}.items():
        params.append({'ParameterKey':key,'ParameterValue':str(value)})
    state['phase']='runtime-update-intent';save_state(path,state)
    cloud.api('cloudformation','update-stack',{'StackName':state['stack_id'],'TemplateBody':TEMPLATE.read_text(),
        'Parameters':params,'Capabilities':['CAPABILITY_NAMED_IAM'],'ClientRequestToken':token+'-runtime'})
    cloud.wait('update',state['stack_id'])
    stack = owned_stack(cloud,state)
    outputs = {v['OutputKey']:v['OutputValue'] for v in stack.get('Outputs',[])}
    expected = 'arn:aws:lambda:'+state['region']+':'+account+':function:'+state['stack_name']
    if outputs.get('FunctionArn') != expected or outputs.get('BucketName') != state['bucket']:
        raise ValueError('Unexpected deployed outputs; journal retained for teardown')
    state.update(phase='deployed',function_arn=expected);save_state(path,state)
    return {'phase':state['phase'],'function_arn':expected,'state_file':str(path),'expires_at':state['expires_at']}


def invoke(cloud, path, start=0, count=20):
    path=Path(path);state=json.loads(path.read_text());validate_state(state)
    if state.get('phase')!='deployed' or time.time()>=state['expires_at']:
        raise ValueError('Demo is not active')
    if type(count) is not int or count<1 or state['invocation_attempts']+count>CONFIG['max_invocations']:
        raise ValueError('Demo invocation allowance exceeded')
    owned_stack(cloud,state)
    data=ROOT/'data/processed/recommendation'/CONFIG['serving_run']/'golden'
    inputs=json.loads((ROOT/'reports/recommendation'/CONFIG['serving_run']/'inputs.json').read_text())
    for name in ['requests.json','responses.json']:
        if sha(data/name)!=inputs['files'][name]['sha256']:
            raise ValueError('Verified development replay changed')
    requests=json.loads((data/'requests.json').read_text());expected=json.loads((data/'responses.json').read_text())
    if type(start) is not int or start<0 or start+count>len(requests):
        raise ValueError('Invalid development replay interval')
    from verify_linux_package import compare_response
    timings=[]
    for i in range(start,start+count):
        state['invocation_attempts']+=1;save_state(path,state)
        tick=time.perf_counter();metadata,response=cloud.invoke(state['function_arn'],requests[i])
        timings.append((time.perf_counter()-tick)*1000)
        if metadata.get('FunctionError') or 'error' in response:
            raise RuntimeError('Cloud invocation failed; attempt counted, no automatic retries')
        response.pop('inference_ms',None)
        compare_response(expected[i],response,1e-10)
    return {'verified_development_requests':count,'invocation_attempts_used':state['invocation_attempts'],
            'roundtrip_ms':timings,'state_file':str(path)}


def teardown(cloud, path):
    path=Path(path);state=json.loads(path.read_text());validate_state(state)
    if state.get('phase')=='deleted':
        return {'phase':'deleted','already_complete':True}
    # A create request can succeed while its response is lost. Resolve only our
    # journaled unique stack name and require its matching ownership tags.
    if not state.get('stack_id'):
        candidate=cloud.api('cloudformation','describe-stacks',{'StackName':state['stack_name']})['Stacks'][0]
        state['stack_id']=candidate['StackId'];validate_state(state);save_state(path,state)
    stack=owned_stack(cloud,state)
    if stack['StackStatus']=='DELETE_COMPLETE':
        state['phase']='deleted';save_state(path,state);return {'phase':'deleted'}
    if stack['StackStatus']=='DELETE_IN_PROGRESS':
        cloud.wait('delete',state['stack_id'])
        state['phase']='deleted';save_state(path,state);return {'phase':'deleted'}
    if any(v in stack['StackStatus'] for v in ['CREATE_IN_PROGRESS','UPDATE_IN_PROGRESS','ROLLBACK_IN_PROGRESS','CLEANUP_IN_PROGRESS']):
        raise RuntimeError('Stack operation still running; wait for it to settle, then rerun teardown')
    if not state.get('artifacts_removed') and state['phase'] not in ['create-intent','bootstrap-pending']:
        tags=cloud.api('s3api','get-bucket-tagging',{'Bucket':state['bucket'],'ExpectedBucketOwner':state['account_id']})
        tags={v['Key']:v['Value'] for v in tags['TagSet']}
        if tags.get('DeploymentId')!=state['deployment_id'] or tags.get('aws:cloudformation:stack-id')!=state['stack_id']:
            raise ValueError('Bucket ownership mismatch; refusing deletion')
        versioning=cloud.api('s3api','get-bucket-versioning',{'Bucket':state['bucket'],'ExpectedBucketOwner':state['account_id']})
        if versioning.get('Status') in ['Enabled','Suspended']:
            raise ValueError('Unexpected bucket versions; refusing an unreviewed bulk deletion')
        listing=cloud.api('s3api','list-objects-v2',{'Bucket':state['bucket'],'ExpectedBucketOwner':state['account_id']})
        allowed={state['runtime_key'],state['model_key']}
        keys=[v['Key'] for v in listing.get('Contents',[])]
        if listing.get('IsTruncated') or set(keys)-allowed:
            raise ValueError('Unexpected objects in demo bucket; nothing was deleted')
        if keys:
            result=cloud.api('s3api','delete-objects',{'Bucket':state['bucket'],'ExpectedBucketOwner':state['account_id'],
                'Delete':{'Objects':[{'Key':key} for key in keys],'Quiet':True}})
            if result.get('Errors'):
                raise RuntimeError('Artifact deletion failed; journal retained')
    state['artifacts_removed']=True;save_state(path,state)
    state['phase']='delete-intent';save_state(path,state)
    cloud.api('cloudformation','delete-stack',{'StackName':state['stack_id']})
    cloud.wait('delete',state['stack_id'])
    state['phase']='deleted';save_state(path,state)
    return {'phase':'deleted','state_file':str(path),'removed':'function, role/policy, log group, artifacts and bucket'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['plan','deploy','invoke','teardown'],nargs='?',default='plan')
    parser.add_argument('--execute',action='store_true',help='Future authorization boundary; absent means no AWS calls')
    parser.add_argument('--profile')
    parser.add_argument('--deployment-id', help='The 16-character ID used in the deployer IAM policy')
    parser.add_argument('--state',type=Path,default=LOCAL/'deployment-state.json')
    parser.add_argument('--start',type=int,default=0)
    parser.add_argument('--count',type=int,default=CONFIG['default_demo_requests'])
    args=parser.parse_args()
    if not args.execute:
        if args.command=='teardown':
            value={'mode':'offline-plan','requested_command':'teardown','state_file':str(args.state),
                'steps':['verify caller and stack ownership','remove only the two recorded artifacts',
                         'delete the owned CloudFormation stack and wait for completion'],
                'account_api_calls':0,'cloud_deployed':False,'aws_spend_usd':0}
        else:
            value=plan();value['requested_command']=args.command
        value['execution_enabled']=False
        print(json.dumps(value,indent=2));return
    if args.command=='plan':
        parser.error('plan is always offline; --execute is only for future cloud operations')
    args.state.parent.mkdir(parents=True,exist_ok=True)
    # A single journal must not be used concurrently to bypass the attempt cap.
    with Path(str(args.state)+'.lock').open('a') as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError('Another operation holds this deployment journal') from error
        cloud=AwsCli(execute=True,profile=args.profile)
        value={'deploy':lambda:deploy(cloud,args.state,args.deployment_id),'invoke':lambda:invoke(cloud,args.state,args.start,args.count),
               'teardown':lambda:teardown(cloud,args.state)}[args.command]()
    print(json.dumps(value,indent=2))


if __name__=='__main__':
    main()
