# The cheapest prepared AWS demonstration

**Prepared locally; not deployed. AWS spending: $0.** Model weights and the completed final test are unchanged. Preparation used synthetic fixtures or the existing 1,000 pre-test development requests.

## What we will demonstrate

Upload the frozen model to private S3, ask Lambda for recommendations, verify answers against known local answers, then delete the demo. Save a recording, response parity, measured cloud timing, actual charges and successful deletion for recruiter evidence. This demonstrates delivery of the evaluated model; no model selection or final evaluation is repeated.

```mermaid
flowchart LR
    A[Local runtime ZIP] --> B[Private S3 bucket]
    C[Frozen model ZIP] --> B
    D[Bounded IAM replay] --> E[Arm Lambda: 1 GiB]
    B -->|Verified download and warm cache| E
    E --> F[Ranked IDs, scores and signals]
    G[Teardown command] --> H[Delete artifacts and owned stack]
```

Runtime ZIP: **75,032,845 bytes compressed / 216,647,637 unpacked**. Model ZIP: **84,177,531 bytes**. The runtime fits our 240 MB ceiling and AWS's [250 MB uncompressed ZIP limit](https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html); its compressed size requires S3 deployment. No ECR, API Gateway, public URL, NAT, standing endpoint, schedule or provisioned concurrency is needed.

## Cost before launch

Region: **us-east-1**. Rates checked December 19, 2026 UTC. Each scenario assumes paid usage, no credits/free tier, 24 hours of storage and teardown afterward.

| Scenario | Assumptions | Estimated total |
| --- | --- | ---: |
| Normal demo envelope | 100 calls × 10 billed seconds, 1 GiB; 0.01 GB logs | **$0.029** |
| Default-call stress | 100 calls × 60 billed seconds; 0.01 GB logs | **$0.096** |
| Extra sensitivity, outside the driver cap | 1,000 calls × 60 billed seconds; 0.1 GB logs | **$0.862** |
| Working allowance | Margin above planned usage | **$0.25** |
| Agreed demo budget | Within the project's $15 total | **$5.00** |

Normal total: about $0.01334 Lambda compute/requests, $0.00031 S3, $0.00501 logs and an extra $0.01 transfer/miscellaneous allowance. Storage uses decimal GB conservatively. S3 estimates assume every call is cold, plus retry/control-request allowance. Sixty-second scenarios allow extra billed initialization/timeouts; the configured function execution timeout is 30 seconds. These are workload estimates, not a hard billing cutoff. Taxes, unrelated account charges and out-of-band usage are excluded.

