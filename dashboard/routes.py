"""FastAPI routes: static page, token auth, aggregated metric endpoints."""
from __future__ import annotations

import hmac
import os
import time
import logging
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, JSONResponse

from dashboard import metrics
from dashboard.app import DB_PATH, DASHBOARD_PAGE
log = logging.getLogger('edpalm.dashboard')

TOKEN = (os.environ.get('DASHBOARD_TOKEN') or '').strip()


def require_token(authorization: str = Header(default='')) -> None:
    """Constant-time bearer check; disabled access fails closed."""
    if not TOKEN:
        raise HTTPException(status_code=503, detail='DASHBOARD_TOKEN is not configured')
    supplied = authorization.removeprefix('Bearer ').strip()
    if not supplied or not hmac.compare_digest(supplied, TOKEN):
        raise HTTPException(status_code=401, detail='invalid token')


def create_app() -> FastAPI:
    app = FastAPI(title='EdPalm Dashboard', docs_url=None, redoc_url=None)
    started = time.monotonic()

    @app.get('/')
    def index():
        if not DASHBOARD_PAGE.exists():
            raise HTTPException(status_code=404, detail='dashboard page not found')
        return FileResponse(DASHBOARD_PAGE, media_type='text/html')

    @app.get('/api/health')
    def health(_=Depends(require_token)):
        return {'status': 'ok', 'uptime_seconds': round(time.monotonic() - started, 1),
                'database_found': DB_PATH.exists()}

    @app.get('/api/metrics')
    def all_metrics(days: int = 14, _=Depends(require_token)):
        days = max(1, min(days, 365))
        try:
            return {
                'days': days,
                'funnel': metrics.funnel(days),
                'speed': metrics.response_speed(days),
                'health': metrics.health(),
                'tariffs': metrics.tariffs(),
                'objections': metrics.objections(days),
                'recent_handoffs': metrics.recent_handoffs(days),
                'daily': metrics.daily_activity(days),
            }
        except FileNotFoundError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except Exception as exc:  # never leak query internals
            log.warning('metrics error: %s', type(exc).__name__)
            raise HTTPException(status_code=500, detail='metrics query failed') from exc

    return app


app = create_app()
