"""Create a development-only snapshot; no reserved targets enter its tables."""
import datetime as dt
import hashlib
import json
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
PROJECT_PATH = ROOT / 'config/recommendation-project.json'
SETTINGS_PATH = ROOT / 'config/local-baselines.json'
PROJECT = json.loads(PROJECT_PATH.read_text())
SETTINGS = json.loads(SETTINGS_PATH.read_text())
ALLOWED = tuple(SETTINGS['allowed_splits'])
LOCAL = ROOT / 'data/processed/recommendation' / SETTINGS['run_id']
REPORT = ROOT / 'reports/recommendation' / SETTINGS['run_id']


class FinalTestAccessError(ValueError):
    pass


def require_development_split(name):
    if name not in ALLOWED:
        raise FinalTestAccessError(f'{name!r} is unavailable to development commands; final access is forbidden')
    block = PROJECT['splits'][name]
    if block['end_exclusive'] > PROJECT['splits']['final_test']['start']:
        raise FinalTestAccessError('Development block reaches the reserved period')
    return block


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as f:
        while block := f.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def write_json(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value, indent=2, default=str) + '\n')


def sql_path(path):
    return "'" + str(Path(path).resolve()).replace("'", "''") + "'"


def scalar(con, sql, parameters=None):
    return con.execute(sql, parameters or []).fetchone()[0]


def configure(con, temp):
    con.execute('SET threads=2')
    con.execute("SET memory_limit='2GB'")
    con.execute('SET temp_directory=?', [str(temp)])


def create_temporal_tables(con, blocks):
    """Shared production path exercised on adversarial fixture events in tests."""
    cases = []
    cutoff = PROJECT['splits']['final_test']['start']
    for name, block in blocks.items():
        require_development_split(name)
        cases.append(f"WHEN start_ts >= TIMESTAMP '{block['start']}' AND end_ts < TIMESTAMP '{block['end_exclusive']}' THEN '{name}'")
    if scalar(con, 'SELECT count(*) FROM events WHERE ts>=?', [cutoff]):
        raise FinalTestAccessError('Reserved events present in development input')
    con.execute("""CREATE TABLE sessions AS SELECT *, CASE """ + ' '.join(cases) + """ END AS split FROM
        (SELECT session_id,min(ts) AS start_ts,max(ts) AS end_ts,count(*) AS clicks
         FROM events GROUP BY session_id)""")
    con.execute("""CREATE TABLE ordered AS SELECT b.*,
        row_number() OVER w AS position,lead(item) OVER w AS next_item,
        lead(ts) OVER w AS next_ts,lead(block_size) OVER w AS next_block_size
        FROM (SELECT e.*,s.split,count(*) OVER (PARTITION BY e.session_id,e.ts) AS block_size
              FROM events e JOIN sessions s USING(session_id) WHERE s.split IS NOT NULL) b
        WINDOW w AS (PARTITION BY session_id ORDER BY ts,event_idx)""")
    con.execute("""CREATE TABLE fit_edges AS SELECT session_id,item,next_item,ts,next_ts
        FROM ordered WHERE split='retrieval_fit' AND next_ts>ts AND block_size=1 AND next_block_size=1""")
    con.execute("""CREATE TABLE queries AS SELECT
        cast(session_id AS VARCHAR)||':'||cast(position AS VARCHAR) AS query_id,
        session_id,split,position,ts AS prediction_time,next_ts AS target_time,
        next_item AS target_item,prefix_items,epoch(ts-first_ts) AS elapsed_seconds
        FROM (SELECT *,list(item) OVER w AS prefix_items,first_value(ts) OVER w AS first_ts
              FROM ordered WHERE split<>'retrieval_fit'
              WINDOW w AS (PARTITION BY session_id ORDER BY position ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW))
        WHERE next_ts>ts AND block_size=1 AND next_block_size=1""")
    assert scalar(con, 'SELECT count(*) FROM queries WHERE prediction_time>=target_time') == 0
    assert scalar(con, 'SELECT count(*) FROM queries WHERE target_time>=?', [cutoff]) == 0
    assert scalar(con, 'SELECT count(*) FROM (SELECT session_id FROM sessions WHERE split IS NOT NULL GROUP BY session_id HAVING count(DISTINCT split)>1)') == 0
    assert scalar(con, 'SELECT count(*) FROM (SELECT query_id FROM queries GROUP BY query_id HAVING count(*)>1)') == 0


