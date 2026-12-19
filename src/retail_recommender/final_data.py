"""New gated final materialization and label-independent whole-session cohort."""
import json
import time

import duckdb

from . import final_release as release
from .data import ROOT, configure, sha, sql_path, write_json


def create_queries(con, start, end, cap, seed=2718):
    """Same immediate-pair/ambiguity/prefix definitions as v1, parameterized for replay."""
    con.execute('''CREATE OR REPLACE TEMP TABLE eligible_visits AS SELECT * FROM sessions
        WHERE start_ts>=cast(? AS TIMESTAMP) AND end_ts<cast(? AS TIMESTAMP)''', [start, end])
    con.execute('''CREATE OR REPLACE TEMP TABLE evaluation_ordered AS SELECT b.*,
        row_number() OVER w AS position,lead(item) OVER w AS next_item,
        lead(ts) OVER w AS next_ts,lead(block_size) OVER w AS next_block_size
        FROM (SELECT e.*,s.start_ts AS session_start,s.end_ts AS session_end,
              count(*) OVER (PARTITION BY e.session_id,e.ts) AS block_size
              FROM events e JOIN eligible_visits s USING(session_id)) b
        WINDOW w AS (PARTITION BY session_id ORDER BY ts,event_idx)''')
    con.execute('''CREATE OR REPLACE TEMP TABLE eligible_queries AS SELECT
        cast(session_id AS VARCHAR)||':'||cast(position AS VARCHAR) AS query_id,
        session_id,session_start,session_end,position,ts AS prediction_time,next_ts AS target_time,
        next_item AS target_item,prefix_items,epoch(ts-first_ts) AS elapsed_seconds,
        strftime(session_start,'%Y-%m-%d') AS snapshot_cutoff
        FROM (SELECT *,list(item) OVER w AS prefix_items,first_value(ts) OVER w AS first_ts
              FROM evaluation_ordered
              WINDOW w AS (PARTITION BY session_id ORDER BY position ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW))
        WHERE next_ts>ts AND block_size=1 AND next_block_size=1''')
    con.execute(f'''CREATE OR REPLACE TEMP TABLE chosen_visits AS SELECT * FROM
        (SELECT session_id,count(*) AS eligible_prefixes,
         md5(cast(session_id AS VARCHAR)||':{int(seed)}') AS sample_hash
         FROM eligible_queries GROUP BY session_id)
        ORDER BY sample_hash,session_id LIMIT {int(cap)}''')
    con.execute('''CREATE OR REPLACE TABLE selected_queries AS SELECT q.*,1.0/s.eligible_prefixes AS session_query_weight
        FROM eligible_queries q JOIN chosen_visits s USING(session_id) ORDER BY q.session_id,q.position''')
    assert con.execute('SELECT count(*) FROM selected_queries WHERE prediction_time>=target_time').fetchall()[0][0] == 0
    assert con.execute('SELECT count(*) FROM (SELECT query_id FROM selected_queries GROUP BY query_id HAVING count(*)<>1)').fetchall()[0][0] == 0
    assert con.execute('''SELECT count(*) FROM (SELECT session_id,sum(session_query_weight) AS weight
        FROM selected_queries GROUP BY session_id HAVING abs(weight-1)>1e-8)''').fetchall()[0][0] == 0


