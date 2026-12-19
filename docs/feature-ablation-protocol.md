# Feature-family ablation, declared before fitting

Question: which available signals help the selected reranker order the **same** candidates? Settings are fixed in [feature-ablation.json](../config/feature-ablation.json). This is a new diagnostic run, preserving every v1/v2/v3 result and the selected v3 model. No final-test reader, raw-source reader or AWS service is part of this work.

## What changes

Retrain the selected 15-leaf, 200-tree LambdaRank recipe after physically removing each feature family. Keep its hyperparameters, seed, two-thread limit, training queries, labels, inverse-session-prefix weights and candidate pools unchanged. Fit on September 1–9 only. Reuse retained columns of the training-only scaler after verifying its statistics from the sealed training matrix; columnwise scaling is unchanged by removing other columns.

| Family | Inputs |
| --- | --- |
| Fusion order | Original combined retrieval rank |
| Transitions | Ordinary and time-decayed next-item ranks/scores |
| Item neighbors | Cosine and support-shrunk co-occurrence ranks/scores |
| Session neighbors | Similar-session rank and score |
| Prefix/repeat | Observed membership, last-item flag, occurrence count, recency distance and prefix source rank/score |
| Popularity | Historical click/session support and popularity rank/score |
| Session context | Observed prefix length and elapsed time |

The seven families are disjoint and cover all 23 inputs. No query/session/item ID, target, label, date or weight becomes a predictor. Missing-target groups are omitted only from optimization; all development queries, including misses, remain in evaluation.

## Ten fixed fits

1. Refit the full model as a reproduction control. Its exact LightGBM model-text hash must match the original before any ablated fit proceeds. Its predictions must reproduce every saved v3 query on both development periods.
2. Seven fits, each removing one family.
3. Fusion-only fit, asking whether learning from the original combined position alone explains the gain.
4. Joint removal of fusion order and transitions, checking information overlap between the two largest v3 importance signals.

No tuning, early stopping, adaptive extra variants or new model selection occurs. Commit settings/code before fitting and fitted artifacts before scoring. Evaluate **every** declared variant on both already-inspected September 10–16 and September 17–23 cohorts. Neither period becomes an untouched test. Do not promote an ablation variant to deployment or change the frozen v3 selection from these diagnostics.

## Comparison and uncertainty

Primary metric: mean-session Hit@10, giving each visit equal weight. For every variant report gain over fixed fusion and the loss from removing inputs, defined as **full model minus ablated model**. A positive loss means the removed family helped this recipe. Include mean-session MRR, click metrics, different-item clicks, unchanged recall@200, daily/prefix/repeat/unseen slices, fit/evaluation runtime and artifact size.

Use 2,000 shared paired session-bootstrap resamples. Report ordinary descriptive 95% intervals and simultaneous bootstrap bands for the seven single-family losses plus the joint-removal loss, within each period. Compute the simultaneous critical value from the maximum absolute centered bootstrap error standardized by each contrast's bootstrap standard deviation. Degenerate contrasts retain their point value. These bands address looking across eight related removals; they do not correct across the two previously inspected periods or establish population/causal effects.

## How to interpret it

Fusion rank already summarizes several source signals. Other families also overlap. A small removal loss means remaining features can substitute under this fixed recipe; it does not prove the source is useless. The joint and fusion-only controls help interpret that redundancy. Fixed hyperparameters do not measure the best achievable model for each subset.

Pool membership, training candidate row order and the original-fusion tie-break remain fixed, including when fusion is removed as an input. Thus this is a **conditional ranking-feature** ablation, not deletion of the underlying retrieval source. Report how often the target's tied score spans rank ten, plus optimistic/pessimistic tie-bound Hit@10, so a heavily tied model cannot quietly receive credit from fallback ordering alone.

Raw browsing sequences, candidate rows, matrices, predictions and fitted models stay ignored locally. Commit aggregate metrics, feature lists, hashes, checks and a plain-English report. The reserved September 24–30 period remains physically excluded from the development source. AWS spending stays **$0**.
