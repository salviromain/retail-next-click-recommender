# Minimal local Linux compatibility test

This image checks the existing frozen serving bundle. It is not a cloud handler or deployment image. It uses digest-pinned Python 3.12.16 / Debian 12 arm64, the native libgomp1 OpenMP runtime, and hash-locked serving dependencies. No compiler, training framework, AWS SDK, model data or repository is included in the image.

The local Docker Desktop context must resolve to a Unix socket. The build context is staged from four allowlisted files; do not build from the entire repository. Docker Hub, Debian repositories and PyPI are used for local dependency installation only. Images are never pushed. Original model/scaler/core/runtime bytes remain unchanged.

The executed order was:

```bash
make linux-replay
make linux-build
make linux-test
```

The completed test checks all 1,000 previously verified, label-free development inputs, then benchmarks five fresh containers and 3,000 sequential warm calls. It records all mismatches rather than stopping at the first numerical discrepancy. **The current linux-test exits nonzero because strict acceptance fails**, even though all 200 learned per-item scores and final ranking positions match exactly. See [the full findings](../../docs/linux-serving-findings.md).

All test containers run as UID/GID 10001 with no networking, a read-only filesystem and bundle, no Linux capabilities, no privilege escalation, a 1 GiB memory/swap limit, two CPUs and 64 PIDs. A 64 MiB temporary filesystem is allowed. Only the private pre-test bundle, label-free replay and its expected outputs are mounted; no final-period data, databases, home directory, credentials, repository root or Docker socket is mounted. The CLI and benchmark containers do not mount the larger expected-output archive. Containers are automatically removed; local images are retained as reproducibility evidence.

Completed creation commands refuse to overwrite their evidence. Use these read-only checks instead:

```bash
make check-linux       # validates evidence integrity; prints the failed acceptance status
make linux-acceptance  # same checks, exits nonzero while strict acceptance remains failed
```

A clean clone includes code, aggregate reports and dependency hashes; it excludes the private model relationships and individual shopping sequences. Reproduction needs the retained original serving bundle and its hashed development replay. The initial fail-fast image/run is retained separately as linux-serving-v1; linux-serving-v2 completes every check under the same numerical thresholds. No tolerance was relaxed and no model was refitted. A future numerical-portability fix must use a new engineering run and preserve the old scientific/final evidence.
