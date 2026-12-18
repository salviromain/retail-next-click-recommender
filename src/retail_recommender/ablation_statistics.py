"""Paired-session ablation contrasts and explicit fallback-tie sensitivity."""
import numpy as np
import pandas as pd

from .reranking_models import target_ranks


def ranks_and_tie_bounds(scores, positions, width=200):
    scores = np.asarray(scores).reshape(-1, width)
    positions = np.asarray(positions, dtype=int)
    fixed = target_ranks(scores, positions, width)
    target = scores[np.arange(len(scores)), np.maximum(positions - 1, 0)]
    higher = (scores > target[:, None]).sum(axis=1)
    equal = (scores == target[:, None]).sum(axis=1)
    present = positions > 0
    optimistic = np.where(present, higher + 1, 0).astype(np.int16)
    pessimistic = np.where(present, higher + equal, 0).astype(np.int16)
    tied = present & (equal > 1)
    return fixed, optimistic, pessimistic, tied


def paired_contrasts(frame, ranks, removal_names, replicates=2000, seed=2718):
    """Shared resamples, pointwise intervals and max-standardized-error bands."""
    if replicates < 40 or replicates % 20:
        raise ValueError('Bootstrap replicates must be a positive multiple of twenty')
    names = list(ranks)
    if 'full_reproduction' not in names or 'fusion' not in names:
        raise ValueError('Both fixed references are required')
    if not set(removal_names) <= set(names):
        raise ValueError('Unknown removal contrast')
    codes, ids = pd.factorize(frame.session_id, sort=True)
    counts = np.bincount(codes)
    session = np.column_stack([
        np.bincount(codes, weights=((np.asarray(ranks[name]) > 0) & (np.asarray(ranks[name]) <= 10))) / counts
        for name in names])
    observed = session.mean(axis=0)
    rng = np.random.default_rng(seed)
    bootstrap = []
    for _ in range(replicates // 20):
        draw = rng.integers(len(ids), size=(20, len(ids)))
        bootstrap.append(session[draw].mean(axis=1))
    bootstrap = np.concatenate(bootstrap)
    full, fusion = names.index('full_reproduction'), names.index('fusion')
    removals = [names.index(name) for name in removal_names]
    losses = observed[full] - observed[removals]
    sampled_losses = bootstrap[:, full, None] - bootstrap[:, removals]
    spread = sampled_losses.std(axis=0, ddof=1)
    usable = spread > 1e-12
    standardized = np.zeros_like(sampled_losses)
    standardized[:, usable] = np.abs(sampled_losses[:, usable] - losses[usable]) / spread[usable]
    critical = float(np.quantile(standardized.max(axis=1), .95))
    simultaneous = {name: [float(value-critical*sd), float(value+critical*sd)]
                    for name, value, sd in zip(removal_names, losses, np.where(usable, spread, 0))}
    result = {}
    for column, name in enumerate(names):
        if name == 'fusion':
            continue
        gain = bootstrap[:, column] - bootstrap[:, fusion]
        loss = bootstrap[:, full] - bootstrap[:, column]
        result[name] = {
            'hit10_gain_vs_fusion': float(observed[column] - observed[fusion]),
            'gain_pointwise_95_interval': np.quantile(gain, [.025, .975]).tolist(),
            'hit10_loss_vs_full': float(observed[full] - observed[column]),
            'loss_pointwise_95_interval': np.quantile(loss, [.025, .975]).tolist(),
            'loss_simultaneous_95_band': simultaneous.get(name),
        }
    return {'variants': result, 'sessions': len(ids), 'replicates': replicates, 'seed': seed,
            'simultaneous_contrasts': removal_names, 'simultaneous_critical_value': critical,
            'method': 'Paired whole-session shared bootstrap; centered standardized maximum error across eight removal contrasts within this period.',
            'caution': 'Descriptive development comparisons; correlated sources, shared products and temporal dependence remain. No correction across the two inspected periods.'}
