# Step-by-step project plan

Build top-ten next-click recommendations, test learned reranking, and deliver a small AWS inference demonstration within $15 total additional spending. The original choices remain in the hash-frozen [v1 configuration](../config/recommendation-project.json); the current learner run is declared in [learned-reranking.json](../config/learned-reranking.json). Dates are UTC and interval ends are exclusive.

## 1. Verify data and starting references — complete

Download and checksum-verify clicks; audit IDs, timestamps, session lengths, duplicates, repeats and catalog coverage. Run popularity, last-item and transition references on a later week.

Deliverables: [audit](../reports/yoochoose/audit.json), verification, findings and reproducible scripts. Acceptance: valid schema, useful ordered examples, same evaluation rows. Passed: 33,003,944 events, 9,249,729 sessions and 52,739 items. The September 17–23 pilot is now development evidence.

## 2. Build the modeling dataset — complete

Implemented evidence: [temporal dataset and baseline findings](temporal-baseline-findings.md). The separate snapshot contains only pre-final events; complete development queries, fixed evaluation samples and the whole-session training sample are materialized locally.

Create one example per eligible prefix: past clicks are inputs and the immediate next click is the label. Use the [temporal blocks](evaluation-protocol.md#dates-and-what-can-be-fitted). Keep sessions inside their assigned block. Remove exact duplicates; exclude pairs touching ambiguous timestamp blocks without bridging removed events. Retain repeats and unknown targets.

Save split assignments, source/config hashes, counts and exclusions in a new local run directory. Acceptance: no session intersections, strictly later labels, no target/final-length feature, and no final reader reachable from development commands. Start with a seeded sample of complete training sessions capped at 50,000 prefixes and ten million candidate rows; expand only when measured memory/runtime permit.

## 3. Establish stronger retrieval baselines — complete, daily refresh improves coverage

Eight explainable references are fitted/evaluated, and a real candidate-feature export is ready. Fixed fusion wins the frozen-v1 sampled development comparison. Its recall@200 falls below the original stretch target, motivating the separately declared rolling catalog/retrieval refresh. The original frozen run remains unchanged.

Follow-up complete: [daily time-correct refresh](retrieval-refresh-findings.md) raises the same fusion's recall@200 to 87.56% / 87.91%, above the stretch target on these development samples. Keep the frozen run as a control. The supervised experiment uses newly regenerated historical-snapshot features, preserving the original training queries.

Fit candidate generators and static item features using July 19–August 31 only. Recompute popularity, last-item and transitions on the new cohort. Add session-cooccurrence neighbors. Combine transition, neighbor, observed-prefix and popularity candidates into a deterministic union capped at 200. Freeze fusion and truncation before training ranking models.

Measure candidate recall at 100/200, unfamiliar and rare-item coverage, repeats, latency and artifact size. Acceptance: unique candidates, deterministic ties, cold targets retained, no label injection. The original validation recall@200 stretch target of 80% is exceeded by the daily refresh experiment; the frozen-v1 control remains below it.

## 4. Train a local reranker — initial six-model comparison complete

Generate September 1–9 candidates with daily historical snapshots, each fitted only on sessions completed strictly before midnight UTC on the visit's start date. Keep the snapshot fixed for the whole visit. Reuse the verified daily snapshots for validation/stress. One prefix and its candidates is one ranking group. The next item is relevant only if actually retrieved. Record retrieval misses; omit all-zero groups from optimization while including them in end-to-end evaluation denominators.

Fit a regularized pointwise logistic reference, then a small CPU LightGBM LambdaRank model. Limit the first experiment to six declared configurations total, two CPU threads and a fixed seed. Candidate features include historical source scores/ranks and support, similarity to earlier prefix items, repeat/last-item flags, prefix recency and elapsed visit time. Fit preprocessing on training only. Weight sessions so long visits do not dominate.

Deliverables: training manifest, feature definitions, fitted local artifacts and validation table. Acceptance: correct group boundaries, no future feature access, no forced positives, recorded runtime and bounded local memory. The exact six configurations and feature list were committed before fitting in [the v3 protocol](learned-reranking-protocol.md). Ranking dependencies are pinned separately in requirements-ranking.txt. Feature-family removal ablations require a separately recorded follow-up rather than expanding this six-model run after inspection.

That separately declared follow-up is now [complete](feature-ablation-findings.md): ten fixed fits include full reproduction, seven family removals, fusion-only and joint fusion/transition removal. Data, weights, hyperparameters and retrieval are fixed. Direct transitions show the clearest conditional loss on both weeks; no new model is selected from the diagnostics.

## 5. Select and diagnose on development data — initial comparison complete

[Measured evidence](learned-reranking-findings.md): validation selected the 15-leaf, 200-tree LambdaRank model; the committed unchanged artifact improves later development mean-session Hit@10 from 63.69% to 65.33%, with positive MRR/different-item changes. This +1.63-point gain is below the two-point strong-result target. Only the selected v3 learner was scored on stress in that experiment. The separate v4 feature-family ablation reports every predeclared diagnostic model on both already-inspected weeks. Production latency measurement remains pending.

Select the strongest behavioral reference and learned model on September 10–16, primarily by mean-session Hit@10, then mean-session MRR@10, then simplicity. Compare learned ranking with the original ordering of exactly the same pool and with the strongest behavioral reference.

Use the already inspected September 17–23 week for stress checks: short prefixes, repeats, different items, unfamiliar targets, rare products and daily variation. Label it development evidence. Record every attempted configuration; if stress checks change the design, update the development record and pre-final manifest. It never becomes an untouched test again.

Acceptance: a scorecard distinguishes retrieval from ranking gains, includes misses and identifies selected models. A losing reranker does not prevent choosing a better simple method for the demo.

## 6. Freeze and evaluate the final period — complete

The [v5 prospective protocol](final-evaluation-protocol.md) and committed release freeze fixed the exact selected v3 model/scaler/all 23 features, candidate policy, daily refresh schedule, source/config/code hashes, sample and decision rules before final access. No ranker refit occurred. Earlier completed final visits may enter subsequent retrieval snapshots, identically for learner and fusion; future/evaluated visits never enter their own snapshot. This declared sequential policy supersedes the original v1 static-retrieval/refit sketch.

One scoring run evaluated the selected learner and fusion (both named references coincide) on 50,000 predetermined hash-selected complete sessions / 158,902 prefixes from September 24–30. Mean-session Hit@10 rises from 63.19% to 64.80%, **+1.61 points**, with a paired descriptive 95% interval of +1.48 to +1.74 points. MRR improves 4.11% and different-item click Hit@10 improves 1.94 points. The directional gain holds, below the two-point strong-result target. [Full verified findings](final-evaluation-findings.md).

The partial September 30 slice is negative but uncertain (161 visits); complete visits ending before it retain +1.61 points. All misses, daily/prefix/repeat/unseen/support slices and catalog coverage are retained. Independent verification reconstructs every saved rank and checks source histories, prefixes, sampling, metrics/intervals and seven fixed score replays. Completed open/fit/score/resume attempts are rejected, with result/ledger bytes unchanged. The final period is consumed; preserve this release. Local serving is now complete below; AWS delivery remains pending, with spending $0.

## 7. Package local inference — complete locally

[Executed evidence](local-serving-findings.md): unchanged model/scaler, an 84 MB portable bundle with the September 23 pre-test snapshot, and exact parity on all 200 scores across 1,000 development queries. Five isolated fresh workers reach first response in 1.14–1.18 seconds; 3,000 warm sequential calls measure 2.50 ms median / 3.13 ms p95 with 511 MiB peak RSS on the named Apple M4 host. The 100 ms warm local engineering target is met. All 49 fixture tests pass. No final-period data or AWS access occurs in packaging/benchmarking.

Implement a callable interface accepting recent item IDs plus observed elapsed visit time (or timestamps from which to derive it), and returning ranked IDs, behavioral signals, model version and elapsed inference time. The frozen full model requires its elapsed-time input. Handle invalid inputs, unknown items and deterministic fallback. Replay development sessions for serving parity without invented product names or images.

Measure warm p50/p95 latency, initialization, memory and artifact size on named hardware. Warm local p95 below 100 ms at 200 candidates is an engineering target, not a promise. Acceptance: versioned deterministic output, no runtime training, matching offline/online features and repeatable demo.

The [minimal Linux/native-dependency check](linux-serving-findings.md) is now complete: all 200 learned item scores/ranks match on 1,000 development requests, with 6.90 ms warm p95, 438 MiB peak RSS and 1.94-second median fresh-worker first response. Strict fusion-array order/explanation precision still fails; no threshold or frozen model/package was changed. Resolve that gate in separately versioned serving work before deployment. Actual cloud timing remains unmeasured; local results do not establish Lambda latency or a safe cloud memory limit.

That separately versioned [numerical fix is complete](portable-serving-findings.md): only the norm reduction changes, with model/scaler/retrieval bytes preserved and no threshold relaxation. All 1,000 requests pass the original Linux verifier and an exact response-JSON probe. The original macOS candidate order and learned predictions also remain unchanged on the replay. Fifty-seven fixture tests pass. Linux warm p95 is 6.99 ms, median fresh-worker first response 1.93 seconds and peak serving RSS 438 MiB. Current make linux-acceptance succeeds. Cloud work remains unperformed and separately scoped.

## 8. Deliver the AWS demonstration

Store a compact versioned artifact/manifest in private S3. Serve through authenticated Lambda invocation, narrowly scoped permissions, bounded logs and request limits. Reuse artifacts across warm calls. Check local/cloud output parity, cold/warm latency and actual charges. Record a demo and execute teardown.

The core demo gets a $5 envelope and a short usage window. Recheck region-specific rates and artifact size first. A one-off SageMaker CPU training example is optional within another $5 envelope and the same $15 total. Keep it local if the priced run cannot fit. See [architecture](architecture.md) and [cost controls](cost-estimate.md).

## 9. Finish recruiter evidence

Deliver the problem statement, baseline table, retrieval/reranking ablation, final temporal test, uncertainty, model card, architecture, inference contract, latency/cost table and teardown record. Record a short demo so a paid live service need not remain active. Repository visibility stays private until explicitly changed.

A resume line uses actual counts, actual gains and AWS services actually exercised. Never present planned components as completed achievements. See [milestones](implementation-roadmap.md).