def create_samples(con):
    seed = SETTINGS['seed']
    con.execute(f"""CREATE TABLE query_sessions AS SELECT split,session_id,count(*) AS eligible_queries,
        md5(cast(session_id AS VARCHAR)||':{seed}') AS sample_hash FROM queries GROUP BY split,session_id""")
    cap = int(SETTINGS['evaluation_sessions_per_split'])
    con.execute(f"""CREATE TABLE evaluation_sessions AS SELECT * FROM query_sessions
        WHERE split IN ('validation','development_stress')
        QUALIFY row_number() OVER (PARTITION BY split ORDER BY sample_hash,session_id)<={cap}""")
    qcap = int(SETTINGS['ranker_training_query_cap'])
    con.execute(f"""CREATE TABLE training_sessions AS SELECT * FROM
        (SELECT *,sum(eligible_queries) OVER (ORDER BY sample_hash,session_id) AS cumulative_queries
         FROM query_sessions WHERE split='ranker_train') WHERE cumulative_queries<={qcap}""")
    con.execute("""CREATE TABLE training_queries AS SELECT q.*,1.0/s.eligible_queries AS session_query_weight
        FROM queries q JOIN training_sessions s USING(session_id,split)""")
    con.execute("""CREATE TABLE evaluation_queries AS SELECT q.*,1.0/s.eligible_queries AS session_query_weight
        FROM queries q JOIN evaluation_sessions s USING(session_id,split)""")
    assert scalar(con, 'SELECT count(*) FROM training_queries') <= qcap


