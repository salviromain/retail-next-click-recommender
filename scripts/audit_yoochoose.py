#!/usr/bin/env python3
"""Structural audit and fixed local next-click pilot, without AWS or a project switch."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data/raw/yoochoose'
LOCAL = ROOT / 'data/processed/yoochoose'
OUT = ROOT / 'reports/yoochoose'
CFG_PATH = ROOT / 'config/yoochoose-audit.json'
CFG = json.loads(CFG_PATH.read_text())


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as f:
        while block := f.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def one(con, sql, params=None):
    cursor = con.execute(sql, params or [])
    return dict(zip([x[0] for x in cursor.description], cursor.fetchone()))


def ranked_candidates(current, transitions, popular, limit=100, repeat=False):
    candidates = ([current] if repeat else transitions.get(current, [])) + popular
    return list(dict.fromkeys(candidates))[:limit]


def clean_events(con):
    con.execute("""CREATE OR REPLACE TABLE clean AS SELECT * FROM events
        QUALIFY row_number() OVER (PARTITION BY session_id,ts,item,category ORDER BY event_idx)=1""")


def create_pairs(con, name):
    assert name in {'train', 'pilot'}
    con.execute(f"""CREATE OR REPLACE TABLE {name}_pairs AS SELECT * FROM
        (SELECT c.session_id,c.item,c.ts,row_number() OVER w AS prefix_clicks,
                lead(c.item) OVER w AS next_item,lead(c.ts) OVER w AS next_ts
         FROM clean c JOIN {name}_sessions s USING(session_id)
         WINDOW w AS (PARTITION BY c.session_id ORDER BY c.ts,c.event_idx))
        WHERE next_ts>ts""")


def contained(start, end, lower, upper):
    return start >= lower and end < upper


def summarize(pairs, ranks, mask=None):
    if mask is None:
        mask = np.ones(len(pairs), dtype=bool)
    selected = pairs.loc[mask]
    rank = ranks[mask]
    if not len(selected):
        return {'pairs': 0, 'sessions': 0}
    scores = pd.DataFrame({'session': selected.session_id.to_numpy(), 'hit10': (rank > 0) & (rank <= 10)})
    return {
        'pairs': len(selected), 'sessions': int(selected.session_id.nunique()),
        'hit_at_10': float(np.mean((rank > 0) & (rank <= 10))),
        'mrr_at_10': float(np.mean(np.where((rank > 0) & (rank <= 10), 1 / np.maximum(rank, 1), 0))),
        'hit_at_20': float(np.mean((rank > 0) & (rank <= 20))),
        'candidate_recall_at_100': float(np.mean(rank > 0)),
        'mean_session_hit_at_10': float(scores.groupby('session').hit10.mean().mean()),
    }


def bootstrap_session_difference(pairs, a, b):
    frame = pd.DataFrame({'session': pairs.session_id, 'diff': ((a > 0) & (a <= 10)).astype(float) - ((b > 0) & (b <= 10)).astype(float)})
    values = frame.groupby('session')['diff'].mean().to_numpy()
    rng = np.random.default_rng(2718)
    means = []
    for _ in range(100):
        means.extend(values[rng.integers(len(values), size=(20, len(values)))].mean(axis=1).tolist())
    return {'point_macro_hit10_difference': float(values.mean()),
            'percentile_95_interval': np.quantile(means, [.025, .975]).tolist(),
            'sessions': len(values), 'replicates': 2000,
            'caution': 'Session bootstrap within one week; shared items and time dependence remain. Not a causal uplift estimate.'}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    LOCAL.mkdir(parents=True, exist_ok=True)
    if (OUT / 'audit.json').exists():
        raise SystemExit('Audit already scored. Preserve the pilot and reserved final week; do not silently retune.')
    download = json.loads((RAW / 'download.json').read_text())
    archive_path = RAW / 'yoochoose-clicks.dat.zip'
    assert sha(archive_path) == download['sha256']
    path = LOCAL / 'yoochoose-clicks.dat'
    if not path.exists():
        with zipfile.ZipFile(archive_path) as archive:
            member = next(x for x in archive.namelist() if Path(x).name == path.name)
            with archive.open(member) as source, path.open('wb') as out:
                shutil.copyfileobj(source, out, 1024 * 1024)
    con = duckdb.connect(str(LOCAL / 'audit.duckdb'))
    con.execute("SET threads=1")
    con.execute("SET memory_limit='2GB'")
    con.execute("SET temp_directory=?", [str(LOCAL / 'spill')])
    print('Reading full click file with strict four-column parsing', flush=True)
    # Explicit schema avoids type inference silently changing IDs or category codes.
    con.execute("""CREATE OR REPLACE TABLE events AS
        SELECT row_number() OVER () AS event_idx,
               try_cast(session_raw AS BIGINT) AS session_id,
               try_cast(ts_raw AS TIMESTAMP) AS ts,
               try_cast(item_raw AS BIGINT) AS item, category
        FROM read_csv(?, header=false, auto_detect=false, delim=',',
          columns={'session_raw':'VARCHAR','ts_raw':'VARCHAR','item_raw':'VARCHAR','category':'VARCHAR'},
          strict_mode=true, ignore_errors=false)""", [str(path)])
    structural = one(con, """SELECT count(*) AS raw_rows, count(DISTINCT session_id) AS raw_sessions,
        count(DISTINCT item) AS raw_items, min(ts) AS first_timestamp, max(ts) AS last_timestamp,
        count(*) FILTER (WHERE session_id IS NULL OR session_id<=0 OR item IS NULL OR item<=0 OR ts IS NULL) AS invalid_id_or_timestamp_rows,
        count(*) FILTER (WHERE category IS NULL) AS missing_category_rows,
        count(DISTINCT category) AS category_codes FROM events""")
    assert structural['invalid_id_or_timestamp_rows'] == 0
    con.execute("SET threads=2")
    structural['file_order_time_decreases_within_session'] = one(con, """SELECT count(*) AS n FROM
        (SELECT ts, lag(ts) OVER (PARTITION BY session_id ORDER BY event_idx) AS prev FROM events)
        WHERE ts<prev""")['n']
    print('Deduplicating and auditing complete sessions', flush=True)
    clean_events(con)
    con.execute("""CREATE OR REPLACE TABLE sessions AS SELECT session_id, min(ts) AS start_ts,
        max(ts) AS end_ts, count(*) AS clicks, count(DISTINCT item) AS items,
        count(DISTINCT ts) AS timestamps FROM clean GROUP BY session_id""")
    structural['clean_rows'] = one(con, 'SELECT count(*) AS n FROM clean')['n']
    structural['exact_duplicate_rows_removed'] = structural['raw_rows'] - structural['clean_rows']
    structural['sessions'] = one(con, """SELECT count(*) AS total,
        count(*) FILTER (WHERE clicks=1) AS single_click,
        count(*) FILTER (WHERE clicks>=2) AS at_least_two_clicks,
        count(*) FILTER (WHERE items>=2) AS at_least_two_distinct_items,
        count(*) FILTER (WHERE timestamps>=2) AS at_least_two_distinct_timestamps,
        count(*) FILTER (WHERE clicks>timestamps) AS containing_tied_timestamps,
        quantile_cont(clicks,[0.5,0.9,0.99]) AS click_length_quantiles_50_90_99,
        max(clicks) AS maximum_clicks,
        quantile_cont(epoch(end_ts-start_ts),[0.5,0.9,0.99]) AS duration_seconds_quantiles_50_90_99,
        max(epoch(end_ts-start_ts)) AS maximum_duration_seconds FROM sessions""")
    structural['adjacent_pairs'] = one(con, """SELECT count(*) AS total,
        count(*) FILTER (WHERE next_ts=ts) AS tied_timestamp_pairs,
        count(*) FILTER (WHERE next_ts>ts) AS strictly_future_pairs,
        count(*) FILTER (WHERE next_ts>ts AND next_item=item) AS strictly_future_repeat_item_pairs
        FROM (SELECT ts,item,lead(ts) OVER w AS next_ts, lead(item) OVER w AS next_item
        FROM clean WINDOW w AS (PARTITION BY session_id ORDER BY ts,event_idx)) WHERE next_ts IS NOT NULL""")
    structural['category_code_counts'] = con.execute('SELECT category,count(*) AS rows FROM events GROUP BY category ORDER BY rows DESC LIMIT 10').fetchdf().to_dict('records')
    structural['daily_click_counts'] = con.execute('SELECT cast(ts AS DATE) AS day,count(*) AS rows FROM events GROUP BY day ORDER BY day').fetchdf().to_dict('records')
    end = structural['last_timestamp'].date() + dt.timedelta(days=1)
    reserve_start = end - dt.timedelta(days=CFG['reserved_final_days'])
    pilot_start = reserve_start - dt.timedelta(days=CFG['pilot_days'])
    train_start = pilot_start - dt.timedelta(days=CFG['training_days'])
    splits = {}
    for name, lower, upper in [('train', train_start, pilot_start), ('pilot', pilot_start, reserve_start), ('reserved', reserve_start, end)]:
        con.execute(f"CREATE OR REPLACE TABLE {name}_sessions AS SELECT * FROM sessions WHERE start_ts>=? AND end_ts<?", [lower,upper])
        splits[name] = dict(start_inclusive=lower, end_exclusive=upper, **one(con, f'SELECT count(*) AS sessions, sum(clicks) AS clicks FROM {name}_sessions'))
    # Simpler explicit boundary diagnostic; contained sessions never appear in multiple splits.
    for name, lower, upper in [('train',train_start,pilot_start),('pilot',pilot_start,reserve_start),('reserved',reserve_start,end)]:
        splits[name]['boundary_crossing_sessions_excluded'] = one(con, 'SELECT count(*) AS n FROM sessions WHERE (start_ts<? AND end_ts>=?) OR (start_ts<? AND end_ts>=?)', [lower,lower,upper,upper])['n']
    for name in ['train','pilot']:
        create_pairs(con, name)
        splits[name]['strictly_future_pairs'] = one(con, f'SELECT count(*) AS n FROM {name}_pairs')['n']
    assert one(con, 'SELECT count(*) AS n FROM train_sessions JOIN pilot_sessions USING(session_id)')['n'] == 0
    print('Fit fixed popularity and first-order transition references on earlier sessions', flush=True)
    pop = con.execute('SELECT c.item,count(*) AS n FROM clean c JOIN train_sessions s USING(session_id) GROUP BY c.item ORDER BY n DESC,c.item').fetchdf()
    popular = pop.item.head(100).tolist()
    known = set(pop.item)
    trans = con.execute("""SELECT item,next_item,n FROM
        (SELECT item,next_item,count(*) AS n FROM train_pairs GROUP BY item,next_item)
        QUALIFY row_number() OVER (PARTITION BY item ORDER BY n DESC,next_item)<=100
        ORDER BY item,n DESC,next_item""").fetchdf()
    transitions = trans.groupby('item',sort=False).next_item.agg(list).to_dict()
    pairs = con.execute('SELECT * FROM pilot_pairs ORDER BY session_id,ts,prefix_clicks').fetchdf()
    assert len(pairs)>0
    seen = pairs.next_item.isin(known).to_numpy()
    different = (pairs.next_item != pairs.item).to_numpy()
    ranks = {name:np.zeros(len(pairs),dtype=np.int16) for name in CFG['models']}
    pop_rank = {item:i+1 for i,item in enumerate(popular)}
    ranks['training_click_popularity'] = pairs.next_item.map(pop_rank).fillna(0).to_numpy(dtype=np.int16)
    for current, indexes in pairs.groupby('item',sort=False).indices.items():
        for name, repeat in [('last_item_then_popularity',True),('first_order_transition_then_popularity',False)]:
            pool = ranked_candidates(current,transitions,popular,repeat=repeat)
            lookup = {item:i+1 for i,item in enumerate(pool)}
            ranks[name][indexes] = pairs.iloc[indexes].next_item.map(lookup).fillna(0).to_numpy(dtype=np.int16)
    metrics = {}
    for name, rank in ranks.items():
        metrics[name] = {'all':summarize(pairs,rank), 'different_next_item':summarize(pairs,rank,different), 'target_unseen_in_training':summarize(pairs,rank,~seen)}
    bootstrap = bootstrap_session_difference(pairs, ranks['first_order_transition_then_popularity'],ranks['training_click_popularity'])
    pairs_info = {
        'rows':len(pairs), 'repeat_current_item_fraction':float(np.mean(~different)),
        'target_seen_in_training_fraction':float(seen.mean()),
        'current_item_seen_in_training_fraction':float(pairs.item.isin(known).mean()),
        'current_has_training_transition_fraction':float(pairs.item.isin(transitions).mean()),
        'unique_target_items':int(pairs.next_item.nunique()), 'training_unique_items':len(known),
    }
    pairs['target_seen_in_training'] = seen
    for name, rank in ranks.items():
        pairs[name+'_rank'] = rank
    pairs.to_csv(LOCAL / 'pilot-predictions.csv',index=False)
    result = dict(completed_at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                  config=CFG,config_sha256=sha(CFG_PATH),script_sha256=sha(Path(__file__)),
                  source=download,structural=structural,splits=splits,pilot=pairs_info,
                  models=metrics,paired_session_bootstrap=bootstrap,
                  reserved_final_week_scored=False,aws_spend_usd=0.0,
                  original_paper_click_count=33040175,
                  runtime={'duckdb':duckdb.__version__,'pandas':pd.__version__,'numpy':np.__version__})
    (OUT / 'audit.json').write_text(json.dumps(result,indent=2,default=str)+'\n')
    con.close()
    print(json.dumps({'splits':splits,'pilot':pairs_info,'models':metrics,'bootstrap':bootstrap},indent=2,default=str),flush=True)


if __name__ == '__main__':
    main()
