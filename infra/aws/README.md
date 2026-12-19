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

The [local model package](../../docs/local-serving-findings.md) is complete: 84 MB, exact development parity, 3.13 ms warm p95 and 511 MiB peak RSS on the measured Apple M4 host. These are local measurements, not Lambda results. Verify minimal Linux/OpenMP compatibility before choosing cloud memory and packaging; 512 MiB leaves essentially no margin based on the local peak. No AWS calls were made for this milestone.

The [minimal Linux follow-up](../../docs/linux-serving-findings.md) now verifies installation and exact learned item ranks/scores on 1,000 development inputs. It measures 6.90 ms warm p95 and 438 MiB peak RSS under a local 1 GiB cap. The stronger internal-order/explanation precision check still fails, so deployment remains blocked by that gate. These are Debian Docker results, not Lambda measurements. The frozen bundle and final study remain unchanged; no image was pushed and no AWS request was made.

The subsequent [portable-serving-v3 fix](../../docs/portable-serving-findings.md) passes the same strict local gate without changing thresholds or model weights. Full recommendation/explanation JSON excluding timing is exact across macOS/Linux; warm p95 is 6.99 ms and peak RSS 438 MiB. The original package/final evidence remain unchanged. This resolves the local numerical block only; no AWS runtime, deployment, upload or paid request was exercised or authorized.

Read the [architecture](../../docs/architecture.md) and [budget](../../docs/cost-estimate.md). Infrastructure code, cloud measurements and teardown remain future work.
