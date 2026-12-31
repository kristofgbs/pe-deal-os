#!/usr/bin/env python3
"""Build a live KBO/BCE seed list for the free sector radar.

Queries the official KBO Public Search activity form for every radar sector
preset and a spread of Belgian municipalities, then writes a CSV compatible
with scripts/import_kbo_seed.py. Run this occasionally to refresh the list:

    cd backend
    python scripts/build_kbo_seed.py seed_data/kbo_seed_live.csv

Only public KBO/BCE data is used (no account or API key). Be polite: the
script spaces its requests and only fetches the first result page per query.
"""

from __future__ import annotations

import csv
import html
import re
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config  # noqa: E402
import kbo_adapter  # noqa: E402

BASE = "https://kbopub.economie.fgov.be/kbopub/zoekactiviteitform.html"

# Largest municipalities spread across Flanders, Brussels and Wallonia.
CITIES = [
    "Antwerpen", "Gent", "Brugge", "Leuven", "Hasselt", "Mechelen",
    "Brussel", "Liège", "Charleroi", "Namur", "Mons", "Wavre",
]

ROW_RE = re.compile(r'<tr class="(?:odd|even)">(.*?)</tr>', re.S)
NUM_RE = re.compile(r"toonondernemingps\.html\?ondernemingsnummer=(\d+)")
NAME_RE = re.compile(r'<td class="benaming">(.*?)</td>', re.S)
ADDR_RE = re.compile(r'<td class="nowrap">(.*?)</td>', re.S)
NACE_RE = re.compile(r"<td>(\d{2}\.\d{3})<br/></td>")
POSTAL_RE = re.compile(r"(\d{4})\s+")


def _text(fragment: str) -> str:
    raw = re.sub(r"<br\s*/?>", ", ", fragment)
    raw = re.sub(r"<[^>]+>", "", raw)
    return re.sub(r"\s+", " ", html.unescape(raw)).strip(" ,")


def _search(client: httpx.Client, nace: str, city: str) -> list[dict]:
    resp = client.get(BASE, params={
        "lang": "nl", "nacecodes": nace, "keuzeopzloc": "gem", "gemeente1": city,
        "_ondNP": "on", "ondRP": "true", "_ondRP": "on", "vest": "true", "_vest": "on",
        "filterEnkelActieve": "true", "_filterEnkelActieve": "on", "actionLu": "Zoek",
    })
    if resp.status_code != 200:
        return []
    rows: list[dict] = []
    for row in ROW_RE.findall(resp.text):
        num_match = NUM_RE.search(row)
        if not num_match:
            continue
        try:
            ent = kbo_adapter.normalize_enterprise_number(num_match.group(1).zfill(10))
        except kbo_adapter.KboValidationError:
            continue
        name_match = NAME_RE.search(row)
        addr_match = ADDR_RE.search(row)
        nace_match = NACE_RE.search(row)
        nace_code = nace_match.group(1).replace(".", "") if nace_match else nace
        address = _text(addr_match.group(1)) if addr_match else ""
        postal_match = POSTAL_RE.search(address)
        postal = postal_match.group(1) if postal_match else None
        region = kbo_adapter.region_from_postal(postal) or "all"
        is_enterprise = "ENT RP" in row
        rows.append({
            "enterprise_number": kbo_adapter.format_enterprise_number(ent),
            "nace_code": nace_code,
            "name": _text(name_match.group(1)) if name_match else "",
            "region": region,
            "status": "active",
            "municipality": city,
            "_is_enterprise": is_enterprise,
        })
    return rows


def main() -> int:
    out_path = Path(sys.argv[1] if len(sys.argv) > 1 else "seed_data/kbo_seed_live.csv")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    prefixes = []
    for preset in config.SECTOR_PRESETS:
        prefixes.extend(preset["nace_prefixes"])
    prefixes = list(dict.fromkeys(prefixes))

    seed: dict[str, dict] = {}
    queries = errors = 0
    headers = {"User-Agent": "Praes/1.0 (+https://praes.vercel.app)"}
    for nace in prefixes:
        for city in CITIES:
            with httpx.Client(headers=headers, timeout=30, follow_redirects=True) as client:
                client.get(BASE, params={"lang": "nl"})
                rows = _search(client, nace, city)
            queries += 1
            if not rows:
                errors += 1
            for row in rows:
                existing = seed.get(row["enterprise_number"])
                if existing is None or (row["_is_enterprise"] and not existing["_is_enterprise"]):
                    seed[row["enterprise_number"]] = row
            time.sleep(0.15)
        print(f"{nace}: {len(seed)} unique enterprises so far", flush=True)

    fields = ["enterprise_number", "nace_code", "name", "region", "status", "municipality"]
    with open(out_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for ent in sorted(seed):
            writer.writerow(seed[ent])
    print(f"Wrote {len(seed)} enterprises to {out_path} ({queries} queries, {errors} empty/errors)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
