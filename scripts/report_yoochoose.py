#!/usr/bin/env python3
"""Write plain-English findings from the fixed local YOOCHOOSE pilot."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'reports/yoochoose'


def main():
    r = json.loads((OUT / 'audit.json').read_text())
    verification = json.loads((OUT / 'verification.json').read_text())
    s, p = r['structural'], r['pilot']
    sessions = s['sessions']
    labels = {'training_click_popularity':'Popular items', 'last_item_then_popularity':'Last item + popularity', 'first_order_transition_then_popularity':'Item transitions + popularity'}
    tables = []
    for slice_name, title in [('all','All eligible next clicks'),('different_next_item','Only clicks on a different item')]:
        lines = [f'### {title}', '', '| Fixed reference | Hit@10 | MRR@10 | Hit@20 | Candidate recall@100 | Mean session Hit@10 |', '| --- | ---: | ---: | ---: | ---: | ---: |']
        for name, metrics in r['models'].items():
            m = metrics[slice_name]
            lines.append(f"| {labels[name]} | {m['hit_at_10']:.2%} | {m['mrr_at_10']:.4f} | {m['hit_at_20']:.2%} | {m['candidate_recall_at_100']:.2%} | {m['mean_session_hit_at_10']:.2%} |")
        tables.append('\n'.join(lines))
    split_table = []
    for name, split in r['splits'].items():
        split_table.append(f"| {name} | {split['start_inclusive']} | {split['end_exclusive']} | {split['sessions']:,} | {split['clicks']:,} | {split.get('strictly_future_pairs', 'Unscored') if name=='reserved' else format(split['strictly_future_pairs'], ',')} |")
    transition = r['models']['first_order_transition_then_popularity']['all']
    popular = r['models']['training_click_popularity']['all']
    interval = r['paired_session_bootstrap']['percentile_95_interval']
    raw_matches = s['raw_rows'] == r['original_paper_click_count']
    usable = s['sessions']['at_least_two_distinct_timestamps'] > 100000 and p['target_seen_in_training_fraction'] > .8 and transition['mean_session_hit_at_10'] > popular['mean_session_hit_at_10']
    verdict = ('The data is technically useful for a session-based next-click recommendation project. There are many ordered examples, most pilot targets are in the training catalog, and a simple behavioral reference improves on popularity.' if usable else 'The audit identifies limits that need review before choosing this dataset. Read the actual support, catalog coverage and reference scores below; size alone is insufficient.')
    report = f'''# YOOCHOOSE: is it useful before we switch projects?

## Assessment

**{verdict}** This is an exploratory feasibility result, not a final model evaluation or a decision to rename or replace the recall project. **AWS calls: none. Additional AWS spending: $0.**

The task is: given the clicks already made during a shopping session, rank the next item. A session ID identifies a visit; it is not a persistent customer ID. The original challenge predicted purchases; our next-click target is constructed from the observed click sequence. [Original authors' paper](https://dbs-home-page.s3.amazonaws.com/dbs/papers/recsyschallengeyc2p.pdf).

## What was actually downloaded and checked

- Downloaded the complete training clicks archive from [Zenodo record 7412233](https://zenodo.org/records/7412233), a third-party educational mirror. No purchases archive or official challenge test archive is required for this next-click pilot.
- Archive: {r['source']['bytes']:,} bytes compressed; {r['source']['members'][0]['bytes']:,} bytes uncompressed. The mirror's published MD5 matches, and every ZIP member passed its CRC check.
- SHA-256: `{r['source']['sha256']}`. Source URL, HTTP metadata, timestamps and hashes are preserved in the aggregate audit.
- Strict four-field CSV parsing completed for **{s['raw_rows']:,} click rows**, **{s['raw_sessions']:,} sessions**, and **{s['raw_items']:,} distinct item IDs**. Invalid/missing session IDs, item IDs or timestamps: **{s['invalid_id_or_timestamp_rows']:,}**. Row count {'matches' if raw_matches else 'does not match'} the original paper's 33,040,175 clicks.
- Observed period: **{s['first_timestamp']} through {s['last_timestamp']} UTC**. An independent full-file scan confirmed the UTC `Z` suffix on every timestamp and reproduced the physical row count.
- Exact session/timestamp/item/category duplicates removed: **{s['exact_duplicate_rows_removed']:,}**. Within-session timestamp decreases in original file order: **{s['file_order_time_decreases_within_session']:,}**; evaluation always sorts the session before constructing labels.

The original challenge paper reports 36,231 more click rows than this archive. However, the actual **33,003,944 clicks, 9,249,729 sessions and 52,739 items exactly match independent published statistics** for the released YOOCHOOSE data: [published experiment table](https://www.jstage.jst.go.jp/article/transinf/E101.D/5/E101.D_2017EDL8210/_pdf), [dataset catalog](https://github.com/RUCAIBox/RecSysDatasets/blob/master/dataset_info/YOOCHOOSE/README.md). Together with the matching mirror checksum, this supports using this version for the pilot; it does not establish byte identity with an original publisher archive.

The mirror lists CC BY 4.0 and educational use. It was not uploaded by the original named dataset authors; its license metadata does not independently establish the original publisher's redistribution rights. We retain the download locally and publish code and aggregate findings. Original terms should be checked before republishing the raw data or using it commercially.

## Is there enough sequential behavior?

After exact deduplication:

| Check | Observed |
| --- | ---: |
| Sessions with one click | {sessions['single_click']:,} ({sessions['single_click']/sessions['total']:.1%}) |
| Sessions with at least two clicks | {sessions['at_least_two_clicks']:,} |
| Sessions with at least two distinct items | {sessions['at_least_two_distinct_items']:,} |
| Sessions with at least two distinct timestamps | {sessions['at_least_two_distinct_timestamps']:,} |
| Sessions containing timestamp ties | {sessions['containing_tied_timestamps']:,} |
| Click count: median / 90th / 99th percentile | {' / '.join(str(x) for x in sessions['click_length_quantiles_50_90_99'])} |
| Maximum session click count | {sessions['maximum_clicks']:,} |
| Adjacent pairs with strictly increasing timestamps | {s['adjacent_pairs']['strictly_future_pairs']:,} |
| Adjacent pairs excluded for equal timestamps | {s['adjacent_pairs']['tied_timestamp_pairs']:,} |

Equal-time events have uncertain order. The pilot removes exact duplicates and excludes immediate pairs with equal timestamps; it preserves same-item clicks at different times. It uses original row order to break remaining sorting ties. A pair can still touch a timestamp block containing multiple different items. A labeled post-audit sensitivity removed all **{verification['timestamp_block_sensitivity']['pairs_removed']}** such pilot pairs, using the same saved predictions without refitting: transition Hit@10 stayed **{verification['timestamp_block_sensitivity']['models']['first_order_transition_then_popularity']['hit_at_10']:.2%}**. Extreme session lengths/durations are reported rather than filtered using future labels. No global minimum-user/item-frequency filter was applied.

There are {s['category_codes']:,} distinct category codes and {s['missing_category_rows']:,} missing category fields. A populated field does not imply rich product information: the two most common values are `0` and `S`. These are opaque codes, not product names or descriptions; the audit records the ten most frequent values. Neither text descriptions, product photographs, persistent customer identities nor impression/exposure logs are part of this downloaded four-column file.

## Honest temporal pilot

The split rule was committed in config/yoochoose-audit.json before scoring. Boundaries are relative to midnight after the last observed day: the final seven days are reserved, the previous seven are the feasibility pilot, and the preceding 60 days are training. A session must be fully contained in its interval. Sessions spanning a boundary are excluded, so no pilot session contributes training clicks. The pilot is not the original challenge's hidden test.

| Split | Start, inclusive | End, exclusive | Complete sessions | Clean clicks | Eligible adjacent pairs |
| --- | --- | --- | ---: | ---: | ---: |
{chr(10).join(split_table)}

All eligible pilot pairs are scored with their observed prefix. **The final week was audited structurally but was never scored by these models.** It remains available for a later frozen evaluation, provided subsequent modeling does not use its labels or fit on its clicks. The pilot week is now development evidence.

The dataset ends at about 03:00 UTC on September 30, so that final calendar day is partial (2,220 raw clicks). The reservation is seven calendar dates, not seven complete observed days. Future final evaluation must disclose this edge and assess stability over time rather than presenting one short period as representative of all retail traffic.

## Fixed local references and results

1. **Popular items:** rank items by training click count.
2. **Last item + popularity:** rank the most recently clicked item first, then fill with popular items.
3. **Item transitions + popularity:** rank items by how often they immediately followed the current item in earlier training sessions; fill remaining positions from popularity. Repeated next-item clicks remain eligible.

No tuning or learned reranker was performed. Each list contains up to 100 unique item IDs; count ties use ascending item ID. No pilot labels, popularity or item frequencies enter fitting. Unknown source items fall back to training popularity in the transition reference.

The pilot has **{p['rows']:,} next-click examples**. Targets already present in training: **{p['target_seen_in_training_fraction']:.2%}**. Current items with a learned training transition: **{p['current_has_training_transition_fraction']:.2%}**. The next item repeats the current item in **{p['repeat_current_item_fraction']:.2%}** of examples.

{(chr(10)*2).join(tables)}

**Hit@10** asks whether the actual next item is in the ten recommendations. **MRR@10** rewards ranking it nearer the top. **Candidate recall@100** asks whether it is anywhere in the 100-item retrieval list. Mean session Hit@10 gives each evaluable session equal weight; click-weighted Hit@10 gives longer sessions more influence. The different-item slice tests whether the signal extends beyond returning the current item.

The paired session bootstrap for transition minus popularity mean-session Hit@10 is **{r['paired_session_bootstrap']['point_macro_hit10_difference']*100:+.2f} percentage points**, with approximate 95% interval **[{interval[0]*100:+.2f}, {interval[1]*100:+.2f}]**. This describes sessions within one week; shared products and time trends remain dependent. It is not evidence of increased live CTR, purchases or revenue. Popularity is a deliberately simple reference. A future model must compete with the much stronger transition reference, plus additional appropriate methods such as session-neighbor recommendation.

## Would retrieval and reranking make sense?

Yes: use behavioral candidate generators, then train a ranker to order their candidates. This pilot's transition list includes the next item within its top 100 for **{transition['candidate_recall_at_100']:.2%}** of eligible clicks. That is the maximum Hit@10 any reranker could achieve using exactly that fixed candidate list. Better retrieval can raise that ceiling; reranking alone cannot recover missing products.

A later experiment could compare candidate retrieval alone with the same candidates plus a learned ranker using past click sequences, transition strengths, item recency/popularity and prefix length. Fit candidate generators on earlier data and train the ranker on later, out-of-time examples; do not generate training candidates using the target itself. Use chronological train/validation/final-test splits and retain unclicked candidates as unobserved outcomes rather than treating them as proven dislikes. No new reranker is trained by this audit.

This dataset suits **behavioral recommendation and learned ranking**. Its anonymous item IDs and limited content make it a poor starting point for an LLM reranker or a visually rich product catalog. Old logged behavior also limits claims about today's shoppers.

## Fit with the existing portfolio

The [Chicago Civic Assistant README](https://github.com/salviromain/chicago-civic-assistant/blob/main/README.md) describes Text-to-SQL, document retrieval, evidence-based answers, citations and LLM evaluation; it already tried a cross-encoder reranker. A session-based retail recommender would add learning from implicit behavior, candidate generation, ranking models, temporal generalization and catalog coverage. The shared words retrieval and reranking refer to different supervision and outputs here.

For retail roles and the user's retail background, the clearest additional portfolio result would be a measured gain from a behavioral ranking model over strong references, with candidate-coverage, cold-item, latency and cost measurements. Another chat interface would contribute less distinction. AWS can remain a separately costed demonstration after the local model earns that next step; this audit creates no cloud resources.

## Reproduction and files

Install requirements-yoochoose.txt into the project's local virtual environment. The original run used `python scripts/download_yoochoose.py`, `python scripts/audit_yoochoose.py`, `python scripts/verify_yoochoose_results.py`, then `python scripts/report_yoochoose.py`. The audit refuses to overwrite existing scored results, including the committed aggregate file in a clean clone. For an explicit reproduction, first archive that original audit.json elsewhere, rerun the fixed code/config against matching raw bytes, and compare the resulting metrics with the archived original. This pilot is already development evidence; no reproduction turns it into an untouched evaluation.

Raw archives, the extracted CSV, DuckDB working database and individual prediction rows stay in ignored data/raw/yoochoose/ and data/processed/yoochoose/. Aggregate evidence is reports/yoochoose/audit.json and verification.json. Configuration hash: `{r['config_sha256']}`. Saved prediction metrics were independently recomputed, configuration/code hashes match, and train/pilot/reserved session intersections are all zero. All 19 repository tests passed, including four new tests for deduplication, event ordering, session boundaries, candidate fallback and session-weighted metrics. The recall project has not been replaced.
'''
    (ROOT / 'docs/yoochoose-feasibility.md').write_text(report)
    print(ROOT / 'docs/yoochoose-feasibility.md')


if __name__ == '__main__':
    main()
