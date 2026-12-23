# Model card for the retail next-click recommender

The model recommends up to ten product IDs from the clicks already observed in a shopping visit. It uses the order of those clicks and the time since the first click. Product IDs are anonymous, and the ranking scores express relative preference within the candidate list.

## Model and data

| Item | Description |
| --- | --- |
| Model | Frozen v3 LightGBM LambdaRank, 200 trees, up to 15 leaves per tree, 23 input features |
| Data | YOOCHOOSE 2014 retail click logs. The audit verified about 33 million clicks across 9.25 million sessions. |
| Retrieval | Up to 200 candidates from historical transitions, item and session neighbors, popularity and products already viewed |
| Training | September 1–9, 2014 UTC. The feature scaler and ranker were frozen before final evaluation. |
| Serving version | `frozen-lambdarank-v3-sep23-portable-v3` with a retrieval snapshot cut off before September 23, 2014 UTC |
| Inference input | 1–256 ordered positive item IDs and `elapsed_seconds`. The first click uses zero elapsed seconds. `top_k` defaults to 10. |
| Inference output | Ranked item IDs, model identity, scores and retrieval signals, including whether the item was already viewed |

## Results

The frozen comparison used 50,000 sampled complete sessions and 158,902 eligible predictions from September 24–30, 2014 UTC. It compared the learner with a fixed fusion order on the same candidate sets. Each visit's retrieval snapshot used sessions completed before its daily cutoff. Under the predeclared policy, an earlier completed visit could inform a later day's retrieval snapshot. Ranker weights and preprocessing stayed frozen throughout.

| Final metric | Fixed fusion | LambdaRank |
| --- | ---: | ---: |
| Mean-session Hit@10 | 63.19% | **64.80%** |
| Mean-session MRR@10 | 0.3570 | **0.3717** |
| Different-item click Hit@10 | 51.60% | **53.54%** |
| Candidate recall@200 | 87.05% | 87.05% |

Mean-session Hit@10 averages hits within each visit and then weights visits equally. The **+1.61 percentage-point gain** had a descriptive paired 95% interval of **+1.48 to +1.74 points** and fell below the two-point stretch goal. In a separate development ablation, removing direct transition features reduced later-development Hit@10 by 0.97 points. [Final evaluation](final-evaluation-findings.md) · [Development ablation](feature-ablation-findings.md)

### Click-gap experiment (development only)

A local follow-up tested the gap between the two latest observed clicks, the median gap across the observed click sequence, and both together. Each variant reused the current model's training queries, ranking settings and candidate lists. Each evaluation window contained 20,000 sessions. Gaps were computed only from clicks already observed at prediction time.

| Features added | Validation Hit@10 | Later development Hit@10 |
| --- | ---: | ---: |
| Current model | 63.78% | 65.33% |
| Last click gap | 63.80% | 65.40% |
| Median click gap | 63.81% | 65.44% |
| Both gaps | 63.79% | 65.37% |

These are mean-session Hit@10 scores. Median gap had the largest later-development gain at +0.11 percentage points, with a simultaneous paired 95% interval of +0.02 to +0.20 points across the three feature comparisons. Its validation interval included zero. On later-development queries with at least two observed clicks, median gap scored 64.11%, compared with 64.14% for the current model. Candidate coverage was identical for all variants.

The earlier development windows were reused for this exploratory comparison. The frozen v3 model remains the serving model. The final test was untouched, and the experiment ran locally with zero AWS spend.

### Ordered two-click transitions (development only)

A local experiment estimated what typically follows the last two items in order. Each daily lookup used only sessions completed before its cutoff. For reranking, the experimental model added the ordered pair's candidate rank and conditional frequency while reusing the same 200 candidates and evaluation queries as the current model.

| Mean-session Hit@10 | Current model | With ordered two-click features | Gain |
| --- | ---: | ---: | ---: |
| Validation | 63.78% | 63.90% | +0.11 percentage points |
| Later development | 65.33% | 65.45% | +0.12 percentage points |

Each development window contained 20,000 sessions. The descriptive paired 95% intervals were +0.02 to +0.20 points on validation and +0.04 to +0.21 points on later development. These windows had been used in earlier experiments.

A separate retrieval test used new candidates from the ordered lookup to replace up to 20 items from the bottom of the fusion list. It recovered 4 targets and displaced 7 on validation, then recovered 3 and displaced 5 on later development. Recall@200 fell slightly in both windows.

The frozen v3 model remains the serving model. This experiment left the final test untouched and used no AWS resources.

### Recent item momentum (development only)

A local retrieval experiment compared items whose click share rose yesterday against items ranked by yesterday's raw click count. Momentum used the most recent complete UTC day and the seven days ending at the same snapshot cutoff. Only sessions completed before the cutoff contributed clicks.

| Candidate recall@200 | Validation | Later development |
| --- | ---: | ---: |
| Current retrieval | 87.56% | 87.91% |
| Add recent item momentum | 87.75% | 88.10% |
| Add yesterday's most-clicked items | 87.86% | 88.24% |

Each window contained 20,000 sessions. Both experimental variants replaced up to 20 items at the bottom of the existing list with new candidates. Yesterday's raw popularity also led at the five-slot budget. This comparison measured candidate coverage. The final test and serving model stayed untouched, and the experiment used no AWS resources.

