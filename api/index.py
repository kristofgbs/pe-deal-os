"""Vercel Python entrypoint — exposes the FastAPI app as one serverless function.

Local development uses backend/run.py or uvicorn directly; this file exposes
the same FastAPI app on Vercel.
"""

from __future__ import annotations

import asyncio
import os
import re
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_BACKEND = os.path.join(_ROOT, "backend")
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

# Vercel's filesystem is read-only outside /tmp; state is mirrored to Blob.
os.environ.setdefault("PE_DATA_DIR", "/tmp/praes-data")
os.environ.setdefault("PE_DB_PATH", "/tmp/praes-data/pe_os.db")
os.environ.setdefault("PE_NO_OPEN", "1")

import blob_sync  # noqa: E402
import db  # noqa: E402
import seed_kbo  # noqa: E402
from main import app  # noqa: E402

# Serverless runtimes may skip ASGI lifespan events; ensure schema + seed exist.
db.init_db()
try:
    seed_kbo.ensure_kbo_seed()
except Exception:
    pass

# Serverless has no shared disk: mirror SQLite + report files to a private
# Vercel Blob store around every API call so all instances see the same state.
if blob_sync.enabled():
    _REPORT_PATH = re.compile(r"^/api/public/reports/([^/]+)/(pdf|xlsx)$")
    _RADAR_EXPORT_PATH = re.compile(r"^/api/public/radar/exports/([^/]+)$")

    @app.middleware("http")
    async def _blob_state_middleware(request, call_next):
        if not request.url.path.startswith("/api/"):
            return await call_next(request)
        await asyncio.to_thread(blob_sync.pull)
        # The pulled database may predate new columns or the bundled radar seed
        # list: migrate it and import the seed once before handling the request.
        try:
            await asyncio.to_thread(db.init_db)
            await asyncio.to_thread(seed_kbo.ensure_kbo_seed)
        except Exception:
            pass
        match = _REPORT_PATH.match(request.url.path)
        if match:
            await asyncio.to_thread(blob_sync.pull_report_file, match.group(1), match.group(2))
        radar_match = _RADAR_EXPORT_PATH.match(request.url.path)
        if radar_match:
            await asyncio.to_thread(blob_sync.pull_radar_export, radar_match.group(1))
        response = await call_next(request)
        await asyncio.to_thread(blob_sync.push)
        return response

__all__ = ["app"]
