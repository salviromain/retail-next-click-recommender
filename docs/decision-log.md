# Project direction and evidence

## December 17, 2026: pivot to retail next-click recommendation

The recall investigation tested structured features and conventional complaint text before AWS spending. Text caught more campaigns on its fresh period but reduced alert precision and average precision, failing the pre-set decision rule. Preserve the experiment and its limitations in [the archive](../archive/recall/README.md).

The YOOCHOOSE audit verified a downloadable clickstream and useful temporal next-click signal. Its item-transition reference reached 55.58% click-weighted Hit@10 and 75.62% candidate recall@100 on the development pilot. These are existing measured references, not a learned-ranker result.

The user authorized restructuring the plan, objectives, baselines and GitHub around recommendation. The active project is therefore retail-next-click-recommender. It retains repository history and private visibility; the old local folder name and ignored local data remain in place.

The core experiment is behavioral retrieval plus learned reranking, measured against both matched-pool ordering and strong behavioral references. The reserved September 24–30 period stays unscored. Static retrieval is fitted before ranker examples to prevent training candidates from already knowing their labels. New model results will use the newly specified common cohort; the old pilot table is not a directly comparable final benchmark.

AWS remains a delivery goal within $15 total: a compact artifact in private S3, authenticated Lambda serving and teardown. An optional bounded SageMaker job must fit its separate envelope. No resources are created by restructuring. No LLM reranker is planned because this clicks file lacks descriptive product content.

Planning documents describe future work. Dataset preparation for the new model experiment, stronger references, learned ranking, final scoring and deployment are not yet implemented. GitHub milestones/issues track those deliverables. Further scope changes must retain the data and budget constraints and identify which evaluation periods have already been inspected.

## Local temporal dataset and baseline milestone

The development-only snapshot, eight explainable behavioral references, fixed-sample validation/stress comparison and real candidate-feature export are complete. See [measured evidence](temporal-baseline-findings.md). Fixed source fusion was selected on validation and stayed strongest on the inspected development stress sample. No learned reranker was fitted, and the reserved period and AWS allowance remain unused.

Freezing retrieval before September exposed substantial catalog freshness limitations: about 30% of validation targets were absent from fitting. Preserve this declared benchmark unchanged. A later rolling catalog/retrieval experiment must use only earlier completed sessions and a separately committed protocol/version; it cannot silently replace these results or consume the reserved final period.

## December 18, 2026: daily retrieval refresh comparison

The separately declared v2 experiment uses 14 daily snapshots, each fitted only on sessions completed strictly before a visit's start-day midnight. All methods/weights and the v1 evaluation query IDs were retained. Full refresh increases fusion recall@200 from 56.67% to 87.56% on validation and 55.28% to 87.91% on development stress. Updating popularity/catalog alone reaches 59.40% / 57.89%, a much smaller gain. [Evidence and limitations](retrieval-refresh-findings.md).

Independent checks reproduce the past-event catalog/support, session membership and example predictions for every snapshot, recompute metrics in SQL, and confirm unchanged v1 evidence and source data. No final period, supervised ranker or AWS service was used. Next regenerate ranker-training features under the same availability rule; do not mix frozen-v1 feature distributions with refreshed serving features. The final release protocol remains to be declared before opening the reserved period.

## December 18, 2026: causal learned-reranking comparison

The v3 protocol and six configurations were committed before fitting. The original 49,999 training queries were regenerated into 9,999,800 candidate rows using nine daily historical snapshots; the 14 existing validation/stress snapshots were reused. No target was inserted into a pool. Optimization omitted 6,363 retrieval-miss groups; all evaluation queries remained in their denominators. Scaling and learner weights used only September 1–9.

Validation selected the 15-leaf, 200-tree LambdaRank model: 63.78% mean-session Hit@10 versus refreshed fusion's 62.33%. The selection/artifact hashes were committed before scoring that learner alone on stress. It reaches 65.33% versus 63.69%, a +1.63-point gain with a descriptive paired 95% interval of +1.42 to +1.84 points. Mean-session MRR improves 3.41%, different-item click Hit@10 improves 2.01 points, and the learner improves Hit@10 on each development date. Candidate recall@200 remains unchanged. [All six configurations and evidence](learned-reranking-findings.md).

Decision: learned ordering adds modest development value, while the full predeclared strong-result rule fails because the gain is below two points. Preserve this finding and the selected learner; keep refreshed fusion available. The 100-tree/15-leaf alternative is effectively tied on validation Hit@10, so a unique advantage for the larger model is not established. Do not expand the grid or switch models using stress results. Feature-family removal ablations and serving tradeoffs need their own recorded follow-up.

Independent verification recomputes all six validation metrics and selected stress metrics in SQL, checks retained training matrix hashes, reproduces selection and a real selected-model prediction, and verifies additive explanations. A SQL identifier quoting error in the verifier was corrected before that check passed; no learner or saved score changed. V1/v2 source/report hashes remain unchanged. The development source contains zero final-period events/targets, and AWS spending remains $0. Final evaluation, local serving parity and AWS deployment are still pending.

## December 18, 2026: retrained feature-family ablation

The user authorized a local feature-family ablation with the final period locked and no AWS spending. The v4 configuration/protocol declared ten fits before training: full reproduction, seven disjoint family removals, fusion-only and joint fusion/transition removal. Every fit reused identical v3 training data, candidate pools, weights, retained training-only scaler columns and fixed LambdaRank parameters. The full fit's exact LightGBM model-text hash matched the original before any ablated fit; all ten model hashes were committed before scoring every variant on both development weeks.

