# Budget and cost controls

**Total additional AWS budget: $15 for the whole project. Spent: $0.** Local downloads, data preparation and model experiments use no AWS. The user has not been assumed eligible for credits or a free tier.

## Spending envelopes

| Work | Allocation | What it covers |
| --- | ---: | --- |
| Local modeling | $0 AWS | Dataset preparation, retrieval, ranking and evaluation |
| Core AWS demonstration | Up to $5 | Small private S3 artifact, bounded Lambda calls and logs, teardown |
| Optional one-off SageMaker example | Up to $5 | Pre-priced short CPU training job and associated storage |
| Unallocated reserve | $5 | Billing delay, storage/log tail and unforeseen small charges |
| Total additional allowance | **$15** | Not a recurring monthly allowance |

Allocations are project limits, not provider quotes or guaranteed bills. The core demo should be much smaller than its envelope under bounded usage, but we will measure the actual artifact and request workload before stating a bill estimate. No cloud infrastructure is created by this plan or its check workflow.

Local packaging is now [measured](local-serving-findings.md): an 84 MB bundle, 511 MiB peak RSS, 1.14–1.18-second fresh-worker first response and 3.13 ms warm p95 on Apple M4. These exclude artifact download, Linux/container/cloud initialization and networking. They support trying a small on-demand function later; they do not determine its billed duration or memory. No AWS deployment or paid request was made.

The subsequent [minimal Linux test](linux-serving-findings.md) measures 438 MiB peak RSS, 1.94-second median fresh-worker first response and 6.90 ms warm p95 under a local 1 GiB container limit. All learned per-item scores/ranks match on the replay, but strict intermediate/explanation precision remains open. The 613 MiB local dependency image was never pushed. These are further local measurements; AWS spending remains $0 and no cloud price/memory setting is inferred as guaranteed.

The [portable numerical revision](portable-serving-findings.md) now passes strict local Linux parity with unchanged thresholds/weights: 438 MiB peak RSS, 1.93-second median fresh-worker first response and 6.99 ms warm p95. It reuses the same cached image and dependencies. No AWS service, image upload or paid request was involved; the $15 allowance remains unspent and actual cloud charges remain unmeasured.

## What to price before deployment

Choose one region, record the date/rates, and use measured artifact bytes, requested memory, cold/warm seconds, maximum request count, storage duration, data transfer and log volume. Recheck the estimate against the remaining cumulative allowance including taxes and any existing project charges. Do not rely on free-tier credits.

Lambda charges depend on requests and execution resources; S3 charges include storage, requests and transfer; SageMaker charges depend on selected compute/storage and usage. See [Lambda pricing](https://aws.amazon.com/lambda/pricing/), [S3 pricing](https://aws.amazon.com/s3/pricing/) and [SageMaker AI pricing](https://aws.amazon.com/sagemaker/ai/pricing/), checked December 17, 2026. A regional estimate is still required before deployment.

For the core demo, start with at most 1,000 explicitly invoked test requests and a 24-hour resource window. Keep the model artifact compact; do not upload the 1.49 GB expanded click log to serve predictions. Use a short log retention and disable public invocation. The offline demo works after cloud teardown.

The SageMaker option requires an explicit priced instance, small input, maximum runtime, storage estimate and cleanup plan before launch. If its allocation cannot cover the bounded run with margin, omit it. Local CPU training plus real S3/Lambda deployment remains a valid AWS project.

## Practical controls

Record cumulative charges across billing months. An alert helps monitor costs but is not a guaranteed $15 cutoff: AWS documents billing/notification delays in [Budgets guidance](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html). Bound the resources, invocation count, concurrency, runtime and teardown window directly. Check charges before a new demo or retry.

Keep CI restricted to local checks. GitHub Actions is manually triggered until account minutes/allowances are confirmed; GitHub billing is separate from AWS and must not silently create extra project expense. No scheduled retraining, public unbounded endpoint, standing notebook, always-on model host or automatic deployment is included.

Before deployment, prepare an estimate file with workload/rates/maximum exposure and a teardown command. Afterward save actual usage, remaining allowance and deletion evidence. These deployment controls are planned; this document does not claim they already exist.
