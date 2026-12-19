"""Final metrics and prospective decision rules, frozen before final access."""
import numpy as np
import pandas as pd

from . import final_release as release
from .evaluation import metrics


def paired(frame, learned, fusion, replicates=None, seed=None):
    replicates = release.CONFIG['bootstrap']['replicates'] if replicates is None else replicates
    seed = release.CONFIG['bootstrap']['seed'] if seed is None else seed
    if frame.empty:
        return {'sessions': 0, 'replicates': 0}
    codes, ids = pd.factorize(frame.session_id, sort=True)
    counts = np.bincount(codes)
    different = frame.target_item.to_numpy() != frame.last_item.to_numpy()
    columns = []
    for rank in [np.asarray(learned), np.asarray(fusion)]:
        hit = (rank > 0) & (rank <= 10)
        rr = np.where(hit, 1/np.maximum(rank, 1), 0)
        columns.extend([np.bincount(codes, weights=hit)/counts,
                        np.bincount(codes, weights=rr)/counts,
                        np.bincount(codes, weights=hit & different)])
    columns.append(np.bincount(codes, weights=different))
    session = np.column_stack(columns)
    def contrasts(values):
        means = values.mean(axis=-2)
        h = means[..., 0]-means[..., 3]
        relative = np.full_like(h, np.nan, dtype=np.float64)
        np.divide(means[..., 1], means[..., 4], out=relative, where=means[..., 4] > 0)
        relative -= 1
        d = np.full_like(h, np.nan, dtype=np.float64)
        np.divide(means[..., 2]-means[..., 5], means[..., 6], out=d, where=means[..., 6] > 0)
        return np.stack([h, relative, d], axis=-1)
    observed = contrasts(session)
    rng = np.random.default_rng(seed); boot = []
    for _ in range(replicates // 20):
        pick = rng.integers(len(ids), size=(20, len(ids)))
        boot.append(contrasts(session[pick]))
    boot = np.concatenate(boot)
    result = {'sessions': len(ids), 'replicates': len(boot), 'seed': seed,
              'caution': release.CONFIG['bootstrap']['limitations']}
    names = release.CONFIG['bootstrap']['contrasts']
    for column, name in enumerate(names):
        valid = boot[:, column][np.isfinite(boot[:, column])]
        result[name] = {'difference': float(observed[column]) if np.isfinite(observed[column]) else None,
                        'percentile_95_interval': np.quantile(valid, [.025, .975]).tolist() if len(valid) else None,
                        'valid_replicates': len(valid)}
    return result


def summarize(frame, rank):
    different = frame.target_item.to_numpy() != frame.last_item.to_numpy()
    frequency = frame.target_history_clicks.to_numpy()
    masks = {'different_next_item': different, 'repeat_current_item': ~different,
             'unseen_in_snapshot': ~frame.target_in_history.to_numpy(dtype=bool),
             'prefix_length_1': frame.position.to_numpy() == 1,
             'prefix_length_2_5': frame.position.between(2, 5).to_numpy(),
             'prefix_length_over_5': frame.position.to_numpy() > 5,
             'target_history_clicks_1_5': (frequency >= 1) & (frequency <= 5),
             'target_history_clicks_6_50': (frequency >= 6) & (frequency <= 50),
             'target_history_clicks_over_50': frequency > 50}
    dates = pd.to_datetime(frame.prediction_time).dt.strftime('%Y-%m-%d')
    return {'overall': metrics(frame, rank),
            'slices': {key: metrics(frame, rank, mask) for key, mask in masks.items()},
            'daily': {day: metrics(frame, rank, dates.eq(day).to_numpy()) for day in sorted(dates.unique())}}


def comparisons(frame):
    learned = frame.learner_rank.to_numpy(); fusion = frame.fusion_rank.to_numpy()
    return {'learner': summarize(frame, learned), 'fusion': summarize(frame, fusion),
            'paired': paired(frame, learned, fusion)}


def decision(paired_result):
    h = paired_result['mean_session_hit10_difference']
    m = paired_result['mean_session_mrr_relative_change']['difference']
    d = paired_result['different_item_click_hit10_difference']['difference']
    rule = release.CONFIG['strong_result_rule']
    primary = h['difference'] > 0 and h['percentile_95_interval'][0] > 0
    secondary = m is not None and d is not None and m >= rule['minimum_mean_session_mrr_relative_change'] and d >= rule['minimum_different_item_click_hit10_change']
    return {'positive_primary_gain_and_interval': bool(primary), 'secondary_guardrails_pass': bool(secondary),
            'gain_holds_directionally': bool(primary and secondary),
            'passes_strong_result_rule': bool(primary and secondary and h['difference'] >= rule['absolute_mean_session_hit10_gain']),
            'hit10_gain': h['difference'], 'mean_session_mrr_relative_change': m,
            'different_item_click_hit10_gain': d, 'distinct_reference_comparisons': 1}
