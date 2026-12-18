#!/usr/bin/env python3
"""Independently verify saved local baseline evidence and development isolation."""
import datetime as dt
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))

import duckdb
import numpy as np
from retail_recommender.baselines import load
from retail_recommender.data import LOCAL, REPORT, ROOT, SETTINGS, SETTINGS_PATH, connect_snapshot, sha, sql_path, write_json
from retail_recommender.evaluation import metrics
from retail_recommender.training import candidate_features


def main():
    dataset=json.loads((REPORT/'dataset.json').read_text())
    fit=json.loads((REPORT/'fit.json').read_text())
    selection=json.loads((REPORT/'baseline-selection.json').read_text())
    export=json.loads((REPORT/'training-export.json').read_text())
    assert dataset['source_database_sha256_before']==dataset['source_database_sha256_after']==sha(ROOT/'data/processed/yoochoose/audit.duckdb')
    assert dataset['development_database_sha256']==sha(LOCAL/'development.duckdb')
    con=connect_snapshot('validation')
    assert con.execute("SELECT count(*) FROM events WHERE ts>='2014-09-24'").fetchone()[0]==0
    assert con.execute("SELECT count(*) FROM queries WHERE target_time>='2014-09-24'").fetchone()[0]==0
    assert con.execute("SELECT count(*) FROM information_schema.tables WHERE lower(table_name) LIKE '%final%' OR lower(table_name) LIKE '%reserved%'").fetchone()[0]==0
    assert con.execute('SELECT count(*) FROM training_sessions JOIN evaluation_sessions USING(session_id)').fetchone()[0]==0
    for split in SETTINGS['evaluation_splits']:
        report=json.loads((REPORT/(split+'.json')).read_text())
        path=LOCAL/(split+'-predictions.parquet')
        assert report['predictions_sha256']==sha(path)
        assert report['fit_manifest_sha256']==sha(REPORT/'fit.json')
        assert report['experiment_config_sha256']==sha(SETTINGS_PATH)
        assert report['evaluation_code_sha256']==sha(ROOT/'src/retail_recommender/evaluation.py')
        frame=con.execute(f'SELECT * FROM read_parquet({sql_path(path)})').fetchdf()
        assert len(frame)==report['queries']
        assert frame.session_id.nunique()==SETTINGS['evaluation_sessions_per_split']
        for name,scores in report['models'].items():
            values=metrics(frame,frame[name+'_rank'].to_numpy())
            for key,value in scores['overall'].items():
                assert np.isclose(value,values[key]),(split,name,key)
            for day,slice_scores in scores['daily'].items():
                actual=metrics(frame,frame[name+'_rank'].to_numpy(),frame.prediction_time.dt.strftime('%Y-%m-%d').eq(day).to_numpy())
                assert np.isclose(actual['mean_session_hit_at_10'],slice_scores['mean_session_hit_at_10'])
    assert selection['validation_result_sha256']==sha(REPORT/'validation.json')
    assert selection['fit_manifest_sha256']==sha(REPORT/'fit.json')
    files=LOCAL/'training_candidates/*.parquet'
    for part in export['part_files']:
        assert sha(LOCAL/'training_candidates'/part['name'])==part['sha256']
    stats=con.execute(f"""SELECT count(*),count(DISTINCT query_id),sum(label) FROM read_parquet({sql_path(files)})""").fetchone()
    assert stats[0]==export['candidate_rows']
    assert stats[1]==export['queries']
    assert stats[2]==export['queries_with_retrieved_target']
    assert con.execute(f"""SELECT count(*) FROM (SELECT query_id,count(*) n,count(DISTINCT candidate_item) d,sum(label) p
        FROM read_parquet({sql_path(files)}) GROUP BY query_id HAVING n<>d OR n>200 OR p>1)""").fetchone()[0]==0
    assert con.execute(f"""SELECT count(*) FROM read_parquet({sql_path(files)}) c JOIN training_queries q USING(query_id)
        WHERE c.label<>cast(c.candidate_item=q.target_item AS INTEGER)""").fetchone()[0]==0
    assert con.execute(f"""SELECT count(*) FROM (SELECT session_id,sum(pointwise_row_weight) w
        FROM read_parquet({sql_path(files)}) GROUP BY session_id HAVING abs(w-1)>1e-8)""").fetchone()[0]==0
    # Recompute real prefix-only features and candidate lists before examining its label.
    model=load()
    example=con.execute('SELECT * FROM training_queries ORDER BY session_id,position LIMIT 1').fetchdf().iloc[0]
    prefix=example.prefix_items.tolist()
    ranking,native=model.rank_all(prefix)
    rebuilt=candidate_features(model,prefix,example.elapsed_seconds,ranking,native)
    saved=con.execute(f'SELECT * FROM read_parquet({sql_path(files)}) WHERE query_id=? ORDER BY fusion_rank',[example.query_id]).fetchdf()
    for field in ['candidate_item']+export['input_features']:
        np.testing.assert_allclose(rebuilt[field].to_numpy(),saved[field].to_numpy(),rtol=1e-6)
    explain=model.explain(prefix,ranking['fusion'][0])
    write_json(LOCAL/'explanation-example.json',{'prefix':prefix,'explanation':explain,'source':'ranker_train, local only'})
    con.close()
    result={
        'verified_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
        'same_queries_for_every_model':True,'saved_metrics_and_daily_scores_recomputed':True,
        'source_database_unchanged':True,'development_database_unchanged':True,
        'final_events_in_snapshot':0,'final_targets_in_snapshot':0,'final_tables_in_snapshot':0,
        'training_evaluation_session_overlap':0,'candidate_rows_verified':stats[0],
        'candidate_queries_verified':stats[1],'positive_labels_verified':stats[2],
        'duplicate_candidates':0,'query_session_weights_verified':True,
        'real_prefix_features_and_candidates_recomputed':True,
        'example_explanation_saved_locally':True,'final_scored':False,'aws_spend_usd':0.0,
        'dataset_manifest_sha256':sha(REPORT/'dataset.json'),'fit_manifest_sha256':sha(REPORT/'fit.json'),
        'selection_manifest_sha256':sha(REPORT/'baseline-selection.json'),'training_export_manifest_sha256':sha(REPORT/'training-export.json'),
    }
    write_json(REPORT/'verification.json',result)
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
