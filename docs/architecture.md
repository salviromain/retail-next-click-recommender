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

Audit/download, development-only temporal preparation, behavioral retrieval baselines and candidate-feature export are implemented. The learned-ranking experiment has its own [fixed protocol](learned-reranking-protocol.md), historical feature exports, grouped CPU learners and independent verification. A standalone [local serving runtime](local-serving-findings.md) is implemented; HTTP/API and AWS deployment remain planned.

The [learned comparison](learned-reranking-findings.md) measures +1.63 mean-session Hit@10 points on later development sessions, below the two-point strong-result target. Its selected model and training-only scaler stay unchanged after validation. Additive score contributions are verified locally; serving now reproduces all 200 scores exactly across 1,000 development requests.

The [retrained feature-family ablation](feature-ablation-findings.md) reuses the sealed v3 matrices and all candidate pools. It verifies exact full-model reproduction and compares seven removals plus fusion-only/joint controls, without replacing the selected model. This tests conditional ranking-input value; it does not remove retrieval sources or establish that serving artifacts can omit those generators.

The [v5 final release](final-evaluation-findings.md) freezes source/config/code/model/scaler identities before access, then seals an independent final cohort and seven causal snapshots before one scoring run. Its 50,000-session test confirms +1.61 Hit@10 points over fusion, below the two-point strong-result target. Earlier completed final visits can enter later snapshots under the prospective policy; the ranker never refits. Exclusive ledgers and committed-file/hash checks reject completed-run repetition. Raw pools/scores remain local for independent verification.

The [daily refresh experiment](retrieval-refresh-findings.md) rebuilds all sources from sessions completed before the visit's start-day cutoff. It preserves v1 and materially increases candidate coverage. The supervised experiment regenerates training features from nine matching historical snapshots and reuses the verified 14 evaluation snapshots.

Keep source bytes and individual events locally. Use compact, versioned outputs: generator tables, item-index mapping, static features, selected ranker/preprocessing, candidate policy and manifest. Each run gets separate ignored data/processed/recommendation/runs/<run-id>/ artifacts and aggregate reports/recommendation/<run-id>/ evidence. No credentials or individual shopping sequences go into Git.

Freeze the generator algorithm and refresh rule before generating ranker-training examples. Freeze each day's fitted snapshot before its assigned visits. Reuse the same candidate construction and feature code in offline evaluation and inference. A model package must state its training cutoffs and data/config/code hashes. Its output scores express ranking preference, not calibrated click probabilities.

## Local inference contract — implemented

Input: a bounded ordered list of observed item IDs plus elapsed time from the first observed click to the latest, or per-click timestamps from which to derive that value. The selected frozen full model includes elapsed_seconds, so its input must remain available for parity; the ablated context-free variant was not promoted. Validate ID types, length, nonnegative elapsed time and chronological order. The demo can replay recorded development prefixes with their actual timing values.

Output: up to ten unique item IDs, rank, score, deterministic source signals, model version and elapsed inference time. Unknown products use explicit fallback. Explain signals such as prior transition support or observed-prefix membership; do not invent product identities or reasons grounded in missing content.

The versioned numerical/text bundle is 84 MB with a pre-test September 23 snapshot. The measured Apple M4 host reaches first response in 1.14–1.18 seconds from inside a fresh process; warm JSON requests take 2.50 ms median / 3.13 ms p95, with 511 MiB peak process RSS. See [protocol, evidence, actual response fields and limitations](local-serving-findings.md). These original macOS measurements precede the Linux follow-up below; actual cloud resources remain unmeasured.

The subsequent [minimal Debian arm64 check](linux-serving-findings.md) confirms all 200 learned per-item scores/ranks on 1,000 development requests without training/AWS packages. Linux measures 6.90 ms warm p95, 438 MiB peak RSS and 1.94-second median first response inside fresh workers. One fusion array swaps positions 71/72 and 42 explanation responses exceed the strict float tolerance; the strict deployment gate remains failed. No frozen code/model/package was changed to force parity. These local results do not establish Lambda compatibility or performance.

The current [portable-serving-v3 revision](portable-serving-findings.md) resolves the numerical failure in a new bundle. Only the query norm calls a defined reduction; all other core logic and model/scaler/retrieval/runtime/dependency payloads are preserved. The unchanged Linux verifier now passes all original thresholds, and an extra test confirms byte-identical response JSON without the timing field. Raw features and model scores are exact; transformed features stay within the original 1e-6 tolerance. Warm p95 is 6.99 ms and peak RSS 438 MiB. The original failed bundle and final study remain intact.

## AWS demonstration

AWS is an intended final deliverable, after local validation. The core is private S3 storage of a compact artifact/manifest plus authenticated Lambda inference. Use IAM-authenticated SDK invocation initially, so a public gateway and unattended public traffic are unnecessary. Add an HTTP interface only if separately priced and useful.

Cache the artifact after cold initialization. Pin the model version per deployment; verify the downloaded artifact hash. Restrict the execution role to reading the model prefix and writing its bounded log group. Record request status/timing/model version while avoiding raw sessions in logs. A short replay demonstration compares cloud output with local output.

Deploy only for the agreed bounded demo, record evidence and tear down function, roles created for this demo, logs and uploaded project artifacts. Verify deletion and record charges. Keep a local demo and recording for recruiter access.

A one-off SageMaker CPU job is optional if a pre-priced input size, instance/runtime and storage budget fit its $5 envelope. Use a maximum runtime and clean up job-associated storage; do not host a standing SageMaker endpoint. If it does not fit, document local training accurately while still delivering S3/Lambda serving.

## Implementation sequence

Original audit and v1–v4 modeling scripts/reports remain unchanged to preserve hashes. The package in src/retail_recommender/ implements data isolation, behavioral retrieval, causal features, learned ranking, ablations and the separate completed final gate/evaluator. Local packaging, callable inference, resource benchmarks and strict Linux parity are complete for portable-serving-v3. Cloud runtime checks and deployment/teardown under [infra/aws](../infra/aws/README.md) remain separate work. Production latency and cloud cost have not yet been measured or authorized here.

The exact phases, completion criteria and status are in the [project plan](project-plan.md) and [milestone checklist](implementation-roadmap.md).
