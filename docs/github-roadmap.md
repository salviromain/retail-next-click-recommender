# GitHub delivery backlog

The repository is [retail-next-click-recommender](https://github.com/salviromain/retail-next-click-recommender). These issues turn the plan into reviewable deliverables. Work in order; each issue includes acceptance criteria. No issue authorizes spending beyond the total $15 allowance or consuming final labels during development.

1. [Build temporal next-click examples and protect the reserved final period](https://github.com/salviromain/retail-next-click-recommender/issues/5)
2. [Implement strong behavioral retrieval baselines and a shared candidate pool](https://github.com/salviromain/retail-next-click-recommender/issues/6)
3. [Test learned reranking against the same candidates and strongest baseline](https://github.com/salviromain/retail-next-click-recommender/issues/7)
4. [Freeze selected artifacts and run the reserved final evaluation once](https://github.com/salviromain/retail-next-click-recommender/issues/8)
5. [Package inference and deliver a bounded S3/Lambda demonstration](https://github.com/salviromain/retail-next-click-recommender/issues/9)
6. [Finish the model card, experiment report and recruiter demo](https://github.com/salviromain/retail-next-click-recommender/issues/10)

The temporal dataset and eight-reference benchmark are implemented locally, with a real training candidate-feature export. See [findings](temporal-baseline-findings.md). The subsequent refresh, learned-ranking, ablation and prospective final evaluation are also complete. Local serving is now complete below; AWS delivery remains pending and spending is $0. Final data were excluded from the earlier development studies and consumed only by the separate v5 release.

The implementation is in [draft PR #12](https://github.com/salviromain/retail-next-click-recommender/pull/12). The next candidate-coverage investigation is tracked in [issue #13](https://github.com/salviromain/retail-next-click-recommender/issues/13), with an explicit requirement to keep final data excluded and preserve the completed v1 benchmark.

The issue #13 experiment is implemented and [verified](retrieval-refresh-findings.md): daily full refresh lifts recall@200 to 87.56% / 87.91% on the same development rows. The issue #7 primary comparison has [verified learned-reranking evidence](learned-reranking-findings.md): causal features regenerated, six learners fitted, selected learner frozen before stress, and +1.63-point development Hit@10 improvement. Its two-point strong-result target is not met. The separately declared feature-family ablation is complete below; keep #7 open pending review. Final data were still excluded at those milestones.

The learned comparison is in [draft PR #15](https://github.com/salviromain/retail-next-click-recommender/pull/15), stacked on the [retrieval refresh draft PR #14](https://github.com/salviromain/retail-next-click-recommender/pull/14). No PR in this stack has been merged by this experiment.

The [v4 feature-family ablation](feature-ablation-findings.md) completes the remaining diagnostic acceptance of #7: ten declared fits, exact reproduction, all variants on both development weeks, source/parameter/feature checks, paired simultaneous bands and real-query replay. Transitions provide the clearest conditional contribution; no replacement model is selected. Serving work remains in #9.

The ablation is in [draft PR #16](https://github.com/salviromain/retail-next-click-recommender/pull/16), stacked on #15. Issue #7 records all experimental acceptance items as implemented and remains open pending review; no PR was merged.

Issue #8 now has a [completed, independently verified v5 final test](final-evaluation-findings.md): exact selected model/scaler, committed freeze before access, 50,000 hash-selected visits / 158,902 prefixes, causal daily retrieval, one scoring run and repeat guards. The gain is +1.61 points with a descriptive paired 95% interval of +1.48 to +1.74; it holds directionally while missing the two-point target. All 43 local tests pass. The final period is consumed; preserve the release while moving to local serving parity and the bounded AWS demonstration.

The final release is in [draft PR #17](https://github.com/salviromain/retail-next-click-recommender/pull/17), stacked on #16. Issue #8 records verified completion and remains open pending review. The prospective freeze is preserved in commit `854fe44`; no PR was merged and no AWS resource was created.

The local portion of issue #9 is complete: [versioned model package, Linux validation and benchmarks](portable-serving-findings.md). The 84 MB package passes Linux/macOS parity on 1,000 development requests, with 57 passing tests, 1.93-second median startup, 6.99 ms warm p95 and 438 MiB peak RSS. Selected model weights and final-study evidence are preserved. AWS delivery remains pending, so issue #9 stays open; spending remains $0.

The serving work is pushed to GitHub in [draft PR #18](https://github.com/salviromain/retail-next-click-recommender/pull/18), stacked on #17. The package, Linux validation and current serving branches are published; no PR has been merged into main.
