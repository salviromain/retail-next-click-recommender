"""Export label-independent candidates/features for the next ranking milestone."""
from collections import Counter, OrderedDict
import datetime as dt
import json
from pathlib import Path
import time

import duckdb
import numpy as np
import pandas as pd

from .baselines import load
from .data import LOCAL, REPORT, SETTINGS, connect_snapshot, sha, sql_path, write_json

SOURCES=['transition','time_decay_transition','cooccurrence_cosine','cooccurrence_shrunk','session_knn','prefix','popularity']
FEATURES=['fusion_rank','training_clicks','training_session_support','candidate_in_prefix','candidate_is_last','prefix_occurrences','prefix_distance','observed_prefix_length','elapsed_seconds']+[field for source in SOURCES for field in [source+'_rank',source+'_score']]


def candidate_features(model,prefix,elapsed_seconds,rankings,native):
    """No target/label argument. Only observed-prefix and frozen-model inputs."""
    pool=np.asarray(rankings['fusion'],dtype=np.int64)
    count=len(pool)
    indexes=np.array([model.item_index.get(int(i),-1) for i in pool])
    known=indexes>=0
    clicks=np.zeros(count,dtype=np.int64);support=np.zeros(count,dtype=np.int64)
    clicks[known]=model.counts[indexes[known]]
    support[known]=model.support[indexes[known]]
    occurrences=Counter(int(i) for i in prefix)
    distance={}
    for offset,item in enumerate(reversed(prefix)):
        distance.setdefault(int(item),offset)
    frame=pd.DataFrame({
        'candidate_item':pool,'fusion_rank':np.arange(1,count+1,dtype=np.int16),
        'training_clicks':clicks,'training_session_support':support,
        'candidate_in_prefix':np.array([int(i) in occurrences for i in pool],dtype=bool),
        'candidate_is_last':pool==int(prefix[-1]),
        'prefix_occurrences':np.array([occurrences.get(int(i),0) for i in pool],dtype=np.int16),
        'prefix_distance':np.array([distance.get(int(i),-1) for i in pool],dtype=np.int16),
        'observed_prefix_length':np.full(count,len(prefix),dtype=np.int16),
        'elapsed_seconds':np.full(count,elapsed_seconds,dtype=np.float32),
    })
    for source in SOURCES:
        values=native[source]
        rank={item:r+1 for r,item in enumerate(values)}
        frame[source+'_rank']=np.array([rank.get(int(i),0) for i in pool],dtype=np.int16)
        frame[source+'_score']=np.array([values.get(int(i),0.0) for i in pool],dtype=np.float32)
    return frame


def export():
    target=LOCAL/'training_candidates'
    if target.exists() or (REPORT/'training-export.json').exists():
        raise FileExistsError('Training export already exists; do not silently change the pool')
    model=load()
    con=connect_snapshot('ranker_train')
    queries=con.execute('SELECT * FROM training_queries ORDER BY session_id,position').fetchdf()
    con.close()
    target.mkdir()
    out=duckdb.connect()
    frames=[];diagnostics=[];parts=[];cache=OrderedDict();rows=0
    start=time.perf_counter()
    def flush():
        nonlocal rows
        if not frames:
            return
        batch=pd.concat(frames,ignore_index=True)
        rows+=len(batch)
        if rows>SETTINGS['ranker_training_query_cap']*SETTINGS['candidate_limit']:
            raise ValueError('Candidate row cap exceeded')
        path=target/f'part-{len(parts):04d}.parquet'
        out.register('batch',batch)
        out.execute(f'COPY batch TO {sql_path(path)} (FORMAT PARQUET, COMPRESSION ZSTD)')
        parts.append({'name':path.name,'rows':len(batch),'sha256':sha(path),'bytes':path.stat().st_size})
        frames.clear()
    print(f'Exporting actual top-200 pools/features for {len(queries):,} sampled ranker-training prefixes',flush=True)
    for index,row in enumerate(queries.itertuples(index=False)):
        prefix=[int(x) for x in row.prefix_items]
        key=tuple(prefix[-SETTINGS['prefix_context_limit']:])
        if key in cache:
            ranking,native=cache.pop(key);cache[key]=(ranking,native)
        else:
            ranking,native=model.rank_all(prefix);cache[key]=(ranking,native)
            if len(cache)>256:
                cache.popitem(last=False)
        frame=candidate_features(model,prefix,float(row.elapsed_seconds),ranking,native)
        # Attach targets only after the candidate list and all input features exist.
        frame['query_id']=row.query_id
        frame['session_id']=row.session_id
        frame['label']=(frame.candidate_item==int(row.target_item)).astype(np.int8)
        frame['session_query_weight']=float(row.session_query_weight)
        frame['pointwise_row_weight']=float(row.session_query_weight)/len(frame)
        assert frame.candidate_item.nunique()==len(frame)
        assert int(frame.label.sum()) in (0,1)
        diagnostics.append({'query_id':row.query_id,'session_id':row.session_id,'target_item':int(row.target_item),
                            'candidate_rows':len(frame),'target_retrieved':bool(frame.label.any()),
                            'session_query_weight':float(row.session_query_weight)})
        frames.append(frame)
        if len(frames)>=256:
            flush()
        if (index+1)%2000==0:
            print(f'Training export: {index+1:,}/{len(queries):,}, {time.perf_counter()-start:.1f}s',flush=True)
    flush()
    diagnostic=pd.DataFrame(diagnostics)
    out.register('diagnostic',diagnostic)
    query_path=LOCAL/'training-retrieval-diagnostics.parquet'
    out.execute(f'COPY diagnostic TO {sql_path(query_path)} (FORMAT PARQUET, COMPRESSION ZSTD)')
    weight=diagnostic.groupby('session_id').session_query_weight.sum().to_numpy()
    np.testing.assert_allclose(weight,np.ones_like(weight))
    result={
        'exported_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'split':'ranker_train',
        'queries':len(diagnostic),'sessions':int(diagnostic.session_id.nunique()),'candidate_rows':rows,
        'queries_with_retrieved_target':int(diagnostic.target_retrieved.sum()),
        'queries_with_no_retrieved_target':int((~diagnostic.target_retrieved).sum()),
        'candidate_recall_at_200':float(diagnostic.target_retrieved.mean()),
        'input_features':FEATURES,'metadata_not_features':['candidate_item','query_id','session_id'],
        'supervision_not_features':['label','session_query_weight','pointwise_row_weight'],
        'target_injection':False,'positive_labels_added_after_feature_generation':True,
        'miss_groups_retained_in_export':True,'session_query_weights_sum_to_one':True,
        'part_files':parts,'diagnostic_sha256':sha(query_path),
        'fit_manifest_sha256':sha(REPORT/'fit.json'),'dataset_manifest_sha256':sha(REPORT/'dataset.json'),
        'training_code_sha256':sha(__file__),'seconds':time.perf_counter()-start,
        'learned_ranker_trained':False,'final_accessed':False,'aws_spend_usd':0.0,
    }
    write_json(REPORT/'training-export.json',result)
    out.close()
    print(json.dumps({key:val for key,val in result.items() if key not in ['part_files','input_features']},indent=2),flush=True)
