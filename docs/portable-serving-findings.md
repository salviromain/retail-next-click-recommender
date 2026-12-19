# Deterministic serving fix and strict Linux acceptance

The numerical reproducibility fix passes the **unchanged Linux verifier and thresholds** on all 1,000 development requests. Candidate membership/order, 200 learned scores and the final item ranking match across macOS and Linux. The recommendation JSON, including all explanation floats and excluding the already-excluded timing field, is **byte-identical**. The model weights, scaler, retrieval state, original packages and final study remain untouched. AWS spending is **$0**; nothing was deployed or uploaded.

The fixed package is portable-serving-v3. Its manifest SHA-256 is:

```text
0b978b3fe3d366ebdbe5350966a0422eda9fa5ffb93dd71035be3537c8a977df
```

## The actual fix

The original session-neighbor code used np.linalg.norm on a float32 query. Different numerical backends reduced its squared terms differently, changing the norm by one float32 step in the recorded regression. That could reorder almost tied source scores and produce different explanatory values.

The [new helper](../src/retail_recommender/portable_numerics.py) defines the reduction explicitly:

1. Keep the original float32 query and overlap computation.
2. Form binary64 products and accumulate the squares with math.fsum.
3. Round that sum once to binary32, take a scalar square root, and round the norm once to binary32.
4. Feed the norm into the existing cosine formula without other changes.

This retains the original norm's float32 input/output precision. It does not round displayed explanation scores, add a tie epsilon, change thresholds, remove signals or refit the learner. The exporter replaces **one function call** in the original packaged core. Reversing that replacement must reproduce the entire original AST. Every other algorithm definition, feature transform, fusion rule and tie rule is unchanged.

Only core.py and version/provenance metadata differ from the original bundle. **model.txt, scaler.npz, retrieval.npz, runtime.py and requirements.txt are byte-for-byte copies**. The original selected artifact identity remains `c0eced95f926898a0a250906ad47c03a4371cdde4f8d3aaa1e764261746e1bcc`. The new bundle totals 84,176,821 bytes, still about 84 MB. No pickle, training database or AWS SDK is needed for inference.

## Verification without moving the old references

The original macOS/Linux packages, 1,000-request development cohort, legacy golden arrays and failed Linux reports remain unchanged. The new version gets a separate package/reference directory. No labels or raw/final-period data are read. A host audit hook restricts data access to the old serving/replay folders and the new engineering folder, and blocks networking.

The revised arithmetic is checked against an independent 80-digit Decimal sum-of-squares/square-root graph on all 1,000 real query vectors, with zero norm difference. Fixture tests also cover the recorded regression vector, all its permutations, 200 bounded synthetic vectors, zero/nonfinite inputs, preserved neighbor ties, rejection of extra core edits, and attempts to relax thresholds or enable final/AWS routes.

The preserved original macOS references provide a separate compatibility comparison:

| Revised macOS versus original macOS, 1,000 requests | Result |
| --- | --- |
| Candidate membership and fusion order | All identical |
| All 200 per-item model scores | All identical; maximum difference 0 |
| Complete learned item ranking and public top ten | All identical |
| Explanatory session-neighbor values | 331 values change in 41 responses; maximum absolute change 9.60e-6 |

The changed explanations are the visible result of the defined arithmetic, not a claimed match to every old intermediate value. The old references were not rewritten, and these differences are [reported explicitly](../reports/recommendation/portable-serving-v3/explanation-drift.json). Original quality metrics remain attached to the frozen original implementation; this work does not rerun the final period or establish new predictive-quality metrics. Matching a development replay does not prove identical behavior for every possible input.

## Strict Linux results

The check reuses the **same content-pinned minimal Linux image, dependencies, original verifier and benchmark worker** as the preceding test. No image rebuild or new dependency was needed. The image is Debian 12 / Python 3.12.16 / native Linux arm64 with OpenMP and only the serving dependencies. Containers retain network=none, read-only mounts/filesystem, UID/GID 10001, no capabilities/privilege escalation, two CPUs, 64 PIDs and a 1 GiB memory/swap limit. The model/replay are mounted privately; final data, repository files, credentials and the Docker socket are not mounted.