[Measured findings](feature-ablation-findings.md): direct transition ranks/scores provide the clearest conditional input contribution. Removing them loses 0.83 validation / 0.97 later-development Hit@10 points; their simultaneous descriptive bands exclude zero on both periods. The later band is +0.70 to +1.23 points. Jointly removing fusion and transitions loses 1.95 / 1.88 points, with a later band of +1.56 to +2.20. Fusion-only exactly matches fixed fusion's Hit@10/MRR; removing fusion rank alone has a negligible effect. This pattern supports overlap between the fusion summary and its direct source features.

Other single-family effects are small or mixed: prefix/repeat removal hurts validation with a positive band, but its later-week band includes zero. Item-neighbor, session-neighbor, popularity and session-context removal bands include zero on both periods. The experiment does not establish a better replacement model. Losses are conditional, nonadditive effects of removing inputs under a fixed recipe; candidate membership, row order and the fusion tie-break still carry source information. This does not authorize deleting retrieval generators.

Independent checks rehash all matrices and prior evidence, verify actual fitted parameters and absent columns, recompute every variant's metrics with SQL and bootstrap bands separately, and replay a real query per variant/period. The full model reproduces all 123,601 original target ranks and its original paired interval. Top-ten tie-bound sensitivity is small relative to the transition/joint losses. All previous selected artifacts and reports are preserved. Decision: retain the v3 selected model; make no new model choice from these diagnostics. Final evaluation/serving/AWS delivery remain pending, final-period rows remain absent, and AWS spending remains $0.

## December 18, 2026: frozen final temporal evaluation

The user authorized freezing the selected model/protocol and one local final test with no AWS spending. The prospective v5 protocol (commit `15b34fa`) retains the exact v3 model/scaler/all 23 features without refit, specifies 50,000 hash-selected complete final sessions and the same causal daily retrieval policy. Earlier completed final visits may enter later snapshots; ranker weights never fit final labels. This explicitly supersedes the original v1 static-retrieval/refit sketch before data access.

Preflight reproduced all 59,551 development-stress queries, a September 23 retrieval artifact exactly, 100 model predictions and the original paired interval. Release freeze `854fe44` was committed before the exclusive final access ledger. The fixed cohort contains 158,902 prefixes from 50,000 sampled sessions out of 171,680 eligible visits. Seven causal snapshot hashes were committed before the exclusive scoring run. The branch/ledgers were published while the final result was still pending.

[Verified final results](final-evaluation-findings.md): selected LambdaRank mean-session Hit@10 is **64.80% versus 63.19%** fusion, **+1.61 points**, with a descriptive paired 95% interval of **+1.48 to +1.74 points**. This is close to development stress's +1.63 points. Relative mean-session MRR improves 4.11% and different-item click Hit@10 improves 1.94 points; both methods retain recall@200 of 87.05%. Decision: the predeclared directional gain holds, while the two-point strong-result threshold is not met. No model changes follow final inspection.

All six complete prediction dates have positive point gains. The partial September 30 slice has only 161 visits / 519 queries, with -1.01 points and a wide interval of -3.74 to +1.30 points. Complete sampled visits ending before that date retain +1.61 points. The primary result includes the partial date; no sensitivity replaces it. Recommended top-ten catalog coverage decreases slightly from 21,487 to 20,893 unique items, reported as a secondary tradeoff.

Independent verification reconstructs every saved pool/score/target rank, all prefixes and cohort membership, SQL metrics and paired intervals, seven source history/catalog/support checks and seven fixed real-query score replays. All 43 tests pass. Repeated completed open/fit/score and completed-score resume attempts are rejected without changing result/ledger hashes. All prior evidence and the exact selected model remain unchanged. A timing-note clarification in the presentation distinguishes component timers from invocation wall time; frozen evaluation code/results are unchanged. The final period is consumed. Local serving parity, production latency and the bounded AWS demonstration remain pending; AWS spending is $0.

## December 18, 2026: local inference package and benchmarks

The user authorized local packaging and startup/memory/inference benchmarks, with the final test untouched and no AWS deployment. The bundle exports the unchanged selected v3 model/scaler plus the existing pre-test September 23 retrieval snapshot. Inference uses LightGBM text and numerical archives with pickle disabled. The original audited retrieval/feature/transform definitions are extracted directly into a standalone core rather than rewritten; source/data/runtime hashes identify the package.

The initial local serving prototype was preserved in ignored storage. The final engineering version, local-serving-v2, additionally executes verified source directly rather than trusting cached bytecode and cleanly rejects extremely large elapsed-time integers. Model weights, features, retrieval rules and all original experiment outputs remain unchanged; there is no new model choice.

[Verification](local-serving-findings.md) checks all 200 candidates/scores and 23 features on 1,000 deterministic development queries against original exported features and saved development ranks. Maximum score difference is zero. Known, unfamiliar, mixed and maximum-length prefixes are deterministic. Six serving fixture tests bring the suite to 49 passing tests; original scientific freeze/hash checks and the new read-only serving evidence check pass.

The final bundle is 84,175,577 bytes. On Apple M4/16 GiB/macOS arm64/Python 3.12 with two numerical threads, five isolated fresh processes reach first response in 1.138–1.183 seconds inside the worker. Three sequential passes over 1,000 development requests give 2.50 ms median / 3.13 ms p95 including JSON, with 511.17 MiB peak process RSS. No request cache is used. Filesystem caches were not flushed; dependency installation, Linux/container/cloud initialization, downloads, networking and concurrency are unmeasured.

Decision: local serving meets the 100 ms warm engineering target and exact parity requirement. Verify minimal Linux/native dependencies before cloud sizing. A 512 MiB function would have essentially no margin from the local result; 1 GiB is only a future sizing candidate. No final-period artifact was opened, no final score was rerun, and AWS spending remains $0. AWS implementation and deployment are still pending.
