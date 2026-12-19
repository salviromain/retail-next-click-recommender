#!/usr/bin/env python3
"""Independent causal-feature and learned-score verification, development only."""
import argparse
import datetime as dt
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))

import duckdb
import numpy as np
import pandas as pd
from retail_recommender import refresh
from retail_recommender.data import ROOT, LOCAL as V1_LOCAL, connect_snapshot, sha, sql_path, write_json
from retail_recommender.reranking_data import CONFIG, CONFIG_PATH, LOCAL, REPORT, FEATURES, query_cohort, reference_seals, require_split, snapshot_for
from retail_recommender.training import candidate_features


def verify_features(split):
    require_split(split)
    manifest=json.loads((REPORT/(split+'-features.json')).read_text())
    assert manifest['config_sha256']==sha(CONFIG_PATH)
    assert manifest['data_code_sha256']==sha(ROOT/'src/retail_recommender/reranking_data.py')
    assert manifest['reference_report_hashes']==reference_seals()
    for part in manifest['parts']:
        assert sha(LOCAL/'features'/split/part['name'])==part['sha256']
    diag=LOCAL/(split+'-queries.parquet');files=LOCAL/'features'/split/'*.parquet'
    assert sha(diag)==manifest['query_metadata_sha256']
    con=connect_snapshot(split)
    original=query_cohort(con,split)
    frame=con.execute('SELECT * FROM read_parquet(?) ORDER BY query_id',[str(diag)]).fetchdf()
    assert set(frame.query_id)==set(original.query_id) and frame.query_id.is_unique
    assert len(frame)==manifest['queries']
    con.execute(f'CREATE TEMP VIEW candidate_rows AS SELECT * FROM read_parquet({sql_path(files)})')
    con.execute(f'CREATE TEMP VIEW diagnostic_rows AS SELECT * FROM read_parquet({sql_path(diag)})')
    counts=con.execute('SELECT count(*),sum(label) FROM candidate_rows').fetchall()[0]
    assert counts[0]==manifest['candidate_rows']==len(frame)*200
    assert counts[1]==manifest['queries_with_target']
    invalid=con.execute('''SELECT count(*) FROM
        (SELECT query_id,count(*) n,count(DISTINCT candidate_item) d,sum(label) p,min(fusion_rank) lo,max(fusion_rank) hi
         FROM candidate_rows GROUP BY query_id) c JOIN diagnostic_rows q USING(query_id)
         WHERE c.n<>200 OR c.d<>200 OR c.p<>cast(q.target_retrieved AS INTEGER) OR c.lo<>1 OR c.hi<>200''').fetchall()[0][0]
    assert invalid==0
    assert con.execute('''SELECT count(*) FROM candidate_rows c JOIN diagnostic_rows q USING(query_id)
        WHERE c.label<>cast(c.candidate_item=q.target_item AS INTEGER) OR c.snapshot_cutoff<>q.snapshot_cutoff''').fetchall()[0][0]==0
    assert con.execute('''SELECT count(*) FROM (SELECT session_id,sum(pointwise_row_weight) w
        FROM candidate_rows GROUP BY session_id HAVING abs(w-1)>1e-8)''').fetchall()[0][0]==0
    assert frame.target_time.max()<pd.Timestamp('2014-09-24')
    assert (pd.to_datetime(frame.snapshot_cutoff)<=frame.session_start).all()
    checks=[]
    for cutoff,active in original.groupby('snapshot_cutoff',sort=True):
        model,info=snapshot_for(split,cutoff)
        assert pd.Timestamp(info['maximum_historical_end'])<pd.Timestamp(cutoff)
        assert not set(active.session_id)&set(model.session_ids.tolist())
        if split=='ranker_train':
            refresh.historical_sessions(con,cutoff)
            source=con.execute('''SELECT e.item,count(*) clicks,count(DISTINCT e.session_id) support
                FROM events e JOIN refresh_history h USING(session_id) GROUP BY e.item ORDER BY e.item''').fetchdf()
            np.testing.assert_array_equal(model.items,source.item.to_numpy())
            np.testing.assert_array_equal(model.counts,source.clicks.to_numpy())
            np.testing.assert_array_equal(model.support,source.support.to_numpy())
        example=active.iloc[0];prefix=example.prefix_items.tolist()
        ranking,native=model.rank_all(prefix)
        rebuilt=candidate_features(model,prefix,example.elapsed_seconds,ranking,native)
        saved=con.execute('SELECT * FROM candidate_rows WHERE query_id=? ORDER BY fusion_rank',[example.query_id]).fetchdf()
        for field in ['candidate_item']+FEATURES:
            np.testing.assert_allclose(rebuilt[field],saved[field],rtol=1e-6)
        checks.append({'cutoff':cutoff,'strict_history_boundary':True,'own_session_overlap':0,
                       'real_query_features_recomputed':1,'source_catalog_support_recomputed':split=='ranker_train'})
        del model
    if split!='ranker_train':
        old=con.execute('SELECT * FROM read_parquet(?)',[str(refresh.LOCAL/(split+'-predictions.parquet'))]).fetchdf().set_index('query_id')
        for method in refresh.METHODS:
            np.testing.assert_array_equal(frame[method+'_rank'].to_numpy(),old.loc[frame.query_id,'full_daily_refresh__'+method+'_rank'].to_numpy())
    con.close()
    result={'verified_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'split':split,
            'feature_manifest_sha256':sha(REPORT/(split+'-features.json')),'candidate_rows_verified':counts[0],
            'same_original_queries':True,'query_session_weights_sum_to_one':True,'no_positive_injection':True,
            'snapshot_checks':checks,'same_refreshed_baseline_ranks':split!='ranker_train',
            'reference_report_hashes':reference_seals(),'final_accessed':False,'aws_spend_usd':0.0}
    write_json(REPORT/(split+'-features-verified.json'),result)
    print(f'Independent {split} feature verification passed: {counts[0]:,} candidates and {len(checks)} causal snapshot examples',flush=True)


