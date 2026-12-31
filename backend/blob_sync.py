"""Persist the SQLite database and generated reports in Vercel Blob.

Serverless instances do not share /tmp, so the app mirrors its state to a private
Vercel Blob store before and after each API request. Local runs and the Docker
image never import this module (no BLOB_STORE_ID => middleware is not installed).
"""

from __future__ import annotations

import os
import sys
from typing import Optional, Tuple

_PREFIX = "state"
_REPORT_PREFIX = "reports"
_DB_BLOB = f"praes/{_PREFIX}/pe_os.db"

_last_db_sig: Optional[Tuple[int, int]] = None
_remote_has_db = False
_synced_files: set[str] = set()
_error_logged = False


def enabled() -> bool:
    return bool(os.environ.get("BLOB_STORE_ID", "").strip())


def _log(message: str) -> None:
    print(f"[blob-sync] {message}", file=sys.stderr, flush=True)


def _blobs():
    from vercel.blob import sync as blob  # imported lazily: only needed on Vercel

    return blob


def _fresh(pathname: str) -> str:
    """Return the private blob URL with the CDN cache bypassed.

    Mirrors the JS SDK's ``useCache: false`` (``?cache=0``). The Python SDK
    percent-encodes query strings appended to a bare pathname, so build the
    full store URL here.
    """
    store = os.environ.get("BLOB_STORE_ID", "").strip()
    if store.startswith("store_"):
        store = store[len("store_"):]
    url = f"https://{store}.private.blob.vercel-storage.com/{pathname.lstrip('/')}"
    return f"{url}{'&' if '?' in url else '?'}cache=0"


def _sig(path: str) -> Optional[Tuple[int, int]]:
    try:
        st = os.stat(path)
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def _write_atomic(path: str, data: bytes) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp-{os.getpid()}"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)


def pull() -> None:
    """Load the latest database from Blob into /tmp before handling a request."""
    global _last_db_sig, _remote_has_db, _error_logged
    try:
        import db

        os.makedirs(db.DATA_DIR, exist_ok=True)
        os.makedirs(db.REPORTS_DIR, exist_ok=True)
        blob = _blobs()
        try:
            result = blob.get_blob(_fresh(_DB_BLOB), access="private")
        except blob.BlobNotFoundError:
            _remote_has_db = False
            _last_db_sig = _sig(db.DB_PATH)
            return
        _write_atomic(db.DB_PATH, result.body)
        _remote_has_db = True
        _last_db_sig = _sig(db.DB_PATH)
    except Exception as exc:  # keep the site serving even if Blob is unreachable
        if not _error_logged:
            _error_logged = True
            _log(f"pull failed: {exc!r}")


def _upload_reports() -> None:
    import db

    blob = _blobs()
    if not os.path.isdir(db.REPORTS_DIR):
        return
    root = os.path.realpath(db.REPORTS_DIR)
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            if rel in _synced_files:
                continue
            try:
                with open(full, "rb") as fh:
                    data = fh.read()
                blob.put_blob(
                    f"praes/{_REPORT_PREFIX}/{rel}",
                    data,
                    access="private",
                    allow_overwrite=True,
                    content_type="application/octet-stream",
                )
                _synced_files.add(rel)
            except Exception as exc:
                _log(f"report upload failed for {rel}: {exc!r}")


def push() -> None:
    """Persist the database (when changed) and any new report artefacts."""
    global _last_db_sig, _remote_has_db, _error_logged
    try:
        import db

        current = _sig(db.DB_PATH)
        if current is not None and (not _remote_has_db or current != _last_db_sig):
            blob = _blobs()
            with open(db.DB_PATH, "rb") as fh:
                data = fh.read()
            blob.put_blob(
                _DB_BLOB,
                data,
                access="private",
                allow_overwrite=True,
                content_type="application/octet-stream",
            )
            _remote_has_db = True
            _last_db_sig = current
        _upload_reports()
    except Exception as exc:
        if not _error_logged:
            _error_logged = True
            _log(f"push failed: {exc!r}")


def _pull_rel(rel: str) -> None:
    """Download one report artefact from Blob when it is not on local disk yet."""
    import db

    if not rel:
        return
    root = os.path.realpath(db.REPORTS_DIR)
    local = os.path.realpath(os.path.join(root, rel))
    if not local.startswith(root + os.sep):
        return
    key = rel.replace(os.sep, "/")
    if os.path.isfile(local):
        _synced_files.add(key)
        return
    blob = _blobs()
    try:
        result = blob.get_blob(
            _fresh(f"praes/{_REPORT_PREFIX}/{key}"),
            access="private",
        )
    except blob.BlobNotFoundError:
        return
    _write_atomic(local, result.body)
    _synced_files.add(key)


def pull_report_file(access_token: str, kind: str) -> None:
    """Fetch a report PDF/XLSX from Blob if this instance does not have it yet."""
    try:
        import db

        order = db.get_report_order_by_token(access_token)
        if not order or order.get("status") != "ready":
            return
        rel = order.get("pdf_path") if kind == "pdf" else order.get("xlsx_path")
        _pull_rel(str(rel or ""))
    except Exception as exc:
        _log(f"report pull failed: {exc!r}")


def pull_radar_export(access_token: str) -> None:
    """Fetch a radar Excel export from Blob if this instance does not have it yet."""
    try:
        import db

        sub = db.get_radar_subscription_by_token(access_token)
        if not sub:
            return
        _pull_rel(str(sub.get("last_export_path") or ""))
    except Exception as exc:
        _log(f"radar export pull failed: {exc!r}")
