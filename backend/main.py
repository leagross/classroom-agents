"""FastAPI backend for the virtual classroom of agents."""

import os

import anthropic
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

import auth
import billing
import config
import observability
import slack_bot
from agent_calls import MissingApiKeyError
from routers.after_lesson import router as after_lesson_router
from routers.catalog import router as catalog_router
from routers.chat import router as chat_router
from routers.sessions import router as sessions_router
from routers.syllabi import router as syllabi_router
from routers.tracks import router as tracks_router

WEB_DIST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web", "dist")

observability.setup_logging()
observability.init_sentry()  # before the app exists, so its routes are instrumented

app = FastAPI(title="Classroom of Agents")

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.cors_origins(),
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(SessionMiddleware, secret_key=config.session_secret())
app.add_middleware(observability.RequestLogMiddleware)  # added last = outermost

API_KEY_MISSING_DETAIL = "לא סופק מפתח API. הזן את מפתח ה-Anthropic האישי שלך בהגדרות (🔑)."
API_KEY_INVALID_DETAIL = "מפתח ה-API שהזנת לא תקין. בדוק אותו בהגדרות ונסה שוב."


@app.exception_handler(MissingApiKeyError)
def _missing_api_key_handler(request: Request, exc: MissingApiKeyError):
    """One place that turns a missing/invalid key into an HTTP error, instead
    of the same try/except pair repeated in six route bodies."""
    return JSONResponse(status_code=401, content={"detail": API_KEY_MISSING_DETAIL})


@app.exception_handler(anthropic.AuthenticationError)
def _invalid_api_key_handler(request: Request, exc: anthropic.AuthenticationError):
    return JSONResponse(status_code=401, content={"detail": API_KEY_INVALID_DETAIL})


for router in (sessions_router, chat_router, after_lesson_router, catalog_router, syllabi_router, tracks_router, slack_bot.router):
    app.include_router(router)
app.include_router(auth.router)
app.include_router(billing.router)

# Serve the built React app (web/dist). Vite's hashed JS/CSS live under
# /assets; everything else (including client-side routes like /pricing or
# /app that have no matching file on disk) falls back to index.html so
# React Router can take over — this must stay the LAST route registered,
# since FastAPI matches routes in registration order and every API route
# above needs to win first.
if os.path.isdir(os.path.join(WEB_DIST, "assets")):  # absent on a clean checkout that has not run `npm run build`
    app.mount("/assets", StaticFiles(directory=os.path.join(WEB_DIST, "assets")), name="web-assets")

# Pyodide (the in-browser Python runtime, see web/src/lib/codeRunner.js) and
# the worker script that loads it. Both are copied from web/public/ into
# web/dist/ by the Vite build; without this mount the catch-all below would
# answer them with index.html instead, which is not valid JavaScript.
if os.path.isdir(os.path.join(WEB_DIST, "pyodide")):  # absent until scripts/fetch_pyodide.sh has run
    app.mount("/pyodide", StaticFiles(directory=os.path.join(WEB_DIST, "pyodide")), name="pyodide")


@app.get("/favicon.svg")
def favicon():
    return FileResponse(os.path.join(WEB_DIST, "favicon.svg"))


@app.get("/pyWorker.js")
def py_worker():
    return FileResponse(os.path.join(WEB_DIST, "pyWorker.js"), media_type="text/javascript")


@app.get("/{full_path:path}")
def spa_fallback(full_path: str):
    return FileResponse(os.path.join(WEB_DIST, "index.html"))