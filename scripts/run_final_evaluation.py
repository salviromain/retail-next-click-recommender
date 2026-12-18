#!/usr/bin/env python3
"""Explicitly gated prospective final evaluation; no AWS or alternate-model route."""
import argparse
from collections import OrderedDict
import json
from pathlib import Path
import pickle
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

import duckdb
import numpy as np

from retail_recommender import final_release as release
from retail_recommender.data import ROOT, LOCAL as DEVELOPMENT, sha, sql_path, write_json


def preflight():
    if (release.REPORT / 'freeze.json').exists() or (release.REPORT / 'access.json').exists():
        raise FileExistsError('Preflight is not a route to restart a frozen/opened release')
    if (release.REPORT / 'preflight.json').exists():
        raise FileExistsError('Preflight already passed; commit it and freeze')
    from retail_recommender.final_data import create_queries
    from retail_recommender.final_retrieval import fit_snapshot
    from retail_recommender.final_scoring import evaluate_batch
    from retail_recommender.final_metrics import paired
    from retail_recommender import refresh
    con = duckdb.connect()
    con.execute('SET threads=2'); con.execute("SET memory_limit='2GB'")
    con.execute(f'ATTACH {sql_path(DEVELOPMENT / "development.duckdb")} AS development (READ_ONLY)')
    con.execute('CREATE VIEW events AS SELECT * FROM development.events')
    con.execute('CREATE VIEW sessions AS SELECT * FROM development.sessions')
    print('Preflight: reproduce only the already-scored development cohort', flush=True)
    create_queries(con, '2014-09-17', '2014-09-24', 20000)
    rebuilt = con.execute('SELECT * FROM selected_queries ORDER BY session_id,position').fetchdf()
    original = con.execute("SELECT * FROM development.evaluation_queries WHERE split='development_stress' ORDER BY session_id,position").fetchdf()
    assert len(rebuilt) == len(original) == 59551
    for field in ['query_id', 'session_id', 'position', 'target_item', 'prediction_time', 'target_time', 'elapsed_seconds', 'session_query_weight']:
        np.testing.assert_array_equal(rebuilt[field].to_numpy(), original[field].to_numpy())
    assert all(np.array_equal(a, b) for a, b in zip(rebuilt.prefix_items, original.prefix_items))
    print('Preflight: reproduce September 23 retrieval artifact from development history', flush=True)
    model, info = fit_snapshot(con, '2014-09-23')
    prior_fit = json.loads((refresh.REPORT / 'fit.json').read_text())
    old_record = next(s for s in prior_fit['snapshots'] if s['cutoff_exclusive'] == '2014-09-23')
    release.LOCAL.mkdir(parents=True, exist_ok=True)
    artifact = release.LOCAL / 'development-preflight-snapshot.pickle'
    with artifact.open('wb') as handle:
        pickle.dump(model, handle, protocol=pickle.HIGHEST_PROTOCOL)
    assert sha(artifact) == old_record['artifact_sha256'], 'New snapshot implementation does not exactly reproduce the sealed development control'
    _, bundle = release.selected_bundle()
    replay = rebuilt.loc[rebuilt.snapshot_cutoff.eq('2014-09-23')].head(100)
    predicted, _ = evaluate_batch(list(replay.itertuples(index=False)), model, bundle, OrderedDict())
    saved = con.execute('SELECT * FROM read_parquet(?)', [str(ROOT / 'data/processed/recommendation/causal-learned-reranking-v3/development_stress-predictions.parquet')]).fetchdf().set_index('query_id')
    np.testing.assert_array_equal(predicted.fusion_rank.to_numpy(), saved.loc[predicted.query_id, 'fusion_rank'].to_numpy())
    np.testing.assert_array_equal(predicted.learner_rank.to_numpy(), saved.loc[predicted.query_id, 'selected_learner_rank'].to_numpy())
    saved = saved.reset_index()
    result = paired(saved, saved.selected_learner_rank.to_numpy(), saved.fusion_rank.to_numpy())
    old = json.loads((ROOT / 'reports/recommendation/causal-learned-reranking-v3/development_stress.json').read_text())
    np.testing.assert_allclose(result['mean_session_hit10_difference']['percentile_95_interval'],
                               old['paired_comparisons']['same_pool_fusion']['paired_hit10']['percentile_95_interval'], atol=1e-11)
    con.close()
    write_json(release.REPORT / 'preflight.json', {'passed_at_utc': release.now(),
               'code_hashes': release.code_hashes(), 'config_sha256': sha(release.CONFIG_PATH),
               'development_queries_reproduced': len(rebuilt), 'snapshot_artifact_sha256': sha(artifact),
               'snapshot_exactly_matches_v2': True, 'selected_model_query_replays': len(replay),
               'old_primary_paired_interval_reproduced': True, 'all_checks_passed': True,
               'final_accessed': False, 'aws_spend_usd': 0.0})
    print('Preflight passed without opening final source/events.', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['preflight', 'freeze', 'open', 'fit', 'score'])
    parser.add_argument('--resume', action='store_true', help='Explicit technical continuation under an identical committed freeze')
    args = parser.parse_args()
    if args.resume and args.stage not in ['open', 'fit', 'score']:
        parser.error('--resume is only valid for unfinished open/fit/score stages')
    if args.stage == 'preflight':
        preflight()
    elif args.stage == 'freeze':
        release.freeze()
    elif args.stage == 'open':
        from retail_recommender.final_data import open_data
        open_data(args.resume)
    elif args.stage == 'fit':
        from retail_recommender.final_retrieval import fit_final
        fit_final(args.resume)
    else:
        from retail_recommender.final_scoring import score
        score(args.resume)


if __name__ == '__main__':
    main()
