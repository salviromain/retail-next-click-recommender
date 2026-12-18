#!/usr/bin/env python3
"""Independent verification of frozen final outputs, not a second model-selection run."""
from collections import Counter, OrderedDict
import json
from pathlib import Path
import pickle
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

import duckdb
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from retail_recommender import final_release as release
from retail_recommender.data import ROOT, sha, sql_path, write_json
from retail_recommender.training import FEATURES, candidate_features


def independent_sql(con, field, where='TRUE'):
    row = con.execute(f'''SELECT count(*),count(DISTINCT session_id),
        avg(cast({field} BETWEEN 1 AND 10 AS DOUBLE)),
        avg(CASE WHEN {field} BETWEEN 1 AND 10 THEN 1.0/{field} ELSE 0 END),
        avg(CASE WHEN {field} BETWEEN 1 AND 10 THEN 1.0/log2({field}+1) ELSE 0 END),
        avg(cast({field} BETWEEN 1 AND 20 AS DOUBLE)),
        avg(cast({field} BETWEEN 1 AND 100 AS DOUBLE)),avg(cast({field}>0 AS DOUBLE))
        FROM predictions WHERE {where}''').fetchall()[0]
    macro = con.execute(f'''SELECT avg(h),avg(m) FROM (SELECT session_id,
        avg(cast({field} BETWEEN 1 AND 10 AS DOUBLE)) h,
        avg(CASE WHEN {field} BETWEEN 1 AND 10 THEN 1.0/{field} ELSE 0 END) m
        FROM predictions WHERE {where} GROUP BY session_id)''').fetchall()[0]
    names = ['queries', 'sessions', 'click_hit_at_10', 'click_mrr_at_10', 'click_ndcg_at_10',
             'click_hit_at_20', 'candidate_recall_at_100', 'candidate_recall_at_200']
    return {**dict(zip(names, row)), 'mean_session_hit_at_10': macro[0], 'mean_session_mrr_at_10': macro[1]}


def check_metrics(con, saved, where='TRUE'):
    for label, field in [('learner', 'learner_rank'), ('fusion', 'fusion_rank')]:
        actual = independent_sql(con, field, where)
        for key, value in actual.items():
            if key in ['queries', 'sessions'] or actual['queries']:
                np.testing.assert_allclose(saved[label]['overall'][key], value, atol=1e-10)


