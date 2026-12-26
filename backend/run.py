#!/usr/bin/env python3
"""Start PE Deal OS: one server, one URL.

- loads the repo-root .env (copied from .env.example on first run)
- generates a random access code if APP_PASSWORD is still empty
- picks the first free port from 8000
- serves the bundled web interface and the API from a single process
- opens the browser (disable with PE_NO_OPEN=1)
"""

from __future__ import annotations

import os
import secrets
import shutil
import socket
import sys
import threading
import webbrowser

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BACKEND_DIR)
ENV_PATH = os.path.join(ROOT, ".env")
EXAMPLE_PATH = os.path.join(ROOT, ".env.example")


def _read_env_value(text: str, key: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith(f"{key}="):
            return stripped.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def ensure_env() -> tuple[str, str, str]:
    """Return (access_code, mock_mode, env_created_note)."""
    created = ""
    if not os.path.isfile(ENV_PATH) and os.path.isfile(EXAMPLE_PATH):
        shutil.copyfile(EXAMPLE_PATH, ENV_PATH)
        created = "created .env from .env.example"
    text = ""
    if os.path.isfile(ENV_PATH):
        with open(ENV_PATH, "r", encoding="utf-8") as fh:
            text = fh.read()

    code = _read_env_value(text, "APP_PASSWORD")
    if not code and "APP_PASSWORD=" in text:
        # First run: generate a code and persist it, so the next start prints the same one.
        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
        code = "".join(secrets.choice(alphabet) for _ in range(6))
        lines = text.splitlines()
        replaced = False
        for i, line in enumerate(lines):
            if line.strip().startswith("APP_PASSWORD="):
                lines[i] = f"APP_PASSWORD={code}"
                replaced = True
        if not replaced:
            lines.append(f"APP_PASSWORD={code}")
        with open(ENV_PATH, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        created = (created + "; generated access code").strip("; ")

    mock = _read_env_value(text, "MOCK_MODE") or "true"
    return code, mock, created


def pick_port(start: int = 8000, end: int = 8020) -> int:
    for port in range(start, end):
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", port))
            return port
        except OSError:
            pass
        finally:
            s.close()
    raise RuntimeError("No free port found between 8000 and 8019")


def main() -> int:
    if sys.version_info < (3, 11):
        print("PE Deal OS needs Python 3.11 or newer.")
        return 1

    # Line-buffered output: the banner must appear immediately, even when piped.
    try:
        sys.stdout.reconfigure(line_buffering=True)  # type: ignore[attr-defined]
    except Exception:
        pass

    code, mock, note = ensure_env()

    # Make sure the app sees the .env values as real environment variables.
    if os.path.isfile(ENV_PATH):
        with open(ENV_PATH, "r", encoding="utf-8") as fh:
            for raw in fh:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                key, value = key.strip(), value.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = value

    os.chdir(BACKEND_DIR)
    sys.path.insert(0, BACKEND_DIR)
    import uvicorn  # noqa: E402
    from main import app  # noqa: E402

    port = pick_port()
    url = f"http://127.0.0.1:{port}"
    rule = "─" * 52
    print()
    print(f"  PE DEAL OS  ·  One system, six layers")
    print(f"  {rule}")
    print(f"  Open         {url}")
    if code:
        print(f"  Access code  {code}        (stored in .env; edit APP_PASSWORD to change)")
    else:
        print("  Access code  off          (APP_PASSWORD is empty in .env)")
    tier_line = "mock mode — zero API keys needed" if mock.lower() in ("1", "true", "yes", "on") else "LIVE models — see .env"
    print(f"  Mode         {tier_line}")
    if note:
        print(f"  Setup        {note}")
    print(f"  Stop         Ctrl+C")
    print(f"  {rule}")
    print()

    # Open the browser once the server is listening (skip with PE_NO_OPEN=1).
    if os.environ.get("PE_NO_OPEN", "0") != "1":
        def _open() -> None:
            try:
                webbrowser.open(url)
            except Exception:
                pass

        threading.Timer(1.4, _open).start()

    try:
        uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
    except KeyboardInterrupt:
        pass
    print("\n  Stopped PE Deal OS.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