def build():
    for name in ALLOWED:
        require_development_split(name)
    LOCAL.mkdir(parents=True, exist_ok=True)
    REPORT.mkdir(parents=True, exist_ok=True)
    target = LOCAL / 'development.duckdb'
    if target.exists() or (REPORT / 'dataset.json').exists():
        raise FileExistsError('This version already has a dataset; preserve it and use a new declared run for changes')
    source = ROOT / 'data/processed/yoochoose/audit.duckdb'
    audit = json.loads((ROOT / 'reports/yoochoose/audit.json').read_text())
    archive = ROOT / 'data/raw/yoochoose/yoochoose-clicks.dat.zip'
    assert sha(archive) == PROJECT['data']['sha256'] == audit['source']['sha256']
    source_hash = sha(source)
    cutoff = PROJECT['splits']['final_test']['start']
    lower = PROJECT['splits']['retrieval_fit']['start']
    temporary = LOCAL / 'development.building.duckdb'
    if temporary.exists():
        temporary.unlink()
    con = duckdb.connect(str(temporary))
    configure(con, LOCAL / 'spill')
    print('Copying only completed pre-final sessions into an isolated development snapshot', flush=True)
    con.execute(f'ATTACH {sql_path(source)} AS audited (READ_ONLY)')
    con.execute("""CREATE TABLE events AS SELECT c.event_idx,c.session_id,c.ts,c.item,c.category
        FROM audited.clean c JOIN audited.sessions s USING(session_id)
        WHERE c.ts>=? AND c.ts<? AND s.start_ts>=? AND s.end_ts<?""", [lower,cutoff,lower,cutoff])
    con.execute('DETACH audited')
    assert scalar(con, 'SELECT count(*) FROM (SELECT session_id,ts,item,category FROM events GROUP BY ALL HAVING count(*)>1)') == 0
    blocks = {name: require_development_split(name) for name in ALLOWED}
    print('Building dated prefixes, unambiguous adjacent targets and whole-session samples', flush=True)
    create_temporal_tables(con, blocks)
    create_samples(con)
    splits = {}
    for name in ALLOWED:
        table = con.execute('SELECT count(*),sum(clicks),min(start_ts),max(end_ts) FROM sessions WHERE split=?', [name]).fetchone()
        counts = {'sessions':table[0], 'events':table[1], 'first_event':table[2], 'last_event':table[3]}
        counts['unambiguous_pairs'] = scalar(con, 'SELECT count(*) FROM ordered WHERE split=? AND next_ts>ts AND block_size=1 AND next_block_size=1', [name])
        counts['pairs_excluded_for_ties'] = scalar(con, 'SELECT count(*) FROM ordered WHERE split=? AND next_ts IS NOT NULL AND (next_ts<=ts OR block_size<>1 OR next_block_size<>1)', [name])
        if name != 'retrieval_fit':
            counts['evaluable_sessions'] = scalar(con, 'SELECT count(*) FROM query_sessions WHERE split=?', [name])
        splits[name] = counts
    sample_stats = {}
    for table in ['training_queries','evaluation_queries']:
        sample_stats[table] = con.execute(f'SELECT split,count(*) AS queries,count(DISTINCT session_id) AS sessions FROM {table} GROUP BY split ORDER BY split').fetchdf().to_dict('records')
        con.execute(f'COPY (SELECT * FROM {table} ORDER BY session_id,position) TO {sql_path(LOCAL / (table + ".parquet"))} (FORMAT PARQUET, COMPRESSION ZSTD)')
    con.execute(f'COPY (SELECT * FROM queries ORDER BY split,session_id,position) TO {sql_path(LOCAL / "development_queries.parquet")} (FORMAT PARQUET, COMPRESSION ZSTD)')
    sample_path = LOCAL / 'sampled-session-ids.parquet'
    con.execute(f"COPY (SELECT 'train' AS purpose,* FROM training_sessions UNION ALL BY NAME SELECT 'evaluate' AS purpose,* FROM evaluation_sessions ORDER BY purpose,split,sample_hash) TO {sql_path(sample_path)} (FORMAT PARQUET)")
    excluded = scalar(con, 'SELECT count(*) FROM sessions WHERE split IS NULL')
    max_time = scalar(con, 'SELECT max(ts) FROM events')
    con.execute('CHECKPOINT')
    con.close()
    assert sha(source) == source_hash, 'Read-only source changed'
    temporary.rename(target)
    result = {
        'created_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
        'source_archive_sha256':sha(archive), 'source_audit_sha256':sha(ROOT / 'reports/yoochoose/audit.json'),
        'source_database_sha256_before':source_hash,'source_database_sha256_after':source_hash,
        'project_config_sha256':sha(PROJECT_PATH),'experiment_config_sha256':sha(SETTINGS_PATH),
        'data_code_sha256':sha(Path(__file__)), 'development_database_sha256':sha(target),
        'sample_ids_sha256':sha(sample_path), 'splits':splits,'samples':sample_stats,
        'internal_boundary_sessions_excluded':excluded,'maximum_development_event_time':max_time,
        'final_event_rows_materialized':0,'final_queries_materialized':0,'final_scored':False,
        'source_access':'Read-only pre-final event projection and previously audited session-boundary metadata; no reserved event/target materialization.',
        'dataset_files':{p.name:{'bytes':p.stat().st_size,'sha256':sha(p)} for p in LOCAL.glob('*.parquet')},
        'aws_spend_usd':0.0,'duckdb_version':duckdb.__version__,
    }
    write_json(REPORT / 'dataset.json', result)
    print(json.dumps({'splits':splits,'samples':sample_stats,'final_scored':False},indent=2,default=str),flush=True)


def connect_snapshot(split=None):
    if split is not None:
        require_development_split(split)
    manifest = json.loads((REPORT / 'dataset.json').read_text())
    if manifest['project_config_sha256'] != sha(PROJECT_PATH) or manifest['experiment_config_sha256'] != sha(SETTINGS_PATH):
        raise ValueError('Protocol changed after dataset creation')
    if manifest['data_code_sha256'] != sha(Path(__file__)):
        raise ValueError('Dataset code changed after creation; declare/rebuild a new version')
    con = duckdb.connect(str(LOCAL / 'development.duckdb'),read_only=True)
    configure(con, LOCAL / 'spill')
    return con
