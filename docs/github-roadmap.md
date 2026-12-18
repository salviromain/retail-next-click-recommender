# GitHub delivery backlog

The repository is [retail-next-click-recommender](https://github.com/salviromain/retail-next-click-recommender). These issues turn the plan into reviewable deliverables. Work in order; each issue includes acceptance criteria. No issue authorizes spending beyond the total $15 allowance or consuming final labels during development.

1. [Build temporal next-click examples and protect the reserved final period](https://github.com/salviromain/retail-next-click-recommender/issues/5)
2. [Implement strong behavioral retrieval baselines and a shared candidate pool](https://github.com/salviromain/retail-next-click-recommender/issues/6)
3. [Test learned reranking against the same candidates and strongest baseline](https://github.com/salviromain/retail-next-click-recommender/issues/7)
4. [Freeze selected artifacts and run the reserved final evaluation once](https://github.com/salviromain/retail-next-click-recommender/issues/8)
5. [Package inference and deliver a bounded S3/Lambda demonstration](https://github.com/salviromain/retail-next-click-recommender/issues/9)
6. [Finish the model card, experiment report and recruiter demo](https://github.com/salviromain/retail-next-click-recommender/issues/10)

The temporal dataset and eight-reference benchmark are implemented locally, with a real training candidate-feature export. See [findings](temporal-baseline-findings.md). Learned ranking, final evaluation and deployment remain pending. The observed frozen-catalog coverage limit warrants a separately versioned time-correct refresh experiment before broad ranker tuning. No final data or AWS resources were used.

The implementation is in [draft PR #12](https://github.com/salviromain/retail-next-click-recommender/pull/12). The next candidate-coverage investigation is tracked in [issue #13](https://github.com/salviromain/retail-next-click-recommender/issues/13), with an explicit requirement to keep final data excluded and preserve the completed v1 benchmark.
