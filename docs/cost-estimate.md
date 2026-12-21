# Budget and cost controls

The project has a **$15 AWS budget**, with **$5** allocated to the core demo. The live demo and its retries were conservatively estimated at **under $0.15 before credits**. The Free plan remained active, and billing data was still processing at teardown. [Demo results](aws-demo-results.md)

## Spending envelopes

| Work | Allocation | Coverage |
| --- | ---: | --- |
| Local modeling and packaging | $0 AWS | Data, retrieval, ranking, evaluation and runtime checks |
| Core AWS demonstration | Up to $5 | Private S3, bounded Lambda calls/logs and teardown |
| Optional one-off SageMaker example | Up to $5 | Separately priced short CPU job/storage; no standing endpoint |
| Unallocated reserve | $5 | Billing delay, storage/log tail and unforeseen charges |
| Total additional allowance | **$15** | Cumulative, not monthly |

## Prepared demonstration estimate

The [AWS runbook](aws-demo-plan.md) and [machine-readable quote](../reports/recommendation/aws-demo-preparation-v1/cost-estimate.json) use actual ZIP sizes, us-east-1 rates checked December 19, 2026 UTC, a 2 GiB Arm Lambda and 24 hours of storage. Direct IAM invocation and a fitting ZIP avoid API Gateway and ECR. The working allowance for one planned run is $0.25.

| Workload | Estimated cost |
| --- | ---: |
| Normal, 100 calls × 10 billed seconds with 0.01 GB logs | **$0.042** |
| Stress, 100 calls × 60 billed seconds with 0.01 GB logs | **$0.175** |
| Sensitivity outside the driver cap, 1,000 calls × 60 seconds with 0.1 GB logs | **$1.661** |

All include S3 storage/requests, logs and an extra $0.01 transfer/miscellaneous allowance. The 60-second scenarios allow extra billed initialization/timeouts; the configured execution timeout is 30 seconds. Taxes, unrelated account charges, changed rates and out-of-band usage are excluded. A budget estimate is not an AWS-enforced billing cutoff.

The runbook records the unit rates and calculations. [Lambda pricing](https://aws.amazon.com/lambda/pricing/) · [S3 pricing](https://aws.amazon.com/s3/pricing/) · [CloudWatch pricing](https://aws.amazon.com/cloudwatch/pricing/) · [CloudFormation pricing](https://aws.amazon.com/cloudformation/pricing/)

## Implemented controls and remaining launch work

Every lifecycle command defaults to an offline plan. Future execution requires explicit `--execute`, a fresh reviewed quote and matching release hashes. Deployment checks for a nonempty unreserved concurrency pool before creating resources. The demo driver makes synchronous calls one at a time, permits 100 recorded attempts, counts failures and prevents simultaneous journal use. The function shares the regional concurrency pool, has a 30-second timeout and rejects inference after 24 hours. Logs retain one day and the private bucket has a one-day lifecycle. Scoped teardown removes the two recorded objects and the owned stack, with retries supported.

Expiry/lifecycle do not replace teardown or enforce the dollar budget. Before launch, verify account permissions, remaining cumulative allowance and current prices; afterward record actual charges and deletion evidence. Keep the journal through cleanup. Full future commands and recovery steps are in the linked plan. No AWS account call or paid request was made during preparation.

The optional SageMaker job remains unprepared and unauthorized for execution. Price its instance, input, maximum runtime, storage and cleanup separately within its allocation. If it cannot fit with margin, omit it; local training plus S3/Lambda delivery remains a valid AWS project.

CI stays manually triggered, with local checks only and no deployment credentials. GitHub billing is separate from AWS; verify available Actions minutes before launching it. No scheduled training or unattended endpoint is included.
