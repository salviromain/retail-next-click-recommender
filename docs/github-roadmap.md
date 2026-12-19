# GitHub delivery backlog

The repository is [retail-next-click-recommender](https://github.com/salviromain/retail-next-click-recommender). These issues turn the plan into reviewable deliverables. Work in order; each issue includes acceptance criteria. No issue authorizes spending beyond the total $15 allowance or consuming final labels during development.

1. [Build temporal next-click examples and protect the reserved final period](https://github.com/salviromain/retail-next-click-recommender/issues/5)
2. [Implement strong behavioral retrieval baselines and a shared candidate pool](https://github.com/salviromain/retail-next-click-recommender/issues/6)
3. [Test learned reranking against the same candidates and strongest baseline](https://github.com/salviromain/retail-next-click-recommender/issues/7)
4. [Freeze selected artifacts and run the reserved final evaluation once](https://github.com/salviromain/retail-next-click-recommender/issues/8)
5. [Package inference and deliver a bounded S3/Lambda demonstration](https://github.com/salviromain/retail-next-click-recommender/issues/9)
6. [Finish the model card, experiment report and recruiter demo](https://github.com/salviromain/retail-next-click-recommender/issues/10)

The temporal dataset and eight-reference benchmark are implemented locally, with a real training candidate-feature export. See [findings](temporal-baseline-findings.md). The subsequent refresh and learned-ranking comparisons are also complete; final evaluation and deployment remain pending. No final data or AWS resources were used.

The implementation is in [draft PR #12](https://github.com/salviromain/retail-next-click-recommender/pull/12). The next candidate-coverage investigation is tracked in [issue #13](https://github.com/salviromain/retail-next-click-recommender/issues/13), with an explicit requirement to keep final data excluded and preserve the completed v1 benchmark.

The issue #13 experiment is implemented and [verified](retrieval-refresh-findings.md): daily full refresh lifts recall@200 to 87.56% / 87.91% on the same development rows. The issue #7 primary comparison now has [verified learned-reranking evidence](learned-reranking-findings.md): causal features regenerated, six learners fitted, selected learner frozen before stress, and +1.63-point development Hit@10 improvement. Its two-point strong-result target is not met. The separately declared feature-family ablation is complete below; keep #7 open pending review. The final period and AWS allowance remain unused.

The learned comparison is in [draft PR #15](https://github.com/salviromain/retail-next-click-recommender/pull/15), stacked on the [retrieval refresh draft PR #14](https://github.com/salviromain/retail-next-click-recommender/pull/14). No PR in this stack has been merged by this experiment.

The [v4 feature-family ablation](feature-ablation-findings.md) completes the remaining diagnostic acceptance of #7: ten declared fits, exact reproduction of the selected model, all variants on both development weeks, source/parameter/feature checks, paired simultaneous bands and real-query replay. Transitions provide the clearest conditional contribution; no replacement model is selected. Local checks now include 34 active tests. Final release freeze and serving work remain in #8 and #9.

The ablation is in [draft PR #16](https://github.com/salviromain/retail-next-click-recommender/pull/16), stacked on #15. Issue #7 records all experimental acceptance items as implemented and remains open pending review; no PR was merged.
