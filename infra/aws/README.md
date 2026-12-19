# AWS demonstration specification

Status: planned; no infrastructure templates, deployment or endpoint exist yet. This directory defines the delivery contract for the later implementation.

## Intended resources

- Private S3 artifact/manifest prefix with versioned model identity.
- Lambda inference function, initially invoked through an IAM-authenticated SDK call.
- A narrowly scoped execution role and bounded CloudWatch log group.
- Explicit deployment parameters, request/runtime limits and teardown command.

The selected model may be a simple behavioral reference if it wins the comparison. Export only compact inference artifacts. Keep raw click logs and evaluation rows local.

## Required before launch

Measure artifact size and local parity; price the selected region/memory/workload; record available cumulative allowance; prepare a maximum 1,000-request, 24-hour demonstration and cleanup. The first demo's envelope is $5 within $15 total. Budget alerts supplement direct workload/resource limits and do not guarantee an immediate billing cutoff.

Deployment must be manual. CI must not assume cloud credentials or create resources. Retain a recorded demo and local replay after teardown. The optional one-off SageMaker job has a separate $5 envelope and no standing host.

The [local serving package](../../docs/portable-serving-findings.md) is verified: 84 MB, Linux/macOS parity on 1,000 development requests and 57 passing tests. Local Linux measurements are 1.93-second median startup, 6.99 ms warm p95 and 438 MiB peak RSS under a 1 GiB limit. Use these as inputs to cloud sizing and cost estimates; actual Lambda performance remains unmeasured. Model weights and final-study evidence are preserved. No AWS resource or paid request has been created.

Read the [architecture](../../docs/architecture.md) and [budget](../../docs/cost-estimate.md). Infrastructure code, cloud measurements and teardown remain future work.
