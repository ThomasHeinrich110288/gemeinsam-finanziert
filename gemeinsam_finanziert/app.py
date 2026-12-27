"""FastAPI-App — bewusst dünn (Legacy §17/§18).

Beim Start werden die Tabellen angelegt (idempotent, `db.init_db`); dazu `/healthz`,
statische Assets und die Routen (`routes.py`). Die reine Rechen-Schicht (`engine.py`)
bleibt strikt getrennt (Legacy §17).

Erste Einrichtung läuft **im Browser**: solange kein Projekt/Oberadmin existiert, führt
`/einrichten` durch die Einrichtung (routes.py) — kein Seed-Skript nötig.

Start lokal:  ./start.sh   →  http://127.0.0.1:8000
Gesundheit:   GET /healthz  →  "ok"
"""

from __future__ import annotations

import os
import secrets
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from gemeinsam_finanziert import APP_NAME, __version__, db, routes
from gemeinsam_finanziert.templating import language

__all__ = ["app", "create_app"]

_BASIS = Path(__file__).resolve().parent
_SECRET = os.environ.get("GF_SECRET") or secrets.token_urlsafe(32)
# Auf einer öffentlichen https-Domain das Session-Cookie als `Secure` markieren (nur über
# https gesendet, Legacy §19). Abgeleitet aus `GF_BASE_URL` (https…) oder explizit `GF_HTTPS=1`.
_HTTPS_ONLY = os.environ.get("GF_BASE_URL", "").startswith("https") or (
    os.environ.get("GF_HTTPS") == "1"
)


def create_app() -> FastAPI:
    db.init_db()

    app = FastAPI(title=APP_NAME, version=__version__)
    # same_site="lax" (Starlette-Default) bindet das Token-Cookie an die Site — pragmatischer
    # CSRF-Schutz für die zustandsändernden POSTs (Legacy §19).
    app.add_middleware(
        SessionMiddleware, secret_key=_SECRET, same_site="lax", https_only=_HTTPS_ONLY
    )

    @app.middleware("http")
    async def page_context(request, call_next):
        choice = request.query_params.get("lang")
        current = choice if choice in ("en", "de") else request.cookies.get("gf_lang")
        lang = "en" if current == "en" else "de"
        reset = language.set(lang)
        try:
            response = await call_next(request)
        finally:
            language.reset(reset)
        if choice in ("en", "de"):
            response.set_cookie("gf_lang", lang, max_age=31536000, secure=_HTTPS_ONLY, httponly=True)
        if not request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["Content-Language"] = lang
        return response

    static_dir = _BASIS / "static"
    if static_dir.is_dir():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    @app.get("/healthz", response_class=PlainTextResponse)
    def healthz() -> str:
        return "ok"

    app.include_router(routes.router)
    return app


app = create_app()
