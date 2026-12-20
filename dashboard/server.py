"""Read-only sales dashboard entry point.

    .venv/bin/python -m dashboard.server --host 127.0.0.1 --port 8000

The DASHBOARD_TOKEN environment variable must be set; without it the API
fails closed (503 on every metric request) rather than exposing customer
aggregates to anyone who can reach the port.
"""
from __future__ import annotations

import argparse
import logging
import os
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dashboard.app import DB_PATH  # noqa: E402
from dashboard.routes import TOKEN, app  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description='EdPalm read-only sales dashboard')
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8000)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s %(message)s')

    if not TOKEN:
        token_file = DB_PATH.parent / 'dashboard-admin.token'
        if token_file.exists():
            token_file.chmod(0o600)
        else:
            token_file.write_text(secrets.token_urlsafe(24) + '\n', encoding='ascii')
            token_file.chmod(0o600)
        print(
            'DASHBOARD_TOKEN is not set. A personal access code was generated in '
            f'{token_file}. Put it into .env as DASHBOARD_TOKEN=<code> and restart '
            'the service, or export it for this run.',
            file=sys.stderr,
        )
        raise SystemExit(2)
    if not DB_PATH.exists():
        print(f'Production database not found: {DB_PATH}', file=sys.stderr)
        raise SystemExit(2)

    import uvicorn

    # Loopback by default: access from the owner's machine goes through an
    # SSH tunnel, the port is never exposed to the internet.
    uvicorn.run(app, host=args.host, port=args.port, log_level='info')


if __name__ == '__main__':
    main()