| New macOS versus Linux, 1,000 requests / 200,000 candidate rows | Result |
| --- | --- |
| Candidate IDs, membership and fusion order | Exact; zero mismatches |
| Raw input features | Exact; maximum difference 0 |
| Transformed features | Pass unchanged 1e-6 absolute/relative tolerance; maximum absolute difference 9.54e-7 |
| All 200 model scores and final ranking | Exact; zero score difference |
| Public responses including explanation signals | Zero mismatches at original 1e-10 absolute tolerance |
| Additional canonical response JSON check | Byte-identical, excluding inference_ms as before |
| Standalone Linux CLI and deterministic edge cases | Pass |
| **Current strict acceptance** | **Pass** |

The transformed feature arrays are not claimed bitwise identical: existing float32 log transforms can differ by one unit within their original tolerance. No threshold was relaxed. More strongly, the extra response-hash probe replaces np.linalg.norm with a function that raises; all 1,000 recommendations still succeed and produce the exact expected JSON hash. Thus the corrected query norm no longer falls back to the backend that caused the bug.

All **57 fixture tests** pass. Read-only checks confirm the original scientific freeze, original serving artifacts, historical failed Linux evidence, current artifact hashes and unchanged thresholds/weights. The historical v2 acceptance remains a failure; the new v3 acceptance passes in its own recorded run.

## Resource measurements

The benchmark uses five fresh containers and a separate warm container, with 20 explicit warmups and three sequential passes over the same 1,000 development requests. Native numerical thread settings remain two; no request cache is enabled.

| Local Linux measurement | Portable v3 |
| --- | ---: |
| First response inside fresh worker, median | **1.926 s** |
| First response range | 1.922–1.961 s |
| Warm full JSON request, median / p95 / p99 | **5.36 / 6.99 / 8.32 ms** |
| Maximum observed warm JSON request | 35.46 ms |
| Peak serving-process RSS | **438.17 MiB** |
| Maximum fresh-process peak RSS | 438.40 MiB |

These are local Docker Desktop measurements on the same Apple M4 host. Cold worker time excludes interpreter/container launch, image pulls and artifact downloads. Bind-mount reading into the VM is included in initialization. Filesystem caches were not flushed. RSS is process high-water memory, not all cgroup overhead. Sequential repeated inputs are not independent traffic samples or a concurrency benchmark. This is not a Lambda/Amazon Linux or other-architecture measurement.

## Files and safe commands

- [Fixed arithmetic/Linux configuration](../config/portable-serving.json), [package hashes](../reports/recommendation/portable-serving-v3/package.json), [reference provenance](../reports/recommendation/portable-serving-v3/inputs.json).
- [Legacy prediction comparison and Decimal oracle](../reports/recommendation/portable-serving-v3/legacy-comparison.json), [explanation changes](../reports/recommendation/portable-serving-v3/explanation-drift.json), [strict Linux and benchmark result](../reports/recommendation/portable-serving-v3/result.json).
- Private payload: data/processed/recommendation/portable-serving-v3/bundle/. Private replay, golden arrays and raw timings remain beside it under ignored data/processed/.

To use the fixed bundle with the existing compatible local environment:

```bash
.venv/bin/python data/processed/recommendation/portable-serving-v3/bundle/runtime.py \
  --manifest-sha256 0b978b3fe3d366ebdbe5350966a0422eda9fa5ffb93dd71035be3537c8a977df \
  --request '{"items":[214536502,214536500],"elapsed_seconds":42.5}'
```

Read-only checks are make check, make test, make check-serving, make check-linux-legacy and **make linux-acceptance**. The last checks current v3 acceptance and now succeeds. make check-linux also points to the current version; make linux-acceptance-legacy intentionally still fails for the preserved old version.

The executed creation sequence was make portable-package followed by make linux-test. The package command also creates the new replay references; linux-replay aliases it. Creation commands refuse to overwrite completed evidence. The Linux test needs the retained original local image and a running local Docker Desktop engine; linux-build remains the historical image-build command and is not needed to reuse that image. A clean clone contains code, aggregate evidence and dependency hashes, not private artifacts or images.

This resolves the observed local cross-platform gate. AWS deployment, actual cloud startup/cost, and cloud-runtime compatibility remain separate work; none was performed or authorized here.
