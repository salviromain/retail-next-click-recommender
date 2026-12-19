# Milestones, objectives and recruiter evidence

The goal is a defensible retail recommendation experiment and a bounded AWS serving demonstration. Difficulty is measured by evidence, not the number of services or model names.

| Milestone | Objective | Completion evidence | Status |
| --- | --- | --- | --- |
| 0. Data feasibility | Verify enough ordered shopping behavior | Hashes, full audit, temporal pilot, exclusions | Complete |
| 1. Project structure | Make task, evaluation, budget and work sequence clear | Active docs, fixed configuration, GitHub structure | Implemented; draft PR stack under review |
| 2. Modeling dataset | Build leakage-controlled prefix/next-click examples | Split manifest, count checks, development-only snapshot | Complete |
| 3. Strong retrieval | Retrieve useful candidates and establish references | Eight references plus same-cohort causal refresh comparison | Complete; daily refresh materially improves coverage |
| 4. Learned ranking | Test whether ordering improves using the same pool | Logistic/LightGBM comparisons, retrained feature-family ablation, runtime | Complete; selected v3 model retained |
| 5. Final evaluation | Test selected models once on later sessions | Committed freeze, final table, intervals, daily/slice analysis | Complete; +1.61-point gain, below two-point target |
| 6. Local serving | Match offline behavior in a callable interface | Contract, deterministic replay, size/memory/latency | Complete locally; exact development parity, 3.13 ms warm p95 |
| 7. AWS demonstration | Exercise reproducible model serving under budget | Private S3 + authenticated Lambda, parity, charges, teardown | Pending; local strict Linux gate now passes, no cloud deployment |
| 8. Portfolio finish | Explain what worked, what failed and why | Model card, concise report, architecture, recorded demo | Planned |

## What would be attractive

Development evidence: [frozen baselines](temporal-baseline-findings.md), [daily refresh comparison](retrieval-refresh-findings.md) and [causal learned reranking](learned-reranking-findings.md). Refresh improves coverage substantially; supervised ordering adds +1.63 mean-session Hit@10 points on development stress. Training features were regenerated from nine historical snapshots. Those studies excluded final data and used no AWS.

The [feature-family ablation](feature-ablation-findings.md) is also complete: ten predeclared fits, exact full-model reproduction, all variants on both development weeks, paired/simultaneous intervals and independent replay. Transitions give the clearest conditional contribution; smaller changes in other families do not establish a replacement model. Retrieval and the selected v3 model remain unchanged.

The [frozen final test](final-evaluation-findings.md) now shows +1.61 mean-session Hit@10 points over fusion on 50,000 sampled visits, with a descriptive paired 95% interval of +1.48 to +1.74 points, better MRR and better different-item Hit@10. Both required references coincide with fusion. This confirms a modest directional gain while falling short of the aspirational two-point criterion. It is a sampled, sequentially refreshed temporal evaluation; ranker weights were unchanged and earlier completed final visits could enter later retrieval snapshots as predeclared. AWS spending remains $0.

The most useful evidence is a table separating candidate coverage from ranking, a clear later-period test, honest unfamiliar/rare-item failures, feature ablations, and measured serving cost/latency. A recorded AWS inference and teardown demonstrates practical delivery without ongoing hosting expense.

The [local serving milestone](local-serving-findings.md) now adds exact all-candidate parity on 1,000 development requests and an 84 MB portable bundle. On the measured Apple M4, first response is 1.14–1.18 seconds inside a fresh worker, warm p95 is 3.13 ms and peak process memory is 511 MiB. These are local measurements; Linux/cloud delivery and charges remain unmeasured.

The [minimal Linux follow-up](linux-serving-findings.md) confirms exact learned item ranks/scores and 200-candidate membership on the same replay. Linux warm p95 is 6.90 ms, peak RSS 438 MiB and median fresh-worker first response 1.94 seconds under a local 1 GiB limit. Two fusion positions swap in one query and explanation floats differ slightly in 42 responses, leaving the predeclared strict acceptance gate failed. The model/package remain unchanged; no cloud delivery or charges exist.

The [portable numerical fix](portable-serving-findings.md) now passes that same gate with the same thresholds and Linux image. Candidate order, per-item scores/ranks and full response JSON excluding timing match on all 1,000 development inputs. Model/scaler/retrieval bytes are unchanged; differences in explanation values versus the old arithmetic are disclosed. All 57 fixture tests pass. Current Linux warm p95 is 6.99 ms with 438 MiB peak RSS. Final data and AWS remain untouched.

Preserve the model selected before final access and explain its measured tradeoffs. Do not substitute another model after final inspection or imply that the offline next-click gain increased retail sales.

## Relationship to the portfolio

The Chicago Civic Assistant demonstrates grounded question answering, SQL generation and document retrieval. This project develops ranking learned from interaction logs, candidate generation, time-based evaluation and model serving. Shared engineering habits strengthen the portfolio; the learning target and evidence differ.

Connect the business explanation to retail product discovery and the user's retail experience. Do not claim the dataset came from a named retailer or from the user's employer.

## Honest resume wording

Today: “Audited 33 million retail clicks and built a time-correct retrieval/reranking pipeline; the frozen model improved mean-session Hit@10 by 1.61 points over strong fusion on a predeclared 50,000-session final temporal test.” Keep the sampled temporal-evaluation context and do not imply AWS deployment has happened.

After completion: replace placeholders only with measured values — “Built a session-based recommender with [actual final gain] over [selected reference], served through [AWS services actually used] at [measured latency/cost].” Do not publish the bracketed template as an achievement.

## Working order

Finish one milestone before expanding scope. Keep each experiment in a new run directory with source/config/code hashes. Final evaluation is complete and guarded against repeats; local packaging/parity/benchmarking and minimal Linux tests use only pre-test development data. The numerical-portability gate now passes in a separate engineering version. Any bounded AWS demonstration still requires its own concrete cost/runtime/deployment work and authorization. Read the [step-by-step plan](project-plan.md) for concrete acceptance criteria.

The [GitHub backlog](github-roadmap.md) links each next deliverable and its acceptance criteria.
