#!/usr/bin/env python3
"""Verify saved pilot scores and boundaries; no refitting or reserved-week scoring."""
import datetime as dt
import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from audit_yoochoose import sha, summarize

ROOT = Path(__file__).resolve().parents[1]


def main():
    out = ROOT / 'reports/yoochoose'
    result = json.loads((out / 'audit.json').read_text())
    assert result['config_sha256'] == sha(ROOT / 'config/yoochoose-audit.json')
    assert result['script_sha256'] == sha(ROOT / 'scripts/audit_yoochoose.py')
    frame = pd.read_csv(ROOT / 'data/processed/yoochoose/pilot-predictions.csv')
    for name, metrics in result['models'].items():
        calculated = summarize(frame, frame[name+'_rank'].to_numpy())
        for key, value in metrics['all'].items():
            assert np.isclose(calculated[key], value), (name,key)
    con = duckdb.connect(str(ROOT / 'data/processed/yoochoose/audit.duckdb'), read_only=True)
    overlaps = {}
    for a,b in [('train','pilot'),('train','reserved'),('pilot','reserved')]:
        n = con.execute(f'SELECT count(*) FROM {a}_sessions JOIN {b}_sessions USING(session_id)').fetchone()[0]
        overlaps[a+'_'+b] = n
        assert n == 0
    assert con.execute("SELECT count(*) FROM information_schema.tables WHERE table_name='reserved_pairs'").fetchone()[0] == 0
    # Post-audit sensitivity, using only the exact same pilot predictions.
    ambiguous = con.execute("""SELECT DISTINCT p.session_id,p.ts,p.prefix_clicks FROM pilot_pairs p JOIN
        (SELECT session_id,ts FROM clean GROUP BY session_id,ts HAVING count(*)>1) t
        ON p.session_id=t.session_id AND (p.ts=t.ts OR p.next_ts=t.ts)""").fetchdf()
    indexes = pd.MultiIndex.from_frame(frame[['session_id','ts','prefix_clicks']].assign(ts=lambda x:pd.to_datetime(x.ts)))
    remove = indexes.isin(pd.MultiIndex.from_frame(ambiguous))
    assert remove.sum() == len(ambiguous)
    sensitivity = {name:summarize(frame, frame[name+'_rank'].to_numpy(), ~remove) for name in result['models']}
    count, non_z = 0, 0
    with (ROOT / 'data/processed/yoochoose/yoochoose-clicks.dat').open('rb') as source:
        for line in source:
            count += 1
            non_z += not line.split(b',',2)[1].endswith(b'Z')
    assert count == result['structural']['raw_rows']
    assert non_z == 0
    verification = {
        'verified_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
        'audit_sha256':sha(out / 'audit.json'), 'frozen_hashes_match':True,
        'saved_metrics_recomputed':True, 'independent_physical_line_count':count,
        'timestamps_without_utc_Z_suffix':non_z, 'session_overlap_counts':overlaps,
        'reserved_pairs_table_exists':False, 'reserved_final_week_scored':False,
        'timestamp_block_sensitivity':{'post_hoc':True, 'no_refitting':True,
            'pairs_removed':int(remove.sum()), 'models':sensitivity},
        'literature_comparison':{
            'original_challenge_paper_rows':33040175,
            'difference_from_original_paper':count-33040175,
            'independent_published_rows':33003944,
            'independent_published_sessions':9249729,
            'independent_published_items':52739,
            'source':'https://www.jstage.jst.go.jp/article/transinf/E101.D/5/E101.D_2017EDL8210/_pdf',
            'alternative_catalog':'https://github.com/RUCAIBox/RecSysDatasets/blob/master/dataset_info/YOOCHOOSE/README.md',
            'matches_independent_counts':count==33003944 and result['structural']['raw_sessions']==9249729 and result['structural']['raw_items']==52739,
            'note':'Independent published statistics corroborate the mirror version; they do not prove byte identity with the original unavailable source.'},
        'aws_spend_usd':0.0,
    }
    con.close()
    (out / 'verification.json').write_text(json.dumps(verification,indent=2)+'\n')
    print(json.dumps(verification,indent=2))


if __name__ == '__main__':
    main()
