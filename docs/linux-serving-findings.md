# Minimal Linux compatibility and prediction parity

**Historical test of the original package.** The subsequent [portable numerical fix](portable-serving-findings.md) passes the same verifier/thresholds and preserves the original model weights. The original results below remain historical evidence; current make linux-acceptance checks the new version. The old acceptance is available as make linux-acceptance-legacy.

The frozen package loads and serves in a fresh, minimal **Linux arm64** environment. Across 1,000 development requests, **all 200 learned per-item scores and final ranking positions match the macOS references exactly**, including the public top ten. Linux warm p95 is **6.90 ms**, with **438 MiB peak process memory** under a local 1 GiB container limit.

**The stronger exact-internals/response check does not pass.** One request has two positions swapped in its retrieval array; 42 responses have small session-neighbor explanation-score differences. The selected model, scaler, package, thresholds and historical results remain unchanged. This is a completed compatibility test with a visible strict acceptance failure, not deployment approval. Final-period data was never opened, no final score was rerun, and AWS spending remains **$0**.

## Environment and dependency installation

Docker Desktop runs locally on the Apple M4 host. The test uses native Linux arm64, not x86 emulation. The engine endpoint is a local Unix socket; remote engines are rejected. The image base is:

```text
docker.io/library/python:3.12-slim-bookworm@sha256:209c477b2d5268b578d813ae5a4668682b55252a5b32ad1148dd49e937119101
```

Inside the image: Debian GNU/Linux 12, Python 3.12.16, glibc 2.36, libgomp.so.1 from libgomp1 12.2.0-14+deb12u1. The [Dockerfile](../infra/local-linux/Dockerfile) installs only the native OpenMP runtime and prebuilt, hash-verified Python wheels. The [Linux dependency lock](../infra/local-linux/requirements.lock) pins all eight required distributions: LightGBM 4.7.0, NumPy 2.3.5, SciPy 1.18.1, pandas 2.2.3, narwhals 2.31.0, python-dateutil 4.0.0, pytz 2026.6 and tzdata 2026.6. Pip is also present as base-image tooling. pip check passes; installed versions match the lock. scikit-learn, DuckDB, boto3, botocore and the project package are absent.

The final local image ID is:

```text
sha256:56353a73e10cbe97f81f5b3f6dca381ad7885e73c4e55cd8c3b4924493744826
```

Its reported local size is 642,934,089 bytes / 613.15 MiB. This differs from the **84 MB model bundle**: the image contains Python and native/Python dependencies, while the bundle is supplied through a read-only mount. The image contains no model, replay data or credentials and was never pushed. Its Python base and wheels are pinned; the installed Debian package version is recorded, but the apt repository is not a complete historical snapshot, so a future rebuild's OS package bytes are not guaranteed identical.

## Protected inputs and execution

The exact manifest is still `f10dd47f4ffbf336ce173ff0db9962a28075deb88769a94179e18f108aea2bf4`. The original selected v3 model/scaler and September 23 pre-test retrieval snapshot are unchanged. The [local package evidence](local-serving-findings.md) already verified the same requests against original development features and saved ranks.

The host creates expected candidate IDs, raw/transformed features, scores and public responses from that verified bundle and the same 1,000 development requests. There is no database or target-label input. Hashes chain those private references to the previous serving parity result. A host audit hook rejects any other data path and networking during reference generation.

Linux receives a staged bundle with only manifest-listed payloads, excluding cached bytecode. Only the private bundle, label-free development references and fixed protocol metadata are mounted. The repository, raw/full-source data, final-period files, training databases, credentials and host Docker socket are unavailable inside the containers.

Containers run as UID/GID 10001 with network=none, read-only mounts/filesystem, all capabilities dropped, no privilege escalation, two CPUs, 64 PIDs and a 1 GiB memory/swap limit. A 64 MiB temporary filesystem is available. The Python network audit guard is exercised. The standalone CLI also runs successfully in its own Linux container. Known, unfamiliar, mixed and 256-click repeat requests are deterministic.

## What matched and what did not

All thresholds stay as originally declared: model score absolute tolerance 1e-10; raw/transformed feature absolute/relative tolerance 1e-6; exact candidate array order and complete learned item ranking required. The full-response checker also uses 1e-10 absolute tolerance for explanatory float signals. No threshold was widened after failure.

| Check across 1,000 requests | Outcome |
| --- | --- |
| Candidate membership: same 200 item IDs | **1,000/1,000 exact** |
| Learned scores aligned by item ID | **200,000/200,000 exact; maximum difference 0** |
| Complete learned ranking, expressed as item IDs | **1,000/1,000 exact** |
| Public top-ten IDs, ranks and prediction scores | **1,000/1,000 exact** |
| Internal fusion candidate array order | 999/1,000 exact |
| Score arrays compared by fusion position | 999/1,000 exact; positions refer to different items in the exceptional query |
| Entire response including strict explanation floats | 958/1,000 pass |
| Overall strict acceptance | **Fail; deployment gate remains blocked** |

An array of ranking indices is meaningful only with its candidate-ID array. An initial diagnostic compared those relative indices and suggested a ranking difference. The complete verifier compares the actual ordered item IDs instead: learned predictions agree throughout. Likewise, the 0.436 positional score-array maximum in result.json compares scores for two different item IDs; it is **not** an error in the score for the same product. The aligned per-item score maximum is zero.

