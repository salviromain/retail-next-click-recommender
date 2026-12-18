"""Causal v3 candidate/features; v1/v2 code and evidence remain immutable."""
from collections import OrderedDict
import datetime as dt
import json
import pickle
import time

import duckdb
import numpy as np
import pandas as pd

from .data import ROOT, LOCAL as V1_LOCAL, REPORT as V1_REPORT, FinalTestAccessError, connect_snapshot, require_development_split, sha, sql_path, write_json
from . import refresh
from .training import FEATURES, candidate_features

CONFIG_PATH=ROOT/'config/learned-reranking.json'
CONFIG=json.loads(CONFIG_PATH.read_text())
LOCAL=ROOT/'data/processed/recommendation'/CONFIG['run_id']
REPORT=ROOT/'reports/recommendation'/CONFIG['run_id']
SPLITS=['ranker_train','validation','development_stress']


def require_split(name):
    require_development_split(name)
    if name not in SPLITS:
        raise FinalTestAccessError('Only declared training/development blocks are available')


def reference_seals():
    paths=list(V1_REPORT.iterdir())+list(refresh.REPORT.iterdir())
    return {str(p.relative_to(ROOT)):sha(p) for p in sorted(paths) if p.is_file()}


def check_references():
    info=json.loads((refresh.REPORT/'fit.json').read_text())
    assert info['refresh_code_sha256']==sha(ROOT/'src/retail_recommender/refresh.py')
    assert info['baseline_code_sha256']==sha(ROOT/'src/retail_recommender/baselines.py')
    assert info['source_database_sha256_before']==sha(V1_LOCAL/'development.duckdb')
    assert info['reference_report_hashes']==refresh.reference_hashes()
    return info


def query_cohort(con,split):
    require_split(split)
    if split=='ranker_train':
        frame=con.execute('SELECT q.*,s.start_ts AS session_start FROM training_queries q JOIN sessions s USING(session_id) ORDER BY q.session_id,q.position').fetchdf()
        frame['snapshot_cutoff']=frame.session_start.map(refresh.session_cutoff)
    else:
        frame=refresh.cohort(con,split)
    assert frame.query_id.is_unique
    assert frame.target_time.max()<pd.Timestamp('2014-09-24')
    return frame


def prepare_snapshots():
    require_split('ranker_train')
    LOCAL.mkdir(parents=True,exist_ok=True);REPORT.mkdir(parents=True,exist_ok=True)
    if (REPORT/'training-snapshots.json').exists():
        raise FileExistsError('Training snapshots are already frozen')
    seals=reference_seals();check_references()
    con=connect_snapshot('ranker_train')
    queries=query_cohort(con,'ranker_train')
    target=LOCAL/'training-snapshots';target.mkdir(exist_ok=True)
    records=[]
    for cutoff in sorted(queries.snapshot_cutoff.unique()):
        if not CONFIG['training_start']<=cutoff<CONFIG['training_end_exclusive']:
            raise ValueError('Training snapshot outside declared fitting block')
        path=target/(cutoff+'.pickle')
        if path.exists():
            raise FileExistsError('Unfinished snapshot already exists; do not silently replace')
        print(f'Fit ranker-training snapshot {cutoff}',flush=True)
        model,info=refresh.fit_one(con,cutoff)
        active=queries.loc[queries.snapshot_cutoff.eq(cutoff)]
        assert not set(active.session_id)&set(model.session_ids.tolist())
        with path.open('wb') as f:
            pickle.dump(model,f,protocol=pickle.HIGHEST_PROTOCOL)
        info.update(artifact_sha256=sha(path),artifact_bytes=path.stat().st_size,
                    minimum_assigned_session_start=active.session_start.min(),assigned_session_overlap=0,
                    assigned_queries=len(active),assigned_sessions=int(active.session_id.nunique()))
        records.append(info);del model
        print(json.dumps(info,default=str),flush=True)
    con.close()
    assert seals==reference_seals()
    write_json(REPORT/'training-snapshots.json',{
        'created_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'snapshots':records,
        'config_sha256':sha(CONFIG_PATH),'data_code_sha256':sha(__file__),
        'reference_report_hashes':seals,'source_database_sha256':sha(V1_LOCAL/'development.duckdb'),
        'final_accessed':False,'aws_spend_usd':0.0})


def snapshot_for(split,cutoff):
    require_split(split)
    refresh.validate_cutoff(cutoff)
    if split=='ranker_train':
        manifest=json.loads((REPORT/'training-snapshots.json').read_text())
        assert manifest['config_sha256']==sha(CONFIG_PATH)
        assert manifest['data_code_sha256']==sha(__file__)
        assert manifest['reference_report_hashes']==reference_seals()
        info=next(x for x in manifest['snapshots'] if x['cutoff_exclusive']==cutoff)
        path=LOCAL/'training-snapshots'/(cutoff+'.pickle')
        assert sha(path)==info['artifact_sha256']
        with path.open('rb') as f:
            model=pickle.load(f)
    else:
        manifest=json.loads((refresh.REPORT/'fit.json').read_text())
        info=next(x for x in manifest['snapshots'] if x['cutoff_exclusive']==cutoff)
        model=refresh.load_snapshot(info)
    assert pd.Timestamp(info['maximum_historical_end'])<pd.Timestamp(cutoff)
    return model,info


