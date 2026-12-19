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

The local portion of issue #9 is implemented in this checkout: [portable package and benchmarks](local-serving-findings.md), exact 200-candidate development parity on 1,000 requests, 3.13 ms warm p95, 511 MiB peak RSS and 49 passing tests. The demonstration uses only a pre-test September 23 snapshot and keeps the final release unchanged. Linux compatibility and AWS implementation are still pending; #9 is not complete and no deployment has occurred.

The [Linux compatibility follow-up](linux-serving-findings.md) now installs only serving dependencies and OpenMP in a digest-pinned local arm64 image. All 200 learned per-item scores/ranks and candidate membership match exactly for the same 1,000 development inputs. Internal fusion positions swap once and explanation floats differ in 42 responses, so strict acceptance remains failed. Linux warm p95 is 6.90 ms and peak RSS 438 MiB under a 1 GiB cap. All 53 fixture tests and evidence integrity checks pass; the strict acceptance command intentionally exits nonzero. Issue #9 remains incomplete; no model change, final-period access, image push or AWS deployment occurred.

The [portable-serving-v3 numerical fix](portable-serving-findings.md) resolves the local strict gate at unchanged thresholds. The same Linux image/verifier passes, response JSON is exact across platforms, and the 1,000 legacy macOS prediction outputs are preserved. Only one norm call changes; model/scaler/retrieval bytes and old evidence remain intact. All 57 fixture tests pass. Local changes are on codex/deterministic-serving; issue #9 still has cloud deliverables pending and no deployment/spending has occurred.
