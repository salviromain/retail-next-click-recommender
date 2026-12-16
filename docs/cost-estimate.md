# AWS project budget: $15 total

Updated December 16, 2026. USD before tax. **Keep AWS. Limit the project to a small, on-demand demonstration, with no planned recurring charges.** The target is to spend $5–$10 and keep the rest available. No AWS resources have been deployed and no paid AI or training jobs have run.

## Allocation

| Item | Maximum planned allocation |
| --- | ---: |
| Bedrock extraction, including small prompt revisions | $4.00 |
| Brief SageMaker training/processing jobs | $3.00 |
| S3 storage and requests during the demonstration | $1.00 |
| Step Functions, API Gateway, Lambda and logs | $1.00 |
| Additional testing/retries | $1.00 |
| Uncommitted reserve | $5.00 |
| Total project allowance | $15.00 |

These are allocations, not provider quotes or enforced service limits. Do the heavy data preparation and model tuning on the existing computer. Use cloud compute only to demonstrate reproducible training and orchestration. No continuously running SageMaker endpoint, paid notebook, chatbot, vector database, NAT gateway or custom domain is included. GitHub stores the code and documents; raw downloads remain local or in S3. Basic private repository storage is included in [GitHub Free](https://github.com/pricing).

## Verified cheaper AI reference

The [AWS public Bedrock price list for US East (N. Virginia)](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonBedrock/current/us-east-1/index.json), published December 11, 2026 and retrieved December 16, lists Nova Lite standard on-demand input at $0.00006 per 1,000 tokens and output at $0.00024 per 1,000 tokens. That is $0.06 and $0.24 per million. The exact selected products and rates are saved in reports/bedrock-pricing-reference.json. Check current [model/Region availability](https://docs.aws.amazon.com/bedrock/latest/userguide/models-supported.html), lifecycle and account access before running. Availability in your account is not yet verified.

A token is a small piece of text. At an assumed 800 input tokens per complaint, including instructions, and 200 output tokens, one extraction costs $0.000096. Therefore:

| Workload | Estimated Bedrock cost |
| --- | ---: |
| 500 complaints, one quality-check pass | $0.048 |
| 10,000 complaints, one pass | $0.96 |
| 10,000 complaints, two passes | $1.92 |
| The same two passes plus 25% contingency | $2.40 |

Formula: complaints × passes × (800 × 0.06 + 200 × 0.24) / 1,000,000. Token lengths are assumptions, not measurements. The initial quality check is part of the total sample. Cache successful results and do not reprocess each component row. No batch discount or free credits are assumed. A cheap model must still pass the human-labeled extraction check; do not switch to a more expensive model without recalculating the remaining budget.

## Other AWS charges

Keep the S3 working set small, preferably under 5 GB, and remove demonstration copies afterward. Retain the raw research snapshots locally. The $1 storage allocation includes requests; the actual amount depends on retention and [S3 prices](https://aws.amazon.com/s3/pricing/).

For SageMaker, choose a small CPU training instance, verify its actual [training price](https://aws.amazon.com/sagemaker/ai/pricing/), and set a maximum runtime before starting. A design example is at most two total instance-hours at a planning rate no higher than $1/hour, leaving $1 of the training allocation for associated storage/processing. That rate is a job-selection constraint, not a quote or a claim that a machine has been selected. If the needed job cannot fit $3, reduce its size or omit extra cloud repetitions.

Keep Step Functions executions below a small fixed count, including polling and retries, and use at most 1,000 API test lookups. AWS's [Standard workflow example](https://aws.amazon.com/step-functions/pricing/) prices 10,000 transitions at $0.25 before free allowances in this Region. API requests, Lambda duration, logs and transfers are separate. We will estimate the final configuration before deployment.

## How we protect the $15 budget

1. Check AWS access, Region and current prices without launching compute. Count the planned input records and estimate each paid job before submission.
2. Run data cleaning and tuning locally, then a 100–500 complaint Bedrock check. Measure actual tokens before increasing the sample.
3. Record estimated and actual spending in a project ledger. Do not submit a job if its conservative estimate exceeds its allocation or the remaining total. Leave the $5 reserve unused unless needed.
4. Use bounded retries, low concurrency, token limits and SageMaker runtime limits. Step Functions runs manually for the demonstration; scheduling configuration can be included but stays disabled.
5. Configure budget alerts and inspect charges after each stage. [AWS Budgets updates periodically](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html); alerts are not a guaranteed hard spending cap. Account for tax and existing account usage before deciding what can actually be spent.
6. Serve saved predictions through Lambda/API Gateway rather than a running model endpoint. Restrict access during testing. Tear down the API and temporary cloud resources after the demo; retain code, results and screenshots locally/GitHub. Remove S3 versions and incomplete uploads where applicable, and set short log retention.

No monthly refresh or continuously hosted demo is assumed. Any later hosting would need its own budget. This estimate excludes existing ChatGPT/Codex subscriptions, personal time and internet service. We will not purchase a paid reviewer. Your $15 constraint applies to total additional project spending, not a monthly allowance.
