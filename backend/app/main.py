"""FastAPI application entry point.

Wires routers, CORS, WebSocket endpoint, and a Postgres LISTEN
loop that forwards notifications from Procrastinate tasks to
WebSocket clients (spec 007).
"""

import asyncio
import json
import logging
from contextlib import asynccontextmanager

import jwt
import psycopg
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.core.settings import settings
from app.routers.auth import router as auth_router
from app.routers.deadlines import router as deadlines_router
from app.routers.drafts import router as drafts_router
from app.routers.files import router as files_router
from app.routers.portal import router as portal_router
from app.tasks import procrastinate_app
from app.websocket import manager

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    listener_task = asyncio.create_task(_listen_pg_notifications())
    procrastinate_app.open()
    try:
        yield
    finally:
        listener_task.cancel()
        procrastinate_app.close()


app = FastAPI(title="PatentFlow TR API", version="0.1.0", lifespan=lifespan)

app.include_router(auth_router)
app.include_router(files_router)
app.include_router(deadlines_router)
app.include_router(drafts_router)
app.include_router(portal_router)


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


def _mount_frontend() -> None:
    """Serve the built SPA at /app, keeping the root URL namespace for the
    API routes the specs define (ADR-0006). Hashed build output is served
    straight from disk; every other path under /app returns index.html so
    react-router can resolve it client-side (deep links like
    /app/files/{id})."""
    index = settings.frontend_dist / "index.html"
    if not index.is_file():
        logger.warning("No SPA build at %s -- skipping /app mount", settings.frontend_dist)
        return

    app.mount(
        "/app/assets",
        StaticFiles(directory=settings.frontend_dist / "assets"),
        name="assets",
    )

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


_mount_frontend()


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
