# Project direction and evidence

## December 17, 2026: pivot to retail next-click recommendation

The recall investigation tested structured features and conventional complaint text before AWS spending. Text caught more campaigns on its fresh period but reduced alert precision and average precision, failing the pre-set decision rule. Preserve the experiment and its limitations in [the archive](../archive/recall/README.md).

The YOOCHOOSE audit verified a downloadable clickstream and useful temporal next-click signal. Its item-transition reference reached 55.58% click-weighted Hit@10 and 75.62% candidate recall@100 on the development pilot. These are existing measured references, not a learned-ranker result.

The user authorized restructuring the plan, objectives, baselines and GitHub around recommendation. The active project is therefore retail-next-click-recommender. It retains repository history and private visibility; the old local folder name and ignored local data remain in place.

The core experiment is behavioral retrieval plus learned reranking, measured against both matched-pool ordering and strong behavioral references. The reserved September 24–30 period stays unscored. Static retrieval is fitted before ranker examples to prevent training candidates from already knowing their labels. New model results will use the newly specified common cohort; the old pilot table is not a directly comparable final benchmark.

AWS remains a delivery goal within $15 total: a compact artifact in private S3, authenticated Lambda serving and teardown. An optional bounded SageMaker job must fit its separate envelope. No resources are created by restructuring. No LLM reranker is planned because this clicks file lacks descriptive product content.

Planning documents describe future work. Dataset preparation for the new model experiment, stronger references, learned ranking, final scoring and deployment are not yet implemented. GitHub milestones/issues track those deliverables. Further scope changes must retain the data and budget constraints and identify which evaluation periods have already been inspected.

## Local temporal dataset and baseline milestone

The development-only snapshot, eight explainable behavioral references, fixed-sample validation/stress comparison and real candidate-feature export are complete. See [measured evidence](temporal-baseline-findings.md). Fixed source fusion was selected on validation and stayed strongest on the inspected development stress sample. No learned reranker was fitted, and the reserved period and AWS allowance remain unused.

Freezing retrieval before September exposed substantial catalog freshness limitations: about 30% of validation targets were absent from fitting. Preserve this declared benchmark unchanged. A later rolling catalog/retrieval experiment must use only earlier completed sessions and a separately committed protocol/version; it cannot silently replace these results or consume the reserved final period.

## December 18, 2026: daily retrieval refresh comparison

The separately declared v2 experiment uses 14 daily snapshots, each fitted only on sessions completed strictly before a visit's start-day midnight. All methods/weights and the v1 evaluation query IDs were retained. Full refresh increases fusion recall@200 from 56.67% to 87.56% on validation and 55.28% to 87.91% on development stress. Updating popularity/catalog alone reaches 59.40% / 57.89%, a much smaller gain. [Evidence and limitations](retrieval-refresh-findings.md).

Independent checks reproduce the past-event catalog/support, session membership and example predictions for every snapshot, recompute metrics in SQL, and confirm unchanged v1 evidence and source data. No final period, supervised ranker or AWS service was used. Next regenerate ranker-training features under the same availability rule; do not mix frozen-v1 feature distributions with refreshed serving features. The final release protocol remains to be declared before opening the reserved period.