### Yesterday's popularity and Hit@10 (development only)

A follow-up retained the 200-candidate limit and replaced up to 20 items from the tail of each candidate list with yesterday's most-clicked items. It compared the frozen ranker on these pools with a local ranker refit on similarly regenerated training pools. The local refit also received yesterday's popularity rank as a feature.

| Mean-session Hit@10 | Validation | Later development |
| --- | ---: | ---: |
| Current pipeline | 63.78% | 65.33% |
| Revised candidate pool and frozen ranker | 63.78% | 65.33% |
| Revised candidate pool and local refit | 63.97% | 65.51% |

The candidate swap alone left Hit@10 essentially flat. The combined refit and added ranking feature gained +0.19 percentage points on validation and +0.18 points on later development. Descriptive paired 95% intervals were +0.06 to +0.32 and +0.05 to +0.30 points, respectively. Both pools reproduced the preceding coverage comparison. These results use development windows that had been examined in earlier experiments.

The frozen serving model and final test stayed untouched. This evaluation ran locally with no AWS spend.

### Yesterday's popularity with ordered two-click features (development only)

Both local refits used identical 200-candidate pools, training queries and model settings. The combined refit added the candidate's historical rank and conditional frequency after the last two observed items in order. The popularity-only refit reproduced its previous results.

| Mean-session Hit@10 | Validation | Later development |
| --- | ---: | ---: |
| Current pipeline | 63.78% | 65.33% |
| Yesterday's popularity refit | 63.97% | 65.51% |
| Popularity refit with ordered two-click features | 63.95% | 65.58% |

Adding the ordered pair changed Hit@10 by −0.03 percentage points on validation and +0.08 points on later development. Descriptive paired 95% intervals were −0.11 to +0.05 and −0.01 to +0.17 points, respectively. Coverage was identical between the refits. The two-click features did not show a consistent incremental gain on these previously examined development windows.

The serving model and final test stayed untouched. This experiment ran locally with zero AWS spend.

### YOOCHOOSE category audit and category matches (development only)

The YOOCHOOSE category field records click context. Codes 1–12 identify regular categories, S identifies a special offer, 0 indicates a missing category, and other numeric values identify brands. Of 13.3 million clicks in the development snapshot, 31.1% carried a regular category. Among those clicks, 99.1% matched the item's most common regular category. [YOOCHOOSE data dictionary](https://github.com/SabreLabs/RecSys/blob/master/data/dataset-README.md#clicks-dataset-file-description)

Each day's category lookup used regular codes from sessions completed before that day. A code needed at least three observations and 80% agreement among the item's regular category observations. The ranker used matches to the latest item's category and to the most common category in the observed clicks. Both models ranked the same original 200 candidates.

| Mean-session Hit@10 | Validation | Later development |
| --- | ---: | ---: |
| Current pipeline | 63.78% | 65.33% |
| With category matches | 63.82% | 65.40% |

The gains were +0.04 and +0.07 percentage points on previously examined development windows. The validation interval included zero, and MRR@10 dipped slightly in both windows. The serving model and final test stayed untouched. This experiment ran locally with zero AWS spend.

### Yesterday's popularity with category matches (development only)

This follow-up added the two category-match features to the local popularity refit. Both rankers used the same training queries, 200-candidate pools, popularity inputs and model settings. The popularity-only refit reproduced its earlier results.

| Mean-session Hit@10 | Validation | Later development |
| --- | ---: | ---: |
| Yesterday's popularity refit | 63.97% | 65.51% |
| Popularity refit with category matches | 63.97% | 65.46% |

Category matches changed Hit@10 by less than 0.01 percentage points on validation and −0.05 points on later development. The descriptive paired 95% intervals were −0.08 to +0.08 and −0.12 to +0.03 points, respectively. Candidate coverage was identical. These previously examined development windows yielded no evidence of an incremental Hit@10 gain from category matching.

The serving model and final test stayed untouched. This experiment ran locally with zero AWS spend.

## Intended use and limits

- **Use:** Prototype within-visit product discovery and compare retrieval or ranking changes in temporal offline experiments.
- **Candidate coverage:** The ranker can reorder the returned candidates. Items missing from retrieval cannot appear in the top ten. New or rare products had lower hit rates in the offline study.
- **Repeat views:** The system can recommend an item already viewed. That follows the next-click target, which includes repeat product views. Use different-item results when product discovery is the priority.
- **Generalization:** The reported results come from one historical dataset and a short sampled final period. The partial September 30 slice had 161 visits and a wide interval. The dataset lacks product descriptions and persistent customer identities. Live conversion, revenue and recommendation exposure effects remain unmeasured.
- **Unknown prefixes:** When all item IDs are unknown to the snapshot, the runtime falls back to prefix and popularity signals. Product-level exposure and cold-start performance would need validation against a current catalog for a retail rollout.

## Delivery evidence

The packaged runtime matched all 1,000 development responses in the offline Lambda image. The bounded private AWS demo matched **20/20** local references and measured **13.55 ms** median warm Lambda duration. Independent service checks verified deletion of the demo bucket, Lambda, log group and runtime role. [Local serving and parity](portable-serving-findings.md) · [AWS replay and cleanup](aws-demo-results.md)
