# Minimal local Linux compatibility test

This image validates the [current serving package](../../docs/portable-serving-findings.md). It uses digest-pinned Python 3.12.16 / Debian 12 arm64, the native libgomp1 OpenMP runtime, and hash-locked serving dependencies. No compiler, training framework, AWS SDK, model data or repository is included in the image.

The local Docker Desktop context must resolve to a Unix socket. The build context is staged from four allowlisted files; do not build from the entire repository. Docker Hub, Debian repositories and PyPI are used for local dependency installation only. Images are never pushed. Original model/scaler/core/runtime bytes remain unchanged.

With the retained local image and original private artifacts available, the current creation sequence is:

```bash
make portable-package
make linux-test
```

The completed test passes on all 1,000 previously verified, label-free development inputs, then benchmarks five fresh containers and 3,000 sequential warm calls. Candidate order, all 200 learned scores/ranks and recommendation explanations match across platforms. See [the full findings](../../docs/portable-serving-findings.md).

All test containers run as UID/GID 10001 with no networking, a read-only filesystem and bundle, no Linux capabilities, no privilege escalation, a 1 GiB memory/swap limit, two CPUs and 64 PIDs. A 64 MiB temporary filesystem is allowed. Only the private pre-test bundle, label-free replay and its expected outputs are mounted; no final-period data, databases, home directory, credentials, repository root or Docker socket is mounted. The CLI and benchmark containers do not mount the larger expected-output archive. Containers are automatically removed; local images are retained as reproducibility evidence.

Completed creation commands refuse to overwrite their evidence. Use these read-only checks instead:

```bash
make check-linux       # validates the current package and saved evidence
make linux-acceptance  # confirms current serving acceptance passes
```

A clean clone includes code, aggregate reports and dependency hashes; it excludes private artifacts and individual shopping sequences. Reproduction needs the retained local image, original serving bundle and hashed development replay. Historical runs remain preserved separately. No tolerance was relaxed and no model was refitted. Use a new run/version for further engineering changes.
