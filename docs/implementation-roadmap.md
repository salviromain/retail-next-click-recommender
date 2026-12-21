# Milestones, objectives and recruiter evidence

The goal is a defensible retail recommendation experiment and a bounded AWS serving demonstration. Difficulty is measured by evidence, not the number of services or model names.

| Milestone | Objective | Completion evidence | Status |
| --- | --- | --- | --- |
| 0. Data feasibility | Verify enough ordered shopping behavior | Hashes, full audit, temporal pilot, exclusions | Complete |
| 1. Project structure | Make task, evaluation, budget and work sequence clear | Active docs, fixed configuration, GitHub structure | Complete; reviewed PR stack merged into main |
| 2. Modeling dataset | Build leakage-controlled prefix/next-click examples | Split manifest, count checks, development-only snapshot | Complete |
| 3. Strong retrieval | Retrieve useful candidates and establish references | Eight references plus same-cohort causal refresh comparison | Complete; daily refresh materially improves coverage |
| 4. Learned ranking | Test whether ordering improves using the same pool | Logistic/LightGBM comparisons, retrained feature-family ablation, runtime | Complete; selected v3 model retained |
| 5. Final evaluation | Test selected models once on later sessions | Committed freeze, final table, intervals, daily/slice analysis | Complete; +1.61-point gain, below two-point target |
| 6. Local serving | Match offline behavior in a callable interface | Contract, deterministic replay, size/memory/latency | Complete; Linux parity verified, 6.99 ms warm p95 |
| 7. AWS demonstration | Exercise reproducible model serving under budget | Private S3 and authenticated Lambda, replay, timing and teardown | 20/20 responses matched and teardown verified. [AWS results](aws-demo-results.md) |
| 8. Portfolio finish | Explain what worked, what failed and why | Model card, concise report, architecture, recorded demo | Planned |

## What would be attractive

Development evidence: [frozen baselines](temporal-baseline-findings.md), [daily refresh comparison](retrieval-refresh-findings.md) and [causal learned reranking](learned-reranking-findings.md). Refresh improves coverage substantially; supervised ordering adds +1.63 mean-session Hit@10 points on development stress. Training features were regenerated from nine historical snapshots. Those studies excluded final data and used no AWS.

The [feature-family ablation](feature-ablation-findings.md) is also complete: ten predeclared fits, exact full-model reproduction, all variants on both development weeks, paired/simultaneous intervals and independent replay. Transitions give the clearest conditional contribution; smaller changes in other families do not establish a replacement model. Retrieval and the selected v3 model remain unchanged.

The [frozen final test](final-evaluation-findings.md) now shows +1.61 mean-session Hit@10 points over fusion on 50,000 sampled visits, with a descriptive paired 95% interval of +1.48 to +1.74 points, better MRR and better different-item Hit@10. Both required references coincide with fusion. This confirms a modest directional gain while falling short of the aspirational two-point criterion. It is a sampled, sequentially refreshed temporal evaluation; ranker weights were unchanged and earlier completed final visits could enter later retrieval snapshots as predeclared.

The portfolio evidence includes candidate coverage, feature ablations, later-period ranking performance and measured cloud replay timing. The AWS report documents the runtime crash, the fix and independent cleanup checks. [AWS results](aws-demo-results.md)

The 84 MB package matched 1,000 development requests across Linux and macOS. Local Linux startup took a median of 1.93 seconds, warm p95 was 6.99 ms and peak RSS was 438 MiB. [Local serving](portable-serving-findings.md)

Preserve the model selected before final access and explain its measured tradeoffs. Do not substitute another model after final inspection or imply that the offline next-click gain increased retail sales.

## Relationship to the portfolio

The Chicago Civic Assistant demonstrates grounded question answering, SQL generation and document retrieval. This project develops ranking learned from interaction logs, candidate generation, time-based evaluation and model serving. Shared engineering habits strengthen the portfolio; the learning target and evidence differ.

Connect the business explanation to retail product discovery and the user's retail experience. Do not claim the dataset came from a named retailer or from the user's employer.

## Honest resume wording

“Audited 33 million retail clicks and built a session-based retrieval and reranking pipeline. The frozen model improved mean-session Hit@10 by 1.61 points over fusion on a 50,000-session temporal test.”

“Served the frozen recommender through private S3 and AWS Lambda, matched 20/20 development responses and verified deletion of the demo resources.”

## Working order

Finish one milestone before expanding scope. Keep each experiment in a new run directory with source/config/code hashes. Final evaluation is complete and guarded against repeats; local packaging/parity/benchmarking and minimal Linux tests use only pre-test development data. Local Linux validation is complete. Any bounded AWS demonstration still requires its own concrete cost/runtime/deployment work and authorization. Read the [step-by-step plan](project-plan.md) for concrete acceptance criteria.

The AWS runbook provides offline-by-default deployment, replay and teardown, with a 100-attempt journal and a quote based on actual ZIP sizes. The bootstrap check matches all 1,000 local development responses. [AWS runbook](aws-demo-plan.md)

The [GitHub backlog](github-roadmap.md) links each next deliverable and its acceptance criteria.
