#!/usr/bin/env python3
"""Check recent recall coverage without computing holdout model performance."""

from collections import defaultdict
import csv
import io
import json
from pathlib import Path
import zipfile

from test_local_text import CFG,OUT,ROOT,day,sha


def main():
    by_year,by_month=defaultdict(set),defaultdict(set)
    dates=[]
    path=ROOT/"data/raw/FLAT_RCL_POST_2010.zip"
    with zipfile.ZipFile(path) as z:
        with z.open(z.namelist()[0]) as raw:
            for row in csv.reader(io.TextIOWrapper(raw,encoding="utf-8",errors="replace"),delimiter="\t",quoting=csv.QUOTE_NONE):
                if len(row)!=29 or row[10].strip()!="V":
                    continue
                value=row[15].strip()
                if len(value)!=8 or not value.isdigit():
                    continue
                by_year[value[:4]].add(row[1].strip())
                by_month[value[:6]].add(row[1].strip())
                dates.append(value)
    latest=max(dates)
    assert day(f"{latest[:4]}-{latest[4:6]}-{latest[6:]}") >= day(CFG["holdout_end"])+365+CFG["outcome_delay_buffer_days"]
    assert all(by_month[f"{year}{month:02d}"] for year in [2025,2026] for month in range(1,13) if year==2025 or month<=8)
    result={"source_sha256":sha(path),"latest_vehicle_report_date":latest,"vehicle_campaigns_by_year":{year:len(ids) for year,ids in sorted(by_year.items()) if year>="2015"},"vehicle_campaigns_by_month_2025_2026":{month:len(ids) for month,ids in sorted(by_month.items()) if month>="202501"},"interpretation":"Recent years/months are populated and the latest report date exceeds the chosen follow-up buffer. This is a consistency check, not proof every recall is present.","holdout_performance_inspected":False}
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/"source-coverage.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()
