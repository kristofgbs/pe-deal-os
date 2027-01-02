"""Import the bundled public-company list used by weekly sector screening."""

from __future__ import annotations

import csv
import os
from typing import Optional

import db
import kbo_adapter

BUNDLED_KBO_SEED = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "seed_data", "kbo_seed_live.csv"
)


def ensure_kbo_seed(path: Optional[str] = None) -> int:
    """Import the bundled candidate list once, when the database is empty."""
    csv_path = path or BUNDLED_KBO_SEED
    with db._lock, db._connect() as conn:
        count = conn.execute("SELECT COUNT(*) AS c FROM kbo_seed_enterprises").fetchone()["c"]
    if count or not os.path.isfile(csv_path):
        return 0

    rows = []
    with open(csv_path, newline="", encoding="utf-8-sig") as fh:
        for raw in csv.DictReader(fh):
            try:
                enterprise_number = kbo_adapter.normalize_enterprise_number(raw.get("enterprise_number"))
            except (kbo_adapter.KboValidationError, TypeError, ValueError):
                continue
            nace_code = "".join(char for char in (raw.get("nace_code") or "") if char.isdigit())
            if not nace_code:
                continue
            status = (raw.get("status") or "active").strip().lower()
            rows.append({
                "enterprise_number": enterprise_number,
                "name": (raw.get("name") or "").strip() or None,
                "nace_code": nace_code,
                "region": (raw.get("region") or "all").strip().lower(),
                "status": "active" if status in ("active", "actief") else status,
                "municipality": (raw.get("municipality") or "").strip() or None,
                "source": "bundled",
            })

    if not rows:
        return 0
    imported = db.upsert_kbo_seed(rows)
    db.audit_log(
        actor="seed",
        action="kbo_seed_imported",
        sensitivity="public",
        details={"rows": imported, "source": "bundled"},
    )
    return imported
