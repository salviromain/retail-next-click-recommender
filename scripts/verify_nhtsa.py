#!/usr/bin/env python3
"""Download and audit a bounded NHTSA pilot using only the Python standard library.

Raw data stays local. Reports contain aggregate counts, not complaint narratives.
Run with --refresh to retrieve a new snapshot; otherwise cached files are reused.
"""

import argparse
import collections
import csv
import datetime as dt
import hashlib
import io
import json
from pathlib import Path
import re
import urllib.request
import zipfile


ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    "complaint_dictionary": "https://static.nhtsa.gov/odi/ffdd/cmpl/CMPL.txt",
    "recall_dictionary": "https://static.nhtsa.gov/odi/ffdd/rcl/RCL.txt",
    "complaints": "https://static.nhtsa.gov/odi/ffdd/cmpl/COMPLAINTS_RECEIVED_2020-2024.zip",
    "recalls": "https://static.nhtsa.gov/odi/ffdd/rcl/FLAT_RCL_POST_2010.zip",
}


def download(name, url, refresh):
    path = ROOT / "data/raw" / url.rsplit("/", 1)[1]
    metadata_path = path.with_suffix(path.suffix + ".metadata.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    if refresh or not path.exists() or not metadata_path.exists():
        print(f"Downloading {name}: {url}", flush=True)
        request = urllib.request.Request(url, headers={"User-Agent": "RecallForecastDataAudit/0.1"})
        temporary = path.with_suffix(path.suffix + ".part")
        with urllib.request.urlopen(request, timeout=60) as response, temporary.open("wb") as out:
            metadata = {
                "url": url,
                "downloaded_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                "http_status": response.status,
                "last_modified": response.headers.get("Last-Modified"),
                "etag": response.headers.get("ETag"),
            }
            while block := response.read(1024 * 1024):
                out.write(block)
        temporary.replace(path)
        metadata_path.write_text(json.dumps(metadata, indent=2) + "\n")
    metadata = json.loads(metadata_path.read_text())
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while block := file.read(1024 * 1024):
            digest.update(block)
    metadata.update(bytes=path.stat().st_size, sha256=digest.hexdigest())
    return path, metadata


def fields(path):
    found = re.findall(r"^\s*(\d+)\s+(\w+)\s+(?:CHAR|NUMBER)\(", path.read_text(), re.M)
    positions = [int(number) for number, _ in found]
    if positions != list(range(1, len(positions) + 1)):
        raise ValueError(f"Unexpected dictionary positions: {path}")
    return [name for _, name in found]


def records(path, names, stats):
    csv.field_size_limit(10_000_000)
    with zipfile.ZipFile(path) as archive:
        bad_member = archive.testzip()
        if bad_member:
            raise ValueError(f"ZIP checksum failed: {bad_member}")
        members = [member for member in archive.infolist() if not member.is_dir()]
        stats["archive_members"] = [member.filename for member in members]
        for member in members:
            with archive.open(member) as raw:
                text = io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
                for row in csv.reader(text, delimiter="\t", quoting=csv.QUOTE_NONE):
                    if not row:
                        continue
                    stats["physical_rows"] += 1
                    stats["field_counts"][len(row)] += 1
                    if len(row) != len(names):
                        stats["malformed_rows"] += 1
                        continue
                    if any("\ufffd" in value for value in row):
                        stats["rows_with_decode_replacement"] += 1
                    yield dict(zip(names, (value.strip() for value in row)))


def date(value):
    try:
        return dt.datetime.strptime(value, "%Y%m%d").date()
    except ValueError:
        return None


def entity(row):
    key = tuple(row[name].upper() for name in ("MAKETXT", "MODELTXT", "YEARTXT"))
    return key if all(key) and key[2].isdigit() and 1900 <= int(key[2]) <= 2030 else None


def component(value):
    # Deliberately simple diagnostic, NOT an approved modeling crosswalk.
    return value.upper().split(":", 1)[0].strip()


def base_stats():
    return collections.defaultdict(
        int,
        field_counts=collections.Counter(),
        malformed_rows=0,
        rows_with_decode_replacement=0,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    files, manifest = {}, {}
    for name, url in SOURCES.items():
        files[name], manifest[name] = download(name, url, args.refresh)
    complaint_fields = fields(files["complaint_dictionary"])
    recall_fields = fields(files["recall_dictionary"])
    if len(complaint_fields) != 51 or len(recall_fields) != 29:
        raise ValueError("Schema changed; inspect dictionaries before updating parser")

    complaints, recalls = base_stats(), base_stats()
    odi_ids, complaint_entities = set(), set()
    complaint_keys = set()
    complaint_dates = collections.defaultdict(set)
    complaint_components = collections.Counter()
    received_years = collections.Counter()
    available_dates = []
    for row in records(files["complaints"], complaint_fields, complaints):
        complaints["parsed_rows"] += 1
        odi_ids.add(row["ODINO"])
        complaints["blank_narrative_rows"] += not bool(row["CDESCR"])
        complaints["recall_mention_rows"] += bool(re.search(r"\brecall", row["CDESCR"], re.I))
        received, added = date(row["LDATE"]), date(row["DATEA"])
        complaints["invalid_received_date_rows"] += received is None
        complaints["invalid_added_date_rows"] += added is None
        if received:
            received_years[received.year] += 1
        if received and added:
            complaints["added_after_received_rows"] += added > received
            available = max(received, added)
            available_dates.append(available)
        else:
            available = None
        key = entity(row)
        root = component(row["COMPDESC"])
        complaint_components[root] += 1
        if key:
            complaint_entities.add(key)
            complaint_keys.add((*key, root))
            if available and root:
                complaint_dates[(*key, root)].add(available)
        else:
            complaints["invalid_entity_rows"] += 1

    campaigns, recall_entities, recall_keys = set(), set(), set()
    recall_components = collections.Counter()
    eligible_events, events_with_prior_complaints = set(), set()
    for row in records(files["recalls"], recall_fields, recalls):
        recalls["parsed_rows"] += 1
        campaigns.add(row["CAMPNO"])
        report_date = date(row["RCDATE"])
        recalls["invalid_report_date_rows"] += report_date is None
        if row["RCLTYPECD"].upper() != "V":
            continue
        recalls["vehicle_rows"] += 1
        key = entity(row)
        root = component(row["COMPNAME"])
        recall_components[root] += 1
        if not key:
            recalls["invalid_vehicle_entity_rows"] += 1
            continue
        recall_entities.add(key)
        joined = (*key, root)
        recall_keys.add(joined)
        # Bounded signal-availability check, not a training label or prevalence estimate.
        if report_date and dt.date(2021, 1, 1) <= report_date <= dt.date(2024, 12, 31):
            event = (row["CAMPNO"], *joined)
            eligible_events.add(event)
            if any(90 <= (report_date - available).days <= 365 for available in complaint_dates.get(joined, ())):
                events_with_prior_complaints.add(event)

    complaints.update(
        distinct_odi_numbers=len(odi_ids),
        distinct_valid_vehicle_keys=len(complaint_entities),
        received_year_row_counts=dict(sorted(received_years.items())),
        top_component_roots=complaint_components.most_common(20),
        availability_proxy_min=str(min(available_dates)) if available_dates else None,
        availability_proxy_max=str(max(available_dates)) if available_dates else None,
    )
    recalls.update(
        distinct_campaign_numbers_all_types=len(campaigns),
        distinct_valid_vehicle_keys=len(recall_entities),
        top_vehicle_component_roots=recall_components.most_common(20),
    )
    overlap = {
        "definition": "Exact uppercase make/model/year; component diagnostic uses text before first colon. No alias resolution or time constraint on key overlap.",
        "complaint_vehicle_keys_with_any_vehicle_recall": len(complaint_entities & recall_entities),
        "complaint_vehicle_component_keys": len(complaint_keys),
        "complaint_vehicle_component_keys_with_any_vehicle_recall": len(complaint_keys & recall_keys),
        "vehicle_recall_campaign_entity_component_events_2021_2024": len(eligible_events),
        "events_with_complaint_available_90_to_365_days_before_report": len(events_with_prior_complaints),
        "limitations": "Pilot complaints received 2020-2024 only. Current revised snapshots; no verified historical publication timestamps. Counts are not class prevalence, prediction performance, or validated component matches.",
    }
    report = {
        "audited_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "complaint_schema": complaint_fields,
        "recall_schema": recall_fields,
        "complaints": dict(complaints),
        "recalls": dict(recalls),
        "overlap": overlap,
        "sources": manifest,
    }
    target = ROOT / "reports/nhtsa_pilot_audit.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"report": str(target), "complaints": dict(complaints), "recalls": dict(recalls), "overlap": overlap}, indent=2))
    if complaints["malformed_rows"] or recalls["malformed_rows"]:
        raise SystemExit("Malformed records found: inspect report before using data")


if __name__ == "__main__":
    main()
