# Local compatibility test image; no model, replay, credentials or repository copied.
FROM docker.io/library/python:3.12-slim-bookworm@sha256:209c477b2d5268b578d813ae5a4668682b55252a5b32ad1148dd49e937119101

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 \
    VECLIB_MAXIMUM_THREADS=2 NUMEXPR_NUM_THREADS=2 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1

# Native OpenMP runtime required by the prebuilt LightGBM wheel; no compilers.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/check
COPY requirements.lock ./requirements.lock
RUN python -m pip install --only-binary=:all: --require-hashes \
        --report /opt/dependency-install.json -r requirements.lock \
    && python -m pip check
COPY verify_linux_package.py benchmark_serving_worker.py ./
USER 10001:10001
ENTRYPOINT ["python", "-I", "/opt/check/verify_linux_package.py"]
