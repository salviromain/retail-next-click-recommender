# AWS serving demo results

On December 21, 2026, the frozen next-click recommender ran on AWS Lambda. **All 20 development requests matched the local reference**, and every demo resource was verified deleted afterward. The replay used existing development examples and left the final test untouched.

## What ran

An authenticated IAM deployer uploaded a pinned runtime ZIP and model bundle to a private S3 bucket in `us-east-1`. A Python 3.12 Arm Lambda with 2 GiB of memory verified the model archive on download, loaded it once per environment and reused it for warm requests. The function was invoked directly through IAM. It returned ranked item IDs, scores and behavioral signals.

| Measurement | Observed |
| --- | ---: |
| Live responses matched | 20/20 |
| First response, including Lambda initialization | 6.58 s |
| Median warm Lambda duration, 19 requests | 13.55 ms |
| Median warm AWS CLI round trip | 0.83 s |
| Peak memory reported by Lambda | 613 MB |

Response structure, item order and non-numeric fields were checked exactly. Floats used the existing absolute tolerance of `1e-10`, with the timing field excluded. The measurements come from one small sequential replay and describe that run.

## The deployment bug and fix

The original Lambda crashed in LightGBM during model loading. Raising memory alone reproduced the crash. Starting the Lambda bootstrap first in the pinned local image reproduced the same failure and showed two copies of the C++ runtime loaded into the process. Setting `LD_PRELOAD` in the CloudFormation template loads the bundled compiler libraries before Python starts. The fix preserved both ZIPs. The revised offline check imports the bootstrap before invoking the handler, checks the mapped compiler libraries and matches all 1,000 development responses exactly.

## Cost and cleanup

CloudFormation reported `DELETE_COMPLETE`. Follow-up service checks confirmed that the private S3 bucket and both ZIPs, Lambda function, CloudWatch log group and runtime IAM role were gone. This includes the four earlier attempts that stopped on their first request. The account remained on the AWS Free plan. The conservative combined estimate was **under $0.15 before credits**. AWS billing data was still processing at teardown.

**Portfolio wording:** “Deployed a session-based product recommender on private S3 and AWS Lambda, verified 20/20 predictions against the local reference, and confirmed full demo teardown.”

[Aggregate AWS evidence](../reports/recommendation/aws-demo-preparation-v1/live-replay-summary.json) · [Offline bootstrap regression check](../reports/recommendation/aws-demo-preparation-v1/bootstrap-validation.json) · [Deployment and teardown runbook](aws-demo-plan.md)
