# The project in plain English

We are building a retail recommendation system. If a shopper has viewed products A, B and C, it returns ten products they might view next. Recorded shopping sessions let us check whether the real next click appears in that list.

## What each part does

**Retrieval** finds up to 200 candidates from tens of thousands of products. It uses earlier visits to learn which products follow one another, which occur together, and which are popular. Previously viewed items remain eligible because shoppers revisit products.

**Reranking** sorts those candidates. A learned model combines transition strength, relationships to earlier clicks, retrieval ranks, and whether the shopper already viewed a candidate. It sees only the visit up to prediction time.

**Evaluation** hides the next click, requests recommendations, and checks them against the recorded item. We train on earlier visits and evaluate on later ones. We also measure missing candidates: no reranker can recover a product retrieval never supplied.

**AWS serving** makes the selected model callable. A small authenticated request sends recent IDs. Lambda loads a versioned artifact from S3 and returns ranked IDs. We measure actual latency and cost, record a demo, and tear it down. The local version remains usable.

## Why test this?

We verified 33 million clicks across 9.25 million sessions. A simple transition method put the next item in its top ten on 55.58% of pilot examples and among 100 candidates on 75.62%. This provides real behavior and a strong reference to beat.

The pilot establishes feasibility. The later experiments measure retrieval freshness and learned ordering separately. Final evaluation and local serving are now complete; AWS deployment remains pending.

The subsequent [time-correct daily refresh test](retrieval-refresh-findings.md) finds the next item among 200 candidates on roughly 88% of the same development examples, up from about 55–57% with stale history. Refreshing the behavioral relationships helps much more than updating popularity alone.

The [learned-reranking experiment](learned-reranking-findings.md) then sorts exactly those same candidates. On the later development week, the actual next product appears in the top ten for **65.33% versus 63.69%** of queries when visits receive equal weight. The improvement is **1.63 percentage points**, with better placement near the top and more hits on different products. This is useful but modest: it falls short of our two-point strong-result target. The final week was excluded from those development studies.

We also [retrained models with groups of inputs removed](feature-ablation-findings.md). Knowing which products tend to follow the current product gives the clearest extra value: removing those signals lowers the later score by about one point. Training on the combined retrieval position alone gives no improvement over the original fusion order. Other inputs overlap, so a small removal effect does not mean we can safely delete their retrieval source. The original selected model stays in place.

We then froze that exact model, its preprocessing and the evaluation rules before opening the [final test](final-evaluation-findings.md). On 50,000 sampled complete visits, it reaches **64.80% versus 63.19%**, a **1.61-point gain**. The gain holds at about the development magnitude, with better ranking position and different-product predictions; it remains below our two-point stretch target. Excluding the partial last date leaves the overall gain essentially unchanged. The final week has now been used once, and AWS spending remains $0.

We have also [packaged the unchanged model for local requests](local-serving-findings.md). The package uses a pre-test snapshot and reproduces all 200 scores exactly on 1,000 development examples. On the measured laptop, the first response takes about 1.16 seconds in a fresh process; subsequent requests usually take a few milliseconds. The bundle is 84 MB and peak process memory is about 511 MiB. The final test was not used again.

The [fresh Linux test](linux-serving-findings.md) now gives identical final item rankings and per-product model scores for all those examples. Linux takes about 1.94 seconds for a fresh-worker first response and 6.90 ms at warm p95, with 438 MiB peak memory. A small internal ordering/rounding difference still fails our stronger exact-details check, so deployment stays pending. The model and original results are unchanged, and no AWS resources were used.

We then [fixed the numerical calculation in a separate serving version](portable-serving-findings.md). The same strict Linux checks now pass without changing thresholds or model weights. Recommendations and explanation numbers match exactly between macOS and Linux; the original macOS predictions are also preserved on the 1,000-request replay. Current warm p95 is about 7 ms. The original failed test and final-study evidence remain intact. This completes local portability work; no AWS deployment has happened.

## What success looks like

A reproducible comparison shows whether learned ranking beats strong behavioral references on later visits. A bounded AWS demonstration shows that the selected system can serve requests. If a simpler method wins, we select it and explain the result.

For recruiters this adds behavioral modeling, candidate generation, ranking and model serving to the Text-to-SQL/RAG skills in the Chicago Civic Assistant. It connects directly to retail product discovery. Offline results do not prove revenue or live click-through gains.

## Budget

The total additional AWS allowance is **$15**, not $15 per month. Local experiments cost $0 in AWS. The core demo gets a $5 envelope, an optional bounded SageMaker example gets at most another $5, and $5 remains reserve. These are allocations, not guaranteed bills. Check current rates and model size before deployment.

Read the [step-by-step plan](project-plan.md) and [baselines](baselines.md).
