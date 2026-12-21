# Budget and cost controls

**Total additional AWS budget: $15 for the project. Spent: $0.** The prepared S3/Lambda demonstration has a **$5 envelope**, with an estimated normal cost of about **$0.03** and a **$0.25 working allowance**. No credits or free tier are assumed. Nothing is deployed.

## Spending envelopes

| Work | Allocation | Coverage |
| --- | ---: | --- |
| Local modeling and packaging | $0 AWS | Data, retrieval, ranking, evaluation and runtime checks |
| Core AWS demonstration | Up to $5 | Private S3, bounded Lambda calls/logs and teardown |
| Optional one-off SageMaker example | Up to $5 | Separately priced short CPU job/storage; no standing endpoint |
| Unallocated reserve | $5 | Billing delay, storage/log tail and unforeseen charges |
| Total additional allowance | **$15** | Cumulative, not monthly |

## Prepared demonstration estimate

The [step-by-step AWS plan](aws-demo-plan.md) and [machine-readable quote](../reports/recommendation/aws-demo-preparation-v1/cost-estimate.json) use actual ZIP sizes, us-east-1 rates checked December 19, 2026 UTC, a 1 GiB Arm Lambda and 24 hours of storage. Direct IAM invocation and a fitting ZIP avoid API Gateway and ECR. There is no NAT, public URL, provisioned concurrency or scheduler.

| Workload | Estimated cost |
| --- | ---: |
| Normal: 100 calls × 10 billed seconds; 0.01 GB logs | **$0.029** |
| Stress: 100 calls × 60 billed seconds; 0.01 GB logs | **$0.096** |
| Sensitivity outside the driver's cap: 1,000 calls × 60 seconds; 0.1 GB logs | **$0.862** |

All include S3 storage/requests, logs and an extra $0.01 transfer/miscellaneous allowance. The 60-second scenarios allow extra billed initialization/timeouts; the configured execution timeout is 30 seconds. Taxes, unrelated account charges, changed rates and out-of-band usage are excluded. A budget estimate is not an AWS-enforced billing cutoff.

Sources: [Lambda](https://aws.amazon.com/lambda/pricing/), [S3](https://aws.amazon.com/s3/pricing/), [CloudWatch](https://aws.amazon.com/cloudwatch/pricing/), [CloudFormation](https://aws.amazon.com/cloudformation/pricing/). The detailed plan records unit rates and calculations. Actual Lambda latency/charges remain unmeasured. Local ZIP validation passed 1,000 exact development responses, with 508 MiB peak RSS under a 1 GiB cap; it incurred no AWS charges.

## Implemented controls and remaining launch work

Every lifecycle command defaults to an offline plan. Future execution requires explicit `--execute`, a fresh reviewed quote and matching release hashes. Deployment checks for a nonempty unreserved concurrency pool before creating resources. The demo driver makes synchronous calls one at a time, permits 100 recorded attempts, counts failures and prevents simultaneous journal use. The function shares the regional concurrency pool, has a 30-second timeout and rejects inference after 24 hours. Logs retain one day and the private bucket has a one-day lifecycle. Scoped teardown removes the two recorded objects and the owned stack, with retries supported.

Expiry/lifecycle do not replace teardown or enforce the dollar budget. Before launch, verify account permissions, remaining cumulative allowance and current prices; afterward record actual charges and deletion evidence. Keep the journal through cleanup. Full future commands and recovery steps are in the linked plan. No AWS account call or paid request was made during preparation.

The optional SageMaker job remains unprepared and unauthorized for execution. Price its instance, input, maximum runtime, storage and cleanup separately within its allocation. If it cannot fit with margin, omit it; local training plus S3/Lambda delivery remains a valid AWS project.

CI stays manually triggered, with local checks only and no deployment credentials. GitHub billing is separate from AWS; verify available Actions minutes before launching it. No scheduled training or unattended endpoint is included.
