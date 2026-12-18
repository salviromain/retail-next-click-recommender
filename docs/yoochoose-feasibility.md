# YOOCHOOSE: is it useful before we switch projects?

## Assessment

**The data is technically useful for a session-based next-click recommendation project. There are many ordered examples, most pilot targets are in the training catalog, and a simple behavioral reference improves on popularity.** This is an exploratory feasibility result, not a final model evaluation or a decision to rename or replace the recall project. **AWS calls: none. Additional AWS spending: $0.**

The task is: given the clicks already made during a shopping session, rank the next item. A session ID identifies a visit; it is not a persistent customer ID. The original challenge predicted purchases; our next-click target is constructed from the observed click sequence. [Original authors' paper](https://dbs-home-page.s3.amazonaws.com/dbs/papers/recsyschallengeyc2p.pdf).

## What was actually downloaded and checked

- Downloaded the complete training clicks archive from [Zenodo record 7412233](https://zenodo.org/records/7412233), a third-party educational mirror. No purchases archive or official challenge test archive is required for this next-click pilot.
- Archive: 342,577,078 bytes compressed; 1,486,798,186 bytes uncompressed. The mirror's published MD5 matches, and every ZIP member passed its CRC check.
- SHA-256: `0b7fe252a8fb9327d7063a43f0e993bcdaf130a81c52a188ccd19e99f9c9d839`. Source URL, HTTP metadata, timestamps and hashes are preserved in the aggregate audit.
- Strict four-field CSV parsing completed for **33,003,944 click rows**, **9,249,729 sessions**, and **52,739 distinct item IDs**. Invalid/missing session IDs, item IDs or timestamps: **0**. Row count does not match the original paper's 33,040,175 clicks.
- Observed period: **2014-04-01 03:00:00.124000 through 2014-09-30 02:59:59.430000 UTC**. An independent full-file scan confirmed the UTC `Z` suffix on every timestamp and reproduced the physical row count.
- Exact session/timestamp/item/category duplicates removed: **68**. Within-session timestamp decreases in original file order: **0**; evaluation always sorts the session before constructing labels.

The original challenge paper reports 36,231 more click rows than this archive. However, the actual **33,003,944 clicks, 9,249,729 sessions and 52,739 items exactly match independent published statistics** for the released YOOCHOOSE data: [published experiment table](https://www.jstage.jst.go.jp/article/transinf/E101.D/5/E101.D_2017EDL8210/_pdf), [dataset catalog](https://github.com/RUCAIBox/RecSysDatasets/blob/master/dataset_info/YOOCHOOSE/README.md). Together with the matching mirror checksum, this supports using this version for the pilot; it does not establish byte identity with an original publisher archive.

The mirror lists CC BY 4.0 and educational use. It was not uploaded by the original named dataset authors; its license metadata does not independently establish the original publisher's redistribution rights. We retain the download locally and publish code and aggregate findings. Original terms should be checked before republishing the raw data or using it commercially.

## Is there enough sequential behavior?

After exact deduplication:

| Check | Observed |
| --- | ---: |
| Sessions with one click | 1,259,742 (13.6%) |
| Sessions with at least two clicks | 7,989,987 |
| Sessions with at least two distinct items | 6,756,575 |
| Sessions with at least two distinct timestamps | 7,989,731 |
| Sessions containing timestamp ties | 1,007 |
| Click count: median / 90th / 99th percentile | 2.0 / 7.0 / 18.0 |
| Maximum session click count | 200 |
| Adjacent pairs with strictly increasing timestamps | 23,753,098 |
| Adjacent pairs excluded for equal timestamps | 1,049 |

Equal-time events have uncertain order. The pilot removes exact duplicates and excludes immediate pairs with equal timestamps; it preserves same-item clicks at different times. It uses original row order to break remaining sorting ties. A pair can still touch a timestamp block containing multiple different items. A labeled post-audit sensitivity removed all **91** such pilot pairs, using the same saved predictions without refitting: transition Hit@10 stayed **55.58%**. Extreme session lengths/durations are reported rather than filtered using future labels. No global minimum-user/item-frequency filter was applied.

There are 339 distinct category codes and 0 missing category fields. A populated field does not imply rich product information: the two most common values are `0` and `S`. These are opaque codes, not product names or descriptions; the audit records the ten most frequent values. Neither text descriptions, product photographs, persistent customer identities nor impression/exposure logs are part of this downloaded four-column file.

## Honest temporal pilot

The split rule was committed in config/yoochoose-audit.json before scoring. Boundaries are relative to midnight after the last observed day: the final seven days are reserved, the previous seven are the feasibility pilot, and the preceding 60 days are training. A session must be fully contained in its interval. Sessions spanning a boundary are excluded, so no pilot session contributes training clicks. The pilot is not the original challenge's hidden test.

| Split | Start, inclusive | End, exclusive | Complete sessions | Clean clicks | Eligible adjacent pairs |
| --- | --- | --- | ---: | ---: | ---: |
| train | 2014-07-19 | 2014-09-17 | 3,549,787 | 12,026,822 | 8,476,757 |
| pilot | 2014-09-17 | 2014-09-24 | 378,822 | 1,276,830 | 897,931 |
| reserved | 2014-09-24 | 2014-10-01 | 230,850 | 774,504 | Unscored |

All eligible pilot pairs are scored with their observed prefix. **The final week was audited structurally but was never scored by these models.** It remains available for a later frozen evaluation, provided subsequent modeling does not use its labels or fit on its clicks. The pilot week is now development evidence.

The dataset ends at about 03:00 UTC on September 30, so that final calendar day is partial (2,220 raw clicks). The reservation is seven calendar dates, not seven complete observed days. Future final evaluation must disclose this edge and assess stability over time rather than presenting one short period as representative of all retail traffic.

## Fixed local references and results

1. **Popular items:** rank items by training click count.
2. **Last item + popularity:** rank the most recently clicked item first, then fill with popular items.
3. **Item transitions + popularity:** rank items by how often they immediately followed the current item in earlier training sessions; fill remaining positions from popularity. Repeated next-item clicks remain eligible.

No tuning or learned reranker was performed. Each list contains up to 100 unique item IDs; count ties use ascending item ID. No pilot labels, popularity or item frequencies enter fitting. Unknown source items fall back to training popularity in the transition reference.

The pilot has **897,931 next-click examples**. Targets already present in training: **98.13%**. Current items with a learned training transition: **98.09%**. The next item repeats the current item in **17.04%** of examples.

### All eligible next clicks

| Fixed reference | Hit@10 | MRR@10 | Hit@20 | Candidate recall@100 | Mean session Hit@10 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Popular items | 1.81% | 0.0089 | 2.95% | 9.87% | 2.34% |
| Last item + popularity | 18.29% | 0.1739 | 19.18% | 24.96% | 24.39% |
| Item transitions + popularity | 55.58% | 0.2936 | 63.79% | 75.62% | 59.40% |

### Only clicks on a different item

| Fixed reference | Hit@10 | MRR@10 | Hit@20 | Candidate recall@100 | Mean session Hit@10 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Popular items | 1.57% | 0.0071 | 2.63% | 9.56% | 2.03% |
| Last item + popularity | 1.51% | 0.0043 | 2.59% | 9.55% | 1.99% |
| Item transitions + popularity | 46.98% | 0.1969 | 56.84% | 71.10% | 48.49% |

**Hit@10** asks whether the actual next item is in the ten recommendations. **MRR@10** rewards ranking it nearer the top. **Candidate recall@100** asks whether it is anywhere in the 100-item retrieval list. Mean session Hit@10 gives each evaluable session equal weight; click-weighted Hit@10 gives longer sessions more influence. The different-item slice tests whether the signal extends beyond returning the current item.

The paired session bootstrap for transition minus popularity mean-session Hit@10 is **+57.06 percentage points**, with approximate 95% interval **[+56.91, +57.22]**. This describes sessions within one week; shared products and time trends remain dependent. It is not evidence of increased live CTR, purchases or revenue. Popularity is a deliberately simple reference. A future model must compete with the much stronger transition reference, plus additional appropriate methods such as session-neighbor recommendation.

## Would retrieval and reranking make sense?

Yes: use behavioral candidate generators, then train a ranker to order their candidates. This pilot's transition list includes the next item within its top 100 for **75.62%** of eligible clicks. That is the maximum Hit@10 any reranker could achieve using exactly that fixed candidate list. Better retrieval can raise that ceiling; reranking alone cannot recover missing products.

A later experiment could compare candidate retrieval alone with the same candidates plus a learned ranker using past click sequences, transition strengths, item recency/popularity and prefix length. Fit candidate generators on earlier data and train the ranker on later, out-of-time examples; do not generate training candidates using the target itself. Use chronological train/validation/final-test splits and retain unclicked candidates as unobserved outcomes rather than treating them as proven dislikes. No new reranker is trained by this audit.

This dataset suits **behavioral recommendation and learned ranking**. Its anonymous item IDs and limited content make it a poor starting point for an LLM reranker or a visually rich product catalog. Old logged behavior also limits claims about today's shoppers.

## Fit with the existing portfolio

The [Chicago Civic Assistant README](https://github.com/salviromain/chicago-civic-assistant/blob/main/README.md) describes Text-to-SQL, document retrieval, evidence-based answers, citations and LLM evaluation; it already tried a cross-encoder reranker. A session-based retail recommender would add learning from implicit behavior, candidate generation, ranking models, temporal generalization and catalog coverage. The shared words retrieval and reranking refer to different supervision and outputs here.

For retail roles and the user's retail background, the clearest additional portfolio result would be a measured gain from a behavioral ranking model over strong references, with candidate-coverage, cold-item, latency and cost measurements. Another chat interface would contribute less distinction. AWS can remain a separately costed demonstration after the local model earns that next step; this audit creates no cloud resources.

## Reproduction and files

Install requirements-yoochoose.txt into the project's local virtual environment. The original run used `python scripts/download_yoochoose.py`, `python scripts/audit_yoochoose.py`, `python scripts/verify_yoochoose_results.py`, then `python scripts/report_yoochoose.py`. The audit refuses to overwrite existing scored results, including the committed aggregate file in a clean clone. For an explicit reproduction, first archive that original audit.json elsewhere, rerun the fixed code/config against matching raw bytes, and compare the resulting metrics with the archived original. This pilot is already development evidence; no reproduction turns it into an untouched evaluation.

Raw archives, the extracted CSV, DuckDB working database and individual prediction rows stay in ignored data/raw/yoochoose/ and data/processed/yoochoose/. Aggregate evidence is reports/yoochoose/audit.json and verification.json. Configuration hash: `4fa3a39baec319489fd9682d33833213e8d90b5a72cb605069fb3c066565bcc1`. Saved prediction metrics were independently recomputed, configuration/code hashes match, and train/pilot/reserved session intersections are all zero. All 19 repository tests passed, including four new tests for deduplication, event ordering, session boundaries, candidate fallback and session-weighted metrics. The recall project has not been replaced.
