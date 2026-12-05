"""KaamCrew for Home Chefs: FastAPI app (runs locally with uvicorn and on Vercel as a Python function).

Accounts and shops live in MongoDB (`MONGODB_URI`). Without that variable the app falls back to an
in-memory mongomock database, which is fine for local tries and tests but forgets everything on restart.
Secrets come from the environment (.env locally, Vercel env vars in production).
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from fastapi import FastAPI, HTTPException, Request  # noqa: E402
from fastapi.responses import JSONResponse, RedirectResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from fastapi.templating import Jinja2Templates  # noqa: E402

import config  # noqa: E402
from mongo_store import MongoStore  # noqa: E402


def connect_mongo() -> MongoStore:
    uri = config.env("MONGODB_URI")
    if config.env("VERCEL"):  # production: refuse to run on the in-memory fallback or a per-process secret
        missing = [n for n in ("MONGODB_URI", "SESSION_SECRET") if not config.env(n)]
        if missing:
            raise RuntimeError(f"set {', '.join(missing)} in the Vercel project environment variables")
    if uri:
        from pymongo import MongoClient
        client = MongoClient(uri, serverSelectionTimeoutMS=8000, appname="kaamcrew")
    else:
        import mongomock
        client = mongomock.MongoClient()
    store = MongoStore(client, config.env("MONGODB_DB", "kaamcrew") or "kaamcrew")
    try:
        store.ensure_indexes()
    except Exception:  # noqa: BLE001 - a slow cold start must not block the first request
        pass
    return store


def create_app(mstore: MongoStore | None = None) -> FastAPI:
    app = FastAPI(title="KaamCrew", docs_url=None, redoc_url=None)
    app.state.mstore = mstore or connect_mongo()
    app.state.templates = Jinja2Templates(directory=str(HERE / "templates"))
    app.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")

    @app.exception_handler(HTTPException)
    async def _redirects(request: Request, exc: HTTPException):
        # auth deps raise 303 with a Location header; everything else stays JSON
        if exc.status_code == 303 and exc.headers and exc.headers.get("Location"):
            return RedirectResponse(exc.headers["Location"], status_code=303)
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=exc.headers)

    import routes_api
    import routes_pages
    import routes_public
    import routes_setup
    app.include_router(routes_public.router)
    app.include_router(routes_api.router)
    app.include_router(routes_setup.router)
    app.include_router(routes_pages.router)
    return app


app = create_app()