def verify_results():
    from retail_recommender.reranking_models import load_models, model_target_ranks, transform_features
    models=json.loads((REPORT/'models.json').read_text())
    selection=json.loads((REPORT/'selection.json').read_text())
    assert models['config_sha256']==selection['config_sha256']==sha(CONFIG_PATH)
    assert models['model_code_sha256']==selection['model_code_sha256']==sha(ROOT/'src/retail_recommender/reranking_models.py')
    assert models['reference_report_hashes']==reference_seals()
    assert [r['spec'] for r in models['models']]==CONFIG['models']
    training_matrix=LOCAL/'matrices/ranker_train/matrix.json'
    assert sha(training_matrix)==models['matrix_manifest_sha256']
    matrix=json.loads(training_matrix.read_text())
    for name,digest in matrix['matrix_files'].items():
        assert sha(training_matrix.parent/name)==digest
    assert matrix['queries']==models['optimization_queries'] and matrix['candidate_rows']==models['optimization_rows']
    validation=json.loads((REPORT/'validation.json').read_text())
    key=lambda s:(s['overall']['mean_session_hit_at_10'],s['overall']['mean_session_mrr_at_10'])
    ordered=[r['name'] for r in CONFIG['models']]
    expected=max(ordered,key=lambda n:(*key(validation['learners'][n]),-ordered.index(n)))
    expected_reference=max(refresh.METHODS,key=lambda n:(*key(validation['references'][n]),-refresh.METHODS.index(n)))
    assert expected==selection['selected_learner'] and expected_reference==selection['selected_reference']
    con=connect_snapshot('validation')
    for split in ['validation','development_stress']:
        result=json.loads((REPORT/(split+'.json')).read_text())
        path=LOCAL/(split+'-predictions.parquet')
        assert result['predictions_sha256']==sha(path)
        assert result['models_manifest_sha256']==sha(REPORT/'models.json')
        assert result['feature_manifest_sha256']==sha(REPORT/(split+'-features.json'))
        frame=con.execute('SELECT * FROM read_parquet(?) ORDER BY query_id',[str(path)]).fetchdf()
        original=con.execute('SELECT * FROM read_parquet(?) ORDER BY query_id',[str(LOCAL/(split+'-queries.parquet'))]).fetchdf()
        for field in ['query_id','session_id','target_item','fusion_rank']+[n+'_rank' for n in refresh.METHODS if n!='fusion']:
            np.testing.assert_array_equal(frame[field].to_numpy(),original[field].to_numpy())
        assert len(frame)==result['queries']
        con.register('predictions',frame)
        names=list(result['learners']) if split=='validation' else ['selected_learner']
        for name in names:
            field=name+'_rank'
            sql_field='"'+field.replace('"','""')+'"'
            saved=result['learners'][name]['overall'] if split=='validation' else result['learner']['overall']
            actual=con.execute(f'''SELECT avg(cast({sql_field} BETWEEN 1 AND 10 AS DOUBLE)),
                avg(cast({sql_field}>0 AS DOUBLE)),avg(CASE WHEN {sql_field} BETWEEN 1 AND 10 THEN 1.0/{sql_field} ELSE 0 END) FROM predictions''').fetchall()[0]
            for metric,value in zip(['click_hit_at_10','candidate_recall_at_200','click_mrr_at_10'],actual):
                assert np.isclose(saved[metric],value),(split,name,metric)
            macro=con.execute(f'''SELECT avg(h),avg(m) FROM (SELECT session_id,
                avg(cast({sql_field} BETWEEN 1 AND 10 AS DOUBLE)) h,
                avg(CASE WHEN {sql_field} BETWEEN 1 AND 10 THEN 1.0/{sql_field} ELSE 0 END) m
                FROM predictions GROUP BY session_id)''').fetchall()[0]
            assert np.isclose(saved['mean_session_hit_at_10'],macro[0])
            assert np.isclose(saved['mean_session_mrr_at_10'],macro[1])
            np.testing.assert_array_equal(frame[field].to_numpy()>0,frame.fusion_rank.to_numpy()>0)
    assert selection['validation_sha256']==sha(REPORT/'validation.json')
    stress=json.loads((REPORT/'development_stress.json').read_text())
    assert stress['selection_sha256']==sha(REPORT/'selection.json') and not stress['refitted_after_validation']
    # Reproduce a real selected-model query and additive explanation.
    record,bundle=next(load_models(selection['selected_learner']))
    frame=con.execute('SELECT * FROM read_parquet(?) ORDER BY query_id LIMIT 1',[str(LOCAL/'development_stress-predictions.parquet')]).fetchdf().iloc[0]
    files=LOCAL/'features/development_stress/*.parquet'
    feature=con.execute(f'SELECT * FROM read_parquet({sql_path(files)}) WHERE query_id=? ORDER BY fusion_rank',[frame.query_id]).fetchdf()
    raw=transform_features(feature[FEATURES].to_numpy(dtype=np.float32))
    rank=model_target_ranks(bundle,raw,np.array([frame.fusion_rank]))
    assert rank[0]==frame.selected_learner_rank
    scaled=(raw-bundle['mean'])/bundle['scale']
    model=bundle['model']
    if bundle['spec']['kind']=='logistic':
        score=model.decision_function(scaled)
        contributions=scaled*model.coef_[0]
        bias=np.full(len(scaled),model.intercept_[0])
        importance=model.coef_[0]
        kind='standardized logistic coefficients'
    else:
        score=model.booster_.predict(scaled,num_threads=2)
        attribution=model.booster_.predict(scaled,pred_contrib=True,num_threads=2)
        contributions=attribution[:,:-1];bias=attribution[:,-1]
        importance=model.booster_.feature_importance(importance_type='gain')
        kind='tree split gain; correlated features are not independent causes'
    np.testing.assert_allclose(contributions.sum(axis=1)+bias,score,rtol=1e-5,atol=1e-5)
    order=np.lexsort((feature.candidate_item.to_numpy(),feature.fusion_rank.to_numpy(),-score))[:3]
    example=[]
    for i in order:
        strongest=np.argsort(np.abs(contributions[i]))[::-1][:5]
        example.append({'candidate_item':int(feature.candidate_item.iloc[i]),'score':float(score[i]),
                        'original_fusion_rank':int(feature.fusion_rank.iloc[i]),
                        'contributions':{FEATURES[j]:float(contributions[i,j]) for j in strongest}})
    write_json(LOCAL/'learned-explanation-example.json',{'query_id':frame.query_id,'model':selection['selected_learner'],
        'top_three':example,'additive_score_check_passed':True,'warning':'Local development example; contributions are not causal or calibrated probabilities.'})
    importance_frame=pd.DataFrame({'feature':FEATURES,'importance':importance,'absolute_importance':np.abs(importance),'type':kind}).sort_values('absolute_importance',ascending=False)
    importance_frame.to_csv(REPORT/'feature-importance.csv',index=False)
    assert con.execute("SELECT count(*) FROM events WHERE ts>='2014-09-24'").fetchall()[0][0]==0
    assert con.execute("SELECT count(*) FROM queries WHERE target_time>='2014-09-24'").fetchall()[0][0]==0
    con.close()
    write_json(REPORT/'verification.json',{'verified_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
        'verifier_code_sha256':sha(__file__),
        'models_manifest_sha256':sha(REPORT/'models.json'),'selection_sha256':sha(REPORT/'selection.json'),
        'validation_sha256':sha(REPORT/'validation.json'),'stress_sha256':sha(REPORT/'development_stress.json'),
        'independent_sql_metrics_recomputed':True,'same_candidate_coverage_for_all_learners':True,
        'selected_real_query_rank_reproduced':True,'additive_explanation_verified':True,
        'stress_not_used_for_selection_or_refit':True,'reference_reports_unchanged':True,
        'training_matrix_hashes_verified':True,'validation_selection_independently_recomputed':True,
        'feature_importance_sha256':sha(REPORT/'feature-importance.csv'),
        'local_explanation_sha256':sha(LOCAL/'learned-explanation-example.json'),
        'final_event_rows':0,'final_target_rows':0,'final_accessed':False,'aws_spend_usd':0.0})
    print('Independent learned-score, candidate-coverage, selection and explanation verification passed.',flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage',choices=['features','results'])
    p.add_argument('--split')
    args=p.parse_args()
    if args.split is not None:
        require_split(args.split)
        if args.stage!='features':
            p.error('--split is only valid for the features stage')
    if args.stage=='features':
        if args.split is None:
            p.error('features requires --split')
        verify_features(args.split)
    else:
        verify_results()


if __name__=='__main__':
    main()
