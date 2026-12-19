# Prepared S3/Lambda demo

**Prepared and tested locally; not deployed. AWS spent: $0.**

Read the [plain-English deployment and cleanup plan](../../docs/aws-demo-plan.md). The lowest-cost prepared route is private S3 and an on-demand **Python 3.12 Arm ZIP Lambda**. Direct IAM invocation avoids a gateway; the ZIP fits Lambda's size limit and avoids ECR.

- [Template](template.json): private encrypted bucket, narrow execution role, one-day logs and 1 GiB Lambda.
- [Handler](lambda_function.py): bounded inputs, verified model download, warm cache and 24-hour expiry.
- [Lifecycle CLI](../../scripts/aws_demo.py): deploy, development replay and teardown; offline unless `--execute` is explicitly supplied later.
- [Locked dependencies](requirements.lock) and [local builder](Dockerfile.build): pinned wheels, bundled SDK/native libraries and original runtime.
- [Release, validation and cost evidence](../../reports/recommendation/aws-demo-preparation-v1).

```bash
make aws-check
make aws-plan
python scripts/aws_demo.py deploy       # Plan only; zero cloud calls
python scripts/aws_demo.py teardown     # Plan only; zero cloud calls
```

Private artifacts are required for `aws-plan` and future deployment. `aws-check` also works on a clean clone without private models. Local build/replay commands refuse to replace completed evidence. CI is manual and deploys nothing.

The quote is approximately **$0.03 for 100 calls over 24 hours**, with a $0.25 working allowance inside the $5 demo budget, without free credits. Actual AWS duration, quotas, permissions and charges remain unmeasured.