def open_data(resume=False):
    if (release.REPORT / 'dataset.json').exists():
        raise FileExistsError('Final cohort is already sealed; never rebuild it')
    locked = release.stage_start('access', resume)
    source = ROOT / 'data/processed/yoochoose/audit.duckdb'
    archive = ROOT / 'data/raw/yoochoose/yoochoose-clicks.dat.zip'
    assert sha(source) == locked['source_audit_database_sha256']
    assert sha(archive) == locked['source_archive_sha256']
    release.LOCAL.mkdir(parents=True, exist_ok=True)
    target = release.LOCAL / 'final.duckdb'
    if target.exists():
        raise FileExistsError('Unsealed final database exists; inspect the interrupted stage')
    temporary = release.LOCAL / 'final.building.duckdb'
    if temporary.exists():
        if not resume:
            raise FileExistsError('Unfinished final input exists')
        temporary.unlink()
    started = time.perf_counter()
    con = duckdb.connect(str(temporary))
    configure(con, release.LOCAL / 'spill')
    con.execute(f'ATTACH {sql_path(source)} AS audited (READ_ONLY)')
    con.execute('''CREATE TABLE events AS SELECT c.event_idx,c.session_id,c.ts,c.item,c.category
        FROM audited.clean c JOIN audited.sessions s USING(session_id)
        WHERE s.start_ts>=cast(? AS TIMESTAMP) AND s.end_ts<cast(? AS TIMESTAMP)
          AND c.ts>=cast(? AS TIMESTAMP) AND c.ts<cast(? AS TIMESTAMP)''',
                [release.CONFIG['history_start_inclusive'], release.CONFIG['final_end_exclusive']] * 2)
    con.execute('DETACH audited')
    con.execute('''CREATE TABLE sessions AS SELECT session_id,min(ts) AS start_ts,max(ts) AS end_ts,count(*) AS clicks
        FROM events GROUP BY session_id''')
    create_queries(con, release.CONFIG['final_start_inclusive'], release.CONFIG['final_end_exclusive'],
                   release.CONFIG['evaluation_sessions'], release.CONFIG['seed'])
    totals = {'eligible_sessions': con.execute('SELECT count(DISTINCT session_id) FROM eligible_queries').fetchall()[0][0],
              'eligible_queries': con.execute('SELECT count(*) FROM eligible_queries').fetchall()[0][0],
              'selected_sessions': con.execute('SELECT count(*) FROM chosen_visits').fetchall()[0][0],
              'selected_queries': con.execute('SELECT count(*) FROM selected_queries').fetchall()[0][0],
              'pairs_excluded_for_ambiguity': con.execute('''SELECT count(*) FROM evaluation_ordered
                  WHERE next_ts IS NOT NULL AND (next_ts<=ts OR block_size<>1 OR next_block_size<>1)''').fetchall()[0][0],
              'sessions_with_no_eligible_pair': con.execute('''SELECT count(*) FROM eligible_visits v
                  WHERE NOT EXISTS (SELECT 1 FROM eligible_queries q WHERE q.session_id=v.session_id)''').fetchall()[0][0],
              'final_start_boundary_crossing_sessions': con.execute('''SELECT count(*) FROM sessions
                  WHERE start_ts<cast(? AS TIMESTAMP) AND end_ts>=cast(? AS TIMESTAMP)''',
                       [release.CONFIG['final_start_inclusive']] * 2).fetchall()[0][0]}
    queries = release.LOCAL / 'selected-queries.parquet'
    con.execute(f'COPY (SELECT * FROM selected_queries ORDER BY session_id,position) TO {sql_path(queries)} (FORMAT PARQUET, COMPRESSION ZSTD)')
    days = con.execute('''SELECT snapshot_cutoff,count(*) AS queries,count(DISTINCT session_id) AS sessions,
        min(session_start) AS minimum_start,max(target_time) AS maximum_target FROM selected_queries
        GROUP BY snapshot_cutoff ORDER BY snapshot_cutoff''').fetchdf().to_dict('records')
    maximum = con.execute('SELECT max(ts) FROM events').fetchall()[0][0]
    assert {d['snapshot_cutoff'] for d in days} <= set(release.CONFIG['snapshot_cutoffs'])
    assert totals['selected_queries'] > 0
    assert totals['selected_sessions'] == min(release.CONFIG['evaluation_sessions'], totals['eligible_sessions'])
    con.execute('CHECKPOINT'); con.close()
    temporary.rename(target)
    assert sha(source) == locked['source_audit_database_sha256']
    assert sha(ROOT / 'data/processed/recommendation/temporal-baselines-v1/development.duckdb') == locked['development_database_sha256']
    write_json(release.REPORT / 'dataset.json', {'opened_at_utc': release.now(), 'counts': totals,
               'session_start_days': days, 'maximum_observed_event': maximum,
               'freeze_sha256': sha(release.REPORT / 'freeze.json'), 'access_sha256': sha(release.REPORT / 'access.json'),
               'database_sha256': sha(target), 'query_file_sha256': sha(queries), 'seconds': time.perf_counter()-started,
               'source_audit_database_sha256': locked['source_audit_database_sha256'],
               'final_accessed': True, 'final_scored': False, 'aws_spend_usd': 0.0})
    print(json.dumps(totals), flush=True)


def connect_final():
    release.verify_release()
    info = json.loads((release.REPORT / 'dataset.json').read_text())
    assert info['freeze_sha256'] == sha(release.REPORT / 'freeze.json')
    target = release.LOCAL / 'final.duckdb'
    assert sha(target) == info['database_sha256']
    con = duckdb.connect(str(target), read_only=True)
    configure(con, release.LOCAL / 'spill')
    return con
