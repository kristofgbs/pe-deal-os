#!/usr/bin/env python3
"""Import a KBO/BCE enterprise list (CSV) into kbo_seed_enterprises.

The weekly radar scans this table to find candidate enterprises by NACE code
and region before it calls a live provider per candidate. That keeps API
quota usage low: one cheap search instead of a full-database crawl.

Usage:
    cd backend
    python scripts/import_kbo_seed.py path/to/enterprises.csv
    python scripts/import_kbo_seed.py path/to/enterprises.csv --truncate

CSV columns (header required, order free, extras ignored):
    enterprise_number   KBO/BCE number, e.g. 0403.170.701 or 0403170701
    nace_code           NACE-BEL code, e.g. 4322 (first 4 digits matter)
    name                optional company name
    region              optional: flanders | brussels | wallonia | all
    status              optional: active (default) | stopped
    municipality        optional city name

Rows with an invalid KBO number get a mod-97 check; invalid rows are skipped
and counted. Nothing is fetched from the network by this script.
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import db  # noqa: E402
import kbo_adapter  # noqa: E402

REGION_ALIASES = {
    "flanders": "flanders", "vlaanderen": "flanders", "vlg": "flanders", "be-vlg": "flanders",
    "brussels": "brussels", "brussel": "brussels", "bru": "brussels", "be-bru": "brussels",
    "wallonia": "wallonia", "wallonie": "wallonia", "wal": "wallonia", "be-wal": "wallonia",
}


def _norm_region(value: str) -> str:
    return REGION_ALIASES.get((value or "").strip().lower(), "all")


def _pick(row: dict, *names: str) -> str:
    lowered = {str(k).strip().lower(): (v or "") for k, v in row.items() if k is not None}
    for name in names:
        if lowered.get(name, "").strip():
            return lowered[name].strip()
    return ""


def import_csv(path: str, truncate: bool = False) -> dict:
    db.init_db()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    inserted = updated = skipped = 0
    seen: set[str] = set()
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise SystemExit("CSV has no header row.")
        with db._lock, db._connect() as conn:
            if truncate:
                conn.execute("DELETE FROM kbo_seed_enterprises")
            for raw in reader:
                ent_raw = _pick(raw, "enterprise_number", "ondernemingsnummer", "kbo", "kbo_number", "bce")
                try:
                    ent = kbo_adapter.normalize_enterprise_number(ent_raw)
                except kbo_adapter.KboValidationError:
                    skipped += 1
                    continue
                if ent in seen:
                    skipped += 1
                    continue
                seen.add(ent)
                nace = _pick(raw, "nace_code", "nace", "nacebel", "nacebel2008", "activity")
                nace = "".join(ch for ch in nace if ch.isdigit())[:8]
                if not nace:
                    skipped += 1
                    continue
                status = (_pick(raw, "status") or "active").lower()
                if status in ("actief", "active"):
                    status = "active"
                exists = conn.execute(
                    "SELECT 1 FROM kbo_seed_enterprises WHERE enterprise_number = ?", (ent,)
                ).fetchone()
                conn.execute(
                    """
                    INSERT INTO kbo_seed_enterprises
                        (enterprise_number, name, nace_code, region, status, municipality, source, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(enterprise_number) DO UPDATE SET
                        name = excluded.name, nace_code = excluded.nace_code, region = excluded.region,
                        status = excluded.status, municipality = excluded.municipality,
                        source = excluded.source, updated_at = excluded.updated_at
                    """,
                    (
                        ent,
                        _pick(raw, "name", "benaming", "company_name") or None,
                        nace,
                        _norm_region(_pick(raw, "region", "regio", "gewest")),
                        status,
                        _pick(raw, "municipality", "gemeente", "city") or None,
                        f"csv:{os.path.basename(path)}",
                        now,
                    ),
                )
                if exists:
                    updated += 1
                else:
                    inserted += 1
    return {"inserted": inserted, "updated": updated, "skipped": skipped}


def main() -> None:
    parser = argparse.ArgumentParser(description="Import a KBO CSV into the radar seed table.")
    parser.add_argument("csv_path", help="Path to the CSV file")
    parser.add_argument("--truncate", action="store_true", help="Clear the seed table before importing")
    args = parser.parse_args()
    if not os.path.isfile(args.csv_path):
        raise SystemExit(f"File not found: {args.csv_path}")
    stats = import_csv(args.csv_path, truncate=args.truncate)
    print(
        f"Imported {stats['inserted']} new, updated {stats['updated']}, "
        f"skipped {stats['skipped']} invalid rows."
    )


if __name__ == "__main__":
    main()
