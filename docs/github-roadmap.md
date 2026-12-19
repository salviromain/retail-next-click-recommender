# GitHub delivery roadmap

The reviewed retail recommender is integrated into the repository's default [main branch](https://github.com/salviromain/retail-next-click-recommender/tree/main). The original experiment and freeze commits are preserved through merge commits.

## Merged deliverables

| PR | Deliverable | Status |
| --- | --- | --- |
| [#11](https://github.com/salviromain/retail-next-click-recommender/pull/11) | Retail next-click project structure and plan | Merged |
| [#12](https://github.com/salviromain/retail-next-click-recommender/pull/12) | Temporal dataset and behavioral baselines | Merged |
| [#14](https://github.com/salviromain/retail-next-click-recommender/pull/14) | Time-correct retrieval refresh | Merged |
| [#15](https://github.com/salviromain/retail-next-click-recommender/pull/15) | Learned reranking | Merged |
| [#16](https://github.com/salviromain/retail-next-click-recommender/pull/16) | Feature-family ablation | Merged |
| [#17](https://github.com/salviromain/retail-next-click-recommender/pull/17) | Frozen one-time final evaluation | Merged |
| [#18](https://github.com/salviromain/retail-next-click-recommender/pull/18) | Model package and Linux serving validation | Merged |

The combined project passes 57 fixture tests and evidence-integrity checks in both the working checkout and a clean tracked-file snapshot without private datasets. The original final-study files and selected weights are preserved. The final test was not reopened or rescored during integration.

The [final study](final-evaluation-findings.md) reports a +1.61-point mean-session Hit@10 gain on 50,000 sampled sessions, below the two-point stretch target. The [local serving package](portable-serving-findings.md) is 84 MB and passes Linux/macOS parity on 1,000 development requests, with 1.93-second median startup, 6.99 ms warm p95 and 438 MiB peak RSS.

## Remaining delivery work

- [#9: bounded S3/Lambda demonstration](https://github.com/salviromain/retail-next-click-recommender/issues/9): [ZIP deployment/teardown preparation](aws-demo-plan.md), target-runtime validation and the sub-$5 estimate are complete. Actual deployment, cloud measurements, charges and deletion evidence remain pending.
- [#10: recruiter deliverables](https://github.com/salviromain/retail-next-click-recommender/issues/10): finish the model card, final portfolio presentation and recorded demo.

The total additional AWS budget remains $15, with $0 spent. Workflows remain manually triggered; merging does not deploy infrastructure or start scheduled training. Private model artifacts and individual shopping sequences stay out of Git.