def export_features(split):
    require_split(split)
    target=LOCAL/'features'/split
    if target.exists() or (REPORT/(split+'-features.json')).exists():
        raise FileExistsError('Feature export already exists; preserve the completed run')
    check_references();seals=reference_seals()
    con=connect_snapshot(split)
    queries=query_cohort(con,split)
    reference=None
    if split!='ranker_train':
        reference=con.execute('SELECT * FROM read_parquet(?)',[str(refresh.LOCAL/(split+'-predictions.parquet'))]).fetchdf().set_index('query_id')
    con.close()
    target.mkdir(parents=True)
    out=duckdb.connect();parts=[];frames=[];diagnostics=[];rows=0;started=time.perf_counter()
    def flush():
        nonlocal rows
        if not frames:
            return
        batch=pd.concat(frames,ignore_index=True)
        rows+=len(batch)
        path=target/f'part-{len(parts):04d}.parquet'
        out.register('batch',batch)
        out.execute(f'COPY batch TO {sql_path(path)} (FORMAT PARQUET, COMPRESSION ZSTD)')
        parts.append({'name':path.name,'rows':len(batch),'sha256':sha(path),'bytes':path.stat().st_size})
        frames.clear()
    print(f'Regenerate causal {split} features: {len(queries):,} queries',flush=True)
    done=0
    for cutoff,indexes in queries.groupby('snapshot_cutoff',sort=True).indices.items():
        model,info=snapshot_for(split,cutoff)
        active=queries.iloc[indexes]
        assert active.session_start.min()>=pd.Timestamp(cutoff)
        assert not set(active.session_id)&set(model.session_ids.tolist())
        cache=OrderedDict();tick=time.perf_counter()
        for row in active.itertuples(index=False):
            prefix=[int(i) for i in row.prefix_items]
            key=tuple(prefix[-20:])
            if key in cache:
                rankings,native=cache.pop(key);cache[key]=(rankings,native)
            else:
                rankings,native=model.rank_all(prefix);cache[key]=(rankings,native)
                if len(cache)>256:
                    cache.popitem(last=False)
            feature=candidate_features(model,prefix,float(row.elapsed_seconds),rankings,native)
            assert len(feature)==CONFIG['candidate_limit'] and feature.candidate_item.is_unique
            # The candidate list and every feature are complete before target use.
            target_item=int(row.target_item)
            labels=(feature.candidate_item.to_numpy()==target_item).astype(np.int8)
            feature['query_id']=row.query_id;feature['session_id']=row.session_id
            feature['label']=labels
            feature['session_query_weight']=float(row.session_query_weight)
            feature['pointwise_row_weight']=float(row.session_query_weight)/len(feature)
            feature['snapshot_cutoff']=cutoff
            diag={'query_id':row.query_id,'session_id':row.session_id,'split':split,'snapshot_cutoff':cutoff,
                  'session_start':row.session_start,'prediction_time':row.prediction_time,'target_time':row.target_time,
                  'target_item':target_item,'last_item':prefix[-1],'position':row.position,
                  'target_retrieved':bool(labels.any()),'target_in_history':target_item in model.item_index,
                  'session_query_weight':float(row.session_query_weight),'candidate_rows':len(feature)}
            for method,items in rankings.items():
                rank=items.index(target_item)+1 if target_item in items else 0
                diag[method+'_rank']=rank
                if reference is not None:
                    assert rank==int(reference.at[row.query_id,'full_daily_refresh__'+method+'_rank']), (row.query_id,method)
            diagnostics.append(diag);frames.append(feature);done+=1
            if len(frames)>=256:
                flush()
        flush();del model
        print(f'{split} cutoff {cutoff}: {done:,}/{len(queries):,} queries; {time.perf_counter()-tick:.1f}s',flush=True)
    diag=pd.DataFrame(diagnostics).sort_values('query_id').reset_index(drop=True)
    out.register('diagnostics',diag)
    diag_path=LOCAL/(split+'-queries.parquet')
    out.execute(f'COPY diagnostics TO {sql_path(diag_path)} (FORMAT PARQUET, COMPRESSION ZSTD)')
    out.close()
    np.testing.assert_allclose(diag.groupby('session_id').session_query_weight.sum().to_numpy(),1)
    assert rows==len(diag)*CONFIG['candidate_limit']
    assert seals==reference_seals()
    result={'exported_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'split':split,
            'queries':len(diag),'sessions':int(diag.session_id.nunique()),'candidate_rows':rows,
            'queries_with_target':int(diag.target_retrieved.sum()),'queries_without_target':int((~diag.target_retrieved).sum()),
            'candidate_recall_at_200':float(diag.target_retrieved.mean()),'input_features':FEATURES,
            'id_label_weight_date_columns_are_not_features':True,'labels_attached_after_generation':True,
            'reference_ranks_reproduced':split!='ranker_train','query_metadata_sha256':sha(diag_path),'parts':parts,
            'config_sha256':sha(CONFIG_PATH),'data_code_sha256':sha(__file__),'reference_report_hashes':seals,
            'seconds':time.perf_counter()-started,'final_accessed':False,'aws_spend_usd':0.0}
    write_json(REPORT/(split+'-features.json'),result)
    print(json.dumps({k:v for k,v in result.items() if k not in ['parts','reference_report_hashes','input_features']},indent=2),flush=True)
