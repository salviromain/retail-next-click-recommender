#!/usr/bin/env python3
"""Render the IAM policies for one demo. This command only writes local files."""
import argparse
import json
from pathlib import Path
import re
import secrets

import aws_demo

DEPLOYER_USER = 'retail-click-demo-deployer'


def permissions(account, deployment_id, release):
    if not re.fullmatch(r'[0-9]{12}', account):
        raise ValueError('Supply a 12-digit AWS account ID')
    if not re.fullmatch(r'[a-f0-9]{16}', deployment_id):
        raise ValueError('Supply a 16-character lowercase hexadecimal deployment ID')

    region = aws_demo.CONFIG['region']
    stack = f'retail-click-demo-{deployment_id}'
    regional = f'{region}:{account}'
    bucket = f'arn:aws:s3:::retail-click-demo-{account}-{deployment_id}'
    role = f'arn:aws:iam::{account}:role/{stack}-runtime'
    boundary = f'arn:aws:iam::{account}:policy/{stack}-runtime-boundary'
    log_group = f'arn:aws:logs:{regional}:log-group:/aws/lambda/{stack}'
    model = f'{bucket}/{release["model_key"]}'
    runtime = f'{bucket}/{release["runtime_key"]}'

    def allow(actions, resource, condition=None):
        statement = {'Effect': 'Allow', 'Action': actions, 'Resource': resource}
        if condition:
            statement['Condition'] = condition
        return statement

    operator = [
        allow(['lambda:GetAccountSettings', 'logs:DescribeLogGroups', 'logs:DescribeResourcePolicies',
               'logs:DescribeIndexPolicies'], '*',
              {'StringEquals': {'aws:RequestedRegion': region}}),
        allow(['cloudformation:CreateStack', 'cloudformation:UpdateStack',
               'cloudformation:DescribeStacks', 'cloudformation:DeleteStack'],
              f'arn:aws:cloudformation:{regional}:stack/{stack}/*'),
        allow(['lambda:CreateFunction', 'lambda:DeleteFunction', 'lambda:GetFunction',
               'lambda:GetFunctionConfiguration', 'lambda:GetFunctionCodeSigningConfig',
               'lambda:GetFunctionRecursionConfig', 'lambda:GetRuntimeManagementConfig',
               'lambda:GetFunctionScalingConfig', 'lambda:ListTags', 'lambda:TagResource',
               'lambda:UntagResource', 'lambda:InvokeFunction'],
              f'arn:aws:lambda:{regional}:function:{stack}'),
        allow(['s3:CreateBucket'], bucket,
              {'StringEquals': {'aws:RequestedRegion': region}}),
        allow(['s3:DeleteBucket', 's3:GetBucketLocation', 's3:GetBucketAcl', 's3:ListBucket',
               's3:GetBucketVersioning', 's3:GetBucketTagging', 's3:PutBucketTagging',
               's3:ListTagsForResource', 's3:TagResource', 's3:UntagResource',
               's3:GetBucketPolicy', 's3:PutBucketPolicy', 's3:DeleteBucketPolicy',
               's3:GetBucketPublicAccessBlock', 's3:PutBucketPublicAccessBlock',
               's3:GetBucketOwnershipControls', 's3:PutBucketOwnershipControls',
               's3:GetEncryptionConfiguration', 's3:PutEncryptionConfiguration',
               's3:GetLifecycleConfiguration', 's3:PutLifecycleConfiguration',
               's3:GetAccelerateConfiguration', 's3:GetAnalyticsConfiguration', 's3:GetBucketCORS',
               's3:GetInventoryConfiguration', 's3:GetBucketLogging', 's3:GetMetricsConfiguration',
               's3:GetBucketNotification', 's3:GetReplicationConfiguration', 's3:GetBucketWebsite',
               's3:GetBucketObjectLockConfiguration', 's3:GetBucketAbac',
               's3:GetIntelligentTieringConfiguration', 's3:GetBucketMetadataTableConfiguration',
               's3:GetBucketDefaultStorageClass'], bucket),
        allow(['s3:PutObject', 's3:GetObject', 's3:DeleteObject'], [runtime, model]),
        allow(['logs:CreateLogGroup', 'logs:DeleteLogGroup', 'logs:PutRetentionPolicy',
               'logs:ListTagsForResource', 'logs:GetDataProtectionPolicy',
               'logs:TagResource', 'logs:UntagResource'],
              [log_group, f'{log_group}:*']),
        allow(['iam:CreateRole'], role, {'StringEquals': {'iam:PermissionsBoundary': boundary}}),
        allow(['iam:GetRole', 'iam:DeleteRole', 'iam:TagRole', 'iam:UntagRole',
               'iam:ListRoleTags', 'iam:ListRolePolicies', 'iam:ListAttachedRolePolicies',
               'iam:GetRolePolicy', 'iam:PutRolePolicy', 'iam:DeleteRolePolicy'], role),
        allow(['iam:PassRole'], role, {'StringEquals': {'iam:PassedToService': 'lambda.amazonaws.com'}}),
        allow(['iam:SimulatePrincipalPolicy'], f'arn:aws:iam::{account}:user/{DEPLOYER_USER}'),
    ]
    execution = [
        allow(['s3:GetObject'], model),
        allow(['logs:CreateLogStream', 'logs:PutLogEvents'], f'{log_group}:log-stream:*'),
    ]
    return ({'Version': '2012-10-17', 'Statement': operator},
            {'Version': '2012-10-17', 'Statement': execution})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--account', required=True)
    parser.add_argument('--deployment-id', default=None)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    deployment_id = args.deployment_id or secrets.token_hex(8)
    release = json.loads((aws_demo.REPORT / 'release.json').read_text())
    operator, boundary = permissions(args.account, deployment_id, release)
    args.output.mkdir(parents=True, exist_ok=False, mode=0o700)
    for name, policy in [('deployer.json', operator), ('runtime-boundary.json', boundary)]:
        (args.output / name).write_text(json.dumps(policy, indent=2) + '\n')
    print(f'Deployment ID {deployment_id}')
    print(f'Runtime boundary name retail-click-demo-{deployment_id}-runtime-boundary')


if __name__ == '__main__':
    main()