def check_bootstrap(con, saved, where='TRUE'):
    values = con.execute(f'''SELECT session_id,
        avg(cast(learner_rank BETWEEN 1 AND 10 AS DOUBLE)) hl,
        avg(CASE WHEN learner_rank BETWEEN 1 AND 10 THEN 1.0/learner_rank ELSE 0 END) ml,
        sum(cast(target_item<>last_item AND learner_rank BETWEEN 1 AND 10 AS DOUBLE)) dl,
        avg(cast(fusion_rank BETWEEN 1 AND 10 AS DOUBLE)) hb,
        avg(CASE WHEN fusion_rank BETWEEN 1 AND 10 THEN 1.0/fusion_rank ELSE 0 END) mb,
        sum(cast(target_item<>last_item AND fusion_rank BETWEEN 1 AND 10 AS DOUBLE)) db,
        sum(cast(target_item<>last_item AS DOUBLE)) dn
        FROM predictions WHERE {where} GROUP BY session_id ORDER BY session_id''').fetchnumpy()
    matrix = np.column_stack([values[name] for name in ['hl', 'ml', 'dl', 'hb', 'mb', 'db', 'dn']])
    if not len(matrix):
        assert saved['sessions'] == 0
        return
    means = matrix.mean(axis=0)
    observed = [means[0]-means[3], means[1]/means[4]-1 if means[4] else np.nan,
                (means[2]-means[5])/means[6] if means[6] else np.nan]
    rng = np.random.default_rng(release.CONFIG['bootstrap']['seed']); repeated = []
    for _ in range(release.CONFIG['bootstrap']['replicates']//20):
        pick = rng.integers(len(matrix), size=(20, len(matrix)))
        selected = matrix[pick].mean(axis=1)
        with np.errstate(divide='ignore', invalid='ignore'):
            repeated.append(np.column_stack([selected[:,0]-selected[:,3], selected[:,1]/selected[:,4]-1,
                                             (selected[:,2]-selected[:,5])/selected[:,6]]))
    boot = np.concatenate(repeated)
    assert saved['sessions'] == len(matrix) and saved['replicates'] == len(boot)
    for column, key in enumerate(release.CONFIG['bootstrap']['contrasts']):
        valid = boot[:,column][np.isfinite(boot[:,column])]
        assert saved[key]['valid_replicates'] == len(valid)
        if np.isfinite(observed[column]):
            np.testing.assert_allclose(saved[key]['difference'], observed[column], atol=1e-10)
        else:
            assert saved[key]['difference'] is None
        if len(valid):
            np.testing.assert_allclose(saved[key]['percentile_95_interval'], np.quantile(valid,[.025,.975]), atol=1e-10)


def verify():
    locked = release.verify_release()
    result = json.loads((release.REPORT / 'result.json').read_text())
    dataset = json.loads((release.REPORT / 'dataset.json').read_text())
    fitted = json.loads((release.REPORT / 'snapshots.json').read_text())
    for field, path in [('freeze_sha256','freeze.json'), ('dataset_sha256','dataset.json'),
                        ('snapshots_sha256','snapshots.json'), ('scoring_ledger_sha256','scoring-started.json')]:
        assert result[field] == sha(release.REPORT / path)
    assert dataset['access_sha256'] == sha(release.REPORT / 'access.json')
    assert fitted['fit_start_ledger_sha256'] == sha(release.REPORT / 'snapshot-fitting-started.json')
    assert not result['ranker_refitted'] and result['final_scored_once']
    assert sha(ROOT / 'data/processed/yoochoose/audit.duckdb') == locked['source_audit_database_sha256']
    assert sha(ROOT / 'data/processed/recommendation/temporal-baselines-v1/development.duckdb') == locked['development_database_sha256']
    target = release.LOCAL / 'predictions.parquet'
    assert sha(target) == result['predictions_sha256']
    for record in result['prediction_parts']:
        assert sha(release.LOCAL / 'prediction-parts' / record['name']) == record['sha256']
    con = duckdb.connect(); con.execute('SET threads=2'); con.execute("SET memory_limit='2GB'")
    con.execute(f'CREATE VIEW predictions AS SELECT * FROM read_parquet({sql_path(target)})')
    frame = con.execute('SELECT * EXCLUDE(pool_items,learned_scores) FROM predictions ORDER BY session_id,position').fetchdf()
    query_path = release.LOCAL / 'selected-queries.parquet'
    assert sha(query_path) == dataset['query_file_sha256']
    queries = con.execute('SELECT * FROM read_parquet(?) ORDER BY session_id,position', [str(query_path)]).fetchdf()
    assert len(frame) == result['queries'] == dataset['counts']['selected_queries'] and frame.query_id.is_unique
    for field in ['query_id','session_id','position','target_item','prediction_time','target_time','session_start','session_end','snapshot_cutoff']:
        np.testing.assert_array_equal(frame[field].to_numpy(), queries[field].to_numpy())
    selected_items = {'learner': set(), 'fusion': set()}; count = 0
    cursor = con.execute('SELECT pool_items,learned_scores,target_item,fusion_rank,learner_rank FROM predictions')
    while True:
        chunk = cursor.fetch_df_chunk(1)
        if chunk.empty:
            break
        pool = np.stack(chunk.pool_items.to_list()); scores = np.stack(chunk.learned_scores.to_list())
        assert pool.shape == scores.shape == (len(chunk),200) and np.isfinite(scores).all()
        ordered_ids = np.sort(pool,axis=1)
        assert np.all(ordered_ids[:,1:] != ordered_ids[:,:-1])
        matches = pool == chunk.target_item.to_numpy()[:,None]
        baseline = np.where(matches.any(axis=1),matches.argmax(axis=1)+1,0)
        order = np.argsort(-scores,axis=1,kind='stable'); reranked = np.take_along_axis(pool,order,axis=1)
        hit = reranked == chunk.target_item.to_numpy()[:,None]
        learned = np.where(hit.any(axis=1),hit.argmax(axis=1)+1,0)
        np.testing.assert_array_equal(baseline,chunk.fusion_rank.to_numpy())
        np.testing.assert_array_equal(learned,chunk.learner_rank.to_numpy())
        assert np.array_equal(baseline>0, learned>0)
        selected_items['fusion'].update(np.unique(pool[:,:10]).tolist())
        selected_items['learner'].update(np.unique(reranked[:,:10]).tolist())
        count += len(chunk)
    assert count == len(frame)
    check_metrics(con,result); check_bootstrap(con,result['paired'])
    cutoff = release.CONFIG['partial_date']
    for name, where in [('complete_visits_before_partial_date',f"session_end<TIMESTAMP '{cutoff}'"),
                        ('partial_prediction_date',f"prediction_time>=TIMESTAMP '{cutoff}'")]:
        check_metrics(con,result['sensitivity'][name],where)
        check_bootstrap(con,result['sensitivity'][name]['paired'],where)
    for label, field in [('learner','learner_rank'),('fusion','fusion_rank')]:
        for key,value in independent_sql(con,field,'target_item<>last_item').items():
            np.testing.assert_allclose(result[label]['slices']['different_next_item'][key], value, atol=1e-10)
    primary = result['paired']['mean_session_hit10_difference']
    m = result['paired']['mean_session_mrr_relative_change']['difference']; d = result['paired']['different_item_click_hit10_difference']['difference']
    rule = release.CONFIG['strong_result_rule']
    positive = primary['difference']>0 and primary['percentile_95_interval'][0]>0
    secondary = m is not None and d is not None and m>=rule['minimum_mean_session_mrr_relative_change'] and d>=rule['minimum_different_item_click_hit10_change']
    assert result['decision']['gain_holds_directionally'] == bool(positive and secondary)
    assert result['decision']['passes_strong_result_rule'] == bool(positive and secondary and primary['difference']>=rule['absolute_mean_session_hit10_gain'])
    from retail_recommender.final_data import connect_final
    source = connect_final()
    # Independently derive eligible adjacent-pair session counts and the fixed sample.
    expected = source.execute('''WITH blocked AS (SELECT e.*,count(*) OVER (PARTITION BY e.session_id,e.ts) b,
          row_number() OVER (PARTITION BY e.session_id ORDER BY ts,event_idx) p
          FROM events e JOIN sessions s USING(session_id) WHERE s.start_ts>=TIMESTAMP '2014-09-24' AND s.end_ts<TIMESTAMP '2014-10-01'),
        nexts AS (SELECT *,lead(ts) OVER w nt,lead(b) OVER w nb FROM blocked WINDOW w AS (PARTITION BY session_id ORDER BY p)),
        eligible AS (SELECT session_id,count(*) n FROM nexts WHERE nt>ts AND b=1 AND nb=1 GROUP BY session_id)
        SELECT * FROM eligible ORDER BY md5(cast(session_id AS VARCHAR)||':2718'),session_id LIMIT 50000''').fetchdf()
    assert set(expected.session_id) == set(queries.session_id)
    counts = queries.groupby('session_id').size()
    np.testing.assert_array_equal(counts.loc[expected.session_id].to_numpy(),expected.n.to_numpy())
    raw = source.execute('''SELECT e.session_id,list(e.item ORDER BY e.ts,e.event_idx) AS items,
        list(e.ts ORDER BY e.ts,e.event_idx) AS times FROM events e
        JOIN (SELECT DISTINCT session_id FROM selected_queries) s USING(session_id) GROUP BY e.session_id''').fetchdf()
    visits = {r.session_id:(r.items,pd.to_datetime(r.times)) for r in raw.itertuples(index=False)}
    for row in queries.itertuples(index=False):
        items,times = visits[row.session_id]; index = row.position-1
        np.testing.assert_array_equal(row.prefix_items,items[:index+1])
        assert row.target_item==items[index+1] and row.prediction_time==times[index] and row.target_time==times[index+1]
        assert np.count_nonzero(times==times[index])==np.count_nonzero(times==times[index+1])==1
        assert row.session_start==times[0] and row.session_end==times[-1]
        assert row.snapshot_cutoff==times[0].date().isoformat()
    _, bundle = release.selected_bundle(); catalog = set(); replay_count = 0; history_counts = []
    for info in fitted['snapshots']:
        day = info['cutoff_exclusive']; path = release.LOCAL / 'snapshots' / (day+'.pickle')
        assert sha(path)==info['artifact_sha256']
        with path.open('rb') as handle:
            model=pickle.load(handle)
        expected_ids = source.execute('''SELECT session_id FROM sessions WHERE start_ts>=TIMESTAMP '2014-07-19'
            AND end_ts<cast(? AS TIMESTAMP) ORDER BY end_ts,session_id''',[day]).fetchnumpy()['session_id']
        np.testing.assert_array_equal(model.session_ids,expected_ids)
        population = source.execute('''SELECT e.item,count(*) clicks,count(DISTINCT e.session_id) support FROM events e
            JOIN sessions s USING(session_id) WHERE s.start_ts>=TIMESTAMP '2014-07-19' AND s.end_ts<cast(? AS TIMESTAMP)
            GROUP BY e.item ORDER BY e.item''',[day]).fetchdf()
        np.testing.assert_array_equal(model.items,population.item.to_numpy())
        np.testing.assert_array_equal(model.counts,population.clicks.to_numpy())
        np.testing.assert_array_equal(model.support,population.support.to_numpy())
        active=queries.loc[queries.snapshot_cutoff.eq(day)]
        assert not set(active.session_id)&set(model.session_ids.tolist())
        catalog.update(model.items.tolist())
        historical_final = source.execute('''SELECT count(*) FROM sessions WHERE start_ts>=TIMESTAMP '2014-09-24'
            AND end_ts<cast(? AS TIMESTAMP)''',[day]).fetchall()[0][0]
        history_counts.append({'cutoff':day,'completed_final_visits_in_history':historical_final,'own_session_overlap':0})
        if len(active):
            row=active.iloc[0]; rankings,native=model.rank_all(row.prefix_items.tolist())
            features=candidate_features(model,row.prefix_items.tolist(),row.elapsed_seconds,rankings,native)
            x=features[FEATURES].to_numpy(dtype=np.float32)
            for column,field in enumerate(FEATURES):
                value=x[:,column]
                if field=='prefix_distance':
                    x[:,column]=np.where(value>=0,1/(np.maximum(value,0)+1),0)
                elif field.endswith('_rank'):
                    x[:,column]=np.where(value>0,1/np.maximum(value,1),0)
                elif field not in ['candidate_in_prefix','candidate_is_last']:
                    x[:,column]=np.log1p(np.maximum(value,0))
            with threadpool_limits(limits=2):
                scores=bundle['model'].booster_.predict((x-bundle['mean'])/bundle['scale'],num_threads=2)
            saved=con.execute('SELECT pool_items,learned_scores FROM predictions WHERE query_id=?',[row.query_id]).fetchall()[0]
            np.testing.assert_array_equal(features.candidate_item.to_numpy(),saved[0])
            np.testing.assert_allclose(scores,saved[1],rtol=1e-12,atol=1e-12)
            replay_count+=1
        del model
        print('Verified final causal snapshot and fixed replay '+day,flush=True)
    for prefix in queries.prefix_items:
        catalog.update(prefix.tolist())
    catalog_path=release.LOCAL/'available-catalog.npy'
    assert sha(catalog_path)==fitted['catalog_sha256']
    np.testing.assert_array_equal(np.array(sorted(catalog)),np.load(catalog_path))
    for name,items in selected_items.items():
        assert items<=catalog
        assert result['recommendation_catalog_coverage'][name]['unique_top10_items']==len(items)
        np.testing.assert_allclose(result['recommendation_catalog_coverage'][name]['fraction'],len(items)/len(catalog))
    source.close();con.close()
    release.verify_release()
    write_json(release.REPORT/'verification.json',{'verified_at_utc':release.now(),
        'freeze_sha256':sha(release.REPORT/'freeze.json'),'result_sha256':sha(release.REPORT/'result.json'),
        'dataset_sha256':sha(release.REPORT/'dataset.json'),'snapshots_sha256':sha(release.REPORT/'snapshots.json'),
        'verifier_code_sha256':sha(__file__),'all_query_ranks_from_saved_scores_verified':count,
        'independent_eligibility_prefixes_sampling_checked':True,'independent_sql_metrics_and_bootstrap_passed':True,
        'snapshot_history_catalog_support_verified':True,'real_query_score_replays':replay_count,
        'history_disclosure':history_counts,'previous_runs_and_selected_model_unchanged':True,
        'final_scored_once':True,'aws_spend_usd':0.0})
    print('Independent final evaluation verification passed.',flush=True)


if __name__=='__main__':
    verify()