### Traced numerical difference

In replay index 604, a six-click prefix has a float32 query-vector norm of **1.4690321683883667 on macOS** versus **1.4690320491790771 on Linux**: one float32 step, 1.1920928955078125e-7. The selected neighboring historical visits are identical. Their normalized similarities differ by at most 7.94e-8; source-score rounding changes the order of two session-neighbor candidates and swaps **fusion positions 71 and 72**. Membership remains unchanged, and the fitted trees give the same per-item scores and final item ranking in this replay.

Across the full replay, session-neighbor explanation scores differ by at most **9.60e-6** in absolute terms. Forty-two full responses exceed the deliberately stricter 1e-10 explanation tolerance. No non-float response difference was observed. The [numerical diagnostic](../reports/recommendation/linux-serving-v2/numerical-diagnostic.json) records the normalization values and affected positions without exposing the shopper prefix or historical visit IDs.

The installed native numerical stacks therefore do not reproduce every intermediate floating-point value. This is an engineering reproducibility issue, not a newly measured loss in Hit@10 or a reason to tune using final labels. The 1,000-request replay does not establish behavior for every possible input or other hardware. We did not patch the frozen math or change the retrieval tie rule to force a pass.

The first fail-fast compatibility run stopped at the explanation-score mismatch. Its build/diagnostic evidence is preserved under linux-serving-v1. The linux-serving-v2 test harness continues through all requests, records every discrepancy and completes the independent benchmarks; its acceptance thresholds and model bytes are identical. This avoids mistaking the first error for the full scope of differences.

## Linux startup, memory and latency

Measured December 18, 2026 on the local Docker Desktop Linux VM, with an Apple M4 host, 16 GiB host RAM and approximately 8 GiB assigned to Docker. The test container is limited to two CPUs and 1 GiB memory with no additional swap allowance. All native numerical thread settings remain two.

| Measurement | Linux result |
| --- | ---: |
| Fresh-worker import time, median of 5 | 0.662 s |
| Bundle verification/loading after imports, median | 1.271 s |
| First response inside fresh worker, median | **1.944 s** |
| First response range across five containers | **1.937–1.955 s** |
| Parent container launch-to-exit, median | 2.318 s |
| Warm JSON request, p50 / p95 / p99 | **5.34 / 6.90 / 7.93 ms** |
| Maximum observed warm JSON request | 23.75 ms |
| Warm runtime peak process RSS | **438.33 MiB** |
| Maximum fresh-runtime peak RSS | 438.48 MiB |

Each cold run uses a new container. Worker timing excludes container launch, interpreter startup, image pulls and artifact download; parent launch-to-exit is a separate metric that includes teardown. The 1.271-second loading phase includes reading the bundle from a macOS bind mount into the local Linux VM; it is not an S3 download measurement. OS/filesystem caches were not flushed, and five runs do not establish a reliable cold-tail estimate.

Warm measurements use a separate container, one initial request, 20 explicit warmups and three passes over 1,000 inputs: 3,000 sequential calls at concurrency one, with no request cache. Timings include JSON decoding, validation, retrieval, all 200 model scores, top-ten signals and JSON serialization. The replay inputs repeat across passes and are not independent traffic samples. No claim about throughput, saturation or concurrent load is made.

The parity process peaks at 490 MiB because it also loads golden arrays and expected responses; the **438 MiB** figure comes from the separate serving benchmark without those references. RSS is process high-water memory and excludes some file-cache/cgroup overhead. Passing the local 1 GiB cap supports that as a future sizing candidate; it is not a guarantee for Lambda or another architecture. This is Debian arm64, not an Amazon Linux/Lambda runtime or deployment test.

## Evidence, reproduction and next decision

- [Fixed Linux protocol](../config/linux-serving.json), [reference provenance](../reports/recommendation/linux-serving-v2/inputs.json), [image build](../reports/recommendation/linux-serving-v2/build.json), [complete parity and benchmarks](../reports/recommendation/linux-serving-v2/result.json).
- [Dockerfile and run instructions](../infra/local-linux/README.md). Individual requests, golden arrays and raw timing data remain under ignored data/processed/recommendation/linux-serving-v2/.
- make check, make test, make check-serving and make check-linux check scientific/source/report integrity and fixtures without new predictions or Docker calls. **make check-linux validates evidence integrity; it does not imply acceptance passed.** make linux-acceptance returns nonzero from saved evidence while the strict gate is failed.
- The executed creation targets are make linux-replay, make linux-build and make linux-test. The last exits nonzero after saving the complete failed acceptance and benchmarks. Completed creation targets refuse overwrites. Images stay local; temporary containers are removed.

Prediction outputs match on this replay, and minimal Linux dependencies work. The remaining engineering decision is how to make native normalization/ties and explanation precision deterministic while preserving the selected system's scientific claims. Any change needs a separately versioned serving implementation and development replay. Keep the original package/final study intact, document any change to retrieval semantics, and do not rerun or tune against the consumed final period. No cloud deployment is authorized or performed by this test.
