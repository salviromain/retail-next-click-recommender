# Milestones, objectives and recruiter evidence

The goal is a defensible retail recommendation experiment and a bounded AWS serving demonstration. Difficulty is measured by evidence, not the number of services or model names.

| Milestone | Objective | Completion evidence | Status |
| --- | --- | --- | --- |
| 0. Data feasibility | Verify enough ordered shopping behavior | Hashes, full audit, temporal pilot, exclusions | Complete |
| 1. Project structure | Make task, evaluation, budget and work sequence clear | Active docs, fixed configuration, GitHub structure | Implemented; draft PR stack under review |
| 2. Modeling dataset | Build leakage-controlled prefix/next-click examples | Split manifest, count checks, development-only snapshot | Complete |
| 3. Strong retrieval | Retrieve useful candidates and establish references | Eight references plus same-cohort causal refresh comparison | Complete; daily refresh materially improves coverage |
| 4. Learned ranking | Test whether ordering improves using the same pool | Logistic/LightGBM comparisons, retrained feature-family ablation, runtime | Development comparisons complete; final selection/release freeze remains separate |
| 5. Final evaluation | Test selected models once on later sessions | Committed freeze, final table, intervals, daily/slice analysis | Reserved |
| 6. Local serving | Match offline behavior in a callable interface | Contract, deterministic replay, size/memory/latency | Planned |
| 7. AWS demonstration | Exercise reproducible model serving under budget | Private S3 + authenticated Lambda, parity, charges, teardown | Planned |
| 8. Portfolio finish | Explain what worked, what failed and why | Model card, concise report, architecture, recorded demo | Planned |

## What would be attractive

Current evidence: [frozen baselines](temporal-baseline-findings.md), [daily refresh comparison](retrieval-refresh-findings.md) and [causal learned reranking](learned-reranking-findings.md). Refresh improves coverage substantially; supervised ordering adds +1.63 mean-session Hit@10 points on development stress, with better MRR and different-item Hit@10. Training features were regenerated from nine historical snapshots. No final period or AWS resources were used.

The [feature-family ablation](feature-ablation-findings.md) is also complete: ten predeclared fits, exact full-model reproduction, all variants on both development weeks, paired/simultaneous intervals and independent replay. Transitions give the clearest conditional contribution; smaller changes in other families do not establish a replacement model. Retrieval and the selected v3 model remain unchanged.

A strong outcome would show an actual final-period reranking gain over both the matched candidate order and the strongest behavioral reference. Our aspirational criterion is at least two absolute mean-session Hit@10 points with limited secondary-metric loss and a positive descriptive paired interval. The current development gain is positive but below that threshold; no final result is established.

The most useful evidence is a table separating candidate coverage from ranking, a clear later-period test, honest unfamiliar/rare-item failures, feature ablations, and measured serving cost/latency. A recorded AWS inference and teardown demonstrates practical delivery without ongoing hosting expense.

A sound result may select transitions or neighbors over the learned ranker. Explain the tradeoff and serve the selected model. Do not hide failed experiments or imply that an offline next-click gain increased retail sales.

## Relationship to the portfolio

The Chicago Civic Assistant demonstrates grounded question answering, SQL generation and document retrieval. This project develops ranking learned from interaction logs, candidate generation, time-based evaluation and model serving. Shared engineering habits strengthen the portfolio; the learning target and evidence differ.

Connect the business explanation to retail product discovery and the user's retail experience. Do not claim the dataset came from a named retailer or from the user's employer.

## Honest resume wording

Today: “Audited 33 million retail clicks and built a time-correct retrieval/reranking pipeline; learned ordering improved mean-session Hit@10 by 1.63 points over refreshed fusion on a later development cohort.” Keep the development qualifier and do not imply AWS deployment has happened.

After completion: replace placeholders only with measured values — “Built a session-based recommender with [actual final gain] over [selected reference], served through [AWS services actually used] at [measured latency/cost].” Do not publish the bracketed template as an achievement.

## Working order

Finish one milestone before expanding scope. Keep each experiment in a new run directory with source/config/code hashes. Update GitHub issues with actual completion evidence; leave final evaluation locked until model choices are frozen. Read the [step-by-step plan](project-plan.md) for concrete acceptance criteria.

The [GitHub backlog](github-roadmap.md) links each next deliverable and its acceptance criteria.
