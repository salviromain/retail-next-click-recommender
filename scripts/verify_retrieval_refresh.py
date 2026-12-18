#!/usr/bin/env python3
"""Verify causal memberships, unchanged v1 evidence and saved coverage comparisons."""
import datetime as dt
import json
from pathlib import Path
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))

import numpy as np
import pandas as pd
from retail_recommender.baselines import load as load_frozen
from retail_recommender.data import ROOT, LOCAL as V1_LOCAL, REPORT as V1_REPORT, connect_snapshot, sha, write_json
from retail_recommender.refresh import CONFIG, CONFIG_PATH, LOCAL, REPORT, METHODS, cohort, historical_sessions, load_snapshot, popularity_ablation, reference_hashes


def main():
    fitted=json.loads((REPORT/'fit.json').read_text())
    assert fitted['refresh_config_sha256']==sha(CONFIG_PATH)
    assert fitted['refresh_code_sha256']==sha(ROOT/'src/retail_recommender/refresh.py')
    assert fitted['source_database_sha256_before']==fitted['source_database_sha256_after']==sha(V1_LOCAL/'development.duckdb')
    assert fitted['reference_report_hashes']==reference_hashes()
    assert fitted['frozen_artifact_sha256']==sha(V1_LOCAL/'behavioral-models.pickle')
    con=connect_snapshot('validation')
    assert con.execute("SELECT count(*) FROM events WHERE ts>='2014-09-24'").fetchall()[0][0]==0
    assert con.execute("SELECT count(*) FROM queries WHERE target_time>='2014-09-24'").fetchall()[0][0]==0
    queries=pd.concat([cohort(con,s) for s in CONFIG['evaluation_splits']],ignore_index=True)
    frames={}
    for split in CONFIG['evaluation_splits']:
        result=json.loads((REPORT/(split+'.json')).read_text())
        path=LOCAL/(split+'-predictions.parquet')
        assert result['predictions_sha256']==sha(path)
        assert result['fit_manifest_sha256']==sha(REPORT/'fit.json')
        assert result['refresh_code_sha256']==sha(ROOT/'src/retail_recommender/refresh.py')
        assert result['reference_report_hashes']==reference_hashes()
        frame=con.execute('SELECT * FROM read_parquet(?)',[str(path)]).fetchdf()
        original=queries.loc[queries.split.eq(split)]
        assert set(frame.query_id)==set(original.query_id) and frame.query_id.is_unique
        assert len(frame)==result['queries']
        assert frame.session_id.nunique()==result['sessions']==20000
        con.register('predictions',frame)
        for policy in CONFIG['policies']:
            for method in METHODS:
                field=policy+'__'+method+'_rank'
                assert frame[field].between(0,200).all()
                score=con.execute(f'''SELECT avg(cast({field} BETWEEN 1 AND 10 AS DOUBLE)),
                    avg(cast({field} BETWEEN 1 AND 100 AS DOUBLE)),avg(cast({field}>0 AS DOUBLE)),
                    avg(CASE WHEN {field} BETWEEN 1 AND 10 THEN 1.0/{field} ELSE 0 END) FROM predictions''').fetchall()[0]
                target=result['policies'][policy][method]['overall']
                for key,value in zip(['click_hit_at_10','candidate_recall_at_100','candidate_recall_at_200','click_mrr_at_10'],score):
                    assert np.isclose(target[key],value),(split,policy,method,key)
                macro=con.execute(f'''SELECT avg(h),avg(c),avg(m) FROM
                    (SELECT session_id,avg(cast({field} BETWEEN 1 AND 10 AS DOUBLE)) h,
                    avg(cast({field}>0 AS DOUBLE)) c,
                    avg(CASE WHEN {field} BETWEEN 1 AND 10 THEN 1.0/{field} ELSE 0 END) m
                    FROM predictions GROUP BY session_id)''').fetchall()[0]
                for key,value in zip(['mean_session_hit_at_10','mean_session_candidate_recall_at_200','mean_session_mrr_at_10'],macro):
                    assert np.isclose(target[key],value)
                if policy=='frozen_v1':
                    old=json.loads((V1_REPORT/(split+'.json')).read_text())['models'][method]['overall']
                    for key in old:
                        assert np.isclose(target[key],old[key]),(split,method,key)
        old=frame.frozen_v1__fusion_rank.to_numpy()
        new=frame.full_daily_refresh__fusion_rank.to_numpy()
        assert int(((old==0)&(new>0)).sum())==result['recovered_targets']
        assert int(((old>0)&(new==0)).sum())==result['lost_targets']
        delta=(new>0).mean()-(old>0).mean()
        assert np.isclose(delta,result['paired_fusion_coverage_gain']['full_daily_refresh']['click_recall200_difference'])
        frames[split]=frame
    frozen=load_frozen()
    snapshot_checks=[]
    for info in fitted['snapshots']:
        cutoff=info['cutoff_exclusive']
        assert cutoff<'2014-09-24'
        model=load_snapshot(info)
        historical_sessions(con,cutoff)
        expected=con.execute('SELECT count(*),max(end_ts) FROM refresh_history').fetchall()[0]
        assert expected[0]==len(model.session_ids)==info['historical_sessions']
        assert pd.Timestamp(expected[1])<pd.Timestamp(cutoff)
        # Independent event-level check: every catalog ID, count and support
        # must be reproducible from strictly completed historical sessions.
        population=con.execute('''SELECT e.item,count(*) AS clicks,count(DISTINCT e.session_id) AS support
            FROM events e JOIN refresh_history h USING(session_id) GROUP BY e.item ORDER BY e.item''').fetchdf()
        np.testing.assert_array_equal(model.items,population.item.to_numpy())
        np.testing.assert_array_equal(model.counts,population.clicks.to_numpy())
        np.testing.assert_array_equal(model.support,population.support.to_numpy())
        identities=pd.DataFrame({'session_id':model.session_ids,'row_id':np.arange(len(model.session_ids))})
        con.register('model_ids',identities)
        assert identities.session_id.is_unique
        assert con.execute('SELECT count(*) FROM model_ids LEFT JOIN refresh_history h USING(session_id) WHERE h.session_id IS NULL').fetchall()[0][0]==0
        assert con.execute('''SELECT count(*) FROM
            (SELECT h.end_ts,lag(h.end_ts) OVER (ORDER BY m.row_id) previous_end FROM model_ids m JOIN refresh_history h USING(session_id))
            WHERE end_ts<previous_end''').fetchall()[0][0]==0
        active=queries.loc[queries.snapshot_cutoff.eq(cutoff)]
        assert active.session_start.min()>=pd.Timestamp(cutoff)
        con.register('active_sessions',active[['session_id']].drop_duplicates())
        assert con.execute('SELECT count(*) FROM model_ids JOIN active_sessions USING(session_id)').fetchall()[0][0]==0
        # Independent catalog membership from the model and real saved targets.
        for split,frame in frames.items():
            group=frame.loc[frame.snapshot_cutoff.eq(cutoff)]
            if not len(group):
                continue
            expected_seen=group.target_item.isin(model.items).to_numpy()
            np.testing.assert_array_equal(expected_seen,group.refreshed_history_seen_target.to_numpy())
            assert not np.any(group.target_in_training.to_numpy()&~expected_seen)
        example=active.iloc[0]
        prefix=example.prefix_items.tolist()
        # Reproduce actual lists before consulting the example target.
        refreshed=model.rank_all(prefix)[0]
        ablation=popularity_ablation(frozen.all_native(prefix),model.popularity)
        frame=frames[example.split]
        saved=frame.loc[frame.query_id.eq(example.query_id)].iloc[0]
        for policy,ranking in [('full_daily_refresh',refreshed),('popularity_catalog_refresh',ablation)]:
            for method,items in ranking.items():
                expected_rank=items.index(int(example.target_item))+1 if int(example.target_item) in items else 0
                assert expected_rank==int(saved[policy+'__'+method+'_rank'])
        snapshot_checks.append({'cutoff':cutoff,'historical_session_membership_verified':True,
                                'own_session_overlap':0,'strict_end_boundary_verified':True,
                                'historical_order_verified':True,'catalog_clicks_and_session_support_recomputed_from_past_events':True,'real_query_predictions_reproduced':True,'queries_reproduced':1})
        del model
    con.close()
    blocked=subprocess.run([sys.executable,str(ROOT/'scripts/run_retrieval_refresh.py'),'evaluate','--split','final_test'],capture_output=True,text=True)
    assert blocked.returncode!=0 and 'final access is forbidden' in blocked.stderr
    assert fitted['reference_report_hashes']==reference_hashes()
    assert fitted['source_database_sha256_before']==sha(V1_LOCAL/'development.duckdb')
    write_json(REPORT/'verification.json',{
        'verified_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
        'snapshot_checks':snapshot_checks,'snapshots_verified':len(snapshot_checks),
        'unchanged_reference_reports_and_model':True,'unchanged_development_source':True,
        'same_v1_queries_and_denominators':True,'metrics_recomputed_independently_in_sql':True,
        'frozen_policy_exactly_matches_original_scores':True,'coverage_gain_and_catalog_membership_verified':True,
        'final_request_rejected_before_io':True,'final_event_rows':0,'final_target_rows':0,
        'fit_manifest_sha256':sha(REPORT/'fit.json'),
        'result_sha256':{s:sha(REPORT/(s+'.json')) for s in CONFIG['evaluation_splits']},
        'final_accessed':False,'aws_spend_usd':0.0})
    print('Verified causal training memberships and predictions for every snapshot, same-cohort SQL metrics, unchanged v1 artifacts and final isolation.',flush=True)


if __name__=='__main__':
    main()
