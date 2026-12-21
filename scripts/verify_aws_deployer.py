#!/usr/bin/env python3
"""Check the signed-in deployer's quota and simulate its IAM policy without deploying."""
import argparse
import json

import aws_demo
from prepare_aws_deployer import DEPLOYER_USER, permissions


def simulate(cloud, principal, actions, resources, context):
    if isinstance(resources, str):
        resources = [resources]
    result = cloud.api('iam', 'simulate-principal-policy', {
        'PolicySourceArn': principal,
        'ActionNames': actions,
        'ResourceArns': resources,
        'ContextEntries': [
            {'ContextKeyName': key, 'ContextKeyType': 'string', 'ContextKeyValues': [value]}
            for key, value in context.items()
        ],
    })
    expected = {(action.lower(), resource) for action in actions for resource in resources}
    results = {}
    for row in result['EvaluationResults']:
        action = row['EvalActionName'].lower()
        if row.get('ResourceSpecificResults'):
            for resource in row['ResourceSpecificResults']:
                results[action, resource['EvalResourceName']] = resource['EvalResourceDecision']
        else:
            results[action, row.get('EvalResourceName') or '*'] = row['EvalDecision']
    if results.keys() != expected or result.get('IsTruncated'):
        raise ValueError(f'IAM simulation mismatch: missing {expected - results.keys()}, '
                         f'unexpected {results.keys() - expected}')
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', required=True)
    parser.add_argument('--deployment-id', required=True)
    args = parser.parse_args()
    cloud = aws_demo.AwsCli(execute=True, profile=args.profile)
    identity = cloud.api('sts', 'get-caller-identity', {})
    account = identity['Account']
    principal = f'arn:aws:iam::{account}:user/{DEPLOYER_USER}'
    if identity['Arn'] != principal:
        raise ValueError(f'Authenticate as {DEPLOYER_USER} before running the preflight')
    release = json.loads((aws_demo.REPORT / 'release.json').read_text())
    operator, _ = permissions(account, args.deployment_id, release)
    limit = cloud.api('lambda', 'get-account-settings', {})['AccountLimit']['UnreservedConcurrentExecutions']
    if limit < aws_demo.MIN_UNRESERVED_CONCURRENCY:
        raise ValueError('The Lambda account has no unreserved capacity')

    region = aws_demo.CONFIG['region']
    allowed = 0
    denied_intended = []
    for statement in operator['Statement']:
        context = {'aws:RequestedRegion': region, **statement.get('Condition', {}).get('StringEquals', {})}
        resources = statement['Resource']
        if isinstance(resources, str) and resources.startswith('arn:aws:cloudformation:'):
            resources = resources.removesuffix('*') + '00000000-0000-0000-0000-000000000000'
        result = simulate(cloud, principal, statement['Action'], resources, context)
        denied_intended.extend(action for (action, _), decision in result.items() if decision != 'allowed')
        allowed += sum(decision == 'allowed' for decision in result.values())

    stack = f'retail-click-demo-{args.deployment_id}'
    runtime = f'arn:aws:iam::{account}:role/{stack}-runtime'
    negatives = [
        ('iam:CreateRole', runtime, {}),
        ('iam:PassRole', runtime, {'iam:PassedToService': 'ec2.amazonaws.com'}),
        ('iam:DeleteRolePermissionsBoundary', runtime, {}),
        ('iam:PutUserPolicy', principal, {}),
        ('iam:CreateAccessKey', principal, {}),
        ('lambda:InvokeFunction', f'arn:aws:lambda:{region}:{account}:function:unrelated', {}),
        ('s3:DeleteObject', 'arn:aws:s3:::unrelated-demo-bucket/example.zip', {}),
        ('ec2:RunInstances', '*', {}),
        ('logs:DescribeIndexPolicies', '*', {'aws:RequestedRegion': 'us-east-2'}),
    ]
    for action, resource, context in negatives:
        result = simulate(cloud, principal, [action], resource, {'aws:RequestedRegion': region, **context})
        if result[(action.lower(), resource)] == 'allowed':
            raise ValueError(f'Unexpected permission: {action} on {resource}')
    print(json.dumps({'principal': DEPLOYER_USER, 'region': region, 'unreserved_concurrency': limit,
                      'allowed_action_resource_checks': allowed, 'denied_checks': len(negatives),
                      'denied_intended_actions': sorted(set(denied_intended)),
                      'verification': 'live identity, quota and IAM policy simulation'}, indent=2))
    if denied_intended:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