Rates: Arm Lambda **$0.0000133334/GB-second** and **$0.20/million requests** ([Lambda](https://aws.amazon.com/lambda/pricing/)); S3 Standard **$0.023/GB-month**, **$0.005/1,000 PUT/LIST**, **$0.0004/1,000 GET** ([S3](https://aws.amazon.com/s3/pricing/), [public regional price file](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonS3/current/us-east-1/index.csv)); logs **$0.50/GB ingestion**, **$0.03/GB-month storage** ([CloudWatch](https://aws.amazon.com/cloudwatch/pricing/)). Standard AWS resource types have no extra [CloudFormation orchestration fee](https://aws.amazon.com/cloudformation/pricing/).

The [machine-readable estimate](../reports/recommendation/aws-demo-preparation-v1/cost-estimate.json) records sizes, assumptions, rates and code hashes. `make aws-plan` recomputes from the retained release. Deployment rejects pricing older than 14 days. Recheck rates and prepare a reviewed quote before a later launch; changed package/configuration needs a new versioned preparation, preserving this evidence.

## Completed local preparation

1. Verified the original model/scaler and pre-test September 23 retrieval snapshot by hashes.
2. Built the ZIP with frozen ML dependencies, pinned SDK and native libraries. Removed package test directories and bytecode, preserving runtime code, metadata and licenses. Builder images remain local.
3. Replayed the actual ZIP in the pinned, unmodified Amazon Linux 2023 Lambda Python 3.12 Arm image, with networking blocked and a 1 GiB cap. A real SDK client received one **stubbed** S3 response from the local model archive.
4. Verified **all 1,000 development responses exactly**, excluding timing. Warm calls reused the model; invalid requests and expiry were checked. Peak RSS: **508 MiB**. First response: **2.99 seconds locally**. These establish compatibility, not AWS latency.
5. Tested deployment/replay/teardown with an in-memory fake cloud: update failures, deletion retries, ownership checks, attempt accounting and refusal to delete foreign objects. The template passes local `cfn-lint`.

Evidence: [release](../reports/recommendation/aws-demo-preparation-v1/release.json), [local validation](../reports/recommendation/aws-demo-preparation-v1/local-validation.json). No AWS account API was called, no model fitted and no final period scored.

## Commands available now — all offline

From the project root with the existing Python environment:

```bash
make aws-check
make aws-plan
python scripts/aws_demo.py deploy
python scripts/aws_demo.py invoke --count 20
python scripts/aws_demo.py teardown
```

Without `--execute`, these commands do not initialize the AWS CLI or read credentials. `aws-check` works on a clean clone using aggregate evidence; other plans except teardown require retained private artifacts. ZIPs, shopping sequences, credentials and deployment journals stay out of Git.

For a **new versioned local preparation**: `make aws-prepare`, `make aws-test-zip`, then `python scripts/estimate_aws_demo.py --write`. These build/validate locally and never deploy. Completed runs refuse replacement. Intentionally select a new run ID/configuration before rebuilding; do not regenerate the selected model or use final data.

## Future launch — only after authorization

These commands are prepared for later use. **They were not run.** Execution requires AWS CLI v2 and an already authenticated profile; offline preparation needs neither. The lifecycle CLI supports macOS/Linux. No credentials enter the journal or archives.

```bash
python scripts/aws_demo.py deploy --execute --profile YOUR_PROFILE --deployment-id DEMO_ID
python scripts/aws_demo.py invoke --execute --profile YOUR_PROFILE --count 20
python scripts/aws_demo.py teardown --execute --profile YOUR_PROFILE
```

Keep the default deployment-state file, or pass the **same** `--state PATH` to every command. It records cleanup identity and the request counter. Retain it through verified deletion; do not reset it or create parallel deployments to extend the demo.

1. **Preflight.** Recheck remaining allowance, prices, hashes, account and permissions. The script requires an unreserved Lambda pool of at least one before creating resources. The account's applied regional quota is 10. The pool is shared with other functions, so competing traffic can still cause throttling. See [Lambda concurrency](https://docs.aws.amazon.com/lambda/latest/dg/lambda-concurrency.html).
2. **Create the bucket:** CloudFormation first creates only a unique private bucket and TLS-only policy. SSE-S3 encryption avoids a customer-managed KMS key. Versioning is off; one-day lifecycle is a storage backstop.
3. **Upload exactly two objects:** hash-addressed runtime and model ZIPs. No raw clicks or evaluation targets are uploaded.
4. **Create inference.** Update the same stack with a generated IAM role, one-day log group and Python 3.12 Arm Lambda with 1,024 MB memory, 512 MB temporary disk, a 30-second timeout and unreserved concurrency. The role reads only the pinned model object and writes only its own log streams.
5. **Replay:** direct synchronous IAM calls, 20 by default, maximum **100 attempts across the journal**. Each attempt is recorded before submission; automatic CLI retries are disabled. Compare at the original response tolerance. A journal lock prevents simultaneous use. Stop on mismatch/failure; the attempt still counts.
6. **Record evidence and tear down immediately:** save timing, model identity, request count and deletion output, then review actual charges when available. No cloud latency/cost result is claimed until measured.

The AWS CLI identity needs `lambda:GetAccountSettings`, stack create/update/describe/delete permissions, and permissions for CloudFormation to create, tag, configure and delete the stack's S3 bucket and policy, IAM role and inline policy, Lambda function and CloudWatch log group. It also needs `iam:PassRole` for the generated Lambda role, `lambda:InvokeFunction` for replay, and S3 object upload, listing, ownership and versioning checks, and deletion for the two ZIPs. CloudFormation uses the caller's permissions for stack operations in this template. See [CloudFormation service roles](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/using-iam-servicerole.html).

## Dedicated CLI deployer

The deployer is an IAM user named `retail-click-demo-deployer`. It has the AWS-managed `SignInLocalDevelopmentAccess` policy for temporary credentials and one customer-managed deployment policy. That policy scopes deploy, replay and teardown to a single deployment ID and the two release ZIPs. The runtime role is named for the same deployment and must have the matching permissions boundary. That boundary permits reading the pinned model and writing to the demo's log streams only. Passing the role is limited to Lambda. See [AWS CLI sign-in](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html).

For a new deployment ID, generate the two policy documents using the operator's account ID and a new private output directory. An account administrator creates the named runtime boundary and attaches the generated deployer policy to the IAM user. The boundary and deployer are account setup resources and remain available after the demo stack is torn down.

```bash
python scripts/prepare_aws_deployer.py --account YOUR_ACCOUNT_ID --output /tmp/retail-deployer-policies
aws login --profile retail-click-demo --region us-east-1
python scripts/verify_aws_deployer.py --profile retail-click-demo --deployment-id DEMO_ID
```

Use the printed deployment ID in both the verification and deployment commands. The verification command checks the authenticated IAM user and regional Lambda pool, then simulates allowed and denied actions for that identity. Policy simulation can check authorization without a deployment. It does not confirm that all live AWS resource operations will succeed. See [IAM policy testing](https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies_testing-policies.html).

CloudWatch Logs requires resource `*` for `logs:DescribeIndexPolicies`. The deployer policy limits that metadata read to `us-east-1`, and the verifier checks that it is denied in another region. See the [CloudWatch Logs permissions reference](https://docs.aws.amazon.com/service-authorization/latest/reference/list_logs.html).

The original build configuration is retained as release evidence. The active concurrency settings come from the deployment template and the offline plan.

## Cleanup and recovery

`teardown --execute` verifies caller account, exact stack ARN, stack/bucket ownership tags and expected bucket owner. It removes **only the two recorded objects**, then deletes the owned stack and waits. This removes function, role/policy, log group, bucket policy and bucket. Unexpected objects/versioning cause refusal before deletion; other namespaces are excluded.

After an upload/update failure, keep the journal and run the same teardown once CloudFormation settles. Artifact removal is journaled independently so cleanup can be retried; deletion already in progress is waited on. Completed teardown is idempotent. If permissions or CloudFormation block completion, retain the journal and inspect the reported error/stack events.

After 24 hours the handler rejects inference before downloading the model. **Expiry does not delete resources or prevent request charges from manual calls.** S3 lifecycle is asynchronous. Run teardown, confirm deletion, retain its record and inspect actual charges. These controls bound the intended demonstration; they are not an AWS-enforced $5 cutoff.
