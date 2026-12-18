# Architecture and delivery boundaries

## Data and modeling

```mermaid
flowchart LR
    A[YOOCHOOSE archive and hash] --> B[Local session and timestamp checks]
    B --> C[Earlier-session candidate generators]
    C --> D[Out-of-time candidate and feature tables]
    D --> E[Local reranker training and validation]
    E --> F[Frozen artifacts and final evaluation]
    F --> G[Versioned model package]
    G --> H[Private S3]
    H --> I[Authenticated Lambda inference]
    I --> J[Ranked item IDs and model version]
```

Audit/download, development-only temporal preparation, behavioral retrieval baselines and candidate-feature export are implemented. The learned-ranking experiment has its own [fixed protocol](learned-reranking-protocol.md), historical feature exports, grouped CPU learners and independent verification. The serving API and AWS deployment remain planned.

The [learned comparison](learned-reranking-findings.md) measures +1.63 mean-session Hit@10 points on later development sessions, below the two-point strong-result target. Its selected model and training-only scaler stay unchanged after validation. Additive score contributions are verified locally; serving parity and latency are still future work.

The [retrained feature-family ablation](feature-ablation-findings.md) reuses the sealed v3 matrices and all candidate pools. It verifies exact full-model reproduction and compares seven removals plus fusion-only/joint controls, without replacing the selected model. This tests conditional ranking-input value; it does not remove retrieval sources or establish that serving artifacts can omit those generators.

The [daily refresh experiment](retrieval-refresh-findings.md) rebuilds all sources from sessions completed before the visit's start-day cutoff. It preserves v1 and materially increases candidate coverage. The supervised experiment regenerates training features from nine matching historical snapshots and reuses the verified 14 evaluation snapshots.

Keep source bytes and individual events locally. Use compact, versioned outputs: generator tables, item-index mapping, static features, selected ranker/preprocessing, candidate policy and manifest. Each run gets separate ignored data/processed/recommendation/runs/<run-id>/ artifacts and aggregate reports/recommendation/<run-id>/ evidence. No credentials or individual shopping sequences go into Git.

Freeze the generator algorithm and refresh rule before generating ranker-training examples. Freeze each day's fitted snapshot before its assigned visits. Reuse the same candidate construction and feature code in offline evaluation and inference. A model package must state its training cutoffs and data/config/code hashes. Its output scores express ranking preference, not calibrated click probabilities.

## Inference contract — to implement

Input: a bounded ordered list of observed item IDs, optionally per-click timestamps. Validate item-ID types, maximum prefix length and chronological order. If timestamps are absent, disable time-dependent features consistently in training and serving or use the recorded ordering-only model; do not fabricate timing inputs.

Output: up to ten unique item IDs, rank, score, deterministic source signals, model version and elapsed inference time. Unknown products use explicit fallback. Explain signals such as prior transition support or observed-prefix membership; do not invent product identities or reasons grounded in missing content.

Measure artifact size, resident memory, warm p50/p95, cold initialization and parity with offline scoring before selecting a cloud memory/package configuration.

## AWS demonstration

AWS is an intended final deliverable, after local validation. The core is private S3 storage of a compact artifact/manifest plus authenticated Lambda inference. Use IAM-authenticated SDK invocation initially, so a public gateway and unattended public traffic are unnecessary. Add an HTTP interface only if separately priced and useful.

Cache the artifact after cold initialization. Pin the model version per deployment; verify the downloaded artifact hash. Restrict the execution role to reading the model prefix and writing its bounded log group. Record request status/timing/model version while avoiding raw sessions in logs. A short replay demonstration compares cloud output with local output.

Deploy only for the agreed bounded demo, record evidence and tear down function, roles created for this demo, logs and uploaded project artifacts. Verify deletion and record charges. Keep a local demo and recording for recruiter access.

A one-off SageMaker CPU job is optional if a pre-priced input size, instance/runtime and storage budget fit its $5 envelope. Use a maximum runtime and clean up job-associated storage; do not host a standing SageMaker endpoint. If it does not fit, document local training accurately while still delivering S3/Lambda serving.

## Implementation sequence

Original audit and frozen-v1/v2 modeling scripts remain unchanged to preserve hashes. The modeling package is src/retail_recommender/: data isolation, behavioral models, sampled evaluation, causal feature generation and grouped learned ranking. After the selected artifacts and final evaluation are separately frozen, implement packaging and an inference adapter. Finally implement deployment/teardown under [infra/aws](../infra/aws/README.md).

The exact phases, completion criteria and status are in the [project plan](project-plan.md) and [milestone checklist](implementation-roadmap.md).
