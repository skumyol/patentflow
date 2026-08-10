"""FastAPI application entry point.

Wires routers, CORS, WebSocket endpoint, and a Postgres LISTEN
loop that forwards notifications from Procrastinate tasks to
WebSocket clients (spec 007).
"""

import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager

import jwt
import psycopg
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

import app.tasks  # noqa: F401 — triggers @app.task registration in all submodules
from app.core.procrastinate import procrastinate_app
from app.core.settings import settings
from app.routers.analytics import router as analytics_router
from app.routers.annuities import router as annuities_router
from app.routers.audit import router as audit_router
from app.routers.auth import router as auth_router
from app.routers.claim_comparison import router as claim_comparison_router
from app.routers.classification import router as classification_router
from app.routers.deadline_rules import router as deadline_rules_router
from app.routers.deadlines import router as deadlines_router
from app.routers.drafts import router as drafts_router
from app.routers.epats_checklists import router as epats_checklists_router
from app.routers.etebs import router as etebs_router
from app.routers.fee_schedule import router as fee_schedule_router
from app.routers.files import router as files_router
from app.routers.import_ import router as import_router
from app.routers.marksoft import router as marksoft_router
from app.routers.portal import router as portal_router
from app.routers.prior_art import router as prior_art_router
from app.routers.reports import router as reports_router
from app.routers.settings import router as settings_router
from app.websocket import manager

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # In test mode, open Procrastinate for job deferral but skip the PG
    # notification listener — it holds a connection that conflicts with
    # the test fixture's wipe between tests (deadlocks, FK violations).
    is_testing = os.environ.get("PATENTFLOW_TESTING") == "1"
    listener_task = None
    procrastinate_app.open()
    if not is_testing:
        listener_task = asyncio.create_task(_listen_pg_notifications())
    try:
        yield
    finally:
        if listener_task:
            listener_task.cancel()
        procrastinate_app.close()


app = FastAPI(title="PatentFlow TR API", version="0.1.0", lifespan=lifespan)

app.include_router(auth_router)
app.include_router(files_router)
app.include_router(deadlines_router)
app.include_router(drafts_router)
app.include_router(portal_router)
app.include_router(audit_router)
app.include_router(import_router)
app.include_router(reports_router)
app.include_router(etebs_router)
app.include_router(settings_router)
app.include_router(marksoft_router)
app.include_router(deadline_rules_router)
app.include_router(annuities_router)
app.include_router(fee_schedule_router)
app.include_router(epats_checklists_router)
app.include_router(analytics_router)
app.include_router(prior_art_router)
app.include_router(classification_router)
app.include_router(claim_comparison_router)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4001)
        return

    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        await websocket.close(code=4001)
        return

    firm_id = payload.get("firm_id")
    if not firm_id:
        await websocket.close(code=4001)
        return

    await manager.connect(websocket, firm_id)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await manager.disconnect(websocket)


def _mount_landing() -> bool:
    """Serve the public marketing page at / (ADR-0006). It is plain HTML/CSS
    shipped as source -- no build step -- and references styles.css and
    assets/ with relative URLs, so those are served from the same root
    namespace (no API route uses /assets or /styles.css). Returns False if the
    landing directory is missing (e.g. a backend-only checkout), so the SPA
    mount below can fall back to redirecting / to /app/."""
    index = settings.landing_dir / "index.html"
    if not index.is_file():
        logger.warning("No landing page at %s -- skipping / mount", settings.landing_dir)
        return False

    app.mount(
        "/assets",
        StaticFiles(directory=settings.landing_dir / "assets"),
        name="landing-assets",
    )

    @app.get("/styles.css", include_in_schema=False)
    def _landing_css() -> FileResponse:
        return FileResponse(settings.landing_dir / "styles.css")

    @app.get("/", include_in_schema=False)
    def _landing() -> FileResponse:
        return FileResponse(index)

    logger.info("Serving landing page from %s at /", settings.landing_dir)
    return True


def _mount_frontend(landing_mounted: bool) -> None:
    """Serve the built SPA at /app, keeping the root URL namespace for the
    API routes the specs define (ADR-0006). Hashed build output is served
    straight from disk; every other path under /app returns index.html so
    react-router can resolve it client-side (deep links like
    /app/files/{id})."""
    index = settings.frontend_dist / "index.html"
    if not index.is_file():
        logger.warning("No SPA build at %s -- skipping /app mount", settings.frontend_dist)
        # Without a SPA to send users to, / still needs to answer -- if the
        # landing page is there it already owns /; otherwise leave / to 404
        # rather than redirecting into a mount that does not exist.
        return

    app.mount(
        "/app/assets",
        StaticFiles(directory=settings.frontend_dist / "assets"),
        name="assets",
    )

    # / redirects to the app only when there is no public landing page owning
    # the root (ADR-0006). With the landing page mounted, / is its route.
    if not landing_mounted:
        @app.get("/", include_in_schema=False)
        def _root() -> RedirectResponse:
            return RedirectResponse("/app/")

    @app.get("/app", include_in_schema=False)
    @app.get("/app/{_client_route:path}", include_in_schema=False)
    def _spa(_client_route: str = "") -> FileResponse:
        # An unknown /app/* path is a client route, not a file -- except under
        # /app/assets, which is mounted above and never reaches here. A missing
        # asset must 404 rather than silently return HTML, or a stale bundle
        # reference turns into an unreadable "unexpected token '<'" at runtime.
        return FileResponse(index)

    logger.info("Serving SPA from %s at /app", settings.frontend_dist)


_mount_frontend(_mount_landing())


async def _listen_pg_notifications() -> None:
    """Background task: listens on Postgres NOTIFY channel
    'patentflow_events' and forwards messages to WebSocket clients
    via the connection manager."""
    conn = psycopg.connect(settings.procrastinate_database_url, autocommit=True)
    conn.execute("LISTEN patentflow_events")
    logger.info("Listening on Postgres channel 'patentflow_events'")

    loop = asyncio.get_running_loop()

    def _consume() -> dict | None:
        try:
            notify = next(conn.notifies(timeout=1.0))
            return json.loads(notify.payload)
        except StopIteration:
            return None

    while True:
        try:
            msg = await loop.run_in_executor(None, _consume)
            if msg:
                firm_id = msg.pop("firm_id", None)
                if firm_id:
                    await manager.send_to_firm(firm_id, msg)
        except Exception:
            logger.exception("Error in PG notification listener")
            await asyncio.sleep(1)
